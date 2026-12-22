#!/usr/bin/env bash
# nginx from the Ubuntu archive, built against the distro OpenSSL.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

conf() { echo "$WORK/nginx-$1-$2.conf"; }

case "${1:-}" in
  meta) echo '{"name":"nginx","homepage":"https://nginx.org/","kind":"server"}' ;;
  install)
    command -v nginx >/dev/null || sudo apt-get install -y -q nginx >/dev/null
    sudo systemctl stop nginx 2>/dev/null || true
    nginx -V 2>&1 | head -n 2
    echo "$(nginx -v 2>&1 | sed 's|.*nginx/||') with $(openssl version | cut -d' ' -f1-2)"
    ;;
  variants) echo "default seclevel0" ;;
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
    sudo nginx -c "$c" || { sudo cat "$c.err" 2>/dev/null; exit 1; }
    wait_port "$port" || { echo "nginx is not listening on $port"; sudo cat "$c.err" 2>/dev/null; exit 1; }
    ;;
  stop) sudo nginx -c "$(conf "$2" "$3")" -s stop 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
