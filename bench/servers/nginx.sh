#!/usr/bin/env bash
# nginx from the Ubuntu archive, built against the distro OpenSSL (3.5.5 on Ubuntu 26.04).
# Variant docker-image: the official nginx image (Debian 13), whose OpenSSL is newer than 3.5.8, the release that
# dropped the check behind "ca md too weak" (openssl/openssl#31195, PR #31271).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

NGINX_IMAGE="${NGINX_IMAGE:-nginx:1.30.9-trixie@sha256:3365b0811db5367912f2591c660ec6b4ec3795f3a9e02f675104d1bd25bbb652}"
conf() { echo "$WORK/nginx-$1-$2.conf"; }

case "${1:-}" in
  meta) echo '{"name":"nginx","homepage":"https://nginx.org/","kind":"server"}' ;;
  install)
    command -v nginx >/dev/null || sudo apt-get install -y -q nginx >/dev/null
    sudo systemctl stop nginx 2>/dev/null || true
    docker pull -q "$NGINX_IMAGE" || echo "docker image not pulled: the docker-image variant will fail"
    nginx -V 2>&1 | head -n 2
    echo "$(nginx -v 2>&1 | sed 's|.*nginx/||') with $(openssl version | cut -d' ' -f1-2)"
    ;;
  variants) echo "default seclevel0 docker-image" ;;
  start)
    variant="$2" port="$3" crt="$4" key="$5" name="$6"
    c="$(conf "$variant" "$port")"; extra=""
    [ "$variant" = seclevel0 ] && extra="ssl_ciphers DEFAULT:@SECLEVEL=0;"
    cat >"$c" <<C
pid $c.pid;
error_log $c.err;
events {}
http { access_log off; server { listen $port ssl; server_name $name; ssl_certificate $crt; ssl_certificate_key $key; $extra
  location / { return 200 "ok\n"; } } }
C
    echo "# variant $variant: ${extra:-distro defaults}"
    if [ "$variant" = docker-image ]; then
      docker run --rm "$NGINX_IMAGE" sh -c 'nginx -V 2>&1 | head -n 3; dpkg-query -W libssl3t64'
      docker run -d --name "nginx-mtc-$port" --network host -v "$WORK:$WORK" "$NGINX_IMAGE" nginx -c "$c" -g "daemon off;" >/dev/null || exit 1
      wait_port "$port" || { docker logs "nginx-mtc-$port"; sudo cat "$c.err" 2>/dev/null; exit 1; }
      exit 0
    fi
    sudo nginx -c "$c" || { sudo cat "$c.err" 2>/dev/null; exit 1; }
    wait_port "$port" || { echo "nginx is not listening on $port"; sudo cat "$c.err" 2>/dev/null; exit 1; }
    ;;
  stop) [ "$2" = docker-image ] && { docker rm -f "nginx-mtc-$3" >/dev/null 2>&1; exit 0; }
    sudo nginx -c "$(conf "$2" "$3")" -s stop 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
