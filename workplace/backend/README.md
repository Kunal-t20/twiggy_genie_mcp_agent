# Twiggy + Genie backend

The FastAPI service provides the PostgreSQL catalog, JWT authentication, user preferences, and competition evaluation accounts. Use Python 3.13, uv, and PostgreSQL 16 for local development.

## Run locally

Run these commands from `workplace/backend`. Keep the local PostgreSQL container running. The backend reads `.env` from its own directory. For a new setup, copy `.env.example` to `.env`, set `DATABASE_URL` to the active PostgreSQL login, and generate an independent random `SECRET_KEY`. URL-encode special characters in the database password.

```powershell
uv sync --locked
uv run --locked python -m scripts.seed_database
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

`GET /` returns the application name. `GET /health` queries PostgreSQL and returns HTTP 503 if the check fails. Swagger UI is at `/docs`. `FRONTEND_URL` sets the allowed CORS origin.

## Authentication and user preferences

Routes handle HTTP requests, Pydantic schemas validate input, services apply account rules, and the user repository runs SQLAlchemy queries. Passwords are stored as Argon2id hashes. JWTs carry the user UUID, issue time, and expiration. The service checks the current account status in PostgreSQL on each authenticated request. A future MCP adapter can call `app.services.auth_service.resolve_authenticated_user(session, token, settings)` directly. The returned user supplies the authoritative preferences.

| Method and path | Request | Success response |
| --- | --- | --- |
| `POST /api/auth/signup` | Profile, email, and password | `201` with the profile |
| `POST /api/auth/login` | Email and password | `200` with `access_token` and `token_type: bearer` |
| `GET /api/users/me` | Bearer token | `200` with the current profile |
| `PATCH /api/users/me` | Bearer token and partial profile | `200` with the updated profile |
| `POST /api/eval/token` | `diet`, `allergens`, `city`, and `budget` | `200` with `token` |

Signup normalizes email casing and accepts passwords of 12–128 characters. Duplicate signup returns `409`. Login uses a generic `401` for invalid credentials. Missing or invalid bearer credentials also return `401`. Invalid request fields return `422`.

`PATCH /api/users/me` accepts `name`, `city`, `delivery_address`, `diet`, `allergens`, `default_budget`, `latitude`, and `longitude`. Omit fields to retain their values. Send `null` for a coordinate to clear it. Budgets are positive integer rupee amounts. Diet accepts `veg`, `jain`, `eggetarian`, and `nonveg`. Supported cities are Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, and Pune. Allergens accept `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, and `tree_nut`. Allergens are trimmed and deduplicated after normalizing case and separators.

```powershell
$api = 'http://127.0.0.1:8000'
$password = '<choose a local demo password with at least 12 characters>'
$signup = @{
    name = 'Demo Customer'
    email = 'demo@example.com'
    password = $password
    city = 'Bengaluru'
    delivery_address = 'Demo delivery address'
    diet = 'veg'
    allergens = @('peanut')
    default_budget = 500
}
Invoke-RestMethod "$api/api/auth/signup" -Method Post -ContentType 'application/json' -Body ($signup | ConvertTo-Json)

$login = Invoke-RestMethod "$api/api/auth/login" -Method Post -ContentType 'application/json' -Body (
    @{ email = 'demo@example.com'; password = $password } | ConvertTo-Json
)
$headers = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod "$api/api/users/me" -Headers $headers
Invoke-RestMethod "$api/api/users/me" -Method Patch -Headers $headers -ContentType 'application/json' -Body (
    @{ diet = 'jain'; default_budget = 650; allergens = @('Peanut', 'peanut', 'tree nut') } | ConvertTo-Json
)
```

## Competition evaluation

`POST /api/eval/token` is intentionally public in every environment. Each successful request creates a fresh account with the validated preferences and returns only its bearer token. That token can use the same self-service profile endpoints as a normal account.

```powershell
$eval = Invoke-RestMethod "$api/api/eval/token" -Method Post -ContentType 'application/json' -Body (
    '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
)
Invoke-RestMethod "$api/api/users/me" -Headers @{ Authorization = "Bearer $($eval.token)" }
```

Public provisioning can consume CPU and database storage through repeated requests. Argon2 work runs off the event loop with bounded concurrency. Requests are accepted without an authentication gate or application rate limit, and evaluation accounts persist without automatic cleanup. This prototype provides expiring access tokens and per-request account checks. Email verification, password reset, refresh tokens, and individual token revocation are outside its scope.

## Environment and database configuration

Set `SECRET_KEY`, `ALGORITHM`, and `ACCESS_TOKEN_EXPIRE_MINUTES` to configure JWTs. The default algorithm is `HS256` and the default lifetime is 30 minutes. HS256, HS384, and HS512 require at least 32, 48, and 64 key bytes respectively. Production rejects known placeholders and disables debug mode.

For Neon, set `ENVIRONMENT=production`, use a direct connection URL, and set `DATABASE_SSL=verify-full`. Standard PostgreSQL and `postgresql+asyncpg` schemes are accepted. Neon URL options `sslmode=require` and `channel_binding=require` are accepted and replaced with certificate and hostname verification through the system trust store. With `DATABASE_SSL=auto`, remote connections use verified TLS. Plaintext is allowed only for local development and tests.

Tune `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE`, and `DATABASE_CONNECT_TIMEOUT` to match the database connection budget. API startup and the seeder create missing tables via `Base.metadata.create_all()`. Phase 2 uses the existing `users` schema. Apply future schema changes manually.

## Dataset ingestion

The seeder reads `restaurants.json` and `dishes.json` from `DATASET_DIR`, which defaults to the supplied `dataset` directory. Relative overrides are resolved from the backend directory. From another working directory, run `uv --directory <path-to-backend> run --locked python -m scripts.seed_database`.

The importer validates the complete dataset before writing, preserves source IDs, and commits both tables together. It inserts new rows, updates changed rows, skips identical rows, and reports the verified dataset and total table counts. Existing rows outside the dataset are retained. The API starts without ingestion. Restaurant descriptions are stored verbatim and require explicit ORM selection. The 40 evaluation examples are in `dataset/intents.json`.

## Tests and lint

Use a dedicated local PostgreSQL database whose name starts with `twiggy_test_`. For example, create one with the existing container if needed, then set its URL in the shell.

```powershell
docker exec twiggy-postgres createdb -U twiggy twiggy_test_phase1
$env:TEST_DATABASE_URL = 'postgresql+asyncpg://twiggy:URL_ENCODED_PASSWORD@127.0.0.1:5433/twiggy_test_phase1'
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked python -m pytest -q
```

The integration tests run in private temporary schemas inside the configured test database. They are skipped when `TEST_DATABASE_URL` is unset. The fixture rejects remote hosts and databases that match the configured application database.
