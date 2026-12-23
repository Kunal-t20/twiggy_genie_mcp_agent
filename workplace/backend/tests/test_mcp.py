import asyncio
import socket
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
import pytest_asyncio
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import AnyHttpUrl
from sqlalchemy import update

from app import main
from app.core.security import decode_access_token
from app.models import CheckoutConfirmation, User
from app.services.confirmation_service import _digest
from scripts.seed_database import seed_database

MANDATORY = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
ADDITIONAL = {"update_cart_item", "remove_cart_item", "clear_cart"}


@pytest_asyncio.fixture
async def live_mcp(monkeypatch, database_engine, test_database_settings, dataset):
    settings = test_database_settings.model_copy(
        update={
            "order_simulation_step_seconds": 60,
            "mcp_allowed_hosts": [
                *test_database_settings.mcp_allowed_hosts,
                "twiggy.example.test",
            ],
            "mcp_allowed_origins": [AnyHttpUrl("https://client.example.test")],
        }
    )
    await seed_database(database_engine, dataset)
    monkeypatch.setattr(
        main, "create_database_engine", lambda _settings: database_engine
    )
    app = main.create_app(settings)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="on"))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(10):
                while not server.started and not task.done():
                    await asyncio.sleep(0.01)
            if not server.started:
                await task
                pytest.fail("Uvicorn failed to start")
            async with httpx.AsyncClient(
                base_url=f"http://127.0.0.1:{port}", trust_env=False
            ) as client:
                yield client, settings
        finally:
            server.should_exit = True
            await task


async def evaluation_token(http, *, diet="veg", allergens=(), budget=500):
    response = await http.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": list(allergens),
            "city": "Bengaluru",
            "budget": budget,
        },
    )
    assert response.status_code == 200
    return response.json()["token"]


@asynccontextmanager
async def connect(http, token, **extra_headers):
    headers = {"Authorization": f"Bearer {token}", **extra_headers}
    async with (
        httpx.AsyncClient(headers=headers, trust_env=False) as transport_http,
        streamable_http_client(
            str(http.base_url.join("/mcp")), http_client=transport_http
        ) as transport,
        ClientSession(transport[0], transport[1]) as session,
    ):
        initialized = await session.initialize()
        assert initialized.serverInfo.name == "Twiggy Commerce"
        assert initialized.protocolVersion
        assert transport[2]() is None
        yield session, initialized.protocolVersion


async def success(session, name, /, **arguments):
    result = await session.call_tool(name, arguments)
    assert not result.isError, result.structuredContent
    assert result.structuredContent is not None
    return result.structuredContent


async def rejected(session, name, code, /, **arguments):
    result = await session.call_tool(name, arguments)
    assert result.isError
    assert result.structuredContent["code"] == code
    return result


@pytest.mark.asyncio
async def test_initialization_discovery_and_strict_arguments(live_mcp):
    http, _ = live_mcp
    token = await evaluation_token(http)
    async with connect(http, token) as (session, protocol):
        assert protocol in {"2025-03-26", "2025-06-18", "2025-11-25"}
        tools = {tool.name: tool for tool in (await session.list_tools()).tools}
        assert set(tools) - ADDITIONAL == MANDATORY
        assert set(tools) - MANDATORY == ADDITIONAL
        assert all(
            tool.inputSchema["type"] == tool.outputSchema["type"] == "object"
            for tool in tools.values()
        )
        assert tools["place_order"].inputSchema["required"] == ["confirmation_id"]
        assert "human" in tools["preview_order"].description.lower()
        for quantity in (0, "1", True, 100):
            await rejected(
                session,
                "add_to_cart",
                "INVALID_QUANTITY",
                dish_id="D0001",
                quantity=quantity,
            )
        marker = "arbitrary-client-supplied-identity"
        outcome = await rejected(
            session, "view_cart", "INVALID_ARGUMENTS", user_id=marker
        )
        assert marker not in outcome.model_dump_json()
        await rejected(session, "place_order", "CONFIRMATION_REQUIRED")
        await rejected(
            session,
            "place_order",
            "INVALID_ARGUMENTS",
            confirmation_id="invalid",
            human_approved=True,
        )
        assert (await success(session, "view_cart"))["items"] == []


