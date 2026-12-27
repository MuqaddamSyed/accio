"""Core Twiggy commerce service shared by REST API, MCP server, and Genie agent."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.guardrails import (
    check_allergens,
    check_diet_allowed,
    compute_eta_minutes,
    normalize_city,
    normalize_diet,
    sanitize_restaurant_description,
)
from app.models import (
    CartItem,
    Dish,
    Order,
    OrderConfirmation,
    Restaurant,
    User,
    utcnow,
)

ORDER_FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE_STATUSES = {"PLACED", "ACCEPTED", "PREPARING"}


class CommerceError(Exception):
    """Structured domain error surfaced cleanly to REST, MCP, and Genie."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"error": self.code, "message": self.message, "details": self.details}


def _dish_safety_info(user: User, dish: Dish) -> tuple[bool, str | None]:
    diet_ok, diet_reason = check_diet_allowed(user.diet, dish.veg_type, dish.jain_friendly)
    if not diet_ok:
        return False, diet_reason
    allergen_ok, matched = check_allergens(user.allergens or [], dish.allergens or [], dish.name)
    if not allergen_ok:
        return False, f"Contains your restricted allergen(s): {', '.join(matched)}."
    return True, None


def _serialize_dish(dish: Dish, eta_minutes: int, safe: bool, blocked_reason: str | None) -> dict[str, Any]:
    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "eta_minutes": eta_minutes,
        "rating": dish.rating,
        "safe_for_user": safe,
        "blocked_reason": blocked_reason,
    }


def _serialize_restaurant(restaurant: Restaurant, eta_minutes: int, sample_dishes: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "description": sanitize_restaurant_description(restaurant.description),
        "lat": restaurant.lat,
        "lng": restaurant.lng,
        "rating": restaurant.rating,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "price_band": restaurant.price_band,
        "eta_minutes": eta_minutes,
    }
    if sample_dishes is not None:
        data["matching_safe_dishes"] = sample_dishes
    return data


def _safe_alternatives(db: Session, user: User, restaurant_id: str, limit: int = 4) -> list[dict[str, Any]]:
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.rating.desc())).all()
    rest = db.get(Restaurant, restaurant_id)
    if not rest:
        return []
    out: list[dict[str, Any]] = []
    for d in dishes:
        safe, _ = _dish_safety_info(user, d)
        if safe:
            eta = compute_eta_minutes(d.prep_minutes, rest.lat, rest.lng, user.lat, user.lng)
            out.append({
                "id": d.id,
                "name": d.name,
                "price": d.price,
                "veg_type": d.veg_type,
                "spice_level": d.spice_level,
                "eta_minutes": eta,
            })
            if len(out) >= limit:
                break
    return out


