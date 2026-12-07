#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${ENV_FILE:-.env}"
KEY_NAME="FRONTEND_API_KEY"
VITE_KEY_NAME="INTERNAL_SERVICE_API_KEY"
EXPIRES_AT_NAME="FRONTEND_API_KEY_EXPIRES_AT"
ROTATE="false"
PRINT_VALUE="false"
EXPIRES_AT=""

usage() {
  cat <<'EOF'
Usage:
  scripts/manage_frontend_api_key.sh [--rotate] [--print] [--expires-at ISO_DATETIME]

Creates or rotates the shared API key used between the React frontend and the
FastAPI backend. The key is stored in .env by default.

Options:
  --rotate      Replace an existing key with a new one.
  --print       Print the generated/existing value. Avoid this on shared screens.
  --expires-at  Set the legacy key expiration datetime, for example:
                2026-12-31T23:59:59+00:00
  -h, --help    Show this help.

Environment overrides:
  ENV_FILE      Default: .env

Strategy:
  - Generate a high-entropy local secret with Python secrets.token_urlsafe(48).
  - Store it only in .env, which is gitignored.
  - Store both FRONTEND_API_KEY for FastAPI/scripts and
    INTERNAL_SERVICE_API_KEY for Vite/browser builds.
  - Store FRONTEND_API_KEY_EXPIRES_AT when --expires-at is provided.
  - Rotate with --rotate when the key may have been exposed.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --rotate)
      ROTATE="true"
      shift
      ;;
    --print)
      PRINT_VALUE="true"
      shift
      ;;
    --expires-at)
      EXPIRES_AT="${2:-}"
      if [[ -z "$EXPIRES_AT" ]]; then
        echo "--expires-at requires an ISO datetime value." >&2
        exit 2
      fi
      shift 2
      ;;
    --expires-at=*)
      EXPIRES_AT="${1#*=}"
      shift
      ;;
    -h|--help|help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PYTHON_BIN="python"
else
  echo "python3 is required to generate a secure API key." >&2
  exit 1
fi

if [[ -n "$EXPIRES_AT" ]]; then
  if ! "$PYTHON_BIN" - "$EXPIRES_AT" <<'PY'
from datetime import datetime
import sys

value = sys.argv[1].replace("Z", "+00:00")
try:
    parsed = datetime.fromisoformat(value)
except ValueError:
    raise SystemExit(1)
if parsed.tzinfo is None:
    raise SystemExit(1)
PY
  then
    echo "Invalid --expires-at value. Use a timezone-aware ISO datetime, e.g. 2026-12-31T23:59:59+00:00." >&2
    exit 2
  fi
fi

existing=""
if [[ -f "$ENV_FILE" ]]; then
  existing="$(grep -E "^${KEY_NAME}=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- || true)"
fi

upsert_env_value() {
  local key="$1"
  local value="$2"
  local tmp_file
  touch "$ENV_FILE"
  chmod 600 "$ENV_FILE" 2>/dev/null || true
  if grep -qE "^${key}=" "$ENV_FILE"; then
    tmp_file="$(mktemp)"
    awk -v key="$key" -v value="$value" '
      BEGIN { replaced = 0 }
      $0 ~ "^" key "=" {
        if (!replaced) {
          print key "=" value
          replaced = 1
        }
        next
      }
      { print }
      END {
        if (!replaced) print key "=" value
      }
    ' "$ENV_FILE" > "$tmp_file"
    mv "$tmp_file" "$ENV_FILE"
  else
    {
      if [[ -s "$ENV_FILE" ]]; then
        printf '\n'
      fi
      printf '%s=%s\n' "$key" "$value"
    } >> "$ENV_FILE"
  fi
}

if [[ -n "$existing" && "$ROTATE" != "true" ]]; then
  upsert_env_value "$VITE_KEY_NAME" "$existing"
  if [[ -n "$EXPIRES_AT" ]]; then
    upsert_env_value "$EXPIRES_AT_NAME" "$EXPIRES_AT"
  fi
  echo "$KEY_NAME already exists in $ENV_FILE."
  echo "$VITE_KEY_NAME synchronized in $ENV_FILE."
  if [[ -n "$EXPIRES_AT" ]]; then
    echo "$EXPIRES_AT_NAME set to $EXPIRES_AT in $ENV_FILE."
  fi
  if [[ "$PRINT_VALUE" == "true" ]]; then
    echo "$existing"
  fi
  exit 0
fi

new_key="$(
  "$PYTHON_BIN" - <<'PY'
import secrets
print(secrets.token_urlsafe(48))
PY
)"

upsert_env_value "$KEY_NAME" "$new_key"
upsert_env_value "$VITE_KEY_NAME" "$new_key"
if [[ -n "$EXPIRES_AT" ]]; then
  upsert_env_value "$EXPIRES_AT_NAME" "$EXPIRES_AT"
fi

if [[ "$ROTATE" == "true" && -n "$existing" ]]; then
  echo "$KEY_NAME and $VITE_KEY_NAME rotated in $ENV_FILE."
else
  echo "$KEY_NAME and $VITE_KEY_NAME created in $ENV_FILE."
fi
if [[ -n "$EXPIRES_AT" ]]; then
  echo "$EXPIRES_AT_NAME set to $EXPIRES_AT in $ENV_FILE."
fi

if [[ "$PRINT_VALUE" == "true" ]]; then
  echo "$new_key"
else
  echo "Stored securely in $ENV_FILE. Use --print only if you need to inspect it."
fi
