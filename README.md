# Twiggy + Genie

Twiggy + Genie is a food ordering web application and AI ordering assistant built with FastAPI, PostgreSQL, the Model Context Protocol (MCP), LangGraph, and React.

- **Twiggy** handles accounts, dietary and allergen profiles, restaurant and dish search, single-restaurant carts, simulated checkout previews, and order tracking.
- **Genie** is a bounded LangGraph agent that discovers catalog and commerce tools over authenticated Streamable HTTP MCP, enforces dietary/allergen/budget guardrails, and requires explicit human approval before placing orders.

## Repository layout

| Path | Purpose |
| --- | --- |
| `dataset/` | Seed catalog (`restaurants.json`, `dishes.json` — 120 restaurants, 3,000 dishes across 6 cities) and 40 evaluation intents (`intents.json`). See [dataset/README.md](dataset/README.md). |
| `docker/` | Local PostgreSQL 16 Docker Compose configuration (`127.0.0.1:5433`). |
| `workplace/backend/` | FastAPI commerce API, PostgreSQL models/repositories, guardrails, MCP server (`/mcp`), and LangGraph Genie agent. See [workplace/backend/README.md](workplace/backend/README.md). |
| `workplace/frontend/` | React + Vite + TanStack Query + Zustand SPA with SSE chat streaming and approval UI. See [workplace/frontend/README.md](workplace/frontend/README.md). |
| `render.yaml` | Render Blueprint for deploying the backend web service. |
| `DEPLOYMENT.md` | Neon, Render, and Vercel deployment and release verification runbook. |

## Prerequisites

- Python 3.13 and `uv`
- Node.js 20.19+ / 22.12+ (or 24.x) and `npm`
- PostgreSQL 16 (via Docker Compose in `docker/` or a local PostgreSQL instance)
- A tool-capable Gemini (`GENIE_PROVIDER=gemini`) or Groq (`GENIE_PROVIDER=groq`) model and API key for live Genie turns

## Quick start (local development)

### 1. Start PostgreSQL

From `docker/`:

```powershell
# Ensure POSTGRES_PASSWORD is set in docker/.env
docker compose up -d
```

PostgreSQL listens on `127.0.0.1:5433` (`twiggy_db`).

### 2. Configure, seed, and start the backend

From `workplace/backend/`:

```powershell
Copy-Item .env.example .env
# Edit .env to set DATABASE_URL, a >=32-byte SECRET_KEY, GENIE_PROVIDER, GENIE_MODEL, and GENIE_API_KEY
uv sync --locked
uv run --locked python -m scripts.seed_database
uv run --locked uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

- Health check: `GET http://127.0.0.1:8000/health`
- API docs: `http://127.0.0.1:8000/docs`
- MCP endpoint: `http://127.0.0.1:8000/mcp`

### 3. Start the frontend

From `workplace/frontend/`:

```powershell
npm.cmd ci
npm.cmd run dev
```

Open `http://localhost:5173`. Vite proxies `/api` requests (including SSE chat streams) to `http://127.0.0.1:8000` by default.

## Key capabilities

- **Safety-first guardrails**: Enforces user-stored and conversation-scoped dietary preferences (`jain`, `veg`, `eggetarian`, `nonveg`), allergen exclusions (`dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`), item/total spending limits, and delivery ETA bounds across SQL queries, cart mutations, and checkout previews.
- **Unresolved allergy holds**: Ambiguous or unsupported allergy statements block ordering across the account's shared cart and REST/MCP/chat endpoints until explicitly clarified in the conversation that raised the hold.
- **Two-stage human checkout approval**: `preview_order` creates an expiring checkout snapshot (`confirmation_id`); the model cannot call `place_order`. Placement requires an explicit human `/approve` (or `approval_id`-bound confirmation), with a separate second approval stage when the order exceeds the active budget or ₹2,000.
- **SSE streaming & durable state**: Conversations, messages, safe tool traces, and pending checkouts persist in PostgreSQL with per-conversation turn leases (`409` on concurrent turns) and no automatic retry of uncertain writes.

## Verification

### Backend

From `workplace/backend/`:

```powershell
# Lint and formatting
uv run --locked ruff check app tests
uv run --locked ruff format --check app tests

# Pure unit tests (no DB required)
uv run --locked python -m pytest --noconftest tests/test_allergy_language.py -q

# Full suite (requires a dedicated local twiggy_test_* PostgreSQL database)
$env:TEST_DATABASE_URL = 'postgresql+asyncpg://twiggy:URL_ENCODED_PASSWORD@127.0.0.1:5433/twiggy_test_phase1'
uv run --locked python -m pytest -q
```

### Frontend

From `workplace/frontend/`:

```powershell
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

### MCP smoke test

With the backend running locally:

```powershell
cd workplace/backend
uv run --locked python -m scripts.mcp_smoke --preview-only
```

## Notes and limitations

- Orders, payments, and delivery status progression (`PLACED` -> `ACCEPTED` -> `PREPARING` -> `OUT_FOR_DELIVERY` -> `DELIVERED`) are simulated.
- Allergen checks rely on catalog labels; kitchen cross-contact information is unavailable.
- For hosted deployment on Neon, Render, and Vercel, see [DEPLOYMENT.md](DEPLOYMENT.md).