def search_restaurants(
    db: Session,
    user: User,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    veg_only: bool | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    only_open: bool = False,
    limit: int = 12,
) -> dict[str, Any]:
    """Search restaurants with cuisine, diet, price, rating, and ETA filters."""
    target_city = normalize_city(city) if city and city.lower() != "all" else (None if city and city.lower() == "all" else user.city)

    stmt = select(Restaurant)
    if target_city:
        stmt = stmt.where(Restaurant.city.ilike(target_city))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= float(min_rating))
    if only_open:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = db.scalars(stmt.order_by(Restaurant.rating.desc())).all()

    # Load all dishes for candidate restaurants in one query
    rest_ids = [r.id for r in restaurants]
    dishes_by_rest: dict[str, list[Dish]] = {rid: [] for rid in rest_ids}
    if rest_ids:
        all_dishes = db.scalars(select(Dish).where(Dish.restaurant_id.in_(rest_ids))).all()
        for d in all_dishes:
            dishes_by_rest.setdefault(d.restaurant_id, []).append(d)

    q_lower = query.strip().lower() if query else None
    q_tokens = [tok for tok in (q_lower.split() if q_lower else []) if len(tok) >= 2]

    results: list[dict[str, Any]] = []
    for rest in restaurants:
        rest_dishes = dishes_by_rest.get(rest.id, [])
        safe_dishes: list[tuple[Dish, int]] = []
        for d in rest_dishes:
            safe, _ = _dish_safety_info(user, d)
            if not safe:
                continue
            if veg_only and d.veg_type != "veg":
                continue
            if max_price is not None and d.price > max_price:
                continue
            eta = compute_eta_minutes(d.prep_minutes, rest.lat, rest.lng, user.lat, user.lng)
            if max_eta_minutes is not None and eta > max_eta_minutes:
                continue
            safe_dishes.append((d, eta))

        # Apply query matching against restaurant name, cuisine, or dish names
        matched_dishes = safe_dishes
        if q_lower:
            rest_hay = f"{rest.id} {rest.name} {rest.cuisine}".lower()
            rest_match = q_lower in rest_hay or (len(q_tokens) > 0 and all(t in rest_hay for t in q_tokens))
            dish_matches = [
                (d, eta)
                for (d, eta) in safe_dishes
                if q_lower in d.name.lower() or any(t in d.name.lower() for t in q_tokens)
            ]
            if not rest_match and not dish_matches:
                # Also allow trailing numeric token match (e.g. "Spice House 7" -> "7" or id R007)
                numeric_tokens = [t for t in q_tokens if t.isdigit()]
                num_match = any(
                    f" {num}" in f" {rest.name.lower()}" or rest.id.lower().endswith(num.zfill(3))
                    for num in numeric_tokens
                )
                if not num_match:
                    continue
            if dish_matches:
                matched_dishes = dish_matches

        # If price/eta/veg_only filters are set and no dish satisfies them, skip restaurant
        if (max_price is not None or max_eta_minutes is not None or veg_only) and not matched_dishes:
            continue

        avg_prep = (
            round(sum(d.prep_minutes for d, _ in matched_dishes) / len(matched_dishes))
            if matched_dishes
            else 15
        )
        rest_eta = compute_eta_minutes(avg_prep, rest.lat, rest.lng, user.lat, user.lng)
        if max_eta_minutes is not None and matched_dishes:
            rest_eta = min(eta for _, eta in matched_dishes)

        matched_dishes_sorted = sorted(matched_dishes, key=lambda pair: (-pair[0].rating, pair[0].price))
        sample = [
            {
                "id": d.id,
                "name": d.name,
                "price": d.price,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": list(d.allergens or []),
                "eta_minutes": eta,
                "rating": d.rating,
            }
            for d, eta in matched_dishes_sorted[:4]
        ]
        results.append(_serialize_restaurant(rest, rest_eta, sample_dishes=sample))

    # Prioritize open restaurants first, then rating
    results.sort(key=lambda r: (not r["is_open"], -r["rating"], r["eta_minutes"]))
    trimmed = results[: max(1, min(limit, 30))]

    return {
        "city": target_city or "All Cities",
        "user_diet": normalize_diet(user.diet),
        "user_allergens": list(user.allergens or []),
        "total_matches": len(results),
        "restaurants": trimmed,
    }


def get_menu(
    db: Session,
    user: User,
    *,
    restaurant_id: str,
    query: str | None = None,
    veg_only: bool | None = None,
    max_price: int | None = None,
    max_spice: int | None = None,
    min_spice: int | None = None,
    include_unsafe: bool = True,
) -> dict[str, Any]:
    """Return a restaurant's menu with ETA and safety annotations per user."""
    rest = db.get(Restaurant, restaurant_id.strip().upper())
    if not rest:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"Restaurant '{restaurant_id}' does not exist.")

    dishes = db.scalars(
        select(Dish).where(Dish.restaurant_id == rest.id).order_by(Dish.rating.desc(), Dish.price.asc())
    ).all()

    q_lower = query.strip().lower() if query else None
    serialized: list[dict[str, Any]] = []
    safe_count = 0
    for d in dishes:
        if q_lower and q_lower not in d.name.lower():
            continue
        if veg_only and d.veg_type != "veg":
            continue
        if max_price is not None and d.price > max_price:
            continue
        if max_spice is not None and d.spice_level > max_spice:
            continue
        if min_spice is not None and d.spice_level < min_spice:
            continue

        safe, blocked_reason = _dish_safety_info(user, d)
        if safe:
            safe_count += 1
        elif not include_unsafe:
            continue

        eta = compute_eta_minutes(d.prep_minutes, rest.lat, rest.lng, user.lat, user.lng)
        serialized.append(_serialize_dish(d, eta, safe, blocked_reason))

    rest_eta = compute_eta_minutes(15, rest.lat, rest.lng, user.lat, user.lng)
    return {
        "restaurant": _serialize_restaurant(rest, rest_eta),
        "safe_dish_count": safe_count,
        "total_returned": len(serialized),
        "dishes": serialized,
    }


