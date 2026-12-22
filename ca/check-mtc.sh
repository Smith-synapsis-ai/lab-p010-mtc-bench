#!/usr/bin/env bash
# Exit 0 if the first certificate in a PEM file is a Merkle Tree Certificate: its signature algorithm is id-alg-mtcProof
# (OID 1.3.6.1.5.5.7.6.67 in draft-ietf-plants-merkle-tree-certs-07). It checks the form, not the proof.
# usage: check-mtc.sh <certificate.pem>
set -euo pipefail
alg="$(openssl x509 -in "${1:?usage: check-mtc.sh <certificate.pem>}" -noout -text 2>/dev/null | awk '/Signature Algorithm/ { sub(/.*Signature Algorithm: */, ""); print; exit }')"
case "$alg" in
  1.3.6.1.5.5.7.6.67|"MTC Proof") echo "$1 is a Merkle Tree Certificate (signature algorithm: $alg)" ;;
  *) echo "$1 is not a Merkle Tree Certificate (signature algorithm: ${alg:-unreadable})" >&2; exit 1 ;;
esac
