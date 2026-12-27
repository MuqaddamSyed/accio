"""Background order lifecycle simulator and SSE event pub/sub."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import Order, utcnow
from app.services.commerce import ORDER_FLOW, _serialize_order

STATUS_NOTES = {
    "ACCEPTED": "Restaurant accepted your order",
    "PREPARING": "Chef is preparing your dishes",
    "OUT_FOR_DELIVERY": "Delivery partner picked up your order",
    "DELIVERED": "Order delivered! Enjoy your meal",
}


class OrderEventBus:
    """In-memory pub/sub for order status SSE streams."""

    def __init__(self) -> None:
        self._order_subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._user_subs: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)

    def subscribe_order(self, order_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=32)
        self._order_subs[order_id].add(q)
        return q

    def unsubscribe_order(self, order_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._order_subs[order_id].discard(q)

    def subscribe_user(self, user_id: str) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=32)
        self._user_subs[user_id].add(q)
        return q

    def unsubscribe_user(self, user_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._user_subs[user_id].discard(q)

    def publish(self, event: dict[str, Any]) -> None:
        order_id = event.get("order_id")
        user_id = event.get("user_id")
        for q in list(self._order_subs.get(order_id, ())):
            if not q.full():
                q.put_nowait(event)
        for q in list(self._user_subs.get(user_id, ())):
            if not q.full():
                q.put_nowait(event)


event_bus = OrderEventBus()


def advance_orders_once() -> list[dict[str, Any]]:
    """Advance active non-terminal orders by one lifecycle step."""
    updated_events: list[dict[str, Any]] = []
    with SessionLocal() as db:
        active = db.scalars(
            select(Order).where(Order.status.in_(["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"]))
        ).all()
        now = utcnow()
        for order in active:
            if order.status not in ORDER_FLOW:
                continue
            idx = ORDER_FLOW.index(order.status)
            if idx + 1 >= len(ORDER_FLOW):
                continue
            next_status = ORDER_FLOW[idx + 1]
            history = list(order.status_history or [])
            history.append({
                "status": next_status,
                "timestamp": now.isoformat(),
                "note": STATUS_NOTES.get(next_status, f"Moved to {next_status}"),
            })
            order.status = next_status
            order.status_history = history
            order.updated_at = now
            if next_status == "OUT_FOR_DELIVERY":
                order.eta_minutes = max(3, int(order.eta_minutes * 0.4))
            elif next_status == "DELIVERED":
                order.eta_minutes = 0
            updated_events.append(_serialize_order(order))
        if updated_events:
            db.commit()

    for evt in updated_events:
        event_bus.publish(evt)
    return updated_events


async def order_simulator_loop(stop_event: asyncio.Event) -> None:
    """Periodic simulator loop running in FastAPI lifespan."""
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.simulator_interval_seconds)
        except asyncio.TimeoutError:
            await asyncio.to_thread(advance_orders_once)
