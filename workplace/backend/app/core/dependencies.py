from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import InvalidAccessToken
from app.db import get_db
from app.models import User
from app.services.auth_service import resolve_authenticated_user

_bearer = HTTPBearer(auto_error=False)
DatabaseSession = Annotated[AsyncSession, Depends(get_db)]


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


AppSettings = Annotated[Settings, Depends(get_settings)]


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DatabaseSession,
    settings: AppSettings,
) -> User:
    if credentials is None:
        raise unauthorized("Bearer authentication required")
    try:
        # Release the authentication transaction so write services can start their own.
        async with session.begin():
            return await resolve_authenticated_user(
                session, credentials.credentials, settings
            )
    except InvalidAccessToken:
        raise unauthorized("Invalid or expired access token") from None


CurrentUser = Annotated[User, Depends(get_current_user)]
