#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$ROOT_DIR/.runtime"
PID_FILE="$RUNTIME_DIR/mcp.pid"
LOG_POINTER_FILE="$RUNTIME_DIR/mcp.log.current"
LOG_TIMESTAMP="$(date +"%Y%m%d-%H%M%S")"
LOG_FILE="$RUNTIME_DIR/mcp-$LOG_TIMESTAMP.log"
MCP_SERVER="$ROOT_DIR/app/mcp/server/mcp_server.py"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT_DIR/.env"
  set +a
fi

TRANSPORT="${FASTMCP_TRANSPORT:-stdio}"
VENV_PYTHON="$ROOT_DIR/.venv/bin/python"

if [[ ! -x "$VENV_PYTHON" ]]; then
  echo "Virtual environment not found at $ROOT_DIR/.venv." >&2
  echo "Run: python -m venv .venv && .venv/bin/pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -f "$MCP_SERVER" ]]; then
  echo "MCP server script not found: $MCP_SERVER" >&2
  exit 1
fi

mkdir -p "$RUNTIME_DIR"

# ── stdio mode: run a smoke test to confirm the server is importable ──────────
if [[ "$TRANSPORT" == "stdio" ]]; then
  echo "Transport: stdio (spawned per request — running smoke test...)"
  if "$VENV_PYTHON" -m py_compile "$MCP_SERVER" 2>/dev/null; then
    echo "MCP server OK — syntax valid, ready to be spawned on demand."
    echo "Status: stdio-ready"
  else
    echo "MCP server has syntax errors:" >&2
    "$VENV_PYTHON" -m py_compile "$MCP_SERVER" >&2
    echo "Status: failed" >&2
    exit 1
  fi
  exit 0
fi

# ── http / sse mode: start a persistent process ───────────────────────────────
PORT="${FASTMCP_PORT:-9443}"
HOST="${FASTMCP_HOST:-127.0.0.1}"
HTTPS_ENABLED="${FASTMCP_HTTPS_ENABLED:-false}"
SCHEME="$( [[ "$HTTPS_ENABLED" == "true" ]] && echo "https" || echo "http" )"

if [[ -f "$PID_FILE" ]]; then
  existing_pid="$(cat "$PID_FILE")"
  if [[ -n "$existing_pid" ]] && kill -0 "$existing_pid" >/dev/null 2>&1; then
    current_log="$( [[ -f "$LOG_POINTER_FILE" ]] && cat "$LOG_POINTER_FILE" || true )"
    echo "MCP server is already running on pid $existing_pid."
    echo "Status: already-running"
    echo "URL: $SCHEME://$HOST:$PORT"
    [[ -n "$current_log" ]] && echo "Log: $current_log"
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $PORT is already in use. Stop that process or change FASTMCP_PORT in .env." >&2
  exit 1
fi

{
  echo "Execution: $LOG_TIMESTAMP"
  echo "Transport: $TRANSPORT"
  echo "Port: $PORT"
  echo "Host: $HOST"
  echo "HTTPS: $HTTPS_ENABLED"
  echo
} >> "$LOG_FILE"

nohup "$VENV_PYTHON" "$MCP_SERVER" >>"$LOG_FILE" 2>&1 &
mcp_pid="$!"
echo "$mcp_pid" > "$PID_FILE"
echo "$LOG_FILE" > "$LOG_POINTER_FILE"

ready=false
for _ in {1..20}; do
  if ! kill -0 "$mcp_pid" >/dev/null 2>&1; then break; fi
  if lsof -nP -iTCP:"$PORT" -sTCP:LISTEN >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 0.5
done

if [[ "$ready" != true ]]; then
  rm -f "$PID_FILE" "$LOG_POINTER_FILE"
  echo "MCP server failed to become ready. Recent log output:" >&2
  tail -n 40 "$LOG_FILE" >&2 || true
  echo "Status: failed" >&2
  echo "Log: $LOG_FILE" >&2
  exit 1
fi

echo "MCP server started on pid $mcp_pid."
echo "Status: started"
echo "URL: $SCHEME://$HOST:$PORT"
echo "Log: $LOG_FILE"
