#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME_DIR="$ROOT_DIR/.runtime"
PID_FILE="$RUNTIME_DIR/mcp.pid"
LOG_POINTER_FILE="$RUNTIME_DIR/mcp.log.current"

if [[ -f "$ROOT_DIR/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$ROOT_DIR/.env"
  set +a
fi

TRANSPORT="${FASTMCP_TRANSPORT:-stdio}"

# stdio processes are short-lived subprocesses managed by the client — nothing to stop.
if [[ "$TRANSPORT" == "stdio" ]]; then
  echo "Transport: stdio — MCP subprocesses are managed by the client, nothing to stop."
  echo "Status: stdio-mode"
  exit 0
fi

PORT="${FASTMCP_PORT:-9443}"
stopped=false
failed=false

if [[ -f "$PID_FILE" ]]; then
  mcp_pid="$(cat "$PID_FILE")"
  if [[ -n "$mcp_pid" ]] && kill -0 "$mcp_pid" >/dev/null 2>&1; then
    if kill "$mcp_pid"; then stopped=true; else failed=true; fi
  fi
  rm -f "$PID_FILE" "$LOG_POINTER_FILE"
fi

port_pids="$(lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null || true)"
if [[ -n "$port_pids" ]]; then
  while IFS= read -r pid; do
    [[ -z "$pid" ]] && continue
    if kill "$pid"; then stopped=true; else failed=true; fi
  done <<< "$port_pids"
fi

if [[ "$failed" == true ]]; then
  echo "MCP server stop failed for one or more processes on port $PORT." >&2
  echo "Status: failed" >&2
  exit 1
elif [[ "$stopped" == true ]]; then
  echo "MCP server stopped."
  echo "Status: stopped"
else
  echo "MCP server was not running on port $PORT."
  echo "Status: not-running"
fi
