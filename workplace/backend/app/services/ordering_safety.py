from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.commerce_errors import CommerceError
from app.guardrails.allergy_language import allergy_clarification
from app.guardrails.validator import DishRestrictions, stricter_diet, user_restrictions
from app.models import User
from app.models.conversation import Conversation
from app.schemas.restaurant import SelectionLimits


async def ordering_restrictions(
    session: AsyncSession, user: User, limits: SelectionLimits | None = None
) -> tuple[DishRestrictions, bool]:
    policy = user_restrictions(user, limits)
    diet, allergens = policy.diet, set(policy.allergens)
    unresolved = False
    # The cart belongs to the account, so an active conversation can only tighten it.
    saved = Conversation.context["limits"]
    pending = Conversation.context["allergy_unresolved"].as_boolean()
    rows = await session.execute(
        select(saved, pending).where(
            Conversation.user_id == user.id,
            or_(
                saved["diet"].as_string().is_not(None),
                saved["exclude_allergens"] != [],
                pending.is_(True),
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
