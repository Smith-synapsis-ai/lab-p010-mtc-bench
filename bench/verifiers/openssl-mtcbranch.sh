#!/usr/bin/env bash
# openssl s_client from OpenSSL's feature/merkle-tree-certificates branch, trusting only the MTC CA (-mtc_cas).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
O="$OPENSSL_MTC/bin/openssl"

case "${1:-}" in
  meta) echo '{"name":"OpenSSL s_client, MTC branch","homepage":"https://github.com/openssl/openssl/tree/feature/merkle-tree-certificates","kind":"verifier"}' ;;
  install) "$O" version && echo "$("$O" version | cut -d' ' -f2) (feature/merkle-tree-certificates ${OPENSSL_MTC_REF:0:7})" ;;
  verify)
    port="$2" name="$3" ca="$4"
    "$O" s_client -connect "localhost:$port" -servername "$name" -verify_hostname "$name" \
      -mtc_cas "$ca" -verify_return_error </dev/null
    ;;
  *) usage_error "${1:-}" ;;
esac
