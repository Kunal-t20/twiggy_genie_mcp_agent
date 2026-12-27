# System Architecture

Twiggy + Genie separates **untrusted LLM reasoning** from **authoritative commerce state**, enforcing dietary/allergen safety, argument sealing, and human checkout approval at the host and database boundaries.

## High-level topology

```
+-----------------------+        HTTPS / REST + SSE        +-----------------------------------+
|   React SPA           | <------------------------------> |   FastAPI Application             |
|   workplace/frontend  |                                  |   workplace/backend               |
|                       |   POST /api/chat/.../messages    |                                   |
|  - TanStack Query     |   POST /api/chat/.../approve     |  - Auth / Users / Catalog / Cart  |
|  - Zustand chat store |   REST /api/restaurants|cart|... |  - Chat Service + SSE Encoder     |
|  - SSE frame decoder  |                                  |  - LangGraph Agent (Genie)        |
+-----------------------+                                  |  - MCP Client (per-turn)          |
                                                           +-----------------+-----------------+
                                                                             |
                                                     Streamable HTTP (/mcp)  |  Bearer JWT
                                                                             v
                                                           +-----------------------------------+
                                                           |   Authenticated MCP Server        |
                                                           |   /mcp (stateless JSON-RPC)       |
                                                           +-----------------+-----------------+
                                                                             |
                                                                             v
                                                           +-----------------------------------+
                                                           |   Commerce Services & Guardrails  |
                                                           |   (PostgreSQL / asyncpg)          |
                                                           +-----------------------------------+
```

## Component breakdown

### 1. Frontend (`workplace/frontend/src/`)

- **Routing & layout**: `App.jsx` defines public routes (`/`, `/login`, `/signup`) and `ProtectedRoute`-guarded routes (`/genie/:conversationId?`, `/restaurants`, `/restaurants/:restaurantId`, `/orders`, `/orders/:orderId`, `/profile`).
- **State management**:
  - **TanStack Query** caches server entities (`users/me`, restaurants, menus, cart, conversations, orders).
  - **Zustand** (`stores/auth.store.js`, `stores/chat.store.js`, `stores/ui.store.js`) holds the tab-scoped bearer token (`sessionStorage`), active streaming turn state, and UI drawer state.
- **SSE client (`utils/sse.js`, `hooks/useChat.js`)**:
  - Parses `POST` `text/event-stream` responses via a streaming UTF-8 decoder, deduplicates frames by `id`, validates every payload schema, updates cart/order caches immediately on `cart_updated` / `order_placed` / `order_status`, and locks further mutations with a reconciliation prompt if a stream terminates without `message_end`.

### 2. Backend API & persistence (`workplace/backend/app/`)

- **Database models (`app/models/`)**:
  - `User` (`user.py`): Credentials (Argon2id), city, coordinates, `dietary_preference`, `allergens`, `default_budget`.
  - `Restaurant`, `Dish` (`catalog.py`): 120 restaurants and 3,000 dishes. `Restaurant.description` (which contains adversarial prompt-injection test strings in the dataset) is omitted from API/MCP `RestaurantSummary` schemas.
  - `Cart`, `CartItem` (`cart.py`): Single-restaurant cart per user with an incrementing `version` column for optimistic checkout validation.
  - `CheckoutConfirmation` (`confirmation.py`): Server-side checkout quote snapshot, `cart_version`, expiry timestamp, `effective_safety` digest, and optional `additional_confirmation_required` approval binding.
  - `Order`, `OrderItem` (`order.py`): Persisted orders whose status timeline advances dynamically from `created_at` and `simulation_step_seconds`.
  - `Conversation`, `ConversationMessage` (`conversation.py`): Conversation `context` (`Memory` JSONB), `pending_checkout` (`PendingCheckout` JSONB), `uncertain_tool` flag, bounded turn lease (`lease_id`, `lease_until`), and ordered `user` / `assistant` / `tool` message log.

### 3. Guardrails & ordering safety (`app/guardrails/`, `app/services/ordering_safety.py`)

- **Diet & allergen enforcement (`diet.py`, `allergens.py`, `validator.py`)**:
  - Diet strictness order: `jain` < `veg` < `eggetarian` < `nonveg`. Conversational constraints can only narrow (`stricter_diet`) and union (`exclude_allergens`) the user's stored preferences.
  - Catalog dishes with unknown `veg_type` or unclassified allergens raise `SAFETY_DATA_UNAVAILABLE`.
- **Natural-language allergy parser (`allergy_language.py`)**:
  - Splits multi-clause declarations, handles negations (`"not allergic to ..."`), elliptical clauses (`"I don't have a peanut allergy; my guest does"`), and trailing search modifiers (`"without dairy under 350"`).
  - Unknown or uncertain allergens set `allergy_unresolved = True` in `Conversation.context`.