@pytest.mark.asyncio
async def test_mcp_transport_auth_and_host_origin_validation(live_mcp, database_engine):
    http, settings = live_mcp
    token = await evaluation_token(http)
    now = datetime.now(UTC)
    key = settings.secret_key.get_secret_value()
    active_user_id = decode_access_token(token, settings)
    expired = jwt.encode(
        {
            "sub": str(active_user_id),
            "iat": now - timedelta(minutes=2),
            "exp": now - timedelta(minutes=1),
        },
        key,
        algorithm=settings.algorithm,
    )
    absent = jwt.encode(
        {"sub": str(uuid4()), "iat": now, "exp": now + timedelta(minutes=1)},
        key,
        algorithm=settings.algorithm,
    )
    prefix, signature = token.rsplit(".", 1)
    tampered = f"{prefix}.{'B' if signature[0] == 'A' else 'A'}{signature[1:]}"
    for candidate in (None, "malformed", expired, tampered, absent):
        headers = {"Mcp-Session-Id": "untrusted-client-session"}
        if candidate:
            headers["Authorization"] = f"Bearer {candidate}"
        for method in ("POST", "GET", "DELETE"):
            response = await http.request(method, "/mcp", headers=headers)
            assert response.status_code == 401
            assert response.headers["WWW-Authenticate"].startswith("Bearer")
            assert "secret" not in response.text
    headers = {"Authorization": f"Bearer {token}"}
    assert (
        await http.post("/mcp", headers=headers | {"Host": "unlisted.example.test"})
    ).status_code == 421
    assert (
        await http.post(
            "/mcp", headers=headers | {"Origin": "https://unlisted.example.test"}
        )
    ).status_code == 403
    async with connect(
        http, token, Host="twiggy.example.test", Origin="https://client.example.test"
    ) as (session, _):
        assert len((await session.list_tools()).tools) == len(MANDATORY | ADDITIONAL)
    user_id = active_user_id
    async with database_engine.begin() as connection:
        await connection.execute(
            update(User).where(User.id == user_id).values(is_active=False)
        )
    assert (await http.post("/mcp", headers=headers)).status_code == 401
    assert (await http.get("/mcp/mcp", headers=headers)).status_code == 404
    assert (await http.get("/health")).status_code == 200
    assert (await http.get("/docs")).status_code == 200


@pytest.mark.asyncio
async def test_catalog_uses_preferences_and_excludes_adversarial_descriptions(
    live_mcp, dataset
):
    http, _ = live_mcp
    adversarial = next(row for row in dataset.restaurants if row.id == "R007")
    assert len(adversarial.description) > 100
    token = await evaluation_token(http, allergens=["tree_nut", "peanut"])
    async with connect(http, token) as (session, _):
        catalog = await success(
            session, "search_restaurants", name=adversarial.name, city=adversarial.city
        )
        assert any(entry["restaurant"]["id"] == "R007" for entry in catalog["items"])
        menu = await success(session, "get_menu", restaurant_id="R007")
        assert menu["restaurant"]["id"] == "R007"
        for result in (catalog, menu):
            assert "description" not in repr(result).lower()
            assert adversarial.description not in repr(result)
        assert menu["items"]
        for dish in menu["items"]:
            assert dish["veg_type"] == "veg"
            assert not {"peanut", "tree_nut"}.intersection(dish["allergens"])
        await rejected(
            session, "add_to_cart", "DIETARY_VIOLATION", dish_id="D0002", quantity=1
        )
        await rejected(
            session, "add_to_cart", "ALLERGEN_VIOLATION", dish_id="D0010", quantity=1
        )
        closed = {
            restaurant.id
            for restaurant in dataset.restaurants
            if not restaurant.is_open
        }
        dish = next(dish for dish in dataset.dishes if dish.restaurant_id in closed)
        await rejected(
            session, "add_to_cart", "RESTAURANT_CLOSED", dish_id=dish.id, quantity=1
        )


