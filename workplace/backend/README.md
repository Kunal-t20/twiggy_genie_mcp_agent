# Twiggy + Genie backend

The FastAPI service provides the PostgreSQL catalog, JWT authentication, user preferences, competition evaluation accounts, and simulated commerce. Use Python 3.13, uv, and PostgreSQL 16 for local development.

## Production verification

- [Vercel frontend](https://twiggy-genie-mcp-agent.vercel.app). The production SPA deep link and the new clarification-link client code were verified.
- [Render backend](https://twiggy-genie-mcp-agent.onrender.com). [Health](https://twiggy-genie-mcp-agent.onrender.com/health) returned HTTP 200 with a healthy database.
- [MCP endpoint](https://twiggy-genie-mcp-agent.onrender.com/mcp). Authenticated initialization negotiated Streamable HTTP protocol version 2025-11-25 and discovered 11 tools. An unauthenticated request returned HTTP 401.

The hosted verification targeted application commit [`29dbe9a`](https://github.com/Kunal-t20/twiggy_genie_mcp_agent/commit/29dbe9a5d57f52775ccdb509dd6b3c416b10f711). A read-only check of the configured Neon database verified 120 restaurants, 3,000 dishes, zero orphans, and source-matching restaurant IDs and dish assignments.

With a disposable Pune account, the original spicy-food query returned five options on a fresh profile. An existing test account with an unresolved allergy received a link to the source chat without calling the model or a tool. The shared hold still blocked REST and external MCP. After explicit clarification, the query returned four compatible options and the saved shellfish exclusion remained. A soy-labelled cart add returned an allergen violation on one tool call. The separate checkout smoke added a compatible dish, showed a 228 INR preview, and placed one simulated order after explicit confirmation. The account had zero orders before approval. MCP tracking returned PLACED. A separate 2,280 INR preview required a second approval. Declining that approval left zero orders.

### Hosted evaluation

The 40 repository cases in [dataset/intents.json](../../dataset/intents.json) ran on the deployed backend with one disposable evaluation account per case. The check used streamed replies and tool outcomes against fixture expectations. Unexpected allergy holds count as failures. A case that could not demonstrate the expected additional approval is inconclusive. This is the repository fixture run.

| Pass | Passed | Failed | Inconclusive | Transport errors |
| --- | ---: | ---: | ---: | ---: |
| First pass | 29 | 5 | 1 | 5 |
| After the transport-only retry | 32 | 5 | 1 | 2 |

The retries passed cases 3, 6, 24. Cases 9, 10 still had transport errors. Unexpected safety holds failed cases 7, 14, 21, 28, 35. Case 5 did not reach a qualifying preview for the second-approval assertion. The evaluation created 0 orders in both passes. First-pass completed streams had a median server-reported turn time of 9.73 seconds and a p95 of 14.74 seconds.

### Remaining submission blockers

- The independent audit's elliptical allergy declaration, "I don't have a peanut allergy; my guest does," still yields no exclusion and no clarification. The separate earlier audit also found some explicitly unsupported cuisine requests can broaden to unrelated catalog results.
- The hosted evaluation reproduced an unnecessary allergy hold for "a vegetarian dinner without dairy under 350." A recognized ingredient exclusion followed by a budget must still be handled safely and usefully.
- The first hosted search smoke hit the 15-second model timeout. Its read-only rerun succeeded. Catalog allergen labels do not account for kitchen cross-contact, and delivery estimates are simulated.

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

Public provisioning can consume CPU and database storage through repeated requests. Argon2 work runs off the event loop with bounded concurrency. Token requests do not require authentication. The Render blueprint configures a shared 40-request rolling-minute limit for the single worker. Evaluation accounts persist without automatic cleanup. This prototype provides expiring access tokens and per-request account checks. Email verification, password reset, refresh tokens, and individual token revocation are outside its scope.

## Environment and database configuration

Set `SECRET_KEY`, `ALGORITHM`, and `ACCESS_TOKEN_EXPIRE_MINUTES` to configure JWTs. The default algorithm is `HS256` and the default lifetime is 30 minutes. HS256, HS384, and HS512 require at least 32, 48, and 64 key bytes respectively. Production rejects known placeholders and disables debug mode.

For Neon, set `ENVIRONMENT=production`, use a direct connection URL, and set `DATABASE_SSL=verify-full`. Standard PostgreSQL and `postgresql+asyncpg` schemes are accepted. Neon URL options `sslmode=require` and `channel_binding=require` are accepted and replaced with certificate and hostname verification through the system trust store. With `DATABASE_SSL=auto`, remote connections use verified TLS. Plaintext is allowed only for local development and tests.

Tune `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE`, and `DATABASE_CONNECT_TIMEOUT` to match the database connection budget. API startup and the seeder create missing tables via `Base.metadata.create_all()`. Phase 2 uses the existing `users` schema. Apply future schema changes manually.

## Dataset ingestion

The seeder reads `restaurants.json` and `dishes.json` from `DATASET_DIR`, which defaults to the supplied `dataset` directory. Relative overrides are resolved from the backend directory. From another working directory, run `uv --directory <path-to-backend> run --locked python -m scripts.seed_database`.

The importer validates the complete dataset before writing, preserves source IDs, and commits both tables together. It inserts new rows, updates changed rows, skips identical rows, and reports the verified dataset and total table counts. Existing rows outside the dataset are retained. The API starts without ingestion. Restaurant descriptions are stored verbatim and require explicit ORM selection. The 40 evaluation examples are in `dataset/intents.json`.

## Commerce API

Use the bearer header from signup and login or the evaluation token endpoint.

| Method and path | Request | Success |
| --- | --- | --- |
| `GET /api/restaurants` | Optional `city`, `name`, `cuisine`, `dish`, `max_price`, `min_rating`, `max_eta_minutes`, `open_only`, `limit`, `offset` | Paginated restaurants with one compatible matching dish and its ETA |
| `GET /api/restaurants/{restaurant_id}/menu` | Optional `dish`, `max_price`, `limit`, `offset` | Restaurant availability and paginated compatible dishes |
| `GET /api/cart` | Optional query `budget` | Cart version, itemized totals, budget, and safety issues |
| `POST /api/cart/items` | `dish_id`, `quantity`, optional `budget` | Cart with the added quantity |
| `PATCH /api/cart/items/{dish_id}` | `quantity`, optional `budget` | Cart with the replacement quantity |
| `DELETE /api/cart/items/{dish_id}` | Optional query `budget` | Cart after removing the line |
| `DELETE /api/cart` | Optional query `budget` | Empty cart |
| `POST /api/orders/preview` | Optional JSON `budget` | Checkout summary, confirmation ID, cart version, and expiry |
| `POST /api/orders/confirm` | `confirmation_id` | Additional approval ID bound to that preview |
| `POST /api/orders/place` | `confirmation_id`, plus `approval_id` when required | `201` with the placed order |
| `GET /api/orders` | Optional `limit` and `offset` | Paginated order history |
| `GET /api/orders/{order_id}` | Order UUID | Current order and status history |
| `POST /api/orders/{order_id}/cancel` | Optional JSON `reason` | Cancelled order or a conflict after dispatch |

Commerce errors use `detail.code` and `detail.message`, with context when relevant. Successful empty searches return an empty `items` list. Search defaults to the account city and open restaurants. It sorts by restaurant rating descending and ID ascending. `min_rating` is the restaurant rating, and the featured dish is the fastest compatible match, with price and dish ID breaking ties. Menu dishes sort by name and ID. A closed restaurant can display its menu, and `is_open` indicates availability.

Search and menu apply the stored diet and allergens in PostgreSQL. The Python guardrails check compatibility on cart changes and checkout using the same dietary rules. They reject unclassified catalog data. Ingredient labels are supplied by the competition dataset. Cross-contact information is unavailable. Catalog responses omit restaurant descriptions.

### Cart, ETA, and checkout

Each user has one cart for a single restaurant. Adding from a different restaurant returns `RESTAURANT_CONFLICT`. Quantities are whole numbers from 1 to 99 per dish. Cart mutations serialize on the user row and advance the version when contents change. Removal and clearing remain available for items that have become incompatible with the profile. All prices come from PostgreSQL. The simulated final total equals the item subtotal.

ETA is an estimate based on Haversine distance, rounded-up travel minutes at `DELIVERY_SPEED_KMH`, `DELIVERY_OVERHEAD_MINUTES`, and preparation time. Multi-item checkout uses the maximum preparation time as an approximation for parallel cooking. If either account coordinate is missing, calculations use the stored city's center and responses set `uses_city_center`.

1. Call `preview_order` and show the restaurant, items, prices, ETA, delivery, and budget warnings to the user. The applicable budget is the lower of the stored default budget and the optional request budget.
2. Wait for explicit user approval before calling `place_order`. A confirmation ID binds the checkout snapshot and expires after `CONFIRMATION_EXPIRE_MINUTES` (five minutes by default). It establishes which checkout is approved. Evidence of actual user consent comes from the conversation or trusted human interface.
3. When the total exceeds ₹2,000 or the applicable budget, ask for a separate explicit response that describes the high total or budget overage. After this second approval, call `approve_order` using that confirmation ID, then pass both IDs to `place_order`. The scope is that checkout and its exact total. Reissuing additional approval replaces the preceding approval ID.

Checkout checks current prices, availability, profile restrictions, delivery details, budget, and cart version. Confirmation consumption, order creation, and cart clearing commit together. Prices, item names, and delivery details are snapshotted in order history. Actual payments and delivery are outside the simulation.

### Simulation and service reuse

The order timeline uses the persisted creation time, simulation interval, and any cancellation time. Each interval advances the order one step through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, and DELIVERED. `ORDER_SIMULATION_STEP_SECONDS` defaults to 15, so dispatch occurs after 45 seconds and delivery after 60 seconds. Cancellation is available until dispatch and stops progression. Tracking projects the same timeline after restarts and leaves persisted order data untouched.

For an MCP adapter, resolve the bearer token through `resolve_authenticated_user`, then call the following services with the resolved user ID and an async SQLAlchemy session.

- `restaurant_service.search_restaurants` and `get_menu`
- `cart_service.get_cart`, `add_item`, `update_item`, `remove_item`, and `clear_cart`
- `order_service.preview_order`, `approve_order`, `place_order`, `list_orders`, `get_order`, and `cancel_order`

Use a fresh session or finish the authentication transaction before calling a service that opens its own transaction. Write services own the commit and rollback. Service failures raise `CommerceError` with a code, message, and optional context. The caller owns the human approval interaction.

## Authenticated MCP

The official Python MCP SDK serves Streamable HTTP at `http://127.0.0.1:8000/mcp` when the FastAPI backend is running locally. The FastAPI lifespan starts and stops the MCP transport with the existing database engine. The endpoint uses stateless JSON responses. Each protocol request, including initialization and discovery, must carry `Authorization: Bearer <JWT>`. Use the token from `POST /api/eval/token` directly. A session header carries no authority.

The HTTP boundary resolves the active user in PostgreSQL and binds only the authenticated UUID to that request. Each tool opens its own database session and calls the existing commerce service. Those services read the current profile and enforce ownership, dietary and allergen restrictions, budgets, and checkout state. The MCP results omit raw restaurant descriptions. Treat remaining catalog text as untrusted data.

### Tool contracts

| Name | Arguments | Structured success |
| --- | --- | --- |
| `search_restaurants` | Optional `city`, `name`, `cuisine`, `dish`, `max_price`, `min_rating`, `max_eta_minutes`, `open_only`, `limit`, `offset` | Ranked page of restaurants with a compatible matching dish, price, rating, and ETA |
| `get_menu` | `restaurant_id`, optional `dish`, `max_price`, `limit`, `offset` | Restaurant with `is_open`, and compatible dishes with classification, Jain flag, allergens, spice level, price, rating, and ETA |
| `add_to_cart` | `dish_id`, integer `quantity` from 1 to 99, optional `budget` | Cart, version, quantities, unit prices, totals, budget, and safety issues |
| `view_cart` | Optional `budget` | Current cart and budget |
| `preview_order` | Optional `budget` | Exact items, total, delivery context, ETA, warnings, additional approval requirement, confirmation ID, and expiration |
| `place_order` | `confirmation_id`, and `approval_id` if checkout requires it | Persisted simulated order and status |
| `track_order` | `order_id` (UUID) | Status, ETA, history, and `cancellation_eligible` |
| `cancel_order` | `order_id` (UUID), optional `reason` | Order with resulting status and cancellation details |
| `update_cart_item` | `dish_id`, replacement `quantity`, optional `budget` | Updated cart |
| `remove_cart_item` | `dish_id`, optional `budget` | Cart with the requested line removed |
| `clear_cart` | Optional `budget` | Empty cart with its current version |

Use `tools/list` for the full JSON Schemas. Tool failures have `isError: true` with a structured `code`, `message`, and optional context. Existing commerce codes such as `DIETARY_VIOLATION`, `ALLERGEN_VIOLATION`, `BUDGET_EXCEEDED`, `CART_CHANGED`, and `ORDER_NOT_FOUND` are retained. Rejected transport authentication returns HTTP 401 with a Bearer challenge.

### Human approval

1. Present the entire checkout preview to the human and wait for an explicit response approving the exact items, delivery details, and total. The confirmation ID binds the checkout in PostgreSQL. Genuine consent comes from the human's response.
2. For a high-value or over-budget preview, present the warning and obtain a separate explicit human response. The authenticated client then calls REST `POST /api/orders/confirm` with `{"confirmation_id":"<preview ID>"}` to obtain the scoped `approval_id`. The additional approval endpoint remains outside MCP tool discovery.
3. Invoke `place_order` with the preview ID and, when required, the scoped approval ID. The backend revalidates the cart, prices, restrictions, budget, and expiry and consumes its confirmation atomically. For a stale checkout, display a new preview and collect fresh approval.

Generic MCP clients are responsible for collecting genuine approval before placement. For a future first-party Genie app, hold the bearer credential in the trusted host adapter. Bind the presented preview and pending approval to the authenticated account, the exact confirmation ID, the total, and the expiry. Accept a one-time user interface confirmation through an authenticated first-party action. For high totals or budget overages, record a separate explicit action tied to that same preview, call the REST approval endpoint from the host, and inject the returned approval token only into the authorized placement call. The agent should propose the tool call while the host checks and consumes the user action before dispatch.

### Recipient restrictions and the shared cart

Genie saves temporary diet and allergen restrictions in the conversation. Because the account has one cart, active restrictions from its conversations also apply to REST and MCP catalog and commerce requests. Saved profile preferences stay authoritative. Changing cuisine, quantity, or budget keeps recipient safety restrictions in effect.

If an allergy declaration cannot be resolved to catalog labels, Genie asks for the supported allergens and blocks ordering until the uncertainty is resolved. In the same conversation, state the complete list using “The only allergies are …”. Existing known exclusions stay in effect. If the recipient changes, clear the cart deliberately and send `Reset ordering restrictions` in the conversation whose temporary restrictions should end. Other conversations and saved profile restrictions still apply. Cart issues flag incompatible items for deliberate removal.

New checkout previews bind the effective safety restrictions in the existing confirmation snapshot. When a new chat restriction changes, existing cart confirmations become stale. Older confirmation records remain readable and are revalidated against current restrictions. Catalog allergen labels cannot establish kitchen cross-contact safety.

### Local verification with the SDK or MCP Inspector

For a disposable run, set `TEST_DATABASE_URL` to your dedicated `twiggy_test_*` PostgreSQL database as described below. In the server shell use that URL for the app, seed it, and start Uvicorn.

```powershell
if (-not $env:TEST_DATABASE_URL) { throw 'Set a disposable TEST_DATABASE_URL first' }
$env:DATABASE_URL = $env:TEST_DATABASE_URL
uv run --locked python -m scripts.seed_database
uv run --locked python -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

In a second shell, the official Python SDK smoke script provisions an evaluation user, initializes MCP, discovers tools, and runs search, menu, cart, and preview. It asks for interactive approval before placement and optionally before cancellation. Use `--preview-only` for an unattended preview.

```powershell
uv run --locked python -m scripts.mcp_smoke --cancel
```

For MCP Inspector CLI, use a Node version supported by Inspector. Mint an evaluation token and keep it in your shell.

```powershell
$base = 'http://127.0.0.1:8000'
$evaluation = Invoke-RestMethod "$base/api/eval/token" -Method Post -ContentType 'application/json' -Body (
    '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
)
$mcpArgs = @('--cli', '--protocol-era', 'legacy', "$base/mcp", '--transport', 'http',
             '--header', "Authorization: Bearer $($evaluation.token)")
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/list
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name search_restaurants --tool-arg 'name=Chaat Hub 1'
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name get_menu --tool-arg 'restaurant_id=R001'
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name add_to_cart --tool-arg 'dish_id=D0001' 'quantity=1'
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name view_cart
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name preview_order
```

Review the actual preview and obtain human approval. If additional approval is required, follow the REST step above. Then run the placement and use the returned UUID for tracking. Cancel only with permission and while the order is eligible.

```powershell
$confirmation = Read-Host 'Confirmation ID from the approved preview'
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name place_order --tool-arg "confirmation_id=$confirmation"
$orderId = Read-Host 'Order UUID returned by placement'
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name track_order --tool-arg "order_id=$orderId"
npx.cmd -y '@modelcontextprotocol/inspector@2.20.0' @mcpArgs --method tools/call --tool-name cancel_order --tool-arg "order_id=$orderId"
```

For a checkout requiring the second approval, also pass `"approval_id=$approvalId"` to `--tool-arg` on the placement call. See the [MCP Inspector CLI documentation](https://github.com/modelcontextprotocol/inspector/blob/main/clients/cli/README.md).

### Remote configuration

Keep SDK Host and Origin checks enabled. Defaults accept loopback Host values and the configured `FRONTEND_URL` as an Origin. Set `MCP_ALLOWED_HOSTS` to a JSON list of exact externally visible Host values, with a port if the proxy forwards one. Set `MCP_ALLOWED_ORIGINS` to a JSON list of additional exact trusted origins if needed by the transport. Direct cross-origin browser access also uses the FastAPI CORS policy configured by `FRONTEND_URL`. Native clients can omit Origin. Use HTTPS and forward `Authorization`, Host, and the MCP protocol headers through the reverse proxy.

The competition server expects a pre-issued Twiggy JWT. Clients that only support automatic OAuth discovery need a different authentication integration. The stateless endpoint uses request-response JSON and has no resumable stream, server push, sampling, or elicitation. Phase 4 uses the existing database schema.

## Genie chat API

Genie uses a bounded LangGraph state machine. It loads the authenticated conversation, chooses a trusted approval or direct-intent path when applicable, and otherwise gives a tool-capable chat model the discovered MCP schemas. Proposals pass through an execution policy and tools run sequentially. Results go back to the graph, which stops at a preview, a terminal policy decision, or the turn limits. For catalog and commerce responses, Genie renders facts from the verified results. It streams genuine model wording for short clarifying questions after validation. Provider reasoning stays internal.

The host opens a separate official MCP client per turn to `GENIE_MCP_URL`, with the caller's JWT in the HTTP Authorization header. It discovers schemas through MCP, validates proposed inputs and structured outputs, and invokes actual commerce tools. The provider receives neither the JWT nor private confirmation IDs. The application stores conversations, user and assistant messages, safe tool traces, and trusted pending checkouts in PostgreSQL. The latest 16 user and assistant messages and a compact selection and cart summary form the model context. Earlier messages remain available through the paginated API.

| Method and path | Contract |
| --- | --- |
| `POST /api/chat/conversations` | Creates an owned conversation and returns its UUID. |
| `GET /api/chat/conversations` | Lists owned conversations with optional `limit` and `offset`. |
| `GET /api/chat/conversations/{id}` | Returns messages and the current public checkout if present. Use `limit` and `before` with a message ID for older messages. |
| `POST /api/chat/conversations/{id}/messages` | Streams events for `{"message":"Find vegetarian food under 300"}`. Optional `approval_id` binds a later explicit approval phrase to a preview. |
| `POST /api/chat/conversations/{id}/approve` | Streams events for `{"approval_id":"<stage UUID>","decision":"approve"}`. Use `decline` to abandon the pending checkout. |

The same authenticated conversation can continue after an application restart. A bounded PostgreSQL lease allows one active turn per conversation. A competing request receives HTTP 409. Writes are journaled before dispatch, and successful results are stored before announcing success. A disconnected turn releases its lease and keeps any durable progress. An uncertain write is never automatically retried. A subsequent turn refreshes the cart and asks the user to check order history when a placement outcome could not be verified.

### Provider configuration

Set `GENIE_PROVIDER=gemini`, `GENIE_MODEL` to a currently available tool-capable Gemini model, and `GENIE_API_KEY` to the provider key. Alternatively, configure `groq` and a tool-capable model for that provider. Genie probes the configured model with a harmless tool proposal before its first use. It applies a low temperature, output limits, provider timeouts, and bounded attempts. A provider failure ends the current reasoning path and reports an error. Trusted direct actions, such as showing the cart or processing a human approval, do not require a model call.

The documented defaults expect Uvicorn on `127.0.0.1:8000`. Set `GENIE_MCP_URL` when using another port or host. Remote MCP URLs require HTTPS. The same configured host provides the trusted REST endpoint for additional approval. The turn metrics include attempted tools, blocks, tool errors, provider latency, token use when reported, total latency, and the approval outcome. Set both `GENIE_INPUT_USD_PER_MILLION` and `GENIE_OUTPUT_USD_PER_MILLION` to enable a cost estimate.

### Checkout approval and safety

1. A checkout request causes the host to call MCP `preview_order`. Genie sends the exact items, total, ETA, delivery context, budget warnings, and expiry. The frontend receives a stage UUID for human approval. The host stores the private commerce confirmation separately.
2. On a later turn, send an authenticated `/approve` action with that stage UUID. For natural-language approval, send `{"message":"yes","approval_id":"<stage UUID>"}` to the message endpoint. The host validates the phrase, reference, owner, conversation, expiry, and cart version. An unbound yes does not authorize a future preview.
3. If the preview exceeds the budget or high-value threshold, the initial action produces a fresh stage UUID and an additional-approval event. Display the warning and obtain a separate human response. The host alone exchanges that second response for the commerce approval token before invoking MCP `place_order`.
4. The host clears a consumed reference before placement. A fresh preview is needed for stale, expired, declined, or invalidated checkouts. The commerce backend independently revalidates the exact order and atomically consumes its own confirmation.

A preview binds the transaction to the cart and price. The later authenticated user action establishes consent. The model cannot invoke placement, obtain an additional approval token, or change trusted state. Cart edits and cancellation need a clear request from the human. Purchase references resolve to a displayed choice, a cart item, or an explicit catalog ID. Genie asks for clarification when the target is ambiguous.

Stored diet and allergen restrictions remain authoritative. Recognized conversational restrictions can narrow the catalog and checkout through MCP. Added allergen exclusions and stricter diets persist in that conversation. Use a new conversation to start with only the account settings. Explicit spending ceilings are enforced before purchase. The catalog describes listed ingredients and does not establish kitchen cross-contact safety.

### SSE

Events contain one JSON object per `data:` line. The response uses `text/event-stream`.

| Event | Data |
| --- | --- |
| `message_start` | Conversation ID and turn ID |
| `tool_start`, `tool_end` | Tool, call ID, safe arguments or concise status and result |
| `recommendations`, `cart_updated` | Catalog-backed suggestions or the authoritative cart |
| `order_preview`, `approval_required` | Public preview, stage UUID, stage, and expiry |
| `approval_invalidated` | Reason the previous preview needs replacement |
| `order_placed`, `order_status` | Authoritative order snapshot |
| `text_delta`, `guardrail`, `error` | Display text or safe error code and message |
| `message_end` | Turn status and metrics |

Use the bearer header from login or the evaluation token endpoint. PowerShell example for a streaming recommendation request:

```powershell
$base = 'http://127.0.0.1:8000'
$headers = @{ Authorization = "Bearer $($evaluation.token)" }
$conversation = Invoke-RestMethod "$base/api/chat/conversations" -Method Post -Headers $headers
$chatUrl = "$base/api/chat/conversations/$($conversation.id)"
$body = @{ message = 'Find vegetarian food under 300, no peanuts' } | ConvertTo-Json -Compress
$body | curl.exe -N "$chatUrl/messages" --header "Authorization: $($headers.Authorization)" --header 'Content-Type: application/json' --data-binary '@-'
```

Automated Genie tests use deterministic model responses over the real MCP HTTP transport and an isolated disposable PostgreSQL schema. Live provider verification requires a valid API key and tool-capable model. LangGraph 1.3.1 and its companion packages are locked to the compatible Windows runtime in this workspace. [LangGraph state and routing documentation](https://reference.langchain.com/python/langgraph/graph/state/StateGraph)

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
