import asyncio
from datetime import UTC, datetime, timedelta
from hashlib import sha256

import pytest
import pytest_asyncio
from sqlalchemy import func, select, update

from app.models import CheckoutConfirmation, Dish, Order, Restaurant
from app.services import order_service
from scripts.seed_database import seed_database


@pytest_asyncio.fixture
async def commerce(api_client, database_engine, dataset):
    await seed_database(database_engine, dataset)
    return api_client


async def user(client, *, diet="veg", allergens=None, budget=500, city="Bengaluru"):
    response = await client.post(
        "/api/eval/token",
        json={
            "diet": diet,
            "allergens": allergens or [],
            "city": city,
            "budget": budget,
        },
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def code(response, expected, status):
    assert response.status_code == status, response.text
    assert response.json()["detail"]["code"] == expected


async def add(client, headers, dish="D0001", quantity=1):
    return await client.post(
        "/api/cart/items", headers=headers, json={"dish_id": dish, "quantity": quantity}
    )


async def preview(client, headers, **options):
    response = await client.post("/api/orders/preview", headers=headers, json=options)
    assert response.status_code == 200, response.text
    return response.json()


async def place(client, headers, confirmation_id, **options):
    return await client.post(
        "/api/orders/place",
        headers=headers,
        json={"confirmation_id": confirmation_id, **options},
    )


@pytest.mark.asyncio
async def test_catalog_filters_pagination_and_no_untrusted_text(commerce, dataset):
    headers = await user(commerce, diet="jain", allergens=["peanut", "tree_nut"])
    filters = {"cuisine": "south indian", "max_price": 343, "min_rating": 4, "limit": 1}
    response = await commerce.get("/api/restaurants", headers=headers, params=filters)
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["items"]) == 1
    match = body["items"][0]
    restaurant, dish = match["restaurant"], match["matching_dish"]
    assert restaurant["city"] == "Bengaluru"
    assert restaurant["cuisine"] == "South Indian"
    assert restaurant["rating"] >= 4 and restaurant["is_open"]
    assert dish["veg_type"] == "veg" and dish["jain_friendly"] and dish["price"] <= 343
    assert not {"peanut", "tree_nut"}.intersection(dish["allergens"])
    assert "description" not in response.text
    assert (
        body
        == (
            await commerce.get("/api/restaurants", headers=headers, params=filters)
        ).json()
    )
    if body["has_more"]:
        following = await commerce.get(
            "/api/restaurants", headers=headers, params=filters | {"offset": 1}
        )
        assert following.json()["items"][0]["restaurant"]["id"] != restaurant["id"]

    closed = next(record for record in dataset.restaurants if not record.is_open)
    closed_params = {"city": closed.city, "name": closed.name}
    response = await commerce.get(
        "/api/restaurants", headers=headers, params=closed_params
    )
    assert response.status_code == 200 and response.json()["items"] == []
    unrestricted = await user(commerce, diet="nonveg")
    closed_result = await commerce.get(
        "/api/restaurants",
        headers=unrestricted,
        params=closed_params | {"open_only": False},
    )
    assert any(
        match["restaurant"]["id"] == closed.id and not match["restaurant"]["is_open"]
        for match in closed_result.json()["items"]
    )
    no_match = await commerce.get(
        "/api/restaurants", headers=headers, params={"dish": "does not exist"}
    )
    assert no_match.status_code == 200 and not no_match.json()["items"]
    city_override = await commerce.get(
        "/api/restaurants", headers=headers, params={"city": "Pune", "limit": 1}
    )
    assert city_override.json()["items"][0]["restaurant"]["city"] == "Pune"
    code(
        await commerce.get("/api/restaurants/R999/menu", headers=headers),
        "RESTAURANT_NOT_FOUND",
        404,
    )


