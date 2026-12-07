#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# When the systemd unit is installed (VM), systemd owns the process: delegate.
# CLOCKWISE_NO_SYSTEMD=1 forces the manual path (used by deploy/systemd/install.sh).
if [[ -z "${CLOCKWISE_NO_SYSTEMD:-}" ]] && command -v systemctl >/dev/null 2>&1 \
   && systemctl cat clockwise-frontend.service >/dev/null 2>&1; then
  [[ -f "$ROOT_DIR/.env" ]] && { set -a; source "$ROOT_DIR/.env"; set +a; }
  if ! (cd "$ROOT_DIR/apps/frontend-replit/artifacts/clockwise" && env BASE_PATH="${BASE_PATH:-/}" pnpm run build); then
    echo "Frontend build failed; service left running on the previous build." >&2
    echo "Status: failed" >&2
    exit 1
  fi
  sudo systemctl restart clockwise-frontend
  echo "Status: started (systemd: clockwise-frontend, rebuilt)"
  echo "Log: $ROOT_DIR/.runtime/frontend.service.log"
  exit 0
fi
FRONTEND_WORKSPACE_DIR="$ROOT_DIR/apps/frontend-replit"
FRONTEND_APP_DIR="$FRONTEND_WORKSPACE_DIR/artifacts/clockwise"
RUNTIME_DIR="$ROOT_DIR/.runtime"
PID_FILE="$RUNTIME_DIR/frontend.pid"
LOG_POINTER_FILE="$RUNTIME_DIR/frontend.log.current"
LOG_TIMESTAMP="$(date +"%Y%m%d-%H%M%S")"
LOG_FILE="$RUNTIME_DIR/frontend-$LOG_TIMESTAMP.log"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT_DIR/.env"
  set +a
fi

PORT="${FRONTEND_PORT:-5190}"
HOST="${FRONTEND_HOST:-127.0.0.1}"
FRONTEND_SCHEME="http"
if [[ "${FRONTEND_HTTPS_ENABLED:-false}" == "true" ]]; then
  FRONTEND_SCHEME="https"
fi
FRONTEND_URL="$FRONTEND_SCHEME://localhost:$PORT/"

mkdir -p "$RUNTIME_DIR"

if ! command -v pnpm >/dev/null 2>&1; then
  echo "pnpm is required to start the frontend. Install pnpm first." >&2
  exit 1
fi

if [[ -f "$PID_FILE" ]]; then
  existing_pid="$(cat "$PID_FILE")"
  if [[ -n "$existing_pid" ]] && kill -0 "$existing_pid" >/dev/null 2>&1; then
    current_log=""
    if [[ -f "$LOG_POINTER_FILE" ]]; then
      current_log="$(cat "$LOG_POINTER_FILE")"
    elif latest_log="$(ls -t "$RUNTIME_DIR"/frontend-*.log 2>/dev/null | head -n 1)"; then
      current_log="$latest_log"
    fi
    echo "Frontend is already running on pid $existing_pid."
    echo "Status: already-running"
    echo "URL: $FRONTEND_URL"
    [[ -n "$current_log" ]] && echo "Log: $current_log"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $PORT is already in use. Stop that process or set FRONTEND_PORT." >&2
  echo "Status: failed" >&2
  echo "Log: $LOG_FILE" >&2
  exit 1
fi

if [[ ! -d "$FRONTEND_WORKSPACE_DIR/node_modules" ]]; then
  if ! pnpm --dir "$FRONTEND_WORKSPACE_DIR" install --frozen-lockfile >"$LOG_FILE" 2>&1; then
    echo "Frontend dependency install failed." >&2
    echo "Status: failed" >&2
    echo "Log: $LOG_FILE" >&2
    tail -n 40 "$LOG_FILE" >&2 || true
    exit 1
  fi
fi

# Production build, served by `vite preview` — not the dev server. The dev
# server compiles each source module on demand on its first request, which
# on a page with a dozen eagerly-imported route components means several
# seconds of a blank page on every cold load (first hit after a restart).
# A build pre-bundles everything once, up front, here.
if ! (cd "$FRONTEND_APP_DIR" && env BASE_PATH="${BASE_PATH:-/}" pnpm run build) >"$LOG_FILE" 2>&1; then
  echo "Frontend build failed." >&2
  echo "Status: failed" >&2
  echo "Log: $LOG_FILE" >&2
  tail -n 40 "$LOG_FILE" >&2 || true
  exit 1
fi

{
  echo "Execution: $LOG_TIMESTAMP"
  echo "Port: $PORT"
  echo "Host: $HOST"
  echo "App: $FRONTEND_APP_DIR"
  echo
} >> "$LOG_FILE"

nohup bash -c 'cd "$1" && exec env PORT="$2" HOST="$3" BASE_PATH="$4" pnpm run serve' \
  _ "$FRONTEND_APP_DIR" "$PORT" "$HOST" "${BASE_PATH:-/}" >>"$LOG_FILE" 2>&1 &
frontend_pid="$!"
echo "$frontend_pid" > "$PID_FILE"
echo "$LOG_FILE" > "$LOG_POINTER_FILE"

ready=false
for _ in {1..20}; do
  if ! kill -0 "$frontend_pid" >/dev/null 2>&1; then
    break
  fi

  if curl -kfsI "$FRONTEND_URL" >/dev/null 2>&1; then
    ready=true
    break
  fi

  sleep 0.5
done

if [[ "$ready" != true ]]; then
  rm -f "$PID_FILE" "$LOG_POINTER_FILE"
  echo "Frontend failed to become ready. Recent log output:" >&2
  tail -n 40 "$LOG_FILE" >&2 || true
  echo "Status: failed" >&2
  echo "Log: $LOG_FILE" >&2
  exit 1
fi

echo "Frontend started on pid $frontend_pid."
echo "Status: started"
echo "URL: $FRONTEND_URL"
echo "Log: $LOG_FILE"
