#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT_DIR"

echo "Renewing certificates ..."
docker compose -f docker-compose.yml -f docker-compose.prod.yml run --rm certbot \
  renew --webroot -w /var/www/certbot

echo "Reload nginx ..."
docker compose -f docker-compose.yml -f docker-compose.prod.yml restart nginx

echo "Renew done."
