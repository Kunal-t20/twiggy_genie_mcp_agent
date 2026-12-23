from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import Settings
from app.db import (
    DATABASE_ERRORS,
    create_database_engine,
    database_is_healthy,
    initialize_database,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        try:
            settings = Settings()
        except ValidationError as error:
            raise RuntimeError(f"Invalid backend configuration\n{error}") from None

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_database_engine(settings)
        try:
            try:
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
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title=settings.app_name, debug=settings.debug, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_credentials=True,
        allow_methods=["GET"],
        allow_headers=["*"],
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
