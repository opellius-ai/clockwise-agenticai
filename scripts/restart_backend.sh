#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# When the systemd unit is installed (VM), systemd owns the process: delegate.
# CLOCKWISE_NO_SYSTEMD=1 forces the manual path (used by deploy/systemd/install.sh).
if [[ -z "${CLOCKWISE_NO_SYSTEMD:-}" ]] && command -v systemctl >/dev/null 2>&1 \
   && systemctl cat clockwise-backend.service >/dev/null 2>&1; then
  sudo systemctl restart clockwise-backend
  echo "Status: restarted (systemd: clockwise-backend)"
  echo "Log: $ROOT_DIR/.runtime/backend.service.log"
  exit 0
fi

"$ROOT_DIR/scripts/stop_backend.sh"
"$ROOT_DIR/scripts/start_backend.sh"
