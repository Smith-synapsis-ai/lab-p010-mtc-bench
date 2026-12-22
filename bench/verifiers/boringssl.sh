#!/usr/bin/env bash
# BoringSSL at a pinned commit of its main branch. Not the last tag (0.20261208.0): that one does not offer ML-DSA
# in the TLS handshake unless the program asks for it, so a server with an ML-DSA-44 MTC answers "handshake failure"
# (bench run 51023064698). Two programs from the same build:
#   - `bssl client -root-certs <ca>`: BoringSSL's own command line. It checks the chain but has no host name option,
#     so its result is printed for information only.
#   - src/mtcclient.cc: a small client on BoringSSL's API that checks chain and host name. It decides the exit code.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
DATE=2026-12-21
COMMIT=44fd7610cb31e1be32736ed9028073f446cc6976
S="$WORK/boringssl"

case "${1:-}" in
  meta) echo '{"name":"BoringSSL","homepage":"https://boringssl.googlesource.com/boringssl/","kind":"verifier"}' ;;
  install)
    set -e
    [ -x "$WORK/bin/mtcclient" ] && { echo "main ${COMMIT:0:7} ($DATE)"; exit 0; }   # built for boringssl-libpki
    command -v ninja >/dev/null || sudo apt-get install -y -q ninja-build >/dev/null
    git init -q "$S" && cd "$S"
    git fetch -q --depth 1 https://github.com/google/boringssl "$COMMIT" && git checkout -q FETCH_HEAD
    cmake -GNinja -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF >/dev/null
    ninja -C build bssl pki ssl crypto | tail -n 1
    cp build/bssl "$WORK/bin/bssl"
    c++ -std=c++17 -O1 -I "$S" -I "$S/include" "$BENCH/verifiers/src/mtcclient.cc" -o "$WORK/bin/mtcclient" \
      build/libpki.a build/libssl.a build/libcrypto.a -lpthread
    echo "main ${COMMIT:0:7} ($DATE)"
    ;;
  verify)
    port="$2" name="$3" ca="$4"
    echo "bssl client -root-certs (chain only, no host name check):"
    printf 'GET / HTTP/1.0\r\n\r\n' | timeout 15 "$WORK/bin/bssl" client -connect "localhost:$port" -server-name "$name" \
      -root-certs "$ca" 2>&1 | grep -a -E '^(Connected|Error|  (Version|Signature algorithm|Cert issuer))|:error:'
    echo "BoringSSL API client (chain and host name):"
    "$WORK/bin/mtcclient" localhost "$port" "$name" "$ca" || exit 1
    # Control: the same server under another name must be refused.
    if "$WORK/bin/mtcclient" localhost "$port" "wrong.$name" "$ca" >/dev/null 2>&1; then
      echo "bench fault: the client accepted a wrong host name"; exit 3
    fi
    echo "control: wrong host name refused"
    ;;
  *) usage_error "${1:-}" ;;
esac
