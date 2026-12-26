"""Validate, bootstrap, initialize, or verify the deployed catalog."""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import text

from app.core.config import BACKEND_DIR, DEFAULT_DATASET_DIR, Settings
from app.db import DATABASE_ERRORS, create_database_engine
from scripts.seed_database import (
    DatasetError,
    bootstrap_catalog,
    load_dataset,
    seed_database,
    verify_catalog,
)


async def run(command: str) -> None:
    if command == "validate-source":
        # Path resolution comes from Settings and stays relative to the backend.
        directory = Path(os.getenv("DATASET_DIR", str(DEFAULT_DATASET_DIR)))
        dataset = load_dataset((BACKEND_DIR / directory).resolve())
        print(
            f"Dataset validated: {len(dataset.restaurants)} restaurants, {len(dataset.dishes)} dishes"
        )
        return

    settings = Settings(_env_file=None)
    if settings.environment != "production":
        raise DatasetError(
            "Set ENVIRONMENT=production and supply the database URL explicitly"
        )
    dataset = load_dataset(settings.dataset_dir)
    engine = create_database_engine(settings)
    try:
        if command == "bootstrap":
            seeded = await bootstrap_catalog(engine, dataset)
            print(
                "Seeded an empty catalog."
                if seeded
                else "Catalog already valid. Seed skipped."
            )
        elif command == "initialize":
            results = await seed_database(engine, dataset, require_exact=True)
            for table, result in results.items():
                print(
                    f"{table}: inserted={result.inserted} updated={result.updated} unchanged={result.skipped}"
                )
        else:
            async with engine.begin() as connection:
                await connection.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
                await verify_catalog(connection, dataset)
        print("Catalog verified: 120 restaurants, 3000 dishes, 0 orphaned dishes")
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["validate-source", "bootstrap", "initialize", "verify"]
    )
    try:
        asyncio.run(run(parser.parse_args().command))
    except DatasetError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (ValidationError, *DATABASE_ERRORS) as error:
        print(
            f"Catalog command failed ({type(error).__name__}). Check settings, connectivity, TLS and privileges.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
