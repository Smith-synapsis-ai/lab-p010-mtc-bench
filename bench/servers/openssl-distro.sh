#!/usr/bin/env bash
# openssl s_server from the Ubuntu archive (OpenSSL 3.5).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

case "${1:-}" in
  meta) echo '{"name":"OpenSSL s_server (Ubuntu)","homepage":"https://www.openssl.org/","kind":"server"}' ;;
  install) openssl version | cut -d' ' -f2 ;;
  variants) echo "default seclevel0" ;;
  start)
    variant="$2" port="$3" crt="$4" key="$5"
    extra=(); [ "$variant" = seclevel0 ] && extra=(-cipher 'DEFAULT:@SECLEVEL=0')
    setsid -f openssl s_server -accept "$port" -cert "$crt" -key "$key" -www "${extra[@]}" >"$WORK/s_server-distro-$port.log" 2>&1 </dev/null
    sleep 1
    wait_port "$port" || { cat "$WORK/s_server-distro-$port.log"; exit 1; }
    ;;
  stop) pkill -f "s_server -accept $3 " 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
