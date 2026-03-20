#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -f .env ]]; then
  echo ".env not found. Creating from .env.example ..."
  cp .env.example .env
  echo "Please edit .env and set DOMAIN / EMAIL, then rerun this script."
  exit 1
fi

# shellcheck disable=SC1091
source .env

: "${DOMAIN:?DOMAIN is required in .env}"
: "${EMAIL:?EMAIL is required in .env}"

echo "Step 1/3: Start app + nginx (HTTP mode first if no cert exists)"
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build fileforge nginx

echo "Step 2/3: Request Let's Encrypt certificate for ${DOMAIN}"
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm certbot \
  certonly --webroot -w /var/www/certbot \
  -d "${DOMAIN}" \
  --email "${EMAIL}" \
  --agree-tos \
  --no-eff-email

echo "Step 3/3: Reload nginx with HTTPS config"
docker compose -f docker-compose.yml -f docker-compose.prod.yml restart nginx

echo "Done. Please visit: https://${DOMAIN}"
