from typing import Any
from uuid import UUID

from sqlalchemy import Row, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


async def insert_user(session: AsyncSession, values: dict[str, Any]) -> User | None:
    statement = (
        insert(User)
        .values(values)
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User)
    )
    return await session.scalar(statement)


async def get_login_credentials(
    session: AsyncSession, email: str
) -> Row[tuple[UUID, str, bool]] | None:
    result = await session.execute(
        select(User.id, User.password_hash, User.is_active).where(User.email == email)
    )
    return result.one_or_none()


async def get_active_user(
    session: AsyncSession, user_id: UUID, *, lock: bool = False
) -> User | None:
    statement = (
        select(User)
        .where(User.id == user_id, User.is_active.is_(True))
        .execution_options(populate_existing=True)
    )
    if lock:
        statement = statement.with_for_update(key_share=True)
    return await session.scalar(statement)


async def update_active_user(
    session: AsyncSession, user_id: UUID, values: dict[str, Any]
) -> User | None:
    statement = (
        update(User)
        .where(User.id == user_id, User.is_active.is_(True))
        .values(values)
        .returning(User)
        .execution_options(populate_existing=True)
    )
    return await session.scalar(statement)
