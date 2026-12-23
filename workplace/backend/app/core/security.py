from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import Settings

_password_hash = PasswordHash((Argon2Hasher(),))


class InvalidAccessToken(ValueError):
    pass


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except (HashVerificationError, UnknownHashError):
        return False


# Verify against a real Argon2 hash even if the submitted email does not exist.
DUMMY_PASSWORD_HASH = hash_password(token_urlsafe(32))


def create_access_token(user_id: UUID, settings: Settings) -> str:
    issued_at = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": issued_at,
            "exp": issued_at + timedelta(minutes=settings.access_token_expire_minutes),
        },
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )


def decode_access_token(token: str, settings: Settings) -> UUID:
    try:
        claims = jwt.decode(
            token,
            settings.secret_key.get_secret_value(),
            algorithms=[settings.algorithm],
            options={"require": ["sub", "iat", "exp"]},
        )
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise InvalidAccessToken("Invalid access token") from None

    issued_at, expires_at = claims["iat"], claims["exp"]
    if (
        type(issued_at) is not int
        or type(expires_at) is not int
        or expires_at <= issued_at
    ):
        raise InvalidAccessToken("Invalid access token")
    return user_id