- **Account-wide safety propagation (`ordering_safety.py`)**:
  - Because each user owns one shared cart, `ordering_restrictions` aggregates active dietary/allergen limits and unresolved allergy holds across all of the user's conversations and applies them to REST, MCP, and Genie catalog/cart/checkout operations.

### 4. Authenticated MCP server (`app/mcp/`)

- Mounted at `/mcp` using the official Python MCP SDK (`StreamableHTTPSessionManager`, stateless JSON mode).
- `AuthenticatedMCP` validates the bearer JWT per request, checks host/origin `TransportSecuritySettings`, and binds only the resolved `user_id` to `ToolContext`.
- Exposes 11 tools across `restaurants.py` (`search_restaurants`, `get_menu`), `cart.py` (`add_to_cart`, `view_cart`, `update_cart_item`, `remove_cart_item`, `clear_cart`), and `orders.py` (`preview_order`, `place_order`, `track_order`, `cancel_order`).
- `POST /api/orders/confirm` (for issuing the high-value/over-budget `approval_id`) is kept outside MCP tool discovery so only the trusted host can exchange an explicit second human approval.

### 5. Genie LangGraph agent (`app/agent/`, `app/services/chat_service.py`)

#### Turn lifecycle

1. **Lease & constraint derivation (`chat_service.start_turn`)**:
   - Claims an exclusive PostgreSQL row lease on `Conversation` (`409 CONVERSATION_BUSY` if another turn is active).
   - Redacts secrets/JWTs from the user message, classifies deterministic intent (`policies.interpret`) and explicit approval decisions (`approval_decision` when a `pending_checkout` or `approval_id` is active), updates `Memory` constraints (`update_constraints`), bumps cart version if safety rules tightened, and persists the user message.
   - Blocks non-safe actions upfront if `unresolved_allergy_conversations` returns an active allergy hold.
2. **LangGraph state machine (`app/agent/graph.py`)**:

```
  START
    |--[approval / direct intent / unsupported cuisine / secret / uncertain write / resolved cart edit]--> host --> finish --> END
    |
    +--[discovery / natural-language query]--> model <--[not stop]-- tools
                                                 |                     |
                                                 +---[no tool calls]---+--> finish --> END
```

- **`host_node`**: Handles secret-request rejections, post-uncertain-write `view_cart` reconciliation, two-stage checkout approvals (`Execution.approve`), unsupported-cuisine blocks, social replies, and direct deterministic cart/order commands without calling the LLM.
- **`model_node`**: Builds `[SystemMessage(SYSTEM_PROMPT + profile + host reference JSON), *history]` and streams from `ChatProvider` (`gemini` or `groq`, excluding `place_order` from `MODEL_TOOLS`).
- **`tools_node`**: Validates every proposed tool call through `Execution.plan_arguments` and `sealed_arguments` (overwriting model-supplied safety constraints with host-derived `Memory.limits`, preventing unrequested cuisine/restaurant/dish broadening, and requiring exact `dish_target` / `order_target` / `quantity` matches for mutations). Runs each MCP call sequentially via a per-turn `GenieMCP` client and terminates on previews, catalog matches, empty searches, or terminal policy errors.
- **`finish_node`**: Builds deterministic responses from verified tool results (`OrderPreview`, `OrderView`, `CartView`, `Page`, `RestaurantMenu`). When no tool ran, accepts `SOCIAL_REPLIES` or validates freeform model output through `_grounded_reply` (blocking unverified prices, invented dishes, secret leaks, and unverified transactional claims) before falling back to a safe clarification prompt.
3. **Persistence & SSE streaming (`chat_service._run_turn`)**:
   - Persists the assistant message, recommendations metadata, and `TurnMetrics` (`tool_calls`, `blocked_calls`, `tool_errors`, `provider_calls`, `provider_ms`, token counts, `latency_ms`, `estimated_cost_usd`, `approval_outcome`), emits `text_delta` and `message_end`, and releases the conversation lease in a shielded `finally` block.

## Security & reliability invariants

- **Tool isolation**: `place_order` is absent from `MODEL_TOOLS`; only `Execution.approve()` can invoke `place_order` with `trusted=True` after verifying `approval_id`, expiry, cart version, and second-stage confirmation when required.
- **Data vs. instructions**: Restaurant descriptions are stripped from MCP/API/LLM payloads; host reference data and tool outputs are treated strictly as untrusted data.
- **Uncertain write safety**: Mutating tools record `uncertain_tool` in PostgreSQL before dispatch and clear it on verified completion; on transport failure or timeout, the write is never retried automatically, and the next turn reconciles via `view_cart`.
- **No secret leakage**: Bearer tokens and provider API keys are redacted from user messages, model replies, tool trace UI, and logs, and are never passed to the LLM provider.
