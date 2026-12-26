from collections import deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from app.agent.llm import ChatProvider
from app.core.commerce_errors import CommerceError
from app.core.config import Settings
from app.db import (
    DATABASE_ERRORS,
    create_database_engine,
    database_is_healthy,
    initialize_database,
)
from app.mcp.auth import AuthenticatedMCP
from app.mcp.server import create_mcp_transport
from app.models.cart import MAX_QUANTITY
from app.routes import auth, cart, chat, eval, orders, restaurants, users
from app.routes.commerce_errors import commerce_error


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        try:
            settings = Settings()
        except ValidationError as error:
            raise RuntimeError(f"Invalid backend configuration\n{error}") from None

    mcp_security = TransportSecuritySettings(
        allowed_hosts=settings.mcp_allowed_hosts,
        allowed_origins=[
            settings.frontend_origin,
            *(str(origin).rstrip("/") for origin in settings.mcp_allowed_origins),
        ],
    )

    def new_mcp_session() -> AsyncSession:
        return app.state.session_factory()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_database_engine(settings)
        try:
            try:
                if settings.database_initialize_on_startup:
                    await initialize_database(engine)
            except DATABASE_ERRORS as error:
                raise RuntimeError(
                    f"Database initialization failed ({type(error).__name__}). "
                    "Check PostgreSQL availability, credentials, TLS and schema permissions."
                ) from None
            app.state.engine = engine
            app.state.session_factory = async_sessionmaker(
                engine, expire_on_commit=False
            )
            transport = create_mcp_transport(settings, new_mcp_session, mcp_security)
            app.state.mcp_transport = transport
            async with transport.run():
                yield
        finally:
            await engine.dispose()

    app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)
    app.state.settings = settings
    app.state.eval_token_requests = deque()
    app.state.genie_provider = ChatProvider(settings)

    async def mcp_dispatch(scope: Scope, receive: Receive, send: Send) -> None:
        await app.state.mcp_transport.handle_request(scope, receive, send)

    app.router.routes.append(
        Route(
            "/mcp",
            AuthenticatedMCP(mcp_dispatch, new_mcp_session, settings, mcp_security),
            methods=["POST", "GET", "DELETE"],
        )
    )
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(eval.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)
    app.add_exception_handler(CommerceError, commerce_error)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["*"],
    )

    if settings.allowed_hosts:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=settings.allowed_hosts,
            www_redirect=False,
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        # Validation errors can contain the raw submitted password or body.
        detail = [
            {field: issue[field] for field in ("type", "loc", "msg")}
            for issue in error.errors()
        ]
        if request.url.path.startswith(
            ("/api/cart", "/api/restaurants", "/api/orders")
        ):
            if request.url.path.startswith("/api/cart/items") and any(
                issue["loc"][:2] == ("body", "quantity") for issue in detail
            ):
                return await commerce_error(
                    request,
                    CommerceError(
                        "INVALID_QUANTITY",
                        f"Use a whole-number quantity from 1 to {MAX_QUANTITY}.",
                    ),
                )
            return await commerce_error(
                request,
                CommerceError(
                    "INVALID_REQUEST", "Check the request fields.", errors=detail
                ),
            )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": detail},
        )

    @app.get("/")
    async def root() -> dict[str, str]:
        return {"name": app.title}

    @app.get("/health", responses={503: {"description": "Database unavailable"}})
    async def health(request: Request, response: Response) -> dict[str, str]:
        if not await database_is_healthy(request.app.state.engine):
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "unavailable", "database": "unavailable"}
        return {"status": "ok", "database": "ok"}

    return app
