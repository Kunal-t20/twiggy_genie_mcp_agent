from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.commerce_errors import CommerceError
from app.core.security import InvalidAccessToken
from app.models import User
from app.repositories.user_repository import get_active_user, update_active_user
from app.schemas.user import UserProfileUpdate


async def update_profile(
    session: AsyncSession, user: User, request: UserProfileUpdate
) -> User:
    if not request:
        return user

    changes = dict(request)
    if "diet" in changes:
        changes["dietary_preference"] = changes.pop("diet")
    updated = await update_active_user(session, user.id, changes)
    if updated is None:
        raise InvalidAccessToken("Invalid access token")
    await session.commit()
    return updated


async def require_commerce_user(
    session: AsyncSession, user_id: UUID, *, lock: bool = False
) -> User:
    user = await get_active_user(session, user_id, lock=lock)
    if user is None:
        raise CommerceError("ACCOUNT_UNAVAILABLE", "Sign in with an active account.")
    return user
