#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# When the systemd unit is installed (VM), systemd owns the process: delegate.
# CLOCKWISE_NO_SYSTEMD=1 forces the manual path (used by deploy/systemd/install.sh).
if [[ -z "${CLOCKWISE_NO_SYSTEMD:-}" ]] && command -v systemctl >/dev/null 2>&1 \
   && systemctl cat clockwise-backend.service >/dev/null 2>&1; then
  sudo systemctl stop clockwise-backend
  echo "Status: stopped (systemd: clockwise-backend)"
  exit 0
fi
RUNTIME_DIR="$ROOT_DIR/.runtime"
PID_FILE="$RUNTIME_DIR/backend.pid"
LOG_POINTER_FILE="$RUNTIME_DIR/backend.log.current"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT_DIR/.env"
  set +a
fi

PORT="${API_PORT:-8443}"

stopped=false
failed=false

if [[ -f "$PID_FILE" ]]; then
  backend_pid="$(cat "$PID_FILE")"
  if [[ -n "$backend_pid" ]] && kill -0 "$backend_pid" >/dev/null 2>&1; then
    if kill "$backend_pid"; then
      stopped=true
    else
      failed=true
    fi
  fi
  rm -f "$PID_FILE"
  rm -f "$LOG_POINTER_FILE"
fi

port_pids="$(lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)"
if [[ -n "$port_pids" ]]; then
  while IFS= read -r pid; do
    if [[ -n "$pid" ]]; then
      if kill "$pid"; then
        stopped=true
      else
        failed=true
      fi
    fi
  done <<< "$port_pids"
fi

if [[ "$failed" == true ]]; then
  echo "Backend stop failed for one or more processes on port $PORT." >&2
  echo "Status: failed" >&2
  exit 1
elif [[ "$stopped" == true ]]; then
  echo "Backend stopped."
  echo "Status: stopped"
else
  echo "Backend was not running on port $PORT."
  echo "Status: not-running"
fi