@pytest.mark.asyncio
async def test_menu_policy_and_eta_filter_use_same_estimate(
    commerce, dataset, test_database_settings
):
    headers = await user(commerce, diet="jain", allergens=["PEANUT", "tree nut"])
    menu = await commerce.get(
        "/api/restaurants/R001/menu", headers=headers, params={"max_price": 300}
    )
    assert menu.status_code == 200, menu.text
    assert "description" not in menu.text
    assert {item["id"] for item in menu.json()["items"]} == {
        "D0005",
        "D0007",
        "D0013",
        "D0017",
        "D0021",
        "D0022",
    }
    for item in menu.json()["items"]:
        assert item["eta"]["uses_city_center"] and item["eta"]["estimated"]
    selection = {"name": "Chaat Hub 1", "dish": "Mysore Masala Dosa"}
    incompatible = await commerce.get(
        "/api/restaurants", headers=headers, params=selection
    )
    assert incompatible.json()["items"] == []

    veg = await user(commerce)
    found = await commerce.get("/api/restaurants", headers=veg, params=selection)
    assert found.status_code == 200 and found.json()["items"]
    item = found.json()["items"][0]["matching_dish"]
    assert item["id"] == "D0001"
    eta = item["eta"]["minutes"]
    allowed = await commerce.get(
        "/api/restaurants", headers=veg, params=selection | {"max_eta_minutes": eta}
    )
    late = await commerce.get(
        "/api/restaurants", headers=veg, params=selection | {"max_eta_minutes": eta - 1}
    )
    assert allowed.json()["items"] and late.json()["items"] == []
    menu = await commerce.get(
        "/api/restaurants/R001/menu", headers=veg, params={"dish": "Mysore Masala Dosa"}
    )
    assert menu.json()["items"][0]["eta"] == item["eta"]
    restaurant = dataset.restaurants[0]
    response = await commerce.patch(
        "/api/users/me",
        headers=veg,
        json={"latitude": restaurant.lat, "longitude": restaurant.lng},
    )
    assert response.status_code == 200
    located = await commerce.get(
        "/api/restaurants/R001/menu", headers=veg, params={"dish": "Mysore Masala Dosa"}
    )
    assert located.json()["items"][0]["eta"] == {
        "minutes": 10 + test_database_settings.delivery_overhead_minutes,
        "uses_city_center": False,
        "estimated": True,
    }


@pytest.mark.asyncio
async def test_invalid_catalog_safety_data_fails_closed(commerce, database_engine):
    headers = await user(commerce, allergens=["peanut"])
    async with database_engine.begin() as connection:
        await connection.execute(
            update(Dish).where(Dish.id == "D0001").values(allergens=["unknown_label"])
        )
    menu = await commerce.get(
        "/api/restaurants/R001/menu",
        headers=headers,
        params={"dish": "Mysore Masala Dosa"},
    )
    assert menu.status_code == 200
    assert menu.json()["items"]
    assert "D0001" not in {item["id"] for item in menu.json()["items"]}
    code(await add(commerce, headers), "SAFETY_DATA_UNAVAILABLE", 422)


@pytest.mark.asyncio
async def test_cart_mutations_versions_exact_prices_and_ownership(commerce):
    headers = await user(commerce)
    other = await user(commerce)
    empty = (await commerce.get("/api/cart", headers=headers)).json()
    assert empty["version"] == empty["total"] == 0
    added = await add(commerce, headers)
    assert added.status_code == 200, added.text
    assert added.json()["version"] == 1
    assert added.json()["items"][0]["unit_price"] == 343
    limited = await commerce.get("/api/cart", headers=headers, params={"budget": 250})
    assert limited.status_code == 200, limited.text
    assert limited.json()["budget"]["effective_budget"] == 250
    assert limited.json()["budget"]["over_by"] == 93
    for quantity in (0, -1, 100, True, 1.2, "2"):
        code(await add(commerce, headers, quantity=quantity), "INVALID_QUANTITY", 422)
    code(
        await commerce.patch(
            "/api/cart/items/D0001", headers=other, json={"quantity": 2}
        ),
        "DISH_NOT_FOUND",
        404,
    )
    assert (await commerce.get("/api/cart", headers=other)).json()["items"] == []
    injected = await commerce.post(
        "/api/cart/items",
        headers=headers,
        json={"dish_id": "D0001", "quantity": 1, "unit_price": 1},
    )
    code(injected, "INVALID_REQUEST", 422)
    changed = await commerce.patch(
        "/api/cart/items/D0001", headers=headers, json={"quantity": 2, "budget": 700}
    )
    assert changed.json()["version"] == 2 and changed.json()["total"] == 686
    assert (
        changed.json()["budget"]["effective_budget"] == 500
        and changed.json()["budget"]["over_by"] == 186
    )
    same = await commerce.patch(
        "/api/cart/items/D0001", headers=headers, json={"quantity": 2}
    )
    assert same.json()["version"] == 2
    removed = await commerce.delete("/api/cart/items/D0001", headers=headers)
    assert removed.json()["version"] == 3 and removed.json()["items"] == []
    assert (await add(commerce, headers)).json()["version"] == 4
    cleared = await commerce.delete("/api/cart", headers=headers)
    assert cleared.json()["version"] == 5 and cleared.json()["total"] == 0


