#!/usr/bin/env bash
# Deploy the GitHub version to this server (run ON the VM, in the app folder, which is a git clone).
#
#   ./scripts/deploy.sh                 pull origin/main (fast-forward only), install what changed, restart
#   ./scripts/deploy.sh --dry-run       show what would be deployed, change nothing
#   ./scripts/deploy.sh --to <commit>   deploy a given commit (e.g. the previous one, to roll back)
#
# Refuses to run when files were edited on the server (git status not clean): commit changes in the
# repo and push them instead. Each deploy is recorded in .runtime/deploys.log (time, from, to).
# Runtime files stay out of git: .env, .venv, certs/, .runtime/, node_modules, dist.
set -euo pipefail
cd "$(dirname "$0")/.."

TARGET="origin/main"
DRY=false
case "${1:-}" in
  --dry-run) DRY=true ;;
  --to) TARGET="${2:?usage: --to <commit>}" ;;
  "") ;;
  *) echo "usage: $0 [--dry-run | --to <commit>]" >&2; exit 2 ;;
esac

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Files were changed on the server; not deploying:" >&2
  git status --short --untracked-files=no >&2
  exit 1
fi

git fetch --quiet origin
FROM="$(git rev-parse --short HEAD)"
TO="$(git rev-parse --short "$TARGET")"
if [ "$FROM" = "$TO" ]; then echo "Already at $TO."; exit 0; fi

echo "Deploying $FROM -> $TO"
git log --oneline "$FROM..$TO" 2>/dev/null || true
CHANGED="$(git diff --name-only "$FROM" "$TO")"
echo "$CHANGED" | sed 's/^/  /'
$DRY && { echo "(dry run: nothing changed)"; exit 0; }

if [ "$TARGET" = "origin/main" ]; then
  git merge --ff-only --quiet origin/main
else
  git checkout --quiet --detach "$TO"
fi

if echo "$CHANGED" | grep -qx "requirements.txt"; then
  echo "requirements.txt changed: installing Python packages"
  .venv/bin/pip install --quiet -r requirements.txt
fi
if echo "$CHANGED" | grep -qE "^apps/frontend-replit/(pnpm-lock.yaml|pnpm-workspace.yaml|package.json|.*/package.json)$"; then
  echo "Frontend packages changed: pnpm install"
  (cd apps/frontend-replit && pnpm install --frozen-lockfile)
fi

sudo systemctl restart clockwise-backend
./scripts/restart_frontend.sh </dev/null   # rebuilds, then restarts the frontend unit

for i in $(seq 1 30); do
  curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1:8443/api/concierge/quota | grep -q 200 && break
  sleep 3
done
systemctl is-active clockwise-backend clockwise-frontend
mkdir -p .runtime
echo "$(date -u +%FT%TZ) $FROM -> $TO" >> .runtime/deploys.log
echo "Deployed $TO. Roll back with: ./scripts/deploy.sh --to $FROM"