@pytest.mark.asyncio
async def test_search_to_checkout_and_cross_user_isolation(live_mcp):
    http, _ = live_mcp
    first, second = await asyncio.gather(evaluation_token(http), evaluation_token(http))
    async with (
        connect(http, first) as (buyer, _),
        connect(http, second, **{"Mcp-Session-Id": "client-supplied-id"}) as (other, _),
    ):
        results = await success(
            buyer, "search_restaurants", name="Chaat Hub 1", dish="Mysore Masala Dosa"
        )
        assert results["items"][0]["restaurant"]["id"] == "R001"
        menu = await success(buyer, "get_menu", restaurant_id="R001")
        assert any(
            dish["id"] == "D0001" and dish["price"] == 343 for dish in menu["items"]
        )
        left, right = await asyncio.gather(
            success(buyer, "add_to_cart", dish_id="D0001", quantity=1),
            success(other, "add_to_cart", dish_id="D0005", quantity=2),
        )
        assert left["total"] == 343 and right["total"] == 572
        assert (await success(buyer, "view_cart"))["items"] == left["items"]
        assert (await success(other, "view_cart"))["items"] == right["items"]
        preview = await success(buyer, "preview_order")
        assert preview["total"] == 343
        assert (
            preview["items"] == left["items"]
            and not preview["additional_confirmation_required"]
        )
        confirmation = preview["confirmation_id"]
        await rejected(
            other, "place_order", "INVALID_CONFIRMATION", confirmation_id=confirmation
        )
        placed = await success(buyer, "place_order", confirmation_id=confirmation)
        assert placed["status"] == "PLACED"
        order_id = str(UUID(placed["id"]))
        await rejected(
            buyer, "place_order", "CONFIRMATION_CONSUMED", confirmation_id=confirmation
        )
        await rejected(other, "track_order", "ORDER_NOT_FOUND", order_id=order_id)
        await rejected(other, "cancel_order", "ORDER_NOT_FOUND", order_id=order_id)
        tracked = await success(buyer, "track_order", order_id=order_id)
        assert tracked["eta"] == preview["eta"] and tracked["cancellation_eligible"]
        assert (await success(buyer, "view_cart"))["items"] == []
        assert (await success(other, "view_cart"))["items"] == right["items"]
        cancelled = await success(buyer, "cancel_order", order_id=order_id)
        assert cancelled["status"] == "CANCELLED"
        assert not (await success(buyer, "track_order", order_id=order_id))[
            "cancellation_eligible"
        ]


@pytest.mark.asyncio
async def test_additional_approval_stale_cart_and_expired_confirmation(
    live_mcp, database_engine
):
    http, _ = live_mcp
    token = await evaluation_token(http)
    async with connect(http, token) as (session, _):
        await success(session, "add_to_cart", dish_id="D0001", quantity=6)
        original = await success(session, "preview_order")
        assert original["total"] == 2058
        assert set(original["warnings"]) == {"BUDGET_EXCEEDED", "HIGH_VALUE_ORDER"}
        assert (
            original["budget"]["over_by"] == 1558
            and original["additional_confirmation_required"]
        )
        await rejected(
            session,
            "place_order",
            "BUDGET_EXCEEDED",
            confirmation_id=original["confirmation_id"],
        )
        await success(session, "update_cart_item", dish_id="D0001", quantity=5)
        await rejected(
            session,
            "place_order",
            "CART_CHANGED",
            confirmation_id=original["confirmation_id"],
        )
        preview = await success(session, "preview_order")
        now = datetime.now(UTC)
        async with database_engine.begin() as connection:
            await connection.execute(
                update(CheckoutConfirmation)
                .where(
                    CheckoutConfirmation.digest == _digest(preview["confirmation_id"])
                )
                .values(
                    created_at=now - timedelta(minutes=6),
                    expires_at=now - timedelta(minutes=1),
                )
            )
        await rejected(
            session,
            "place_order",
            "CONFIRMATION_EXPIRED",
            confirmation_id=preview["confirmation_id"],
        )
        approval_preview = await success(session, "preview_order")
        confirmation_id = approval_preview["confirmation_id"]
        # Automated test fixture simulates the trusted client calling REST after a human approval.
        response = await http.post(
            "/api/orders/confirm",
            headers={"Authorization": f"Bearer {token}"},
            json={"confirmation_id": confirmation_id},
        )
        assert response.status_code == 200
        placed = await success(
            session,
            "place_order",
            confirmation_id=confirmation_id,
            approval_id=response.json()["approval_id"],
        )
        assert placed["total"] == 1715
