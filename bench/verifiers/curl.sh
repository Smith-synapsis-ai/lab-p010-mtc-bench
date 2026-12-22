#!/usr/bin/env bash
# curl from the Ubuntu archive (built on the distro OpenSSL), trusting only the MTC CA certificate.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

case "${1:-}" in
  meta) echo '{"name":"curl","homepage":"https://curl.se/","kind":"verifier"}' ;;
  install) curl --version | head -n 1 && curl --version | head -n 1 | awk '{print $2}' ;;
  verify)
    port="$2" name="$3" ca="$4"
    curl -sS -v --max-time 20 --cacert "$ca" --connect-to "$name:443:localhost:$port" "https://$name/" -o /dev/null
    ;;
  *) usage_error "${1:-}" ;;
esac
