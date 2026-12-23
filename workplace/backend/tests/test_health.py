import socket
from typing import Annotated
from unittest.mock import Mock

import asyncpg
import pytest
from fastapi import Depends
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import main
from app.db import create_database_engine, database_is_healthy, get_db
from app.models import Restaurant


@pytest.mark.asyncio
async def test_health_handles_asyncpg_connect_errors():
    engine = Mock()
    engine.connect.side_effect = asyncpg.InvalidPasswordError()
    assert not await database_is_healthy(engine)


@pytest.mark.asyncio
async def test_lifespan_routes_and_request_rollback(
    monkeypatch, database_engine, test_database_settings
):
    monkeypatch.setattr(
        main, "create_database_engine", lambda _settings: database_engine
    )
    app = main.create_app(test_database_settings)

    @app.post("/test-rollback")
    async def fail_after_insert(session: Annotated[AsyncSession, Depends(get_db)]):
        await session.execute(
            insert(Restaurant).values(
                id="R001",
                name="Test",
                city="Pune",
                cuisine="Test",
                description="Test",
                lat=0,
                lng=0,
                rating=4,
                open_hours="09:00-21:00",
                is_open=True,
                price_band=1,
            )
        )
        raise RuntimeError("forced request error")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url="http://test") as client,
    ):
        assert (await client.get("/")).json() == {
            "name": test_database_settings.app_name
        }
        assert (await client.get("/docs")).status_code == 200
        health = await client.get(
            "/health", headers={"Origin": test_database_settings.frontend_origin}
        )
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "database": "ok"}
        assert (
            health.headers["access-control-allow-origin"]
            == test_database_settings.frontend_origin
        )

        assert (await client.post("/test-rollback")).status_code == 500
        async with database_engine.connect() as connection:
            assert (
                await connection.scalar(select(func.count()).select_from(Restaurant))
                == 0
            )

        # Bind without listening so the health check reaches a real unavailable TCP endpoint.
        with socket.socket() as endpoint:
            endpoint.bind(("127.0.0.1", 0))
            url = test_database_settings.async_database_url.set(
                host="127.0.0.1", port=endpoint.getsockname()[1]
            )
            unavailable_settings = test_database_settings.model_copy(
                update={
                    "database_url": SecretStr(url.render_as_string(hide_password=False))
                }
            )
            unavailable_engine = create_database_engine(unavailable_settings)
            try:
                app.state.engine = unavailable_engine
                response = await client.get("/health")
            finally:
                await unavailable_engine.dispose()
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable", "database": "unavailable"}
