import asyncio
import os
import re
from uuid import uuid4

import pytest
import pytest_asyncio
from dotenv import dotenv_values
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from app import main
from app.core.config import BACKEND_DIR, LOOPBACK_HOSTS, Settings
from app.db import create_database_engine
from scripts.seed_database import load_dataset


@pytest.fixture(scope="session")
def dataset_dir():
    return (BACKEND_DIR / "../../dataset").resolve()


@pytest.fixture(scope="session")
def dataset(dataset_dir):
    return load_dataset(dataset_dir)


@pytest.fixture
def test_database_settings():
    value = os.environ.get("TEST_DATABASE_URL")
    if not value:
        pytest.skip("Set TEST_DATABASE_URL to a dedicated local twiggy_test_* database")
    try:
        settings = Settings(
            _env_file=None,
            database_url=value,
            secret_key="integration-fixture-signing-material-only",
            environment="test",
        )
    except ValidationError as error:
        pytest.fail(f"Invalid TEST_DATABASE_URL\n{error}", pytrace=False)
    url = settings.async_database_url
    if url.host not in LOOPBACK_HOSTS or not re.fullmatch(
        r"twiggy_test_[a-z0-9_]+", url.database
    ):
        pytest.fail(
            "TEST_DATABASE_URL must target a local twiggy_test_* database",
            pytrace=False,
        )

    development_urls = (
        os.environ.get("DATABASE_URL"),
        dotenv_values(BACKEND_DIR / ".env").get("DATABASE_URL"),
    )
    if any(
        value and make_url(value).database == url.database for value in development_urls
    ):
        pytest.fail(
            "TEST_DATABASE_URL matches a configured application database", pytrace=False
        )
    return settings


@pytest_asyncio.fixture
async def database_engine(test_database_settings):
    schema = f"phase1_{uuid4().hex}"
    admin_engine = create_database_engine(test_database_settings)
    engine = create_database_engine(test_database_settings)

    @event.listens_for(engine.sync_engine, "connect")
    def set_test_schema(connection, _record):
        cursor = connection.cursor()
        try:
            cursor.execute(f"SET search_path TO {schema}")
        finally:
            cursor.close()
        connection.commit()

    try:
        async with admin_engine.begin() as connection:
            await connection.execute(CreateSchema(schema))
        try:
            yield engine
        finally:
            await engine.dispose()
            async with admin_engine.begin() as connection:
                await connection.execute(DropSchema(schema, cascade=True))
    finally:
        await admin_engine.dispose()


@pytest.fixture
def signup_data():
    return {
        "name": "Test Customer",
        "email": " Tester@Example.COM ",
        "password": "A synthetic test passphrase",
        "city": "Pune",
        "delivery_address": "Test address",
        "diet": "eggetarian",
        "allergens": [" Peanut ", "TREE-NUT", "peanut"],
        "default_budget": 500,
        "latitude": 18.52,
        "longitude": 73.86,
    }


@pytest_asyncio.fixture
async def api_client(monkeypatch, database_engine, test_database_settings):
    monkeypatch.setattr(
        main, "create_database_engine", lambda _settings: database_engine
    )
    app = main.create_app(test_database_settings)
    ready, stop = asyncio.Event(), asyncio.Event()

    async def run_lifespan():
        # The SDK task group must enter and exit in the same task.
        async with app.router.lifespan_context(app):
            ready.set()
            await stop.wait()

    lifespan = asyncio.create_task(run_lifespan())
    startup = asyncio.create_task(ready.wait())
    try:
        await asyncio.wait({startup, lifespan}, return_when=asyncio.FIRST_COMPLETED)
        if lifespan.done():
            await lifespan
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client
    finally:
        startup.cancel()
        stop.set()
        await lifespan
