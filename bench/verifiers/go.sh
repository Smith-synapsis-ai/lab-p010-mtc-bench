#!/usr/bin/env bash
# Go's crypto/tls (the Go version set up by the workflow), through tools/goclient.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

case "${1:-}" in
  meta) echo '{"name":"Go crypto/tls","homepage":"https://pkg.go.dev/crypto/tls","kind":"verifier"}' ;;
  install)
    set -e
    ( cd "$BENCH/../tools/goclient" && go build -o "$WORK/bin/goclient" . )
    go version | awk '{print $3}' | sed 's/^go//'
    ;;
  verify) "$WORK/bin/goclient" "localhost:$2" "$3" "$4" ;;
  *) usage_error "${1:-}" ;;
esac
