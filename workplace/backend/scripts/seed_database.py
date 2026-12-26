import asyncio
import json
import sys
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ValidationError
from sqlalchemy import Table, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from app.core.config import Settings
from app.db import DATABASE_ERRORS, create_database_engine, create_missing_tables
from app.models import Dish, Restaurant
from app.schemas.dataset import DishRecord, RestaurantRecord


class DatasetError(ValueError):
    def __init__(self, message: str, failed: int = 0) -> None:
        super().__init__(message)
        self.failed = failed


@dataclass
class Dataset:
    restaurants: list[RestaurantRecord]
    dishes: list[DishRecord]


@dataclass
class SeedResult:
    inserted: int
    updated: int
    skipped: int
    dataset_count: int
    total_count: int


def read_records[Record: (RestaurantRecord, DishRecord)](
    path: Path, schema: type[Record], expected_count: int
) -> list[Record]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise DatasetError(
            f"{path.name}: could not read JSON ({type(error).__name__})"
        ) from None
    if not isinstance(raw, list) or len(raw) != expected_count:
        raise DatasetError(
            f"{path.name}: expected a JSON array of {expected_count:,} records"
        )

    records: list[Record] = []
    errors: list[str] = []
    seen: set[str] = set()
    for position, item in enumerate(raw, start=1):
        try:
            record = schema.model_validate(item)
        except ValidationError as error:
            issue = error.errors(
                include_input=False, include_context=False, include_url=False
            )[0]
            field = next(iter(issue["loc"]), None)
            location = f" ({field})" if field in schema.model_fields else ""
            errors.append(f"record {position}{location}: {issue['type']}")
            continue
        if record.id in seen:
            errors.append(f"record {position}: duplicate identifier {record.id}")
            continue
        seen.add(record.id)
        records.append(record)

    if errors:
        raise DatasetError(f"{path.name}: {'; '.join(errors[:5])}", failed=len(errors))
    return records


def load_dataset(directory: Path) -> Dataset:
    restaurants = read_records(directory / "restaurants.json", RestaurantRecord, 120)
    dishes = read_records(directory / "dishes.json", DishRecord, 3_000)
    restaurant_ids = {record.id for record in restaurants}
    orphans = [
        record.id for record in dishes if record.restaurant_id not in restaurant_ids
    ]
    if orphans:
        raise DatasetError(
            f"dishes.json: unknown restaurant for dish IDs {', '.join(orphans[:5])}",
            failed=len(orphans),
        )
    return Dataset(restaurants, dishes)


async def seed_table(
    connection: AsyncConnection, table: Table, records: Sequence[BaseModel]
) -> SeedResult:
    rows = [record.model_dump() for record in records]
    ids = [row["id"] for row in rows]
    matching = table.c.id.in_(ids)
    current_rows = {
        row["id"]: dict(row)
        for row in (await connection.execute(select(table).where(matching))).mappings()
    }
    changed = [row for row in rows if row != current_rows.get(row["id"])]
    inserted = sum(row["id"] not in current_rows for row in changed)

    if changed:
        statement = insert(table)
        statement = statement.on_conflict_do_update(
            index_elements=[table.c.id],
            set_={
                column.key: statement.excluded[column.key]
                for column in table.c
                if not column.primary_key
            },
        )
        await connection.execute(statement, changed)

    count = select(func.count()).select_from(table)
    dataset_count = await connection.scalar(count.where(matching))
    total_count = await connection.scalar(count)
    if dataset_count != len(rows) or total_count is None:
        raise DatasetError(
            f"{table.name}: could not verify imported identifiers", failed=len(rows)
        )
    return SeedResult(
        inserted,
        len(changed) - inserted,
        len(rows) - len(changed),
        dataset_count,
        total_count,
    )


async def verify_catalog(connection: AsyncConnection, dataset: Dataset) -> None:
    restaurant_ids = set(await connection.scalars(select(Restaurant.id)))
    if restaurant_ids != {record.id for record in dataset.restaurants}:
        raise DatasetError("restaurants: catalog IDs differ from the dataset")

    dish_restaurants = dict(
        (await connection.execute(select(Dish.id, Dish.restaurant_id))).all()
    )
    expected = {record.id: record.restaurant_id for record in dataset.dishes}
    if dish_restaurants.keys() != expected.keys():
        raise DatasetError("dishes: catalog IDs differ from the dataset")
    if not set(dish_restaurants.values()) <= restaurant_ids:
        raise DatasetError("Catalog contains orphaned dishes")
    if dish_restaurants != expected:
        raise DatasetError("dishes: restaurant assignments differ from the dataset")


@asynccontextmanager
async def _catalog_transaction(engine: AsyncEngine) -> AsyncIterator[AsyncConnection]:
    async with engine.begin() as connection:
        await create_missing_tables(connection)
        # Keep validation and imports consistent with concurrent catalog writers.
        await connection.execute(
            text("LOCK TABLE restaurants, dishes IN SHARE ROW EXCLUSIVE MODE")
        )
        yield connection


async def _import_catalog(
    connection: AsyncConnection, dataset: Dataset
) -> dict[str, SeedResult]:
    restaurants = await seed_table(
        connection, Restaurant.__table__, dataset.restaurants
    )
    dishes = await seed_table(connection, Dish.__table__, dataset.dishes)
    return {"restaurants": restaurants, "dishes": dishes}


async def bootstrap_catalog(engine: AsyncEngine, dataset: Dataset) -> bool:
    """Create the schema and seed it only when both catalog tables are empty."""
    async with _catalog_transaction(engine) as connection:
        restaurants = await connection.scalar(
            select(func.count()).select_from(Restaurant)
        )
        dishes = await connection.scalar(select(func.count()).select_from(Dish))
        empty = restaurants == 0 and dishes == 0
        if empty:
            await _import_catalog(connection, dataset)
        elif (restaurants, dishes) != (len(dataset.restaurants), len(dataset.dishes)):
            raise DatasetError(
                f"Catalog is partial or inconsistent: found {restaurants} restaurants "
                f"and {dishes} dishes; expected both tables empty or "
                f"{len(dataset.restaurants)} restaurants and {len(dataset.dishes)} dishes. "
                "Inspect the configured database before retrying."
            )
        await verify_catalog(connection, dataset)
    return empty


async def seed_database(
    engine: AsyncEngine, dataset: Dataset, *, require_exact: bool = False
) -> dict[str, SeedResult]:
    async with _catalog_transaction(engine) as connection:
        results = await _import_catalog(connection, dataset)
        if require_exact:
            await verify_catalog(connection, dataset)
    return results


async def main() -> int:
    try:
        settings = Settings()
    except ValidationError as error:
        print(f"Invalid backend configuration\n{error}", file=sys.stderr)
        return 1
    try:
        dataset = load_dataset(settings.dataset_dir)
    except DatasetError as error:
        print(
            f"{error}\ninserted=0 updated=0 skipped=0 failed={error.failed}",
            file=sys.stderr,
        )
        return 1

    engine = create_database_engine(settings)
    try:
        results = await seed_database(engine, dataset)
    except (DatasetError, *DATABASE_ERRORS) as error:
        failed = len(dataset.restaurants) + len(dataset.dishes)
        print(
            f"Import failed ({type(error).__name__}). No dataset changes committed. "
            f"inserted=0 updated=0 skipped=0 failed={failed}",
            file=sys.stderr,
        )
        return 1
    finally:
        await engine.dispose()

    for table, result in results.items():
        print(
            f"{table}: inserted={result.inserted} updated={result.updated} skipped={result.skipped} "
            f"failed=0 dataset_count={result.dataset_count} total_count={result.total_count}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
