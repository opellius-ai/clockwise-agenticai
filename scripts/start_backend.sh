#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# When the systemd unit is installed (VM), systemd owns the process: delegate.
# CLOCKWISE_NO_SYSTEMD=1 forces the manual path (used by deploy/systemd/install.sh).
if [[ -z "${CLOCKWISE_NO_SYSTEMD:-}" ]] && command -v systemctl >/dev/null 2>&1 \
   && systemctl cat clockwise-backend.service >/dev/null 2>&1; then
  sudo systemctl start clockwise-backend
  echo "Status: started (systemd: clockwise-backend)"
  echo "Log: $ROOT_DIR/.runtime/backend.service.log"
  exit 0
fi
RUNTIME_DIR="$ROOT_DIR/.runtime"
PID_FILE="$RUNTIME_DIR/backend.pid"
LOG_POINTER_FILE="$RUNTIME_DIR/backend.log.current"
LOG_TIMESTAMP="$(date +"%Y%m%d-%H%M%S")"
LOG_FILE="$RUNTIME_DIR/backend-$LOG_TIMESTAMP.log"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT_DIR/.env"
  set +a
fi

PORT="${API_PORT:-8443}"
HOST="${API_HOST:-127.0.0.1}"
BACKEND_HTTPS_ENABLED="${BACKEND_HTTPS_ENABLED:-false}"

if [[ "$BACKEND_HTTPS_ENABLED" == "true" ]]; then
  SCHEME="https"
else
  SCHEME="http"
fi
BACKEND_URL="$SCHEME://localhost:$PORT/"

mkdir -p "$RUNTIME_DIR"

# Locate the Python interpreter inside the project's venv.
VENV_PYTHON="$ROOT_DIR/.venv/bin/python"
if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "Virtual environment not found at $ROOT_DIR/.venv." >&2
  echo "Run: python -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

# Check if already running.
if [[ -f "$PID_FILE" ]]; then
  existing_pid="$(cat "$PID_FILE")"
  if [[ -n "$existing_pid" ]] && kill -0 "$existing_pid" >/dev/null 2>&1; then
    current_log=""
    if [[ -f "$LOG_POINTER_FILE" ]]; then
      current_log="$(cat "$LOG_POINTER_FILE")"
    fi
    echo "Backend is already running on pid $existing_pid."
    echo "Status: already-running"
    echo "URL: $BACKEND_URL"
    [[ -n "$current_log" ]] && echo "Log: $current_log"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $PORT is already in use. Stop that process or change API_PORT in .env." >&2
  exit 1
fi

{
  echo "Execution: $LOG_TIMESTAMP"
  echo "Port: $PORT"
  echo "Host: $HOST"
  echo "HTTPS: $BACKEND_HTTPS_ENABLED"
  echo
} >> "$LOG_FILE"

# Build uvicorn arguments.  uvicorn requires lowercase log level.
UVICORN_LOG_LEVEL="$(echo "${LOG_LEVEL:-info}" | tr '[:upper:]' '[:lower:]')"
UVICORN_ARGS=(
  "app.main:app"
  "--host" "$HOST"
  "--port" "$PORT"
  "--log-level" "$UVICORN_LOG_LEVEL"
)

if [[ "$BACKEND_HTTPS_ENABLED" == "true" ]]; then
  CERT_FILE="${BACKEND_SSL_CERT_FILE:-certs/local/backend.crt}"
  KEY_FILE="${BACKEND_SSL_KEY_FILE:-certs/local/backend.key}"

  # Resolve relative paths from repo root.
  [[ "$CERT_FILE" != /* ]] && CERT_FILE="$ROOT_DIR/$CERT_FILE"
  [[ "$KEY_FILE" != /* ]] && KEY_FILE="$ROOT_DIR/$KEY_FILE"

  if [[ ! -f "$CERT_FILE" || ! -f "$KEY_FILE" ]]; then
    echo "TLS certificate files not found. Run ./scripts/generate_local_https_cert.sh first." >&2
    exit 1
  fi

  UVICORN_ARGS+=("--ssl-certfile" "$CERT_FILE" "--ssl-keyfile" "$KEY_FILE")
fi

nohup bash -c '"$1" -m uvicorn "${@:2}"' _ "$VENV_PYTHON" "${UVICORN_ARGS[@]}" \
  >>"$LOG_FILE" 2>&1 &
backend_pid="$!"
echo "$backend_pid" > "$PID_FILE"
echo "$LOG_FILE" > "$LOG_POINTER_FILE"

# Wait up to 10 seconds for the backend to become ready.
ready=false
for _ in {1..20}; do
  if ! kill -0 "$backend_pid" >/dev/null 2>&1; then
    break
  fi
  if curl -kfso /dev/null "${BACKEND_URL}api/healthz" 2>&1; then
    ready=true
    break
  fi
  sleep 0.5
done

if [[ "$ready" != true ]]; then
  rm -f "$PID_FILE" "$LOG_POINTER_FILE"
  echo "Backend failed to become ready. Recent log output:" >&2
  tail -n 40 "$LOG_FILE" >&2 || true
  echo "Status: failed" >&2
  echo "Log: $LOG_FILE" >&2
  exit 1
fi

echo "Backend started on pid $backend_pid."
echo "Status: started"
echo "URL: $BACKEND_URL"
echo "Docs: ${BACKEND_URL}api/docs"
echo "Log: $LOG_FILE"
