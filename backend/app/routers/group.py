"""Group ordering routes: shareable links where friends add items to a shared cart."""

from __future__ import annotations

import secrets
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.guardrails import sanitize_restaurant_description
from app.models import Dish, GroupOrder, Restaurant, User
from app.schemas import GroupAddItemRequest, GroupCreateRequest
from app.security import get_current_user
from app.services import commerce

router = APIRouter(prefix="/api/group", tags=["group"])


def _serialize_group(db: Session, group: GroupOrder) -> dict[str, Any]:
    rest = db.get(Restaurant, group.restaurant_id) if group.restaurant_id else None
    subtotal = sum(int(item["unit_price"]) * int(item["quantity"]) for item in (group.items or []))
    return {
        "code": group.code,
        "host_name": group.host_name,
        "city": group.city,
        "status": group.status,
        "order_id": group.order_id,
        "restaurant": (
            {
                "id": rest.id,
                "name": rest.name,
                "cuisine": rest.cuisine,
                "is_open": rest.is_open,
                "description": sanitize_restaurant_description(rest.description),
            }
            if rest
            else None
        ),
        "items": list(group.items or []),
        "subtotal": subtotal,
    }


@router.post("")
def create_group_order(
    payload: GroupCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    rest_id: str | None = None
    if payload.restaurant_id:
        rest = db.get(Restaurant, payload.restaurant_id.strip().upper())
        if not rest:
            raise HTTPException(status_code=404, detail="Restaurant not found")
        if not rest.is_open:
            raise HTTPException(status_code=409, detail=f"{rest.name} is currently closed")
        rest_id = rest.id
    else:
        cart = commerce.view_cart(db, user)
        if cart.get("restaurant"):
            rest_id = cart["restaurant"]["id"]

    code = f"TWG-{secrets.token_hex(3).upper()}"
    group = GroupOrder(
        code=code,
        host_user_id=user.id,
        host_name=user.name,
        city=user.city,
        restaurant_id=rest_id,
        status="OPEN",
        items=[],
    )
    db.add(group)
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


@router.get("/{code}")
def get_group_order(code: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    group = db.get(GroupOrder, code.strip().upper())
    if not group:
        raise HTTPException(status_code=404, detail="Group order not found")

    # Provide browseable open restaurants in the host's city if restaurant not locked yet
    suggested_restaurants: list[dict[str, Any]] = []
    menu_dishes: list[dict[str, Any]] = []
    if group.restaurant_id:
        dishes = db.scalars(
            select(Dish).where(Dish.restaurant_id == group.restaurant_id).order_by(Dish.rating.desc())
        ).all()
        menu_dishes = [
            {
                "id": d.id,
                "name": d.name,
                "price": d.price,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": list(d.allergens or []),
                "rating": d.rating,
            }
            for d in dishes
        ]
    else:
        rests = db.scalars(
            select(Restaurant)
            .where(Restaurant.city.ilike(group.city), Restaurant.is_open.is_(True))
            .order_by(Restaurant.rating.desc())
            .limit(8)
        ).all()
        suggested_restaurants = [
            {"id": r.id, "name": r.name, "cuisine": r.cuisine, "rating": r.rating}
            for r in rests
        ]

    data = _serialize_group(db, group)
    data["menu_dishes"] = menu_dishes
    data["suggested_restaurants"] = suggested_restaurants
    return data


@router.post("/{code}/items")
def add_group_item(
    code: str,
    payload: GroupAddItemRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    group = db.get(GroupOrder, code.strip().upper())
    if not group:
        raise HTTPException(status_code=404, detail="Group order not found")
    if group.status != "OPEN":
        raise HTTPException(status_code=409, detail="This group order is already completed")

    dish = db.get(Dish, payload.dish_id.strip().upper())
    if not dish:
        raise HTTPException(status_code=404, detail="Dish not found")
    rest = db.get(Restaurant, dish.restaurant_id)
    if not rest or not rest.is_open:
        raise HTTPException(status_code=409, detail="Restaurant is closed")

    if group.restaurant_id and group.restaurant_id != rest.id:
        raise HTTPException(
            status_code=409,
            detail=f"Group order is locked to {group.restaurant_id}. Please choose a dish from that restaurant.",
        )

    group.restaurant_id = rest.id
    items = list(group.items or [])
    items.append({
        "id": uuid.uuid4().hex[:8],
        "contributor_name": payload.contributor_name.strip(),
        "dish_id": dish.id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "unit_price": dish.price,
        "quantity": payload.quantity,
    })
    group.items = items
    db.commit()
    db.refresh(group)
    return _serialize_group(db, group)


@router.post("/{code}/sync-to-cart")
def sync_group_to_host_cart(
    code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Import group items into the host's personal Twiggy cart (enforcing host diet/allergens!)."""
    group = db.get(GroupOrder, code.strip().upper())
    if not group or group.host_user_id != user.id:
        raise HTTPException(status_code=404, detail="Group order not found for your account")
    if not group.items:
        raise HTTPException(status_code=400, detail="No items in the group order yet")

    commerce.clear_cart(db, user)
    skipped: list[dict[str, str]] = []
    for item in group.items:
        try:
            commerce.add_to_cart(
                db,
                user,
                dish_id=item["dish_id"],
                quantity=int(item["quantity"]),
                replace_cart=False,
                added_by=item["contributor_name"],
            )
        except commerce.CommerceError as err:
            skipped.append({"dish": item["name"], "contributor": item["contributor_name"], "reason": err.message})

    return {"cart": commerce.view_cart(db, user), "skipped": skipped}