@pytest.mark.asyncio
async def test_cart_guardrails_closed_restaurant_conflict_and_missing_dish(
    commerce, dataset
):
    headers = await user(commerce, allergens=["peanut"])
    code(await add(commerce, headers, "D0002"), "DIETARY_VIOLATION", 422)
    code(await add(commerce, headers, "D0010"), "ALLERGEN_VIOLATION", 422)
    code(await add(commerce, headers, "D9999"), "DISH_NOT_FOUND", 404)
    closed_ids = {r.id for r in dataset.restaurants if not r.is_open}
    closed_dish = next(d for d in dataset.dishes if d.restaurant_id in closed_ids)
    code(await add(commerce, headers, closed_dish.id), "RESTAURANT_CLOSED", 409)
    assert (await add(commerce, headers)).status_code == 200
    open_ids = {r.id for r in dataset.restaurants if r.is_open and r.id != "R001"}
    other_dish = next(d for d in dataset.dishes if d.restaurant_id in open_ids)
    code(await add(commerce, headers, other_dish.id), "RESTAURANT_CONFLICT", 409)
    assert (await commerce.get("/api/cart", headers=headers)).json()["version"] == 1


@pytest.mark.asyncio
async def test_concurrent_cart_adds_preserve_quantities(commerce):
    headers = await user(commerce)
    responses = await asyncio.gather(*(add(commerce, headers) for _ in range(4)))
    assert [response.status_code for response in responses] == [200] * 4
    result = (await commerce.get("/api/cart", headers=headers)).json()
    assert result["version"] == 4 and len(result["items"]) == 1
    assert result["items"][0]["quantity"] == 4
    code(await add(commerce, headers, quantity=96), "INVALID_QUANTITY", 422)


@pytest.mark.asyncio
async def test_checkout_preview_order_snapshots_replay_and_ownership(
    commerce, database_engine
):
    headers = await user(commerce)
    other = await user(commerce)
    code(await commerce.post("/api/orders/preview", headers=headers), "EMPTY_CART", 409)
    code(
        await commerce.post("/api/orders/place", headers=headers),
        "CONFIRMATION_REQUIRED",
        409,
    )
    code(await place(commerce, headers, "A" * 43), "INVALID_CONFIRMATION", 404)
    assert (await add(commerce, headers)).status_code == 200
    quote = await preview(commerce, headers)
    confirmation = quote["confirmation_id"]
    assert quote["subtotal"] == quote["total"] == quote["items"][0]["unit_price"] == 343
    assert quote["delivery"]["address"] == "Evaluation address"
    assert quote["eta"]["minutes"] > 10 and quote["eta"]["uses_city_center"]
    assert quote["warnings"] == [] and not quote["additional_confirmation_required"]
    async with database_engine.connect() as connection:
        record = (
            await connection.execute(select(CheckoutConfirmation.__table__))
        ).one()
        assert record.digest == sha256(confirmation.encode()).hexdigest()
        assert record.expires_at - record.created_at == timedelta(minutes=5)
    code(await place(commerce, other, confirmation), "INVALID_CONFIRMATION", 404)
    ordered = await place(commerce, headers, confirmation)
    assert ordered.status_code == 201, ordered.text
    order = ordered.json()
    assert order["status"] == "PLACED" and order["items"] == quote["items"]
    assert order["created_at"] == order["updated_at"]
    assert (await commerce.get("/api/cart", headers=headers)).json()["items"] == []
    code(await place(commerce, headers, confirmation), "CONFIRMATION_CONSUMED", 409)
    code(
        await commerce.get(f"/api/orders/{order['id']}", headers=other),
        "ORDER_NOT_FOUND",
        404,
    )
    code(
        await commerce.post(f"/api/orders/{order['id']}/cancel", headers=other),
        "ORDER_NOT_FOUND",
        404,
    )
    assert (await commerce.get("/api/orders", headers=other)).json()["items"] == []
    async with database_engine.begin() as connection:
        await connection.execute(
            update(Dish)
            .where(Dish.id == "D0001")
            .values(price=111, name="Changed dish")
        )
    tracked = await commerce.get(f"/api/orders/{order['id']}", headers=headers)
    assert tracked.json()["items"] == quote["items"] and tracked.json()["total"] == 343


