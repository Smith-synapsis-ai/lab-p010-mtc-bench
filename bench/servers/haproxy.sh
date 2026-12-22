#!/usr/bin/env bash
# HAProxy from the Ubuntu archive, built against the distro OpenSSL.
# HAProxy loads the certificate before it applies the cipher string, so its knob is the global `ssl-security-level`;
# the variant ciphers-seclevel0 shows what the cipher string (the nginx and Apache workaround) does here.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

base() { echo "$WORK/haproxy-$1-$2"; }

case "${1:-}" in
  meta) echo '{"name":"HAProxy","homepage":"https://www.haproxy.org/","kind":"server"}' ;;
  install)
    if ! command -v haproxy >/dev/null; then
      sudo ln -sf /dev/null /etc/systemd/system/haproxy.service
      sudo apt-get install -y -q haproxy >/dev/null || exit 1
    fi
    haproxy -vv | grep -iE '^HAProxy version|OpenSSL'
    echo "$(haproxy -v | sed -n 's/^HAProxy version \([0-9.]*\).*/\1/p') with $(openssl version | cut -d' ' -f1-2)"
    ;;
  variants) echo "default seclevel0 ciphers-seclevel0" ;;
  start)
    variant="$2" port="$3" crt="$4" key="$5"
    b="$(base "$variant" "$port")"; extra=""
    [ "$variant" = seclevel0 ] && extra="ssl-security-level 0"
    [ "$variant" = ciphers-seclevel0 ] && extra="ssl-default-bind-ciphers DEFAULT:@SECLEVEL=0"
    ( umask 077; cat "$crt" "$key" >"$b.pem" )   # HAProxy wants certificate and key in one file
    cat >"$b.cfg" <<C
global
  $extra
defaults
  mode http
  timeout connect 5s
  timeout client 20s
  timeout server 20s
frontend mtc
  bind :$port ssl crt $b.pem
  http-request return status 200 content-type text/plain string "ok"
C
    echo "# variant $variant: ${extra:-distro defaults}"
    haproxy -c -f "$b.cfg" || exit 1
    haproxy -D -p "$b.pid" -f "$b.cfg" || exit 1
    wait_port "$port" || { echo "HAProxy is not listening on $port"; exit 1; }
    ;;
  stop) kill "$(cat "$(base "$2" "$3").pid" 2>/dev/null)" 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
