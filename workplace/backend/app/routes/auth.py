from fastapi import APIRouter, HTTPException, Response, status

from app.core.dependencies import AppSettings, DatabaseSession, unauthorized
from app.schemas.auth import AccessTokenResponse, LoginRequest, SignupRequest
from app.schemas.user import UserProfile
from app.services.auth_service import (
    EmailAlreadyRegistered,
    InvalidCredentials,
    login,
    register_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(request: SignupRequest, session: DatabaseSession) -> UserProfile:
    try:
        user = await register_user(session, request)
    except EmailAlreadyRegistered:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        ) from None
    return UserProfile.model_validate(user)


@router.post("/login")
async def login_route(
    request: LoginRequest,
    response: Response,
    session: DatabaseSession,
    settings: AppSettings,
) -> AccessTokenResponse:
    try:
        token = await login(session, request, settings)
    except InvalidCredentials:
        raise unauthorized("Invalid email or password") from None
    response.headers["Cache-Control"] = "no-store"
    return AccessTokenResponse(access_token=token)