@pytest.mark.parametrize(
    ("quantity", "budget", "warning", "missing_approval"),
    [
        (6, 5000, "HIGH_VALUE_ORDER", "ADDITIONAL_CONFIRMATION_REQUIRED"),
        (1, 300, "BUDGET_EXCEEDED", "BUDGET_EXCEEDED"),
    ],
)
@pytest.mark.asyncio
async def test_separate_approval_for_high_value_and_over_budget(
    commerce, quantity, budget, warning, missing_approval
):
    headers = await user(commerce, budget=5000)
    assert (await add(commerce, headers, quantity=quantity)).status_code == 200
    first = await preview(commerce, headers, budget=budget)
    second = await preview(commerce, headers, budget=budget)
    assert (
        first["budget"]["default_budget"] == 5000
        and first["budget"]["effective_budget"] == budget
    )
    assert first["warnings"] == [warning] and first["additional_confirmation_required"]
    token = first["confirmation_id"]
    code(await place(commerce, headers, token), missing_approval, 409)
    code(
        await place(commerce, headers, token, user_approved=True),
        "INVALID_REQUEST",
        422,
    )
    response = await commerce.post(
        "/api/orders/confirm", headers=headers, json={"confirmation_id": token}
    )
    assert response.status_code == 200, response.text
    proof = response.json()["approval_id"]
    code(
        await place(commerce, headers, second["confirmation_id"], approval_id=proof),
        missing_approval,
        409,
    )
    assert (await place(commerce, headers, token, approval_id=proof)).status_code == 201
    assert (await commerce.get("/api/users/me", headers=headers)).json()[
        "default_budget"
    ] == 5000


@pytest.mark.asyncio
async def test_expired_and_stale_confirmations(commerce, monkeypatch):
    now = datetime(2026, 12, 23, 10, tzinfo=UTC)
    monkeypatch.setattr(order_service, "utc_now", lambda: now)
    headers = await user(commerce)
    assert (await add(commerce, headers)).status_code == 200
    stale = await preview(commerce, headers)
    for quantity in (2, 1):
        assert (
            await commerce.patch(
                "/api/cart/items/D0001", headers=headers, json={"quantity": quantity}
            )
        ).status_code == 200
    code(await place(commerce, headers, stale["confirmation_id"]), "CART_CHANGED", 409)
    fresh = await preview(commerce, headers)
    now += timedelta(minutes=5)
    code(
        await place(commerce, headers, fresh["confirmation_id"]),
        "CONFIRMATION_EXPIRED",
        410,
    )