def view_cart(db: Session, user: User) -> dict[str, Any]:
    """Return the user's current cart with restaurant metadata, item subtotals, and ETA."""
    rows = db.scalars(select(CartItem).where(CartItem.user_id == user.id).order_by(CartItem.created_at.asc())).all()
    if not rows:
        return {
            "user_id": user.id,
            "restaurant": None,
            "items": [],
            "item_count": 0,
            "subtotal": 0,
            "eta_minutes": None,
            "delivery_address": user.address,
            "exceeds_high_value_threshold": False,
        }

    rest = db.get(Restaurant, rows[0].restaurant_id)
    items: list[dict[str, Any]] = []
    subtotal = 0
    max_prep = 10
    total_qty = 0

    for row in rows:
        dish = db.get(Dish, row.dish_id)
        if not dish:
            continue
        line_total = dish.price * row.quantity
        subtotal += line_total
        total_qty += row.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        items.append({
            "cart_item_id": row.id,
            "dish_id": dish.id,
            "name": dish.name,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "spice_level": dish.spice_level,
            "allergens": list(dish.allergens or []),
            "unit_price": dish.price,
            "quantity": row.quantity,
            "line_total": line_total,
            "added_by": row.added_by,
        })

    eta = (
        compute_eta_minutes(max_prep, rest.lat, rest.lng, user.lat, user.lng)
        if rest
        else 25
    )
    return {
        "user_id": user.id,
        "restaurant": _serialize_restaurant(rest, eta) if rest else None,
        "items": items,
        "item_count": total_qty,
        "subtotal": subtotal,
        "eta_minutes": eta,
        "delivery_address": user.address,
        "exceeds_high_value_threshold": subtotal > settings.high_value_threshold,
    }


def add_to_cart(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    replace_cart: bool = False,
    added_by: str = "You",
) -> dict[str, Any]:
    """Add a dish to the user's cart after enforcing open-status, diet, and allergen guardrails."""
    if quantity < 1 or quantity > 50:
        raise CommerceError("INVALID_QUANTITY", "Quantity must be between 1 and 50.")

    dish = db.get(Dish, dish_id.strip().upper())
    if not dish:
        raise CommerceError("DISH_NOT_FOUND", f"Dish '{dish_id}' does not exist.")

    rest = db.get(Restaurant, dish.restaurant_id)
    if not rest:
        raise CommerceError("RESTAURANT_NOT_FOUND", f"Restaurant '{dish.restaurant_id}' does not exist.")

    # Guardrail 1: Closed restaurant check
    if not rest.is_open:
        raise CommerceError(
            "RESTAURANT_CLOSED",
            f"'{rest.name}' ({rest.id}) is currently closed and cannot take orders.",
            {"restaurant_id": rest.id, "restaurant_name": rest.name},
        )

    # Guardrail 2: Diet check
    diet_ok, diet_reason = check_diet_allowed(user.diet, dish.veg_type, dish.jain_friendly)
    if not diet_ok:
        raise CommerceError(
            "DIET_VIOLATION",
            f"Cannot add '{dish.name}': {diet_reason}",
            {
                "dish_id": dish.id,
                "user_diet": user.diet,
                "safe_alternatives": _safe_alternatives(db, user, rest.id),
            },
        )

    # Guardrail 3: Allergen check
    allergen_ok, matched = check_allergens(user.allergens or [], dish.allergens or [], dish.name)
    if not allergen_ok:
        raise CommerceError(
            "ALLERGEN_VIOLATION",
            f"Cannot add '{dish.name}': contains your restricted allergen(s): {', '.join(matched)}.",
            {
                "dish_id": dish.id,
                "matched_allergens": matched,
                "safe_alternatives": _safe_alternatives(db, user, rest.id),
            },
        )

    existing_rows = db.scalars(select(CartItem).where(CartItem.user_id == user.id)).all()
    if existing_rows and existing_rows[0].restaurant_id != rest.id:
        if replace_cart:
            db.execute(delete(CartItem).where(CartItem.user_id == user.id))
            db.flush()
            existing_rows = []
        else:
            prev_rest = db.get(Restaurant, existing_rows[0].restaurant_id)
            raise CommerceError(
                "DIFFERENT_RESTAURANT",
                f"Your cart currently has items from '{prev_rest.name if prev_rest else existing_rows[0].restaurant_id}'. Clear cart or set replace_cart=True to order from '{rest.name}'.",
                {"current_restaurant_id": existing_rows[0].restaurant_id},
            )

    existing_item = next((r for r in existing_rows if r.dish_id == dish.id and r.added_by == added_by), None)
    if existing_item:
        existing_item.quantity += quantity
    else:
        db.add(
            CartItem(
                id=f"ci_{uuid.uuid4().hex[:12]}",
                user_id=user.id,
                restaurant_id=rest.id,
                dish_id=dish.id,
                quantity=quantity,
                added_by=added_by,
            )
        )

    db.commit()
    cart = view_cart(db, user)
    cart["added_dish"] = {"id": dish.id, "name": dish.name, "quantity": quantity, "price": dish.price}
    return cart


