#!/usr/bin/env bash
# Put HTTPS in front of the plain-HTTP test CA (lego refuses http:// directories).
# The front uses a throwaway ECDSA CA made here and trusted only by this runner.
# usage: tls-front.sh <upstream host:port>   -> https://localhost:14443
set -euo pipefail
W="${WORK:?}/front"; mkdir -p "$W"; cd "$W"
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-384 -nodes -keyout ca.key -out ca.pem -days 2 -subj "/CN=bench front CA" -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null
openssl req -x509 -CA ca.pem -CAkey ca.key -newkey ec -pkeyopt ec_paramgen_curve:P-384 -nodes -keyout front.key -out front.pem \
  -days 2 -subj "/CN=localhost" -addext "subjectAltName=DNS:localhost" -addext "basicConstraints=critical,CA:FALSE" -addext "keyUsage=critical,digitalSignature" 2>/dev/null
sudo cp ca.pem /usr/local/share/ca-certificates/bench-front.crt
sudo update-ca-certificates >/dev/null
cat >front.conf <<C
pid $W/nginx.pid;
error_log $W/nginx.err;
events {}
http { access_log off; server { listen 14443 ssl; server_name localhost;
  ssl_certificate $W/front.pem; ssl_certificate_key $W/front.key;
  location / { proxy_pass http://$1; proxy_set_header Host \$http_host; proxy_set_header X-Forwarded-Proto https; } } }
C
sudo nginx -c "$W/front.conf"
timeout 20 sh -c 'until curl -sSf https://localhost:14443/directory; do sleep 1; done'
