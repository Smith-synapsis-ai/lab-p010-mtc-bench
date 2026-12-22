#!/usr/bin/env bash
# rustls through xh, an HTTP client whose official binary is built on rustls; trusts the MTC CA certificate (--verify).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
VERSION=0.26.3
SHA256=cbbf53bd76007d57d95e4bed8ba7fb3b7fcec22af4bdfc1ff119cd5de351e74f

case "${1:-}" in
  meta) echo '{"name":"rustls (through xh)","homepage":"https://github.com/rustls/rustls","kind":"verifier"}' ;;
  install)
    set -e
    d="$WORK/xh"; mkdir -p "$d"
    curl -fsSL -o "$d.tar.gz" "https://github.com/ducaale/xh/releases/download/v$VERSION/xh-v$VERSION-x86_64-unknown-linux-musl.tar.gz"
    echo "$SHA256  $d.tar.gz" | sha256sum -c -
    tar -xzf "$d.tar.gz" -C "$d" --strip-components=1
    "$d/xh" --version
    # The rustls version is in the source paths that the compiler left in the binary (.../rustls-0.23.46/src/...).
    rustls="$(LC_ALL=C grep -aoE '/rustls-[0-9]+\.[0-9]+\.[0-9]+/src/' "$d/xh" | sort -u || true)"
    [[ "$rustls" =~ ^/rustls-([0-9.]+)/src/$ ]] || { echo "bench: expected one rustls version in the xh binary, found: ${rustls:-none}"; exit 1; }
    echo "${BASH_REMATCH[1]} (xh $VERSION)"
    ;;
  verify)
    port="$2" name="$3" ca="$4"
    "$WORK/xh/xh" --ignore-stdin --timeout 20 --verify "$ca" --resolve "$name:127.0.0.1" --headers GET "https://$name:$port/"
    ;;
  *) usage_error "${1:-}" ;;
esac
