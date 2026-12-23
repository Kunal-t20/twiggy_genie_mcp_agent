import re
from datetime import datetime, timedelta
from hashlib import sha256
from hmac import compare_digest
from secrets import token_urlsafe
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.commerce_errors import CommerceError
from app.models import CheckoutConfirmation
from app.repositories.order_repository import find_confirmation
from app.schemas.order import CheckoutSummary

_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")


def _digest(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def create_confirmation(
    session: AsyncSession,
    user_id: UUID,
    cart_version: int,
    summary: CheckoutSummary,
    now: datetime,
    expiry_minutes: int,
) -> tuple[str, CheckoutConfirmation]:
    token = token_urlsafe(32)
    record = CheckoutConfirmation(
        digest=_digest(token),
        user_id=user_id,
        cart_version=cart_version,
        snapshot=summary.model_dump(mode="json"),
        created_at=now,
        expires_at=now + timedelta(minutes=expiry_minutes),
    )
    session.add(record)
    return token, record


async def require_confirmation(
    session: AsyncSession, user_id: UUID, token: str | None
) -> CheckoutConfirmation:
    if token is None:
        raise CommerceError(
            "CONFIRMATION_REQUIRED",
            "Preview the cart and supply its confirmation ID after approval.",
        )
    if not _TOKEN_PATTERN.fullmatch(token):
        raise CommerceError(
            "INVALID_CONFIRMATION",
            "Use a confirmation ID from your current checkout preview.",
        )
    record = await find_confirmation(session, user_id, _digest(token))
    if record is None:
        raise CommerceError(
            "INVALID_CONFIRMATION",
            "Use a confirmation ID from your current checkout preview.",
        )
    return record


def require_unused_confirmation(record: CheckoutConfirmation, now: datetime) -> None:
    if record.consumed_at is not None:
        raise CommerceError(
            "CONFIRMATION_CONSUMED", "This confirmation has already placed an order."
        )
    if record.expires_at <= now:
        raise CommerceError(
            "CONFIRMATION_EXPIRED",
            "Preview your cart again to get a fresh confirmation.",
        )


def issue_additional_approval(record: CheckoutConfirmation) -> str:
    token = token_urlsafe(32)
    record.approval_digest = _digest(token)
    return token


def has_additional_approval(record: CheckoutConfirmation, approval: str | None) -> bool:
    return bool(
        record.approval_digest
        and approval
        and _TOKEN_PATTERN.fullmatch(approval)
        and compare_digest(record.approval_digest, _digest(approval))
    )
