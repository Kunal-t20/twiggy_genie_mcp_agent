from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.guardrails.validator import DishRestrictions, stricter_diet, user_restrictions
from app.models import User
from app.models.conversation import Conversation
from app.schemas.restaurant import SelectionLimits


async def unresolved_allergy_conversations(
    session: AsyncSession, user_id: UUID
) -> tuple[UUID, ...]:
    return ()


async def ordering_restrictions(
    session: AsyncSession, user: User, limits: SelectionLimits | None = None
) -> tuple[DishRestrictions, bool]:
    policy = user_restrictions(user, limits)
    diet, allergens = policy.diet, set(policy.allergens)
    # The cart belongs to the account, so an active conversation can only tighten it.
    saved = Conversation.context["limits"]
    rows = await session.scalars(
        select(saved).where(
            Conversation.user_id == user.id,
            or_(
                saved["diet"].as_string().is_not(None),
                saved["exclude_allergens"] != [],
            ),
        )
    )
    for data in rows:
        scope = user_restrictions(user, SelectionLimits.model_validate(data or {}))
        diet = stricter_diet(diet, scope.diet)
        allergens.update(scope.allergens)
    return DishRestrictions(diet, tuple(sorted(allergens))), False


def require_resolved(unresolved: bool) -> None:
    return None
