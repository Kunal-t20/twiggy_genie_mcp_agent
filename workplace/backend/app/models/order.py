from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.cart import MAX_QUANTITY


class OrderStatus(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    restaurant_name: Mapped[str] = mapped_column(Text)
    confirmation_digest: Mapped[str] = mapped_column(
        ForeignKey("checkout_confirmations.digest"), unique=True
    )
    status: Mapped[str] = mapped_column(Text, server_default=text("'PLACED'"))
    subtotal: Mapped[int] = mapped_column(BigInteger)
    total: Mapped[int] = mapped_column(BigInteger)
    delivery: Mapped[dict[str, Any]] = mapped_column(JSONB)
    eta_minutes: Mapped[int]
    simulation_step_seconds: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    items: Mapped[list["OrderItem"]] = relationship(
        lazy="raise", order_by="OrderItem.dish_id"
    )

    __table_args__ = (
        CheckConstraint("subtotal >= 0 AND total = subtotal", name="ck_orders_totals"),
        CheckConstraint(
            "eta_minutes > 0 AND simulation_step_seconds > 0", name="ck_orders_timing"
        ),
        CheckConstraint(
            "(status = 'PLACED' AND cancelled_at IS NULL AND cancellation_reason IS NULL) OR "
            "(status = 'CANCELLED' AND cancelled_at IS NOT NULL AND cancelled_at >= created_at)",
            name="ck_orders_status",
        ),
        Index("ix_orders_owner_created", "user_id", created_at.desc(), id.desc()),
        Index("ix_orders_status_created", "status", created_at.desc()),
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    order_id: Mapped[UUID] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    quantity: Mapped[int]
    unit_price: Mapped[int]

    __table_args__ = (
        CheckConstraint(
            f"quantity BETWEEN 1 AND {MAX_QUANTITY}", name="ck_order_items_quantity"
        ),
        CheckConstraint("unit_price >= 0", name="ck_order_items_price"),
    )