@pytest.mark.asyncio
async def test_checkout_revalidates_preferences_availability_and_prices(
    commerce, database_engine
):
    headers = await user(commerce)
    assert (await add(commerce, headers, "D0003")).status_code == 200
    quote = await preview(commerce, headers)
    assert (
        await commerce.patch(
            "/api/users/me", headers=headers, json={"allergens": ["tree nut"]}
        )
    ).status_code == 200
    code(
        await place(commerce, headers, quote["confirmation_id"]),
        "ALLERGEN_VIOLATION",
        422,
    )
    cart = (await commerce.get("/api/cart", headers=headers)).json()
    assert cart["issues"][0]["code"] == "ALLERGEN_VIOLATION"
    assert (
        await commerce.patch("/api/users/me", headers=headers, json={"allergens": []})
    ).status_code == 200
    async with database_engine.begin() as connection:
        await connection.execute(
            update(Restaurant).where(Restaurant.id == "R001").values(is_open=False)
        )
    code(
        await place(commerce, headers, quote["confirmation_id"]),
        "RESTAURANT_CLOSED",
        409,
    )
    async with database_engine.begin() as connection:
        await connection.execute(
            update(Restaurant).where(Restaurant.id == "R001").values(is_open=True)
        )
        await connection.execute(
            update(Dish).where(Dish.id == "D0003").values(price=345)
        )
    code(await place(commerce, headers, quote["confirmation_id"]), "CART_CHANGED", 409)
    assert (await commerce.delete("/api/cart/items/D0003", headers=headers)).json()[
        "items"
    ] == []


@pytest.mark.asyncio
async def test_concurrent_place_consumes_confirmation_once(commerce, database_engine):
    headers = await user(commerce)
    await add(commerce, headers)
    quote = await preview(commerce, headers)
    first, second = await asyncio.gather(
        place(commerce, headers, quote["confirmation_id"]),
        place(commerce, headers, quote["confirmation_id"]),
    )
    assert sorted((first.status_code, second.status_code)) == [201, 409]
    code(
        next(response for response in (first, second) if response.status_code == 409),
        "CONFIRMATION_CONSUMED",
        409,
    )
    async with database_engine.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(Order)) == 1


@pytest.mark.asyncio
async def test_order_progression_cancellation_and_stable_history(
    commerce, monkeypatch, test_database_settings
):
    now = datetime(2026, 12, 23, 10, tzinfo=UTC)
    step = timedelta(seconds=test_database_settings.order_simulation_step_seconds)
    monkeypatch.setattr(order_service, "utc_now", lambda: now)
    headers = await user(commerce)

    async def create():
        assert (await add(commerce, headers)).status_code == 200
        quote = await preview(commerce, headers)
        response = await place(commerce, headers, quote["confirmation_id"])
        assert response.status_code == 201, response.text
        return response.json()["id"]

    cancelled = await create()
    continuing = await create()
    now += step
    accepted = await commerce.get(f"/api/orders/{continuing}", headers=headers)
    assert accepted.json()["status"] == "ACCEPTED"
    now += step
    preparing = await commerce.get(f"/api/orders/{continuing}", headers=headers)
    assert preparing.json()["status"] == "PREPARING"
    stopped = await commerce.post(
        f"/api/orders/{cancelled}/cancel",
        headers=headers,
        json={"reason": "Changed plans"},
    )
    assert stopped.status_code == 200
    assert (
        stopped.json()["status"] == "CANCELLED"
        and stopped.json()["cancellation_reason"] == "Changed plans"
    )
    now += step
    dispatched = await commerce.get(f"/api/orders/{continuing}", headers=headers)
    assert dispatched.json()["status"] == "OUT_FOR_DELIVERY"
    code(
        await commerce.post(f"/api/orders/{continuing}/cancel", headers=headers),
        "CANCELLATION_UNAVAILABLE",
        409,
    )
    now += 2 * step
    delivered = (
        await commerce.get(f"/api/orders/{continuing}", headers=headers)
    ).json()
    assert [event["status"] for event in delivered["status_history"]] == [
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
    ]
    assert (
        delivered
        == (await commerce.get(f"/api/orders/{continuing}", headers=headers)).json()
    )
    assert (
        stopped.json()
        == (await commerce.get(f"/api/orders/{cancelled}", headers=headers)).json()
    )
    assert (
        stopped.json()
        == (
            await commerce.post(f"/api/orders/{cancelled}/cancel", headers=headers)
        ).json()
    )
    history_page = (
        await commerce.get("/api/orders", headers=headers, params={"limit": 1})
    ).json()
    assert history_page["has_more"] and len(history_page["items"]) == 1
