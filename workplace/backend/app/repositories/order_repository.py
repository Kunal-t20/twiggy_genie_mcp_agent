from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import CheckoutConfirmation, Order
from app.schemas.restaurant import PageQuery


async def find_confirmation(
    session: AsyncSession, user_id: UUID, digest: str
) -> CheckoutConfirmation | None:
    statement = (
        select(CheckoutConfirmation)
        .where(
            CheckoutConfirmation.digest == digest,
            CheckoutConfirmation.user_id == user_id,
        )
        .with_for_update()
    )
    return await session.scalar(statement)


async def find_order(
    session: AsyncSession, user_id: UUID, order_id: UUID, *, lock: bool = False
) -> Order | None:
    statement = (
        select(Order)
        .where(Order.user_id == user_id, Order.id == order_id)
        .options(selectinload(Order.items))
    )
    if lock:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def find_orders(
    session: AsyncSession, user_id: UUID, page: PageQuery
) -> list[Order]:
    statement = (
        select(Order)
        .where(Order.user_id == user_id)
        .options(selectinload(Order.items))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .offset(page.offset)
        .limit(page.limit + 1)
    )
    return list((await session.scalars(statement)).all())
