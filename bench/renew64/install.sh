#!/usr/bin/env bash
# Installs every client of combos.py: pinned releases on the test machine, and each distribution's own packages in a
# container of that distribution. Runs before the clock moves (afterwards no public web site has a valid certificate).
# usage: install.sh vm | distros
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; BENCH="$(dirname "$HERE")"; export BENCH
. "$BENCH/lib.sh"
v() { python3 -I -c "import runpy,sys; print(runpy.run_path(sys.argv[1])[sys.argv[2]])" "$HERE/combos.py" "$1"; }
gh=https://github.com
cd "$WORK"

release() {   # release <url base> <archive> <checksums file> <sha tool> <file in archive> <target>
  local d; d="$(mktemp -d)"
  curl -sSfL -o "$d/$2" "$1/$2"; curl -sSfL -o "$d/sums" "$1/$3"
  (cd "$d" && grep -E "[ /*]$2\$" sums | sed -E "s#[ *]+\.?/?($2)\$#  \1#" | "$4" -c - && tar -xzf "$2" "$5")
  mv "$d/$5" "$WORK/$6"; chmod +x "$WORK/$6"; rm -rf "$d"
}

case "${1:-}" in
  vm)
    python3 -m venv certbot && certbot/bin/pip -q install "certbot==$(v CERTBOT)" && certbot/bin/certbot --version
    release "$gh/go-acme/lego/releases/download/v$(v LEGO5)" "lego_v$(v LEGO5)_linux_amd64.tar.gz" "lego_$(v LEGO5)_checksums.txt" sha256sum lego lego5
    release "$gh/go-acme/lego/releases/download/v$(v LEGO4)" "lego_v$(v LEGO4)_linux_amd64.tar.gz" "lego_$(v LEGO4)_checksums.txt" sha256sum lego lego4
    release "$gh/caddyserver/caddy/releases/download/v$(v CADDY)" "caddy_$(v CADDY)_linux_amd64.tar.gz" "caddy_$(v CADDY)_checksums.txt" sha512sum caddy caddy
    release "$gh/traefik/traefik/releases/download/v$(v TRAEFIK)" "traefik_v$(v TRAEFIK)_linux_amd64.tar.gz" "traefik_v$(v TRAEFIK)_checksums.txt" sha256sum traefik traefik
    git -c advice.detachedHead=false clone -q --depth 1 -b "v$(v ACMESH)" $gh/acmesh-official/acme.sh acmesh-new
    git -c advice.detachedHead=false clone -q --depth 1 -b "$(v ACMESH_OLD)" $gh/acmesh-official/acme.sh acmesh-old
    git -c advice.detachedHead=false clone -q --depth 1 -b "v$(v DEHYDRATED)" $gh/dehydrated-io/dehydrated dehydrated
    git -c advice.detachedHead=false clone -q --depth 1 -b "v$(v GETSSL)" $gh/srvrco/getssl getssl-new
    git -c advice.detachedHead=false clone -q --depth 1 -b "v$(v GETSSL_OLD)" $gh/srvrco/getssl getssl-old
    git -c advice.detachedHead=false clone -q --depth 1 -b "v$(v UACME)" $gh/ndilieto/uacme uacme
    (cd uacme && { [ -x ./configure ] || autoreconf -fi; } && ./configure --with-openssl --disable-docs --without-ualpn >/dev/null && make >/dev/null && chmod +x uacme.sh)
    for x in lego5 lego4 caddy traefik; do ./$x --version 2>/dev/null || ./$x version; done
    ;;
  distros)
    python3 -I -c "import runpy,sys
for k, (image, pkgs, _) in runpy.run_path(sys.argv[1])['DISTROS'].items(): print(k, image, *pkgs.split())" "$HERE/combos.py" |
    while read -r name image pkgs; do
      docker run -d --name "$name" --network host -v "$WORK:$WORK" \
        -v /usr/local/share/ca-certificates/bench-front.crt:/usr/local/share/ca-certificates/bench-front.crt:ro \
        -e REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt -e DEBIAN_FRONTEND=noninteractive "$image" sleep infinity </dev/null
      docker exec "$name" sh -c "apt-get update -q >/dev/null && apt-get install -y -q ca-certificates curl openssl procps $pkgs >/dev/null 2>&1; update-ca-certificates >/dev/null; . /etc/os-release; echo \"\$PRETTY_NAME\"; dpkg-query -W -f '\${Package} \${Version}\n' $pkgs" </dev/null
    done
    ;;
  *) usage_error "${1:-}" ;;
esac
