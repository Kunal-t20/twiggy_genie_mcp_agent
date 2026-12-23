from secrets import token_urlsafe
from typing import Any
from uuid import uuid4

from anyio import CapacityLimiter, to_thread
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    InvalidAccessToken,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models import User
from app.repositories.user_repository import (
    get_active_user,
    get_login_credentials,
    insert_user,
)
from app.schemas.auth import EvaluationTokenRequest, LoginRequest, SignupRequest

# Bound concurrent Argon2 memory use without imposing a request rate limit.
_password_work = CapacityLimiter(4)


class EmailAlreadyRegistered(ValueError):
    pass


class InvalidCredentials(ValueError):
    pass


async def _create_account(session: AsyncSession, values: dict[str, Any]) -> User:
    async with session.begin():
        user = await insert_user(session, values)
        if user is None:
            raise EmailAlreadyRegistered
    return user


async def register_user(session: AsyncSession, signup: SignupRequest) -> User:
    values = signup.model_dump(exclude={"password"})
    values["dietary_preference"] = values.pop("diet")
    values["password_hash"] = await to_thread.run_sync(
        hash_password, signup.password.get_secret_value(), limiter=_password_work
    )
    return await _create_account(session, values)


async def login(
    session: AsyncSession, request: LoginRequest, settings: Settings
) -> str:
    async with session.begin():
        credentials = await get_login_credentials(session, request.email)
    stored_hash = credentials.password_hash if credentials else DUMMY_PASSWORD_HASH
    password_matches = await to_thread.run_sync(
        verify_password,
        request.password.get_secret_value(),
        stored_hash,
        limiter=_password_work,
    )
    if credentials is None or not credentials.is_active or not password_matches:
        raise InvalidCredentials
    return create_access_token(credentials.id, settings)


async def create_evaluation_token(
    session: AsyncSession, request: EvaluationTokenRequest, settings: Settings
) -> str:
    user_id = uuid4()
    password_hash = await to_thread.run_sync(
        hash_password, token_urlsafe(32), limiter=_password_work
    )
    user = await _create_account(
        session,
        {
            "id": user_id,
            "name": "Evaluation User",
            "email": f"eval-{user_id.hex}@eval.twiggy.invalid",
            "city": request.city,
            "delivery_address": "Evaluation address",
            "dietary_preference": request.diet,
            "allergens": request.allergens,
            "default_budget": request.budget,
            "password_hash": password_hash,
        },
    )
    return create_access_token(user.id, settings)


async def resolve_authenticated_user(
    session: AsyncSession, token: str, settings: Settings
) -> User:
    user_id = decode_access_token(token, settings)
    user = await get_active_user(session, user_id)
    if user is None:
        raise InvalidAccessToken("Invalid access token")
    return user
