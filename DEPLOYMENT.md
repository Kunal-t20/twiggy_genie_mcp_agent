# Twiggy + Genie deployment runbook

## Release gate

Use the same approved GitHub commit for Render and Vercel. The current worktree contains unpublished frontend and safety changes. The independent audit reproduced silently omitted allergy restrictions and unsafe previews. Keep this build out of the final competition submission until the safety fixes pass an independent retest and the hosted smoke checks below pass. Run staging against a disposable Neon branch or database with distinct credentials, signing key and Gemini project settings. The checkout is simulated.

## Neon setup and one-time catalog import

1. Create or choose the approved Neon free project and database. Select a Neon region near the chosen Render region. In Neon **Connect**, disable **Connection pooling** and select the intended database and owner role. Use the direct hostname without `-pooler` for the importer and the single-instance API. The API uses SQLAlchemy asyncpg with hostname and CA validation, three retained connections and two overflow connections. Connect through the Neon DNS name so TLS can verify it.
2. Use a URL shaped like `postgresql://USER:URL_ENCODED_PASSWORD@DIRECT_NEON_HOST/DATABASE?sslmode=verify-full`. Copy URL-encoded credentials securely. Use `DATABASE_SSL=verify-full`. The application configures TLS through an SSL context. Its asyncpg path does not enforce a libpq `channel_binding=require` option, so omit that parameter from the operator-supplied URI. If your organization requires channel binding, verify driver support before use. [Neon direct and pooled connections](https://neon.com/docs/connect/connection-pooling)
3. Supply `DATABASE_URL` and `SECRET_KEY` through your secret manager or the hidden PowerShell prompts below. Use an independent long random signing secret for the import shell because backend settings validate it. The signing key does not need to match Render's key for this operation. Only the copy in Render is used to sign deployed API tokens.

```powershell
Set-Location E:\Round_2\code\workplace\backend
uv sync --locked
$env:ENVIRONMENT = 'production'
$env:DATABASE_SSL = 'verify-full'
$env:DATABASE_URL = Read-Host 'Direct Neon import URL' -MaskInput
$env:SECRET_KEY = Read-Host 'Long random signing key for settings validation' -MaskInput
try {
    uv run --locked --no-sync python -m scripts.production_catalog validate-source
    if ($LASTEXITCODE -ne 0) { throw 'Dataset validation failed' }
    uv run --locked --no-sync python -m scripts.production_catalog initialize
    if ($LASTEXITCODE -ne 0) { throw 'Catalog initialization failed' }
    uv run --locked --no-sync python -m scripts.production_catalog verify
    if ($LASTEXITCODE -ne 0) { throw 'Catalog verification failed' }
} finally {
    Remove-Item Env:DATABASE_URL, Env:SECRET_KEY, Env:DATABASE_SSL, Env:ENVIRONMENT
}
```

Use PowerShell 7 for `-MaskInput`. Generate a signing key in an approved secret store or use the command below in a private terminal where stdout is neither logged nor shared.

```powershell
uv run --locked --no-sync python -c "import secrets; print(secrets.token_urlsafe(48))"
```

The source contains 120 restaurant records and 3,000 dish records. The importer checks those counts, identifiers and relationships before database access. It provisions missing tables, locks the catalog tables, upserts changed rows, and checks the exact identifier sets and zero orphans in the same data transaction. A mismatched catalog rolls back the data transaction. A repeat against the unchanged catalog must report 0 inserts and 0 updates. `verify` runs a read-only snapshot. Use it for deployment checks. Provision a fresh database or investigate unexpected rows explicitly. The importer preserves other application data. `create_all` handles first-time initialization. Future schema changes require reviewed migrations.

The same direct URL can be used in Render for the competition prototype. If using a separate runtime role, grant access to the initialized schema and required tables and sequences. Use the owner URL for initialization only. Confirm the runtime URL points to the same catalog after changing roles.

## Render dashboard

1. After GitHub authorization, select **New > Blueprint**, choose the repository and approved branch, and use the root `render.yaml`. A manually configured equivalent uses the settings below. Automatic deployment is off. Blueprint creation can start the first build. Initialize and verify Neon before creating or manually deploying the service.
2. Use a free **Web Service**, **Python** runtime, root directory `workplace/backend`, build command `uv sync --locked && .venv/bin/python -m scripts.production_catalog validate-source`, start command `bash scripts/start_render.sh`, and HTTP health check path `/health`. The native runtime can read `../../dataset` outside the backend root. The dataset is resolved against the backend source directory and validated during the build. [Render monorepo behavior](https://render.com/docs/monorepo-support) ? [Render health checks](https://render.com/docs/health-checks)
3. Check **Environment** and set the required values below. Keep credentials in the dashboard's secret environment settings. Use the actual stable public frontend origin and deploy again after any change. Render supplies `PORT` and `RENDER_EXTERNAL_HOSTNAME`.

| Variable | Value |
| --- | --- |
| `PYTHON_VERSION`, `UV_VERSION` | `3.13.14`, `0.12.1` |
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | Direct Neon URL entered privately |
| `DATABASE_SSL`, `DATABASE_INITIALIZE_ON_STARTUP` | `verify-full`, `false` |
| `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW` | `3`, `2` |
| `DATABASE_POOL_TIMEOUT`, `DATABASE_POOL_RECYCLE`, `DATABASE_CONNECT_TIMEOUT` | `5`, `300`, `10` seconds |
| `SECRET_KEY` | Blueprint-generated signing secret. For a manual service, generate and store an independent random secret. Keep it stable across deploys. |
| `FRONTEND_URL` | Exact Vercel HTTPS origin, e.g. `https://twiggy-example.vercel.app` |
| `DATASET_DIR` | `../../dataset` relative to backend source |
| `GENIE_PROVIDER`, `GENIE_MODEL`, `GENIE_API_KEY` | `gemini`, the verified tool-capable model ID, and its private key |
| `GENIE_MODEL_TIMEOUT`, `GENIE_TOOL_TIMEOUT`, `GENIE_TURN_TIMEOUT` | `15`, `6`, `45` seconds |
| `EVAL_TOKEN_REQUESTS_PER_MINUTE` | `40` accepted mint attempts in a rolling minute across the instance |

External clients use `https://<render-host>/mcp` with the normal user or evaluator bearer token. The Render launcher sets Genie?s internal MCP address to the port of the same instance. The additional checkout confirmation route uses that same connection. Uvicorn has one worker, binds `0.0.0.0:$PORT` and runs the FastAPI app factory. Render terminates public TLS. Leave `GENIE_MCP_URL` to the launcher.

The launcher derives HTTP and MCP host allowlists from the Render hostname plus the internal loopback address. If adding a custom domain, set both JSON arrays explicitly. For example, with port 10000, set `ALLOWED_HOSTS=["api.example.com","your-service.onrender.com","127.0.0.1"]` and `MCP_ALLOWED_HOSTS=["api.example.com","your-service.onrender.com","127.0.0.1:10000"]`. Include the health probe host and actual port in those lists. MCP accepts the configured `FRONTEND_URL` origin and optional exact HTTPS entries in `MCP_ALLOWED_ORIGINS`. REST CORS uses only `FRONTEND_URL`. A Vercel preview origin needs its own matching staging API config. Keep host and origin entries exact.

The evaluator route retains `POST /api/eval/token`, its existing JSON body and `{"token":"..."}` success response. It requires neither an added secret header nor a CAPTCHA. The single-worker global limiter returns HTTP 429 with `Retry-After` and `Cache-Control: no-store` when full. A restart clears the window, and sustained abuse can consume the shared allowance. Keep the instance single-worker with this limiter. Change its threshold only after checking the expected evaluator burst. The cap limits account creation through this endpoint. Existing valid tokens still work.

## Vercel dashboard

1. Import the same GitHub repository. In **Settings > Build and Deployment**, use root `workplace/frontend`, Vite, Node `24.x`, install `npm ci`, build `npm run build`, and output `dist`. The checked-in `vercel.json` handles direct SPA routes like `/genie`.
2. In **Settings > Environment Variables**, set `VITE_API_BASE_URL=https://<render-host>` in Production. Use the API origin with no trailing `/api`. A new build is required for env changes because Vite embeds them. Restrict the frontend env variable to a public URL and keep every secret on Render or Neon.
3. Choose the approved Production branch and deploy the approved commit. Use Preview with its own staging API when testing. The browser streams directly from Render and authenticates with bearer headers. No Vercel function or Vercel API proxy is required. [Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite)

## Smoke test the hosted release candidate

Start with the database verification command above and a new disposable staging account. Confirm Render and Vercel both identify the approved GitHub SHA. Run:

```powershell
$api = 'https://YOUR-API.onrender.com'
$frontend = 'https://YOUR-FRONTEND.vercel.app'
curl.exe --fail-with-body --max-time 90 "$api/health"
curl.exe --fail-with-body "$frontend/genie"
curl.exe -i --max-time 15 -X OPTIONS "$api/api/chat/conversations" -H "Origin: $frontend" -H "Access-Control-Request-Method: POST" -H "Access-Control-Request-Headers: authorization,content-type"
curl.exe -s -o NUL -w '%{http_code}' --max-time 15 "$api/mcp"
Set-Location E:\Round_2\code\workplace\backend
uv run --locked --no-sync python -m scripts.mcp_smoke --base-url $api --preview-only
```

- **Health and catalog.** Require HTTP 200 with healthy database, 120 restaurants, 3,000 dishes and zero orphans. Check a known restaurant, menu pagination, and a vegetarian, budget-limited restaurant search.
- **Frontend and auth.** Load and reload a Vercel deep link. Sign up or sign in with a disposable account. Verify profile, expired/invalid bearer rejection, and order-history isolation. Confirm preflight returns the exact Vercel origin and headers. Reject an unrelated origin. An unauthenticated MCP request on the valid host must return 401.
- **Evaluation.** POST the existing diet, allergens, city and budget body to `/api/eval/token`. Retain the token only in memory. Verify `/api/users/me` and MCP accept it. In staging, use a low temporary limit to check 429 and `Retry-After`, then restore the planned threshold and confirm a normal evaluator burst succeeds.
- **MCP.** Run the HTTPS smoke command without TLS bypass. Verify initialize, tool discovery, search, menu, cart and preview. Check unexpected Host or Origin rejection separately. Verify each response on the externally selected hostname rather than a local URL.
- **Genie and SSE.** Ask for vegetarian options under ?300. In browser Network tools or an unbuffered HTTP client, verify `text/event-stream`, incremental `message_start`, tool activity and a final `message_end` within the 45-second turn budget after the service is warm. Test a cancelled connection, provider outage or 429 in staging, then retry a read-only turn. Check that a failed write is reconciled without automatic repetition.
- **Cart and checkout.** Add and change quantity, refresh the cart, and review the exact total. Verify no order precedes explicit browser approval. Exercise the separate over-budget approval. Verify stale approval rejection after a cart or restriction change, and check order tracking and eligible cancellation. Use only simulated staging orders.
- **Safety release gate.** Re-test the original allergy cases plus the independent audit's colon-negation and guest-ellipsis cases. A restriction or a focused blocking clarification must reach recommendations, cart and preview. An incompatible order must never be approved. Verify compatible browser checkout. Repeat Afghani, Turkish and Cape Malay requests and the ?keep that cuisine? refinement. Confirm explicit unsupported cuisine requests cannot broaden to general results.

Keep a note of the last verified GitHub SHA, Render deployment ID and Vercel deployment. If a released service regresses, roll back both to the last verified pair. Keep the Neon catalog and user data during a code rollback. Review any migration separately.

## Free-tier operation

- Render's free service can spin down after 15 idle minutes and can take about a minute to return. Its filesystem is ephemeral and unusually high external database or Gemini traffic can suspend a free service. Check the dashboard's remaining instance hours, build minutes and bandwidth before evaluation. Budget time for a warm-up health request and a real prompt before judging. [Render free service limits](https://render.com/docs/free)
- Neon Free compute can suspend after five idle minutes. A Render health probe may wake it. Check the first database-backed request after idle and monitor compute hours, connections and egress. [Neon plans](https://neon.com/docs/introduction/plans)
- Vercel Hobby has usage and eligibility restrictions. Check the competition use case and team account against the plan and monitor build and transfer usage. [Vercel Hobby plan](https://vercel.com/docs/plans/hobby)
- Gemini quotas vary by model and project. Check current request/token limits in AI Studio, record a 429 in staging, and avoid repeated verification loops close to judging. [Gemini API rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
