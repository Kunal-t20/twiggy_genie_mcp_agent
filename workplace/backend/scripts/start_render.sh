#!/usr/bin/env bash
set -euo pipefail

: "${PORT:?Render must provide PORT}"
: "${RENDER_EXTERNAL_HOSTNAME:?Render must provide RENDER_EXTERNAL_HOSTNAME}"
: "${FRONTEND_URL:?Set the production Vercel HTTPS origin}"
case "$FRONTEND_URL" in
  https://*) ;;
  *) echo "FRONTEND_URL must be an HTTPS origin" >&2; exit 1 ;;
esac

# Use the authenticated Streamable HTTP route on this instance.
export GENIE_MCP_URL="http://127.0.0.1:${PORT}/mcp"
export MCP_ALLOWED_HOSTS="${MCP_ALLOWED_HOSTS:-[\"${RENDER_EXTERNAL_HOSTNAME}\",\"127.0.0.1:${PORT}\"]}"
export ALLOWED_HOSTS="${ALLOWED_HOSTS:-[\"${RENDER_EXTERNAL_HOSTNAME}\",\"127.0.0.1\"]}"

# Seed an empty database and validate the catalog before opening the HTTP port.
.venv/bin/python -m scripts.production_catalog bootstrap

exec .venv/bin/python -m uvicorn app.main:create_app --factory --host 0.0.0.0 --port "$PORT" --workers 1
