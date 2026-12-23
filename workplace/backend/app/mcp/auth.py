from collections.abc import Callable

from mcp.server.transport_security import (
    TransportSecurityMiddleware,
    TransportSecuritySettings,
)
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import MutableHeaders
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings
from app.core.security import InvalidAccessToken
from app.db import DATABASE_ERRORS
from app.services.auth_service import resolve_authenticated_user


class AuthenticatedMCP:
    def __init__(
        self,
        app: ASGIApp,
        new_session: Callable[[], AsyncSession],
        settings: Settings,
        security: TransportSecuritySettings,
    ) -> None:
        self.app = app
        self.new_session = new_session
        self.settings = settings
        self.security = TransportSecurityMiddleware(security)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)
        rejection = await self.security.validate_request(request)
        if rejection is not None:
            await rejection(scope, receive, send)
            return

        try:
            headers = request.headers.getlist("authorization")
            scheme, _, token = (
                headers[0].partition(" ") if len(headers) == 1 else ("", "", "")
            )
            token = token.strip()
            if scheme.lower() != "bearer" or not token or len(token) > 4096:
                raise InvalidAccessToken
            async with self.new_session() as session:
                user = await resolve_authenticated_user(session, token, self.settings)
                request.state.twiggy_mcp_user_id = user.id
        except InvalidAccessToken:
            response = JSONResponse(
                {"detail": "A valid bearer token is required."},
                status_code=401,
                headers={"WWW-Authenticate": 'Bearer realm="Twiggy"'},
            )
            await response(scope, receive, send)
            return
        except DATABASE_ERRORS:
            response = JSONResponse(
                {"detail": "Authentication temporarily unavailable."}, status_code=503
            )
            await response(scope, receive, send)
            return

        async def send_without_caching(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_without_caching)
