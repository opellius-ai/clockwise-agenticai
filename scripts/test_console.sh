#!/usr/bin/env bash
# Concierge test console: a localhost page that runs the test prompts and conversations
# (scripts/test_console/tests.json) against the backend and keeps feedback and follow-ups.
#   ./scripts/test_console.sh                 then open http://127.0.0.1:8790
#   TEST_CONSOLE_BACKEND=https://127.0.0.1:8443 (default: the local backend)
#   TEST_CONSOLE_PORT=8790
# Results and feedback: .runtime/test_console/results.json
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${TEST_CONSOLE_PORT:-8790}"
exec .venv/bin/python -m uvicorn console:app --app-dir scripts/test_console --host 127.0.0.1 --port "$PORT"
