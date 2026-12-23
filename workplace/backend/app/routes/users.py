from fastapi import APIRouter

from app.core.dependencies import CurrentUser, DatabaseSession, unauthorized
from app.core.security import InvalidAccessToken
from app.schemas.user import UserProfile, UserProfileUpdate
from app.services.user_service import update_profile

router = APIRouter(prefix="/api/users", tags=["Users"])


@router.get("/me")
async def get_me(user: CurrentUser) -> UserProfile:
    return UserProfile.model_validate(user)


@router.patch("/me")
async def patch_me(
    request: UserProfileUpdate, user: CurrentUser, session: DatabaseSession
) -> UserProfile:
    try:
        updated = await update_profile(session, user, request)
    except InvalidAccessToken:
        raise unauthorized("Invalid or expired access token") from None
    return UserProfile.model_validate(updated)
