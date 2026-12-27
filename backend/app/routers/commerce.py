"""Commerce REST API routes (restaurants, menus, carts, orders, SSE live tracking)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import AddToCartRequest, PlaceOrderRequest, UpdateCartRequest
from app.security import get_current_user, resolve_user_from_token
from app.services import commerce
from app.services.simulator import advance_orders_once, event_bus

router = APIRouter(prefix="/api", tags=["commerce"])


def _raise_http(err: commerce.CommerceError) -> None:
    status_map = {
        "RESTAURANT_NOT_FOUND": 404,
        "DISH_NOT_FOUND": 404,
        "ORDER_NOT_FOUND": 404,
        "CART_ITEM_NOT_FOUND": 404,
        "INVALID_CONFIRMATION_ID": 400,
        "CONFIRMATION_REQUIRED": 400,
        "CONFIRMATION_EXPIRED": 400,
        "CONFIRMATION_ALREADY_USED": 409,
        "HIGH_VALUE_CONFIRMATION_REQUIRED": 409,
        "RESTAURANT_CLOSED": 409,
        "DIFFERENT_RESTAURANT": 409,
        "CART_MODIFIED": 409,
        "CANNOT_CANCEL": 409,
        "DIET_VIOLATION": 422,
        "ALLERGEN_VIOLATION": 422,
        "GUARDRAIL_VIOLATION": 422,
        "EMPTY_CART": 400,
        "INVALID_QUANTITY": 400,
    }
    raise HTTPException(status_code=status_map.get(err.code, 400), detail=err.to_dict())


@router.get("/restaurants")
def list_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_only: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    only_open: bool = False,
    limit: int = Query(default=12, ge=1, le=30),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return commerce.search_restaurants(
        db,
        user,
        city=city,
        cuisine=cuisine,
        query=query,
        veg_only=veg_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        only_open=only_open,
        limit=limit,
    )


@router.get("/restaurants/{restaurant_id}/menu")
def restaurant_menu(
    restaurant_id: str,
    query: str | None = None,
    veg_only: bool | None = None,
    max_price: int | None = None,
    max_spice: int | None = None,
    min_spice: int | None = None,
    include_unsafe: bool = True,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.get_menu(
            db,
            user,
            restaurant_id=restaurant_id,
            query=query,
            veg_only=veg_only,
            max_price=max_price,
            max_spice=max_spice,
            min_spice=min_spice,
            include_unsafe=include_unsafe,
        )
    except commerce.CommerceError as err:
        _raise_http(err)


@router.get("/cart")
def get_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return commerce.view_cart(db, user)


@router.post("/cart/items")
def add_cart_item(
    payload: AddToCartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.add_to_cart(
            db,
            user,
            dish_id=payload.dish_id,
            quantity=payload.quantity,
            replace_cart=payload.replace_cart,
        )
    except commerce.CommerceError as err:
        _raise_http(err)


@router.patch("/cart/items/{dish_id}")
def patch_cart_item(
    dish_id: str,
    payload: UpdateCartRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.update_cart_item(db, user, dish_id=dish_id, quantity=payload.quantity)
    except commerce.CommerceError as err:
        _raise_http(err)


@router.delete("/cart")
def clear_user_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return commerce.clear_cart(db, user)


@router.post("/orders/preview")
def create_order_preview(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    try:
        return commerce.preview_order(db, user)
    except commerce.CommerceError as err:
        _raise_http(err)


@router.post("/orders")
def create_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        order = commerce.place_order(
            db,
            user,
            confirmation_id=payload.confirmation_id,
            high_value_confirmed=payload.high_value_confirmed,
        )
        event_bus.publish(order)
        return order
    except commerce.CommerceError as err:
        _raise_http(err)


@router.get("/orders")
def get_user_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, Any]:
    return {"orders": commerce.list_orders(db, user)}


@router.get("/orders/{order_id}")
def get_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        return commerce.track_order(db, user, order_id=order_id)
    except commerce.CommerceError as err:
        _raise_http(err)


@router.post("/orders/{order_id}/cancel")
def cancel_user_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    try:
        order = commerce.cancel_order(db, user, order_id=order_id)
        event_bus.publish(order)
        return order
    except commerce.CommerceError as err:
        _raise_http(err)


@router.post("/orders/simulator/tick")
def trigger_simulator_tick(user: User = Depends(get_current_user)) -> dict[str, Any]:
    """Deterministic helper endpoint to advance active orders by one step (useful for demos/tests)."""
    events = advance_orders_once()
    user_events = [e for e in events if e.get("user_id") == user.id]
    return {"advanced": len(user_events), "orders": user_events}


@router.get("/orders/{order_id}/events")
async def order_events_sse(
    order_id: str,
    request: Request,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """SSE stream pushing live status updates for a specific order."""
    auth_header = request.headers.get("Authorization")
    raw_token = token or (auth_header.split(" ", 1)[1] if auth_header and " " in auth_header else None)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing token")
    user = resolve_user_from_token(db, raw_token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")

    try:
        initial = commerce.track_order(db, user, order_id=order_id)
    except commerce.CommerceError as err:
        _raise_http(err)

    norm_id = initial["order_id"]

    async def stream():
        queue = event_bus.subscribe_order(norm_id)
        try:
            yield f"data: {json.dumps(initial)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(evt)}\n\n"
                    if evt.get("status") in {"DELIVERED", "CANCELLED"}:
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe_order(norm_id, queue)

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get("/events/orders")
async def user_orders_sse(
    request: Request,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """SSE stream pushing live status updates for ALL of the authenticated user's orders."""
    auth_header = request.headers.get("Authorization")
    raw_token = token or (auth_header.split(" ", 1)[1] if auth_header and " " in auth_header else None)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Missing token")
    user = resolve_user_from_token(db, raw_token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid token")

    user_id = user.id

    async def stream():
        queue = event_bus.subscribe_user(user_id)
        try:
            yield f"data: {json.dumps({'type': 'connected', 'user_id': user_id})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield f"data: {json.dumps(evt)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe_user(user_id, queue)

    return StreamingResponse(stream(), media_type="text/event-stream")
