#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# When the systemd unit is installed (VM), systemd owns the process: delegate.
# CLOCKWISE_NO_SYSTEMD=1 forces the manual path (used by deploy/systemd/install.sh).
if [[ -z "${CLOCKWISE_NO_SYSTEMD:-}" ]] && command -v systemctl >/dev/null 2>&1 \
   && systemctl cat clockwise-frontend.service >/dev/null 2>&1; then
  exec "$ROOT_DIR/scripts/start_frontend.sh"
fi

"$ROOT_DIR/scripts/stop_frontend.sh"
"$ROOT_DIR/scripts/start_frontend.sh"
