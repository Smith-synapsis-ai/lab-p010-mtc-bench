#!/usr/bin/env bash
# openssl s_client from the Ubuntu archive (OpenSSL 3.5), trusting only the MTC CA certificate.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

case "${1:-}" in
  meta) echo '{"name":"OpenSSL s_client (Ubuntu)","homepage":"https://www.openssl.org/","kind":"verifier"}' ;;
  install) openssl version | cut -d' ' -f2 ;;
  verify)
    port="$2" name="$3" ca="$4"
    openssl s_client -connect "localhost:$port" -servername "$name" -verify_hostname "$name" \
      -CAfile "$ca" -verify_return_error </dev/null
    ;;
  *) usage_error "${1:-}" ;;
esac
