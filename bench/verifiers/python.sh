#!/usr/bin/env bash
# Python's standard ssl module (Ubuntu's python3, built on the distro OpenSSL), trusting only the MTC CA certificate.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

case "${1:-}" in
  meta) echo '{"name":"Python ssl module","homepage":"https://docs.python.org/3/library/ssl.html","kind":"verifier"}' ;;
  install) /usr/bin/python3 -I -c 'import platform, ssl; print(f"{platform.python_version()} ({ssl.OPENSSL_VERSION})")' ;;
  verify)
    /usr/bin/python3 -I - "$2" "$3" "$4" <<'PY'
import socket, ssl, sys
port, name, ca = int(sys.argv[1]), sys.argv[2], sys.argv[3]
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # verifies chain and host name; no default CAs loaded
try:
    ctx.load_verify_locations(ca)
    with socket.create_connection(("localhost", port), timeout=20) as s, ctx.wrap_socket(s, server_hostname=name) as t:
        print("verified: yes", t.version(), t.cipher()[0])
except (ssl.SSLError, OSError) as e:
    print(f"{type(e).__module__}.{type(e).__qualname__}: {e}")
    sys.exit(1)
PY
    ;;
  *) usage_error "${1:-}" ;;
esac
