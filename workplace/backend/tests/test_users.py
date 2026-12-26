import pytest
from sqlalchemy import func, select

from app.models import User

EVAL_REQUEST = {
    "diet": "veg",
    "allergens": ["peanut"],
    "city": "Bengaluru",
    "budget": 500,
}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_authenticated_profile_can_be_partially_updated(api_client, signup_data):
    signup = await api_client.post("/api/auth/signup", json=signup_data)
    login = await api_client.post(
        "/api/auth/login",
        json={"email": signup_data["email"], "password": signup_data["password"]},
    )
    headers = bearer(login.json()["access_token"])
    before = await api_client.get("/api/users/me", headers=headers)
    assert before.status_code == 200
    assert before.json() == signup.json()

    response = await api_client.patch(
        "/api/users/me",
        headers=headers,
        json={
            "diet": "jain",
            "allergens": [" DAIRY ", "dairy", "TREE NUT", "tree-nut"],
            "default_budget": 900,
            "latitude": None,
        },
    )
    assert response.status_code == 200
    assert response.json() == before.json() | {
        "diet": "jain",
        "allergens": ["dairy", "tree_nut"],
        "default_budget": 900,
        "latitude": None,
    }
    fresh_read = await api_client.get("/api/users/me", headers=headers)
    assert fresh_read.json() == response.json()
    assert (
        await api_client.patch("/api/users/me", headers=headers, json={})
    ).json() == response.json()


@pytest.mark.asyncio
async def test_profile_rejects_invalid_and_protected_fields(api_client):
    evaluation = await api_client.post("/api/eval/token", json=EVAL_REQUEST)
    headers = bearer(evaluation.json()["token"])
    original = (await api_client.get("/api/users/me", headers=headers)).json()
    for field, value in (
        ("diet", "pescatarian"),
        ("allergens", ["unsupported"]),
        ("allergens", None),
        ("city", "Kolkata"),
        ("default_budget", 0),
        ("default_budget", 1.5),
        ("default_budget", True),
        ("latitude", 90.01),
        ("longitude", -181),
        ("name", " "),
        ("delivery_address", "x" * 301),
        ("id", "another user"),
        ("password", "new password"),
        ("password_hash", "synthetic hash"),
        ("email", "different@example.com"),
        ("is_active", False),
        ("created_at", "2026-01-01"),
        ("updated_at", "2026-01-01"),
    ):
        response = await api_client.patch(
            "/api/users/me", headers=headers, json={field: value}
        )
        assert response.status_code == 422, field
    assert (await api_client.get("/api/users/me", headers=headers)).json() == original


@pytest.mark.asyncio
async def test_evaluation_token_contract_persistence_and_isolation(
    api_client, database_engine
):
    accounts = []
    for _ in range(2):
        response = await api_client.post("/api/eval/token", json=EVAL_REQUEST)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert set(response.json()) == {"token"}
        headers = bearer(response.json()["token"])
        profile = await api_client.get("/api/users/me", headers=headers)
        assert profile.status_code == 200
        body = profile.json()
        assert {key: body[key] for key in ("diet", "allergens", "city")} == {
            key: EVAL_REQUEST[key] for key in ("diet", "allergens", "city")
        }
        assert body["default_budget"] == EVAL_REQUEST["budget"]
        assert not {"password", "password_hash", "is_active"} & body.keys()
        accounts.append((headers, body))

    (first_headers, first), (second_headers, second) = accounts
    assert first_headers != second_headers
    assert first["id"] != second["id"]
    assert first["email"] != second["email"]
    denied = await api_client.patch(
        "/api/users/me",
        headers=first_headers,
        json={"id": second["id"], "default_budget": 600},
    )
    assert denied.status_code == 422
    changed = await api_client.patch(
        "/api/users/me", headers=first_headers, json={"default_budget": 725}
    )
    assert changed.status_code == 200
    assert changed.json()["id"] == first["id"]
    assert (
        await api_client.get("/api/users/me", headers=second_headers)
    ).json() == second
    async with database_engine.connect() as connection:
        users = (await connection.execute(select(User.__table__))).all()
        assert len(users) == 2
        assert {user.default_budget for user in users} == {500, 725}
        assert all(user.password_hash.startswith("$argon2id$") for user in users)


@pytest.mark.asyncio
async def test_invalid_evaluation_requests_create_no_users(api_client, database_engine):
    for invalid in (
        EVAL_REQUEST | {"diet": "egg"},
        EVAL_REQUEST | {"allergens": ["unknown"]},
        EVAL_REQUEST | {"city": "Kolkata"},
        EVAL_REQUEST | {"budget": -1},
        EVAL_REQUEST | {"budget": "500"},
        EVAL_REQUEST | {"username": "extra"},
        {"diet": "veg", "city": "Bengaluru", "budget": 500},
    ):
        response = await api_client.post("/api/eval/token", json=invalid)
        assert response.status_code == 422
    async with database_engine.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(User)) == 0


@pytest.mark.asyncio
async def test_production_eval_control_keeps_token_contract(api_client, monkeypatch):
    app = api_client._transport.app
    monkeypatch.setattr(app.state.settings, "eval_token_requests_per_minute", 2)
    current_time = 100.0
    monkeypatch.setattr("app.routes.eval.monotonic", lambda: current_time)

    for _ in range(2):
        accepted = await api_client.post("/api/eval/token", json=EVAL_REQUEST)
        assert accepted.status_code == 200 and set(accepted.json()) == {"token"}
        assert accepted.headers["Cache-Control"] == "no-store"
    rejected = await api_client.post(
        "/api/eval/token", json=EVAL_REQUEST, headers={"X-Forwarded-For": "192.0.2.10"}
    )
    assert rejected.status_code == 429 and rejected.headers["Retry-After"] == "60"
    assert rejected.headers["Cache-Control"] == "no-store"
    current_time += 60
    assert (
        await api_client.post("/api/eval/token", json=EVAL_REQUEST)
    ).status_code == 200