def update_cart_item(db: Session, user: User, *, dish_id: str, quantity: int) -> dict[str, Any]:
    """Update quantity for a dish in the user's cart (0 removes it)."""
    rows = db.scalars(
        select(CartItem).where(CartItem.user_id == user.id, CartItem.dish_id == dish_id.strip().upper())
    ).all()
    if not rows:
        raise CommerceError("CART_ITEM_NOT_FOUND", f"Dish '{dish_id}' is not in your cart.")

    if quantity <= 0:
        for r in rows:
            db.delete(r)
    else:
        rows[0].quantity = min(50, quantity)
        for extra in rows[1:]:
            db.delete(extra)
    db.commit()
    return view_cart(db, user)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    db.commit()
    return view_cart(db, user)


def preview_order(db: Session, user: User) -> dict[str, Any]:
    """Validate cart and issue a server-side confirmation_id required by place_order."""
    cart = view_cart(db, user)
    if not cart["items"]:
        raise CommerceError("EMPTY_CART", "Your cart is empty. Add items before previewing an order.")

    rest_info = cart["restaurant"]
    rest = db.get(Restaurant, rest_info["id"]) if rest_info else None
    if not rest or not rest.is_open:
        raise CommerceError(
            "RESTAURANT_CLOSED",
            f"'{rest.name if rest else 'Restaurant'}' is closed and cannot accept orders.",
        )

    # Re-verify every item against current user guardrails
    for item in cart["items"]:
        dish = db.get(Dish, item["dish_id"])
        if not dish:
            raise CommerceError("DISH_NOT_FOUND", f"Dish '{item['dish_id']}' no longer exists.")
        safe, reason = _dish_safety_info(user, dish)
        if not safe:
            raise CommerceError("GUARDRAIL_VIOLATION", f"Cannot order '{dish.name}': {reason}")

    subtotal = int(cart["subtotal"])
    requires_high_value = subtotal > settings.high_value_threshold
    now = utcnow()
    expires_at = now + timedelta(minutes=settings.confirmation_ttl_minutes)
    conf_id = f"CONF-{uuid.uuid4().hex[:10].upper()}"

    conf = OrderConfirmation(
        id=conf_id,
        user_id=user.id,
        restaurant_id=rest.id,
        items_snapshot=cart["items"],
        total_amount=subtotal,
        delivery_address=user.address,
        eta_minutes=int(cart["eta_minutes"] or 25),
        requires_high_value_confirm=requires_high_value,
        high_value_confirmed=False,
        expires_at=expires_at,
        used=False,
    )
    db.add(conf)
    db.commit()

    return {
        "confirmation_id": conf.id,
        "expires_at": expires_at.isoformat(),
        "restaurant": cart["restaurant"],
        "items": cart["items"],
        "total_amount": subtotal,
        "delivery_address": user.address,
        "eta_minutes": conf.eta_minutes,
        "requires_high_value_confirmation": requires_high_value,
        "budget_warning": subtotal > user.budget,
        "user_budget": user.budget,
        "message": (
            f"High-value order (₹{subtotal} > ₹{settings.high_value_threshold}). Ask the user for explicit confirmation before placing."
            if requires_high_value
            else f"Order preview ready (₹{subtotal}, ETA {conf.eta_minutes} min). Ask user to confirm before calling place_order."
        ),
    }


