import asyncio
import os
import socket
import subprocess
import sys
from dataclasses import replace

import pytest
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import selectinload, undefer

from app.core.config import BACKEND_DIR
from app.db import database_is_healthy, initialize_database
from app.models import Dish, Restaurant, User
from scripts.seed_database import (
    DatasetError,
    SeedResult,
    bootstrap_catalog,
    seed_database,
    verify_catalog,
)


@pytest.mark.asyncio
async def test_connectivity_and_user_constraints(database_engine):
    assert await database_is_healthy(database_engine)
    await initialize_database(database_engine)
    user = {
        "name": "Test User",
        "email": "test@example.com",
        "password_hash": "fixture",
        "city": "Pune",
        "delivery_address": "Test address",
        "dietary_preference": "eggetarian",
        "default_budget": 500,
    }
    async with database_engine.begin() as connection:
        row = (
            await connection.execute(
                insert(User).values(user).returning(User.__table__)
            )
        ).one()
        assert row.id and row.is_active and row.allergens == []
        assert row.created_at.utcoffset().total_seconds() == 0
        assert row.updated_at == row.created_at

    for invalid_fields, expected in (
        ({}, "users_email_key"),
        (
            {"dietary_preference": "invalid", "email": "other@example.com"},
            "ck_users_dietary_preference",
        ),
    ):
        with pytest.raises(IntegrityError, match=expected):
            async with database_engine.begin() as connection:
                await connection.execute(insert(User).values(user | invalid_fields))


@pytest.mark.asyncio
async def test_seeding_counts_relationships_updates_and_rolls_back(
    database_engine, dataset
):
    first = await seed_database(database_engine, dataset)
    assert first == {
        "restaurants": SeedResult(120, 0, 0, 120, 120),
        "dishes": SeedResult(3_000, 0, 0, 3_000, 3_000),
    }
    assert await seed_database(database_engine, dataset) == {
        "restaurants": SeedResult(0, 0, 120, 120, 120),
        "dishes": SeedResult(0, 0, 3_000, 3_000, 3_000),
    }

    sessions = async_sessionmaker(database_engine)
    async with sessions() as session:
        restaurant = await session.scalar(
            select(Restaurant)
            .where(Restaurant.id == dataset.restaurants[0].id)
            .options(selectinload(Restaurant.dishes).joinedload(Dish.restaurant))
        )
        assert len(restaurant.dishes) == 25
        assert all(dish.restaurant is restaurant for dish in restaurant.dishes)
        with pytest.raises(InvalidRequestError, match="raiseload"):
            _ = restaurant.description

        missing_restaurants = (
            select(func.count())
            .select_from(Dish)
            .outerjoin(Restaurant)
            .where(Restaurant.id.is_(None))
        )
        assert await session.scalar(missing_restaurants) == 0
        descriptions = await session.scalars(
            select(Restaurant)
            .order_by(Restaurant.id)
            .options(undefer(Restaurant.description))
        )
        assert {row.id: row.description for row in descriptions} == {
            row.id: row.description for row in dataset.restaurants
        }

    edited_restaurant = dataset.restaurants[0].model_copy(
        update={"name": "Edited name"}
    )
    edited = replace(dataset, restaurants=[edited_restaurant, *dataset.restaurants[1:]])
    updated = await seed_database(database_engine, edited)
    assert updated["restaurants"] == SeedResult(0, 1, 119, 120, 120)

    for field_values, expected in (
        ({"price": -1}, "ck_dishes_price"),
        ({"restaurant_id": "R999"}, "dishes_restaurant_id_fkey"),
    ):
        invalid_dish = dataset.dishes[0].model_copy(update=field_values)
        invalid = replace(dataset, dishes=[invalid_dish, *dataset.dishes[1:]])
        with pytest.raises(IntegrityError, match=expected):
            await seed_database(database_engine, invalid)
        async with database_engine.connect() as connection:
            name = await connection.scalar(
                select(Restaurant.name).where(Restaurant.id == edited_restaurant.id)
            )
            assert name == edited_restaurant.name


