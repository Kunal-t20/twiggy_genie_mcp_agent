from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation, ConversationMessage


async def owned_conversation(
    session: AsyncSession, user_id: UUID, conversation_id: UUID
) -> Conversation | None:
    return await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )


async def claim_conversation(
    session: AsyncSession,
    user_id: UUID,
    conversation_id: UUID,
    lease_id: UUID,
    seconds: int,
) -> Conversation | None:
    return await session.scalar(
        update(Conversation)
        .where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            or_(
                Conversation.lease_id.is_(None), Conversation.lease_until <= func.now()
            ),
        )
        .values(
            lease_id=lease_id,
            lease_until=func.now() + timedelta(seconds=seconds),
            updated_at=func.now(),
        )
        .returning(Conversation)
    )


async def messages_for(
    session: AsyncSession,
    conversation_id: UUID,
    limit: int,
    *,
    include_tools: bool = True,
    before: int | None = None,
) -> list[ConversationMessage]:
    query = select(ConversationMessage).where(
        ConversationMessage.conversation_id == conversation_id
    )
    if not include_tools:
        query = query.where(ConversationMessage.role != "tool")
    if before is not None:
        query = query.where(ConversationMessage.id < before)
    rows = (
        await session.scalars(
            query.order_by(ConversationMessage.id.desc()).limit(limit)
        )
    ).all()
    return list(reversed(rows))