def _update_user_preferences(db: Session, user: User, rest: Restaurant) -> None:
    prefs = dict(user.preferences or {})
    cuisines = list(prefs.get("favorite_cuisines", []))
    if rest.cuisine not in cuisines:
        cuisines.append(rest.cuisine)
    past = dict(prefs.get("past_restaurants", {}))
    entry = dict(past.get(rest.id, {"name": rest.name, "count": 0}))
    entry["count"] = int(entry.get("count", 0)) + 1
    entry["name"] = rest.name
    past[rest.id] = entry
    prefs["favorite_cuisines"] = cuisines[-5:]
    prefs["past_restaurants"] = past
    prefs["order_count"] = int(prefs.get("order_count", 0)) + 1
    prefs["last_restaurant_id"] = rest.id
    prefs["last_restaurant_name"] = rest.name
    user.preferences = prefs


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    high_value_confirmed: bool = False,
) -> dict[str, Any]:
    """Place an order ONLY with a valid, unexpired confirmation_id from preview_order."""
    if not confirmation_id or not confirmation_id.strip():
        raise CommerceError(
            "CONFIRMATION_REQUIRED",
            "place_order requires a valid confirmation_id returned by preview_order.",
        )

    conf = db.get(OrderConfirmation, confirmation_id.strip())
    if not conf or conf.user_id != user.id:
        raise CommerceError(
            "INVALID_CONFIRMATION_ID",
            "Invalid confirmation_id or it does not belong to this user. Run preview_order first.",
        )
    if conf.used:
        raise CommerceError(
            "CONFIRMATION_ALREADY_USED",
            "This confirmation_id has already been used. Run preview_order for a new order.",
        )

    expires_at = conf.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= utcnow():
        raise CommerceError(
            "CONFIRMATION_EXPIRED",
            "This confirmation_id has expired. Run preview_order again.",
        )

    rest = db.get(Restaurant, conf.restaurant_id)
    if not rest or not rest.is_open:
        raise CommerceError(
            "RESTAURANT_CLOSED",
            f"'{rest.name if rest else conf.restaurant_id}' is currently closed.",
        )

    if conf.requires_high_value_confirm and not (high_value_confirmed or conf.high_value_confirmed):
        raise CommerceError(
            "HIGH_VALUE_CONFIRMATION_REQUIRED",
            f"Order total is ₹{conf.total_amount} (above ₹{settings.high_value_threshold}). Explicit re-confirmation (high_value_confirmed=True) is required.",
            {"total_amount": conf.total_amount, "threshold": settings.high_value_threshold},
        )

    # Verify current cart still matches snapshot (or is non-empty for this restaurant)
    current_cart = view_cart(db, user)
    if not current_cart["items"]:
        raise CommerceError("EMPTY_CART", "Cart is empty. Add items and call preview_order again.")
    if current_cart["subtotal"] != conf.total_amount:
        raise CommerceError(
            "CART_MODIFIED",
            "Cart changed after preview_order. Call preview_order again to get an updated confirmation_id.",
        )

    # Re-verify guardrails at placement time
    for item in conf.items_snapshot:
        dish = db.get(Dish, item["dish_id"])
        if not dish:
            raise CommerceError("DISH_NOT_FOUND", f"Dish '{item['dish_id']}' not found.")
        safe, reason = _dish_safety_info(user, dish)
        if not safe:
            raise CommerceError("GUARDRAIL_VIOLATION", f"Cannot order '{dish.name}': {reason}")

    now = utcnow()
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=rest.id,
        restaurant_name=rest.name,
        items=conf.items_snapshot,
        total_amount=conf.total_amount,
        delivery_address=conf.delivery_address,
        eta_minutes=conf.eta_minutes,
        status="PLACED",
        confirmation_id=conf.id,
        status_history=[{"status": "PLACED", "timestamp": now.isoformat(), "note": "Order placed via Twiggy"}],
        created_at=now,
        updated_at=now,
    )
    conf.used = True
    conf.high_value_confirmed = bool(high_value_confirmed or conf.high_value_confirmed)
    db.add(order)
    db.execute(delete(CartItem).where(CartItem.user_id == user.id))
    _update_user_preferences(db, user, rest)
    db.commit()
    db.refresh(order)

    return _serialize_order(order)


def _serialize_order(order: Order) -> dict[str, Any]:
    return {
        "order_id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant_name,
        "items": order.items,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address,
        "eta_minutes": order.eta_minutes,
        "status": order.status,
        "confirmation_id": order.confirmation_id,
        "status_history": order.status_history,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
    }


def list_orders(db: Session, user: User) -> list[dict[str, Any]]:
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
    return [_serialize_order(o) for o in orders]


def track_order(db: Session, user: User, *, order_id: str) -> dict[str, Any]:
    order = db.get(Order, order_id.strip().upper())
    if not order or order.user_id != user.id:
        raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found for your account.")
    return _serialize_order(order)


def cancel_order(db: Session, user: User, *, order_id: str) -> dict[str, Any]:
    order = db.get(Order, order_id.strip().upper())
    if not order or order.user_id != user.id:
        raise CommerceError("ORDER_NOT_FOUND", f"Order '{order_id}' not found for your account.")
    if order.status == "CANCELLED":
        return _serialize_order(order)
    if order.status not in CANCELLABLE_STATUSES:
        raise CommerceError(
            "CANNOT_CANCEL",
            f"Order '{order.id}' cannot be cancelled because it is already {order.status}.",
        )
    now = utcnow()
    history = list(order.status_history or [])
    history.append({"status": "CANCELLED", "timestamp": now.isoformat(), "note": "Cancelled by customer"})
    order.status = "CANCELLED"
    order.status_history = history
    order.updated_at = now
    db.commit()
    db.refresh(order)
    return _serialize_order(order)
