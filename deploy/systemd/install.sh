#!/usr/bin/env bash
# Install the Clockwise systemd units on the VM and hand the running apps over
# to systemd. Run from the repo root on the VM: sudo ./deploy/systemd/install.sh
#
# Stops any manually started backend/frontend first (via the pid files and
# ports), so expect a few seconds of downtime per app.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
UNITS=(clockwise-backend clockwise-frontend)

if [[ $EUID -ne 0 ]]; then
  echo "Run with sudo." >&2
  exit 1
fi

for unit in "${UNITS[@]}"; do
  install -m 0644 "$ROOT_DIR/deploy/systemd/$unit.service" "/etc/systemd/system/$unit.service"
done
systemctl daemon-reload

# Stop the manually started processes. CLOCKWISE_NO_SYSTEMD makes the stop
# scripts act on pid files and ports instead of delegating to systemd.
sudo -u ubuntu env CLOCKWISE_NO_SYSTEMD=1 "$ROOT_DIR/scripts/stop_backend.sh" || true
sudo -u ubuntu env CLOCKWISE_NO_SYSTEMD=1 "$ROOT_DIR/scripts/stop_frontend.sh" || true
sleep 2

for unit in "${UNITS[@]}"; do
  systemctl enable --now "$unit"
done
systemctl --no-pager --lines=0 status "${UNITS[@]}" || true
