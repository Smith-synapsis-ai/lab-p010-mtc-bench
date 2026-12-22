#!/usr/bin/env bash
# uacme's development branch at its commit "Add ML-DSA key support" (15 Dec 2026, after release 1.8.1).
set -uo pipefail
export UACME_ID=uacme-git UACME_NAME="uacme (git)" UACME_KEYTYPE=MLDSA44
export UACME_COMMIT=1876c4a6d2f796dcbc76f022e075c68fb708afe5 UACME_LABEL="1.8.1+git (1876c4a)"
exec "$(dirname "$0")/uacme.sh" "$@"
