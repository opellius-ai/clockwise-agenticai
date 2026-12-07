#!/usr/bin/env bash
set -euo pipefail

ENV_FILE="${ENV_FILE:-.env}"
CERT_DIR="${CERT_DIR:-certs/local}"
CERT_FILE="${CERT_FILE:-$CERT_DIR/clockwise-local.crt}"
KEY_FILE="${KEY_FILE:-$CERT_DIR/clockwise-local.key}"
DAYS="${DAYS:-825}"

usage() {
  cat <<'EOF'
Usage:
  scripts/generate_local_https_cert.sh

Generates a local self-signed HTTPS certificate for localhost and 127.0.0.1,
then writes the required API/frontend TLS variables to .env.

Environment overrides:
  ENV_FILE   Default: .env
  CERT_DIR   Default: certs/local
  CERT_FILE  Default: certs/local/clockwise-local.crt
  KEY_FILE   Default: certs/local/clockwise-local.key
  DAYS       Default: 825

Generated .env keys:
  SSL_CERTFILE
  SSL_KEYFILE
  HTTPS_CERT_PATH
  HTTPS_KEY_PATH
  API_PROXY_TARGET=https://127.0.0.1:${API_PORT:-8443}
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" || "${1:-}" == "help" ]]; then
  usage
  exit 0
fi

if [[ $# -gt 0 ]]; then
  echo "Unknown option: $1" >&2
  usage >&2
  exit 2
fi

if ! command -v openssl >/dev/null 2>&1; then
  echo "openssl is required to generate local HTTPS certificates." >&2
  exit 1
fi

mkdir -p "$CERT_DIR"

openssl req \
  -x509 \
  -newkey rsa:4096 \
  -sha256 \
  -days "$DAYS" \
  -nodes \
  -keyout "$KEY_FILE" \
  -out "$CERT_FILE" \
  -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

chmod 600 "$KEY_FILE" 2>/dev/null || true
chmod 644 "$CERT_FILE" 2>/dev/null || true

touch "$ENV_FILE"
chmod 600 "$ENV_FILE" 2>/dev/null || true

existing_api_port=""
if [[ -f "$ENV_FILE" ]]; then
  existing_api_port="$(grep -E "^API_PORT=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- || true)"
fi
api_port="${API_PORT:-${existing_api_port:-8443}}"

set_env_value() {
  local key="$1"
  local value="$2"
  local tmp_file
  tmp_file="$(mktemp)"
  if grep -qE "^${key}=" "$ENV_FILE"; then
    awk -v key="$key" -v value="$value" '
      $0 ~ "^" key "=" { print key "=" value; next }
      { print }
    ' "$ENV_FILE" > "$tmp_file"
    mv "$tmp_file" "$ENV_FILE"
  else
    rm -f "$tmp_file"
    printf '%s=%s\n' "$key" "$value" >> "$ENV_FILE"
  fi
}

set_env_value "SSL_CERTFILE" "$CERT_FILE"
set_env_value "SSL_KEYFILE" "$KEY_FILE"
set_env_value "HTTPS_CERT_PATH" "$CERT_FILE"
set_env_value "HTTPS_KEY_PATH" "$KEY_FILE"
set_env_value "API_PROXY_TARGET" "https://127.0.0.1:${api_port}"
set_env_value "API_CA_BUNDLE" "$CERT_FILE"
set_env_value "BACKEND_SSL_CERT_FILE" "$CERT_FILE"
set_env_value "BACKEND_SSL_KEY_FILE" "$KEY_FILE"
set_env_value "FRONTEND_SSL_CERT_FILE" "$CERT_FILE"
set_env_value "FRONTEND_SSL_KEY_FILE" "$KEY_FILE"
set_env_value "FASTMCP_SSL_CERT_FILE" "$CERT_FILE"
set_env_value "FASTMCP_SSL_KEY_FILE" "$KEY_FILE"

echo "Generated local HTTPS certificate:"
echo "  certificate: $CERT_FILE"
echo "  private key: $KEY_FILE"
echo "Updated $ENV_FILE with API and frontend HTTPS paths."
echo
echo "Your browser may warn because this is self-signed. Trust the certificate locally if you want a warning-free development experience."
