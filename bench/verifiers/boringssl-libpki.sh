#!/usr/bin/env bash
# BoringSSL's libpki, the certificate path builder Chrome uses, through src/mtcclient.cc (chain and host name).
# Not Chrome itself: Chrome adds its own root store and cosigner policy on top. Same build as boringssl.sh.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

case "${1:-}" in
  meta) echo '{"name":"BoringSSL libpki (the library behind Chrome'"'"'s verifier)","homepage":"https://boringssl.googlesource.com/boringssl/+/refs/heads/main/pki/","kind":"verifier"}' ;;
  install) "$BENCH/verifiers/boringssl.sh" install ;;
  verify)
    "$WORK/bin/mtcclient" --pki localhost "$2" "$3" "$4" || exit 1
    # Control: the same server under another name must be refused.
    if "$WORK/bin/mtcclient" --pki localhost "$2" "wrong.$3" "$4" >/dev/null 2>&1; then
      echo "bench fault: the client accepted a wrong host name"; exit 3
    fi
    echo "control: wrong host name refused"
    ;;
  *) usage_error "${1:-}" ;;
esac
