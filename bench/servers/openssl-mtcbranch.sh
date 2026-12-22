#!/usr/bin/env bash
# openssl s_server from OpenSSL's feature/merkle-tree-certificates branch (built by the workflow's openssl job).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
O="$OPENSSL_MTC/bin/openssl"

case "${1:-}" in
  meta) echo '{"name":"OpenSSL s_server, MTC branch","homepage":"https://github.com/openssl/openssl/tree/feature/merkle-tree-certificates","kind":"server"}' ;;
  install) "$O" version && echo "$("$O" version | cut -d' ' -f2) (feature/merkle-tree-certificates ${OPENSSL_MTC_REF:0:7})" ;;
  variants) echo "default" ;;
  start)
    port="$3" crt="$4" key="$5"
    setsid -f "$O" s_server -accept "$port" -cert "$crt" -key "$key" -www >"$WORK/s_server-mtc-$port.log" 2>&1 </dev/null
    wait_port "$port" || { cat "$WORK/s_server-mtc-$port.log"; exit 1; }
    ;;
  stop) pkill -f "s_server -accept $3 " 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
