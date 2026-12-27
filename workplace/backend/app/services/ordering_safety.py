from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.commerce_errors import CommerceError
from app.guardrails.allergy_language import allergy_clarification
from app.guardrails.validator import DishRestrictions, stricter_diet, user_restrictions
from app.models import User
from app.models.conversation import Conversation
from app.schemas.restaurant import SelectionLimits


def _unresolved_allergy():
    return Conversation.context["allergy_unresolved"].as_boolean().is_(True)


async def unresolved_allergy_conversations(
    session: AsyncSession, user_id: UUID
) -> tuple[UUID, ...]:
    return tuple(
        await session.scalars(
            select(Conversation.id)
            .where(Conversation.user_id == user_id, _unresolved_allergy())
            .order_by(Conversation.updated_at.desc(), Conversation.id)
            .limit(6)
        )
    )


async def ordering_restrictions(
    session: AsyncSession, user: User, limits: SelectionLimits | None = None
) -> tuple[DishRestrictions, bool]:
    policy = user_restrictions(user, limits)
    diet, allergens = policy.diet, set(policy.allergens)
    unresolved = False
    # The cart belongs to the account, so an active conversation can only tighten it.
    saved = Conversation.context["limits"]
    pending = _unresolved_allergy()
    rows = await session.execute(
        select(saved, pending).where(
            Conversation.user_id == user.id,
            or_(
                saved["diet"].as_string().is_not(None),
                saved["exclude_allergens"] != [],
                pending,
            ),
        )
    )
    for data, unclear in rows:
        scope = user_restrictions(user, SelectionLimits.model_validate(data or {}))
        diet = stricter_diet(diet, scope.diet)
        allergens.update(scope.allergens)
        unresolved |= bool(unclear)
    return DishRestrictions(diet, tuple(sorted(allergens))), unresolved


def require_resolved(unresolved: bool) -> None:
    if unresolved:
        raise CommerceError("ALLERGY_CLARIFICATION_REQUIRED", allergy_clarification())
