from dataclasses import replace

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError, InvalidRequestError
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.orm import selectinload, undefer

from app.db import database_is_healthy, initialize_database
from app.models import Dish, Restaurant, User
from scripts.seed_database import DatasetError, SeedResult, seed_database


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