@pytest.mark.asyncio
async def test_production_seed_verifies_exact_ids_and_rolls_back(
    database_engine, dataset
):
    first = await seed_database(database_engine, dataset, require_exact=True)
    assert first["restaurants"].inserted == 120
    assert first["dishes"].inserted == 3_000
    second = await seed_database(database_engine, dataset, require_exact=True)
    assert second["restaurants"] == SeedResult(0, 0, 120, 120, 120)
    assert second["dishes"] == SeedResult(0, 0, 3_000, 3_000, 3_000)

    record = dataset.restaurants[0]
    async with database_engine.begin() as connection:
        await connection.execute(
            insert(Restaurant), [record.model_dump() | {"id": "R999"}]
        )
    pending = replace(
        dataset,
        restaurants=[
            record.model_copy(update={"name": "Uncommitted change"}),
            *dataset.restaurants[1:],
        ],
    )
    with pytest.raises(DatasetError, match="catalog IDs differ"):
        await seed_database(database_engine, pending, require_exact=True)
    async with database_engine.connect() as connection:
        assert (
            await connection.scalar(select(func.count()).select_from(Restaurant)) == 121
        )
        assert (
            await connection.scalar(
                select(Restaurant.name).where(Restaurant.id == record.id)
            )
            == record.name
        )


@pytest.mark.asyncio
async def test_concurrent_bootstrap_seeds_once_and_skips_on_restart(
    database_engine, dataset, monkeypatch
):
    outcomes = await asyncio.gather(
        bootstrap_catalog(database_engine, dataset),
        bootstrap_catalog(database_engine, dataset),
    )
    assert sorted(outcomes) == [False, True]

    async with database_engine.begin() as connection:
        await verify_catalog(connection, dataset)
        user_id = await connection.scalar(
            insert(User)
            .values(
                name="Existing User",
                email="existing@example.com",
                password_hash="fixture",
                city="Pune",
                delivery_address="Existing address",
                dietary_preference="veg",
                default_budget=500,
            )
            .returning(User.id)
        )

    async def unexpected_import(*_):
        pytest.fail("A complete catalog must skip importing rows")

    monkeypatch.setattr("scripts.seed_database._import_catalog", unexpected_import)
    assert not await bootstrap_catalog(database_engine, dataset)
    async with database_engine.connect() as connection:
        assert (
            await connection.scalar(select(User.name).where(User.id == user_id))
            == "Existing User"
        )


@pytest.mark.asyncio
async def test_bootstrap_rejects_partial_catalog_and_rolls_back_ddl(
    database_engine, dataset
):
    async with database_engine.begin() as connection:
        await connection.run_sync(Restaurant.__table__.create)
        await connection.execute(
            insert(Restaurant), [dataset.restaurants[0].model_dump()]
        )

    with pytest.raises(DatasetError, match="found 1 restaurants and 0 dishes"):
        await bootstrap_catalog(database_engine, dataset)
    async with database_engine.connect() as connection:
        assert (
            await connection.scalar(select(func.count()).select_from(Restaurant)) == 1
        )
        assert await connection.scalar(text("SELECT to_regclass('dishes')")) is None


@pytest.mark.asyncio
async def test_bootstrap_rejects_wrong_restaurant_with_complete_counts(
    database_engine, dataset
):
    await bootstrap_catalog(database_engine, dataset)
    record = dataset.dishes[0]
    wrong = next(
        restaurant.id
        for restaurant in dataset.restaurants
        if restaurant.id != record.restaurant_id
    )
    async with database_engine.begin() as connection:
        await connection.execute(
            update(Dish).where(Dish.id == record.id).values(restaurant_id=wrong)
        )
    with pytest.raises(DatasetError, match="restaurant assignments differ"):
        await bootstrap_catalog(database_engine, dataset)


def test_production_bootstrap_returns_failure_when_database_is_unreachable():
    with socket.socket() as closed_listener:
        closed_listener.bind(("127.0.0.1", 0))
        port = closed_listener.getsockname()[1]
        credentials = "synthetic-password"
        result = subprocess.run(
            [sys.executable, "-m", "scripts.production_catalog", "bootstrap"],
            cwd=BACKEND_DIR,
            check=False,
            env=os.environ
            | {
                "ENVIRONMENT": "production",
                "DATABASE_URL": f"postgresql://fixture:{credentials}@127.0.0.1:{port}/fixture",
                "DATABASE_SSL": "verify-full",
                "DATABASE_CONNECT_TIMEOUT": "1",
                "SECRET_KEY": "synthetic-signing-key-for-startup-failure-check",
            },
            capture_output=True,
            text=True,
            timeout=20,
        )
    assert result.returncode == 1
    assert "Check settings, connectivity, TLS and privileges" in result.stderr
    assert credentials not in result.stdout + result.stderr
