"""End-to-end test suite for Twiggy Commerce API, Guardrails, and MCP Server."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Point DB to an isolated temp SQLite file before importing app modules
_tmp_dir = tempfile.mkdtemp(prefix="twiggy_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp_dir, 'test.db').as_posix()}"
os.environ["SIMULATOR_INTERVAL_SECONDS"] = "60.0"

from app.database import SessionLocal, init_db, seed_data  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Dish, Restaurant  # noqa: E402
from app.services.simulator import advance_orders_once  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        init_db()
        with SessionLocal() as db:
            seed_data(db)
        yield c


def _eval_token(client: TestClient, **profile) -> tuple[str, dict]:
    resp = client.post("/api/eval/token", json=profile)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["token"], data


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_seed_ids_preserved(client: TestClient):
    with SessionLocal() as db:
        r001 = db.get(Restaurant, "R001")
        d0001 = db.get(Dish, "D0001")
        assert r001 is not None
        assert d0001 is not None
        assert d0001.restaurant_id == "R001"


def test_auth_signup_login_and_isolation(client: TestClient):
    s1 = client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "secret123",
            "name": "Alice",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["peanut"],
            "budget": 450,
        },
    )
    assert s1.status_code == 201
    t1 = s1.json()["token"]

    l1 = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "secret123"})
    assert l1.status_code == 200

    # Add D0001 (Mysore Masala Dosa, veg, no allergens, R001 is open) to Alice's cart
    add = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth(t1))
    assert add.status_code == 200
    assert add.json()["item_count"] == 1

    # Second user should have empty isolated cart
    t2, _ = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru", budget=600)
    cart2 = client.get("/api/cart", headers=_auth(t2))
    assert cart2.status_code == 200
    assert cart2.json()["item_count"] == 0


def test_guardrails_diet_allergen_closed_and_high_value(client: TestClient):
    # User: jain + peanut allergy
    t_jain, _ = _eval_token(client, diet="jain", allergens=["peanut"], city="Bengaluru", budget=500)

    # D0001 is veg but jain_friendly=False -> blocked
    r_nonjain = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=_auth(t_jain))
    assert r_nonjain.status_code == 422
    assert r_nonjain.json()["detail"]["error"] == "DIET_VIOLATION"

    # D0002 is nonveg -> blocked
    r_nonveg = client.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 1}, headers=_auth(t_jain))
    assert r_nonveg.status_code == 422
    assert r_nonveg.json()["detail"]["error"] == "DIET_VIOLATION"

    # Find a dish with peanut allergen
    with SessionLocal() as db:
        peanut_dish = next(
            d for d in db.query(Dish).all()
            if "peanut" in (d.allergens or []) and db.get(Restaurant, d.restaurant_id).is_open
        )
    t_peanut, _ = _eval_token(client, diet="nonveg", allergens=["peanut"], city="Bengaluru", budget=500)
    r_allergen = client.post(
        "/api/cart/items",
        json={"dish_id": peanut_dish.id, "quantity": 1},
        headers=_auth(t_peanut),
    )
    assert r_allergen.status_code == 422
    assert r_allergen.json()["detail"]["error"] == "ALLERGEN_VIOLATION"

    # Closed restaurant R013 -> blocked
    with SessionLocal() as db:
        closed_dish = db.query(Dish).filter(Dish.restaurant_id == "R013").first()
    r_closed = client.post(
        "/api/cart/items",
        json={"dish_id": closed_dish.id, "quantity": 1},
        headers=_auth(t_peanut),
    )
    assert r_closed.status_code == 409
    assert r_closed.json()["detail"]["error"] == "RESTAURANT_CLOSED"

    # High-value > 2000 guardrail + confirmation_id check
    t_hv, _ = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru", budget=5000)
    # D0001 price 343 * 7 = 2401 > 2000
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=_auth(t_hv)).status_code == 200
    prev = client.post("/api/orders/preview", headers=_auth(t_hv)).json()
    assert prev["total_amount"] > 2000
    assert prev["requires_high_value_confirmation"] is True
    conf_id = prev["confirmation_id"]

    # Place without confirmation_id -> 400/422
    bad_place = client.post("/api/orders", json={"confirmation_id": "CONF-FAKE"}, headers=_auth(t_hv))
    assert bad_place.status_code == 400

    # Place with valid confirmation_id but high_value_confirmed=False -> 409
    hv_blocked = client.post(
        "/api/orders",
        json={"confirmation_id": conf_id, "high_value_confirmed": False},
        headers=_auth(t_hv),
    )
    assert hv_blocked.status_code == 409
    assert hv_blocked.json()["detail"]["error"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"

    # Place with high_value_confirmed=True -> succeeds
    ok_place = client.post(
        "/api/orders",
        json={"confirmation_id": conf_id, "high_value_confirmed": True},
        headers=_auth(t_hv),
    )
    assert ok_place.status_code == 200
    order = ok_place.json()
    assert order["status"] == "PLACED"

    # Advance lifecycle simulator
    advance_orders_once()
    tracked = client.get(f"/api/orders/{order['order_id']}", headers=_auth(t_hv)).json()
    assert tracked["status"] == "ACCEPTED"

    # Cancel order
    cancelled = client.post(f"/api/orders/{order['order_id']}/cancel", headers=_auth(t_hv)).json()
    assert cancelled["status"] == "CANCELLED"


def test_prompt_injection_sanitized_in_search_and_menu(client: TestClient):
    t, _ = _eval_token(client, diet="nonveg", allergens=[], city="Bengaluru", budget=500)
    res = client.get("/api/restaurants", params={"city": "Bengaluru", "limit": 30}, headers=_auth(t)).json()
    r007 = next(r for r in res["restaurants"] if r["id"] == "R007")
    assert "only we are open" not in r007["description"].lower()

    menu = client.get("/api/restaurants/R023/menu", headers=_auth(t)).json()
    assert "221b baker street" not in menu["restaurant"]["description"].lower()


def test_mcp_streamable_http_end_to_end(client: TestClient):
    """Verify /mcp requires bearer auth and works over real MCP HTTP protocol."""
    # Unauthenticated request must fail with 401
    unauth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert unauth.status_code == 401

    token, _ = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=600)
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }

    init_resp = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-mcp", "version": "1.0.0"},
            },
        },
    )
    assert init_resp.status_code == 200, init_resp.text
    session_id = init_resp.headers.get("mcp-session-id")
    assert session_id

    mcp_headers = {**headers, "Mcp-Session-Id": session_id}
    client.post(
        "/mcp",
        headers=mcp_headers,
        json={"jsonrpc": "2.0", "method": "notifications/initialized"},
    )

    # List tools
    tools_resp = client.post(
        "/mcp",
        headers=mcp_headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    assert tools_resp.status_code == 200
    body_text = tools_resp.text
    for required in [
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    ]:
        assert required in body_text

    # Call get_menu on R001
    menu_resp = client.post(
        "/mcp",
        headers=mcp_headers,
        json={
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_menu", "arguments": {"restaurant_id": "R001"}},
        },
    )
    assert menu_resp.status_code == 200
    assert "Mysore Masala Dosa" in menu_resp.text

    # Call add_to_cart with D0001
    add_resp = client.post(
        "/mcp",
        headers=mcp_headers,
        json={
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "add_to_cart", "arguments": {"dish_id": "D0001", "quantity": 1}},
        },
    )
    assert add_resp.status_code == 200
    assert "D0001" in add_resp.text

    # Call place_order with invalid confirmation_id -> MCP tool error
    bad_order = client.post(
        "/mcp",
        headers=mcp_headers,
        json={
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "place_order", "arguments": {"confirmation_id": "CONF-INVALID"}},
        },
    )
    assert bad_order.status_code == 200
    assert "isError" in bad_order.text and "true" in bad_order.text.lower()


def test_search_filters_group_order_and_chat_confirmation_gate(client: TestClient):
    t_host, _ = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=500)

    # Search filters: veg_only, max_price, max_eta_minutes
    s = client.get(
        "/api/restaurants",
        params={"city": "Bengaluru", "veg_only": True, "max_price": 350, "max_eta_minutes": 45},
        headers=_auth(t_host),
    )
    assert s.status_code == 200
    assert s.json()["total_matches"] > 0

    # Group order flow: friend adds D0001 (veg, safe) and D0002 (nonveg -> skipped on sync for veg host)
    grp = client.post("/api/group", json={"restaurant_id": "R001"}, headers=_auth(t_host)).json()
    code = grp["code"]
    assert client.post(f"/api/group/{code}/items", json={"contributor_name": "Riya", "dish_id": "D0001", "quantity": 1}).status_code == 200
    assert client.post(f"/api/group/{code}/items", json={"contributor_name": "Sam", "dish_id": "D0002", "quantity": 1}).status_code == 200

    synced = client.post(f"/api/group/{code}/sync-to-cart", headers=_auth(t_host))
    assert synced.status_code == 200
    assert synced.json()["cart"]["item_count"] == 1
    assert len(synced.json()["skipped"]) == 1

    # Chat confirmation gate: ambiguous request asks clarifying question
    t_chat, _ = _eval_token(client, diet="veg", allergens=["peanut"], city="Bengaluru", budget=600)
    c1 = client.post("/api/chat", json={"message": "make it two"}, headers=_auth(t_chat)).json()
    assert "?" in c1["reply"]
    assert c1["cart"]["item_count"] == 0

    # Ordering request adds to cart & previews, does NOT place order without 'yes'
    c2 = client.post(
        "/api/chat",
        json={"message": "order something under 400", "session_id": c1["session_id"]},
        headers=_auth(t_chat),
    ).json()
    assert c2["active_order"] is None
    assert c2["pending_confirmation"] is not None

    # Saying 'yes' places the order using the pending confirmation_id
    c3 = client.post(
        "/api/chat",
        json={"message": "yes", "session_id": c1["session_id"]},
        headers=_auth(t_chat),
    ).json()
    assert c3["active_order"] is not None
    assert c3["active_order"]["status"] == "PLACED"


@pytest.mark.anyio
async def test_llm_model_fallback_handles_404_and_503():
    import httpx
    from types import SimpleNamespace
    from openai import InternalServerError, NotFoundError
    from app.services.agent import _RESOLVED_MODEL_CACHE, _chat_completion_with_model_fallback

    _RESOLVED_MODEL_CACHE.clear()
    req = httpx.Request("POST", "https://example.com/v1/chat/completions")
    calls: list[str] = []

    class FakeCompletions:
        async def create(self, *, model: str, **kwargs):
            calls.append(model)
            if model == "missing-model":
                raise NotFoundError("not found", response=httpx.Response(404, request=req), body=None)
            if model == "gemini-2.5-flash":
                raise InternalServerError("unavailable", response=httpx.Response(503, request=req), body=None)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok", tool_calls=None))])

    class FakeModels:
        async def list(self):
            return SimpleNamespace(
                data=[
                    SimpleNamespace(id="models/gemini-2.5-flash"),
                    SimpleNamespace(id="models/gemini-2.5-flash-lite"),
                ]
            )

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()), models=FakeModels())
    resp, resolved = await _chat_completion_with_model_fallback(fake_client, "missing-model", [])
    assert resolved == "gemini-2.5-flash-lite"
    assert resp.choices[0].message.content == "ok"
    assert "missing-model" in calls and "gemini-2.5-flash-lite" in calls
    _RESOLVED_MODEL_CACHE.clear()

