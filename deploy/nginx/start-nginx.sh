#!/bin/sh
set -eu

if [ -z "${DOMAIN:-}" ]; then
  echo "ERROR: DOMAIN is required. Please set DOMAIN in .env."
  exit 1
fi

CERT_DIR="/etc/letsencrypt/live/${DOMAIN}"
FULLCHAIN="${CERT_DIR}/fullchain.pem"
PRIVKEY="${CERT_DIR}/privkey.pem"

if [ -f "${FULLCHAIN}" ] && [ -f "${PRIVKEY}" ]; then
  echo "Using HTTPS config for ${DOMAIN}"
  envsubst '${DOMAIN}' < /etc/nginx/templates/https.conf.template > /etc/nginx/conf.d/default.conf
else
  echo "Certificate not found for ${DOMAIN}, using HTTP config temporarily"
  envsubst '${DOMAIN}' < /etc/nginx/templates/http.conf.template > /etc/nginx/conf.d/default.conf
fi

nginx -g 'daemon off;'
