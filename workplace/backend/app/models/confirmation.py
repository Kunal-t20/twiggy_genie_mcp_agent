from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class CheckoutConfirmation(Base):
    __tablename__ = "checkout_confirmations"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("carts.user_id"))
    cart_version: Mapped[int] = mapped_column(BigInteger)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    approval_digest: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("cart_version >= 0", name="ck_confirmations_cart_version"),
        CheckConstraint("expires_at > created_at", name="ck_confirmations_expiry"),
        CheckConstraint(
            "consumed_at >= created_at AND consumed_at < expires_at",
            name="ck_confirmations_consumed_at",
        ),
        Index("ix_confirmations_owner_expiry", "user_id", "expires_at"),
    )
