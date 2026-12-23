import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.services.auth_service import resolve_authenticated_user


def test_password_hashing_and_verification():
    password = "synthetic fixture passphrase"
    encoded = hash_password(password)
    assert encoded.startswith("$argon2id$")
    assert encoded != password
    assert verify_password(password, encoded)
    assert not verify_password("wrong password", encoded)
    assert not verify_password(password, "not-an-argon2-hash")
    assert not verify_password(
        password, "$argon2id$v=19$m=65536,t=3,p=4$bad_salt$bad_digest"
    )


@pytest.mark.asyncio
async def test_signup_and_login(
    api_client, signup_data, database_engine, test_database_settings
):
    signup = await api_client.post("/api/auth/signup", json=signup_data)
    assert signup.status_code == 201
    profile = signup.json()
    assert profile["email"] == "tester@example.com"
    assert profile["allergens"] == ["peanut", "tree_nut"]
    assert not {"password", "password_hash", "is_active"} & profile.keys()
    async with database_engine.connect() as connection:
        user = (await connection.execute(select(User.__table__))).one()
        assert user.password_hash.startswith("$argon2id$")
        assert verify_password(signup_data["password"], user.password_hash)

    login = await api_client.post(
        "/api/auth/login",
        json={"email": " TESTER@example.COM ", "password": signup_data["password"]},
    )
    assert login.status_code == 200
    assert login.headers["Cache-Control"] == "no-store"
    assert set(login.json()) == {"access_token", "token_type"}
    assert login.json()["token_type"] == "bearer"
    token = login.json()["access_token"]
    assert decode_access_token(token, test_database_settings) == UUID(profile["id"])
    claims = jwt.decode(
        token,
        test_database_settings.secret_key.get_secret_value(),
        algorithms=[test_database_settings.algorithm],
    )
    assert set(claims) == {"sub", "iat", "exp"}
    assert (
        claims["exp"] - claims["iat"]
        == test_database_settings.access_token_expire_minutes * 60
    )

    async with async_sessionmaker(database_engine)() as session:
        current = await resolve_authenticated_user(
            session, token, test_database_settings
        )
        assert str(current.id) == profile["id"]
        assert current.dietary_preference == signup_data["diet"]


@pytest.mark.asyncio
async def test_concurrent_duplicate_normalized_email(
    api_client, signup_data, database_engine
):
    first, second = await asyncio.gather(
        api_client.post("/api/auth/signup", json=signup_data),
        api_client.post(
            "/api/auth/signup", json=signup_data | {"email": "tester@EXAMPLE.com"}
        ),
    )
    assert sorted([first.status_code, second.status_code]) == [201, 409]
    async with database_engine.connect() as connection:
        assert await connection.scalar(select(func.count()).select_from(User)) == 1


@pytest.mark.asyncio
async def test_invalid_signup_and_login_credentials_are_redacted(
    api_client, signup_data
):
    for fields in (
        {"email": "invalid"},
        {"password": "too-short"},
        {"password": "long invalid password " * 10},
        {"is_active": True},
    ):
        attempt = signup_data | fields
        response = await api_client.post("/api/auth/signup", json=attempt)
        assert response.status_code == 422
        assert attempt["password"] not in response.text
        assert all("input" not in error for error in response.json()["detail"])

    assert (
        await api_client.post("/api/auth/signup", json=signup_data)
    ).status_code == 201
    wrong = await api_client.post(
        "/api/auth/login",
        json={"email": signup_data["email"], "password": "wrong password"},
    )
    unknown = await api_client.post(
        "/api/auth/login",
        json={"email": "missing@example.com", "password": "wrong password"},
    )
    assert wrong.status_code == unknown.status_code == 401
    assert (
        wrong.headers["WWW-Authenticate"]
        == unknown.headers["WWW-Authenticate"]
        == "Bearer"
    )
    assert wrong.json() == unknown.json() == {"detail": "Invalid email or password"}


@pytest.mark.asyncio
async def test_bearer_rejects_missing_malformed_expired_and_tampered_tokens(
    api_client, signup_data, test_database_settings
):
    signup = await api_client.post("/api/auth/signup", json=signup_data)
    user_id = UUID(signup.json()["id"])
    valid = create_access_token(user_id, test_database_settings)
    prefix, signature = valid.rsplit(".", 1)
    first = "B" if signature[0] == "A" else "A"
    tampered = f"{prefix}.{first}{signature[1:]}"
    now = datetime.now(UTC)
    key = test_database_settings.secret_key.get_secret_value()
    algorithm = test_database_settings.algorithm
    expired = jwt.encode(
        {
            "sub": str(user_id),
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        key,
        algorithm=algorithm,
    )
    no_expiry = jwt.encode({"sub": str(user_id), "iat": now}, key, algorithm=algorithm)
    bad_subject = jwt.encode(
        {"sub": "not-a-uuid", "iat": now, "exp": now + timedelta(minutes=5)},
        key,
        algorithm=algorithm,
    )
    wrong_algorithm = jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=5)},
        "fixture-signature-key-for-alternate-algorithm-only",
        algorithm="HS384",
    )

    for token in (
        None,
        "malformed",
        expired,
        tampered,
        no_expiry,
        bad_subject,
        wrong_algorithm,
    ):
        headers = {} if token is None else {"Authorization": f"Bearer {token}"}
        response = await api_client.get("/api/users/me", headers=headers)
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_missing_and_inactive_users_cannot_authenticate(
    api_client, signup_data, database_engine, test_database_settings
):
    signup = await api_client.post("/api/auth/signup", json=signup_data)
    user_id = UUID(signup.json()["id"])
    issued = create_access_token(user_id, test_database_settings)
    async with database_engine.begin() as connection:
        await connection.execute(
            update(User).where(User.id == user_id).values(is_active=False)
        )

    login = await api_client.post(
        "/api/auth/login",
        json={"email": signup_data["email"], "password": signup_data["password"]},
    )
    assert login.status_code == 401
    assert login.json() == {"detail": "Invalid email or password"}
    for token in (issued, create_access_token(uuid4(), test_database_settings)):
        assert (
            await api_client.get(
                "/api/users/me", headers={"Authorization": f"Bearer {token}"}
            )
        ).status_code == 401
