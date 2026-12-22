#!/usr/bin/env bash
# gnutls-cli from the Ubuntu archive, trusting only the MTC CA certificate.
# Ubuntu's 3.8.12 fails before it looks at the certificate: it offers ML-DSA in the handshake but was built without the
# library that checks ML-DSA signatures (leancrypto), so any ML-DSA-44 server key ends the same way; a self-signed one
# did in run 51026708273 (stub in lib/nettle/pk.c, ml_dsa_verify).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

case "${1:-}" in
  meta) echo '{"name":"GnuTLS (gnutls-cli)","homepage":"https://www.gnutls.org/","kind":"verifier"}' ;;
  install)
    set -e
    sudo apt-get install -y -q gnutls-bin >/dev/null
    gnutls-cli --list 2>&1 | grep -E '^(Public Key Systems|PK-signatures|Groups)'
    ldd "$(command -v gnutls-cli)" | grep -i -E 'gnutls|leancrypto|oqs' || true
    gnutls-cli --version | head -n 1 | awk '{print $NF}'
    ;;
  verify)
    port="$2" name="$3" ca="$4"
    args=(--port "$port" --sni-hostname "$name" --verify-hostname "$name" --x509cafile "$ca" localhost)
    timeout 20 gnutls-cli "${args[@]}" </dev/null && exit 0
    echo "the same with certificate checking off (--insecure), to see whether the handshake itself works:"
    timeout 20 gnutls-cli --insecure "${args[@]}" </dev/null
    echo "exit $?"
    exit 1
    ;;
  *) usage_error "${1:-}" ;;
esac
