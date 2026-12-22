#!/usr/bin/env bash
# Boulder (Let's Encrypt's CA software, started by bench/ca/boulder.sh, unchanged) set up like Let's Encrypt's default
# from 10 Feb 2027: the profile a client gets when it asks for nothing special ("legacy" in Boulder's test config) issues
# certificates that are valid for LIFETIME_DAYS (default 64), and a passed validation can be reused for 10 days (with
# 45-day certificates: 7 hours, as announced for 16 Feb 2028).
# In front of it: one nginx with the ACME directory on https://localhost:14443 (every request is logged) and one web root
# on port 80 for all HTTP-01 clients. This is a test set-up, not Let's Encrypt itself.
# usage: ca64.sh start      PROXIED="<domain>:<port> ..." for clients that answer HTTP-01 themselves (Caddy, Traefik)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; BENCH="$(dirname "$HERE")"; export BENCH
. "$BENCH/lib.sh"
LIFETIME_DAYS="${LIFETIME_DAYS:-64}"
[ "${1:-}" = start ] || usage_error "${1:-}"
B="$WORK/boulder"; W="$WORK/front"; WEBROOT="$WORK/webroot"

RAISE_RATE_LIMITS=true "$BENCH/ca/boulder.sh" start

python3 -I "$HERE/overlay.py" "$B" "$LIFETIME_DAYS"
(cd "$B" && git --no-pager diff -U0 -- test/config-next/ca.json test/config-next/ra.json | grep '^[+-]')
. "$BENCH/pins.env"; export BOULDER_TOOLS_TAG BOULDER_VTCOMBOSERVER_TAG BOULDER_SUNLIGHT_TAG
export COMPOSE_FILE="docker-compose.yml:docker-compose.next.yml:$BENCH/ca/boulder.override.yml"
(cd "$B" && docker compose restart boulder)
sleep 5
timeout 300 sh -c 'until curl -sf http://localhost:4001/directory >/dev/null; do sleep 2; done'
sleep 5

# The front that tls-front.sh starts has a 2-day certificate, and the clock will move by months: replace it.
sudo nginx -c "$W/front.conf" -s stop || true
sleep 1
cd "$W"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout ca.key -out ca.pem -days 900 \
  -subj "/CN=renew64 front CA" -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
openssl req -x509 -CA ca.pem -CAkey ca.key -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout front.key -out front.pem \
  -days 390 -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost" -addext "basicConstraints=critical,CA:FALSE" \
  -addext "keyUsage=critical,digitalSignature" 2>/dev/null
sudo cp ca.pem /usr/local/share/ca-certificates/bench-front.crt
sudo update-ca-certificates --fresh >/dev/null
mkdir -p "$WEBROOT/.well-known/acme-challenge"; chmod -R a+rwX "$WEBROOT"
{
  echo "pid $W/nginx64.pid;"
  echo "error_log $W/nginx64.err;"
  echo "events {}"
  echo "http {"
  echo "  server_names_hash_bucket_size 128;"
  echo "  log_format acme '\$msec|\$status|\$request_method \$uri|\$http_user_agent';"
  echo "  server { listen 14443 ssl; server_name localhost; access_log $RESULTS/acme-access.log acme;"
  echo "    ssl_certificate $W/front.pem; ssl_certificate_key $W/front.key;"
  echo "    location / { proxy_pass http://localhost:4001; proxy_set_header Host \$http_host; proxy_set_header X-Forwarded-Proto https; } }"
  echo "  server { listen 80 default_server; access_log off; root $WEBROOT; }"
  for p in ${PROXIED:-}; do
    echo "  server { listen 80; server_name ${p%%:*}; access_log off; location / { proxy_pass http://127.0.0.1:${p##*:}; proxy_set_header Host \$host; } }"
  done
  echo "}"
} >front64.conf
chmod a+rx "$WORK" "$W"
sudo nginx -c "$W/front64.conf"
for _ in $(seq 1 20); do curl -sSf https://localhost:14443/directory && exit 0; sleep 1; done
cat "$W/nginx64.err"; exit 1
