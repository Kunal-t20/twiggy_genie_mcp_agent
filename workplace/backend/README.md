# Twiggy + Genie backend

Phase 1 provides a FastAPI service, a PostgreSQL schema, and a standalone catalog importer. Use Python 3.13, uv, and PostgreSQL 16 for local development. The project uses the SQLAlchemy 2.0 async ORM API.

## Run locally

Run these commands from `workplace/backend`. Keep the existing PostgreSQL container running and set `DATABASE_URL` to the active local login for `twiggy_db` at `127.0.0.1:5433`. For a new setup, copy `.env.example` to `.env`, fill in `DATABASE_URL` and `SECRET_KEY`, and URL-encode any special characters in the database password.

```powershell
uv sync --locked
uv run --locked python -m scripts.seed_database
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

If the local backend URL has a stale password, this PowerShell command uses the existing Docker configuration for the current shell.

```powershell
$env:DATABASE_URL = uv run --locked python -c "from dotenv import dotenv_values; from sqlalchemy import URL; print(URL.create('postgresql+asyncpg', username='twiggy', password=dotenv_values('../../docker/.env')['POSTGRES_PASSWORD'], host='127.0.0.1', port=5433, database='twiggy_db').render_as_string(hide_password=False))"
```

`GET /` returns the application name. `GET /health` checks PostgreSQL with `SELECT 1` and responds with HTTP 503 if the check fails. Swagger UI is at `/docs`. `FRONTEND_URL` sets the allowed CORS origin.

## Database configuration

For Neon, set `ENVIRONMENT=production`, use the direct connection URL, set `DATABASE_SSL=verify-full`, and supply a secret of at least 32 bytes. The driver accepts standard PostgreSQL URLs and the `postgresql+asyncpg` scheme. Neon URL options `sslmode=require` and `channel_binding=require` are accepted and replaced with certificate and hostname verification through the system trust store. With `DATABASE_SSL=auto`, remote connections use verified TLS. Plaintext is allowed only for local development and tests. Production disables application debug mode.

Tune `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE`, and `DATABASE_CONNECT_TIMEOUT` to match the database connection budget. API startup and the seeder create missing tables via `Base.metadata.create_all()`. Schema migrations are intentionally excluded from this prototype. Apply schema changes manually when using an existing database.

## Dataset ingestion

The seeder reads `restaurants.json` and `dishes.json` from `DATASET_DIR`. The default resolves to the supplied `dataset` directory. Relative overrides are resolved from the backend directory. From any working directory, point uv to the backend with `uv --directory <path-to-backend> run --locked python -m scripts.seed_database`.

The importer validates the complete dataset before writing, preserves source IDs, and commits both tables together. It inserts new rows, updates changed rows, skips identical rows, and reports the verified dataset and total table counts. Existing rows outside the dataset are retained. The API starts without running ingestion. Restaurant descriptions are stored verbatim and require explicit ORM selection because they contain untrusted text. The 40 evaluation examples remain in `dataset/intents.json`.

## Tests and lint

Use a dedicated local PostgreSQL database whose name starts with `twiggy_test_`. For example, create one using the existing container and set its connection URL in the shell.

```powershell
docker exec twiggy-postgres createdb -U twiggy twiggy_test_phase1
$env:TEST_DATABASE_URL = 'postgresql+asyncpg://twiggy:URL_ENCODED_PASSWORD@127.0.0.1:5433/twiggy_test_phase1'
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m pytest -q
```

The integration tests run in private temporary schemas inside the configured test database. They are skipped when `TEST_DATABASE_URL` is unset. The fixture rejects remote hosts and databases that match the configured application database.
