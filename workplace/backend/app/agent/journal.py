from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.state import Memory, PendingCheckout
from app.models.conversation import Conversation, ConversationMessage


class TurnLost(Exception):
    pass


@dataclass
class TurnJournal:
    sessions: async_sessionmaker[AsyncSession]
    conversation_id: UUID
    user_id: UUID
    lease_id: UUID
    memory: Memory
    pending: PendingCheckout | None
    uncertain: str | None

    def _owned_lease(self):
        return (
            Conversation.id == self.conversation_id,
            Conversation.user_id == self.user_id,
            Conversation.lease_id == self.lease_id,
        )

    async def save(
        self, role: str | None = None, content: str = "", **details: Any
    ) -> int | None:
        async with self.sessions.begin() as session:
            row = await session.scalar(
                select(Conversation).where(*self._owned_lease()).with_for_update()
            )
            if row is None:
                raise TurnLost
            row.context = self.memory.model_dump(mode="json")
            row.pending_checkout = (
                self.pending.model_dump(mode="json") if self.pending else None
            )
            row.uncertain_tool = self.uncertain
            row.updated_at = func.now()
            if role:
                message = ConversationMessage(
                    conversation_id=self.conversation_id,
                    role=role,
                    content=content,
                    details=details,
                )
                session.add(message)
                await session.flush()
                return message.id
        return None

    async def release(self) -> None:
        async with self.sessions.begin() as session:
            await session.execute(
                update(Conversation)
                .where(*self._owned_lease())
                .values(lease_id=None, lease_until=None)
            )
