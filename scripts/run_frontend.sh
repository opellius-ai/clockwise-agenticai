#!/usr/bin/env bash
# Foreground frontend runner for systemd (deploy/systemd/clockwise-frontend.service).
# Serves the existing production build with `vite preview`. It only builds when
# no build exists, so a reboot doesn't wait on a full rebuild; restart_frontend.sh
# rebuilds before restarting the service.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_WORKSPACE_DIR="$ROOT_DIR/apps/frontend-replit"
FRONTEND_APP_DIR="$FRONTEND_WORKSPACE_DIR/artifacts/clockwise"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  source "$ROOT_DIR/.env"
  set +a
fi

PORT="${FRONTEND_PORT:-5190}"
HOST="${FRONTEND_HOST:-127.0.0.1}"
BASE_PATH="${BASE_PATH:-/}"

echo "=== frontend start $(date +"%Y-%m-%d %H:%M:%S") port=$PORT ==="

if [[ ! -d "$FRONTEND_WORKSPACE_DIR/node_modules" ]]; then
  pnpm --dir "$FRONTEND_WORKSPACE_DIR" install --frozen-lockfile
fi
if [[ ! -f "$FRONTEND_APP_DIR/dist/public/index.html" ]]; then
  (cd "$FRONTEND_APP_DIR" && env BASE_PATH="$BASE_PATH" pnpm run build)
fi

cd "$FRONTEND_APP_DIR"
exec env PORT="$PORT" HOST="$HOST" BASE_PATH="$BASE_PATH" pnpm run serve
