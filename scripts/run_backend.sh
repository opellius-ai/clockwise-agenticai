#!/usr/bin/env bash
# Foreground backend runner for systemd (deploy/systemd/clockwise-backend.service).
# Same settings as start_backend.sh, but execs uvicorn in the foreground so
# systemd owns the process: restart on crash, start on boot.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  source "$ROOT_DIR/.env"
  set +a
fi

PORT="${API_PORT:-8443}"
HOST="${API_HOST:-127.0.0.1}"
UVICORN_LOG_LEVEL="$(echo "${LOG_LEVEL:-info}" | tr '[:upper:]' '[:lower:]')"

ARGS=("app.main:app" "--host" "$HOST" "--port" "$PORT" "--log-level" "$UVICORN_LOG_LEVEL")

if [[ "${BACKEND_HTTPS_ENABLED:-false}" == "true" ]]; then
  CERT_FILE="${BACKEND_SSL_CERT_FILE:-certs/local/backend.crt}"
  KEY_FILE="${BACKEND_SSL_KEY_FILE:-certs/local/backend.key}"
  [[ "$CERT_FILE" != /* ]] && CERT_FILE="$ROOT_DIR/$CERT_FILE"
  [[ "$KEY_FILE" != /* ]] && KEY_FILE="$ROOT_DIR/$KEY_FILE"
  ARGS+=("--ssl-certfile" "$CERT_FILE" "--ssl-keyfile" "$KEY_FILE")
fi

echo "=== backend start $(date +"%Y-%m-%d %H:%M:%S") port=$PORT ==="
exec "$ROOT_DIR/.venv/bin/python" -m uvicorn "${ARGS[@]}"
