# Twiggy + Genie frontend

Twiggy is the food ordering interface for the FastAPI commerce backend. Genie streams assistant turns and the MCP operations that drive them. The public landing page leads to account creation and a protected ordering workspace.

## Run locally

Use Node.js 20.19+, 22.12+, or a newer supported Node release. Start the API and PostgreSQL using the [backend setup](../backend/README.md). The API should be running on port 8000 unless you configure a different proxy target.

From this directory on Windows PowerShell:

```powershell
npm.cmd ci
npm.cmd run dev
```

Open `http://localhost:5173`. Vite proxies `/api` to the local FastAPI server. On other shells use `npm`.

| Variable | Purpose |
| --- | --- |
| `BACKEND_PROXY_TARGET` | Vite development proxy target. Defaults to `http://127.0.0.1:8000` |
| `VITE_API_BASE_URL` | Optional public backend origin. Leave empty for same-origin `/api` requests |

Copy `.env.example` to `.env` only to override these defaults. Vite exposes `VITE_` values to the browser. Keep provider, database and signing credentials in the backend environment.

## Architecture

- The Vite React JavaScript setup uses JSX, React Router and Tailwind CSS. Shared tokens, self-hosted Manrope and Instrument Serif fonts, and Lucide icons define the visual system.
- TanStack Query manages profiles, catalog pages, carts, conversations and orders. Zustand holds the session, the active turn, and interaction state. Only a tab-scoped bearer JWT is persisted. Sign-out and authenticated 401 responses clear the session and protected query data.
- The authenticated Fetch client reads the chat POST response with a streaming UTF-8 decoder. Actual tool events and stored tool traces appear in the conversation. Assistant Markdown is rendered with HTML, links and images disabled.
- Cart tool snapshots update the cart immediately. After streams and manual changes, the client reloads the authoritative state. An interrupted turn locks new writes until the user checks the latest cart and order state. The client never retries an approval or cart write automatically.
- Checkout uses the Genie preview and the authenticated chat approval endpoint. The exact preview includes backend totals, ETA, expiry and delivery information. A high-value or over-budget request displays a distinct additional stage and requires another click for the new reference. Expired or stale quotes require a fresh preview.
- Restaurant discovery and menu pages use server filters and apply the saved diet and allergen profile. Catalog icons indicate cuisine or food category. Allergen labels do not establish kitchen cross-contact safety. Delivery estimates use backend data.
- Order details poll every five seconds until delivery or cancellation. The app confirms cancellations and shows the state returned by the server. Payments and delivery are simulated.

Session storage keeps chats accessible after a refresh in the same tab and is readable by scripts that execute on the origin. The backend uses expiring JWTs and has no refresh-token flow. On expiry, the user signs in again and can reopen their persisted conversations.

## Checks and production build

```powershell
npm.cmd run lint
npm.cmd run test
npm.cmd run build
```

Serve `dist/` with static asset caching and an SPA fallback to `index.html` for application routes. Route `/api/` to FastAPI before the SPA fallback. When using a separate API origin, configure backend `FRONTEND_URL` with the exact frontend origin for CORS.

Forward `Authorization` and preserve `text/event-stream` responses. Disable response buffering and caching for chat POST endpoints, and give the reverse proxy a read timeout that covers the backend turn limit. The development proxy is handled by Vite. Production hosting is outside this setup.

## Visual asset

`public/editorial-thali.png` is an illustrative hero photograph produced with the built-in ImageGen tool. The prompt requested a top-down vegetarian Indian thali on a dark evergreen table, with the plate on the right, soft window light and space for text on the left. Restaurant and dish cards use category icons and backend data.
