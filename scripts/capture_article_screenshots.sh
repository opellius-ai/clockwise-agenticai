#!/usr/bin/env bash
# Article screenshots from the live site (scripts/article_screenshots/capture.js).
#   ./scripts/capture_article_screenshots.sh          all five shots
#   ./scripts/capture_article_screenshots.sh 4        only shot 4
# Needs Node, Google Chrome and the Playwright package (not a dependency of this project):
#   PLAYWRIGHT_NODE_MODULES  a node_modules folder that contains playwright; default: the sibling
#                            checkout ../opellius-llm-studio/node_modules when it exists
#   CLOCKWISE_SITE_KEY       the live site's access key; default: read over ssh from the server's .env
#   DEPLOY_SSH_KEY / DEPLOY_SSH_HOST  ssh key and user@host of the server (environment or local .env)
#   OUT                      output folder (default doc/article-screenshots; not committed)
set -euo pipefail
cd "$(dirname "$0")/.."

modules="${PLAYWRIGHT_NODE_MODULES:-$(cd .. && pwd)/opellius-llm-studio/node_modules}"
if ! NODE_PATH="$modules" node -e 'require("playwright")' 2>/dev/null; then
  echo "Playwright not found: set PLAYWRIGHT_NODE_MODULES to a node_modules folder that contains it" >&2
  echo "(for example: npm install --prefix /tmp/pw playwright, then PLAYWRIGHT_NODE_MODULES=/tmp/pw/node_modules)" >&2
  exit 1
fi

envval() { [ -f .env ] && grep "^$1=" .env | tail -1 | cut -d= -f2- | sed 's/#.*//;s/["[:space:]]//g' || true; }
key="${CLOCKWISE_SITE_KEY:-}"
ssh_key="${DEPLOY_SSH_KEY:-$(envval DEPLOY_SSH_KEY)}"
ssh_host="${DEPLOY_SSH_HOST:-$(envval DEPLOY_SSH_HOST)}"
if [ -z "$key" ] && [ -n "$ssh_host" ]; then
  key=$(ssh ${ssh_key:+-i "${ssh_key/#\~/$HOME}"} "$ssh_host" \
    'cd ~/clockwise-agenticai && grep "^SITE_ACCESS_API_KEY=" .env | cut -d= -f2- | sed "s/#.*//;s/[\"[:space:]]//g"')
fi
[ -n "$key" ] || { echo "No site access key (set CLOCKWISE_SITE_KEY, or DEPLOY_SSH_HOST to read it from the server)" >&2; exit 1; }

SITE_KEY="$key" OUT="${OUT:-doc/article-screenshots}" NODE_PATH="$modules" \
  node scripts/article_screenshots/capture.js "$@"
