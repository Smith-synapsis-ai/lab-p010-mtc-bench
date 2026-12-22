#!/usr/bin/env bash
# Install the clients under test on the runner.
set -euo pipefail
W="${WORK:?}"; mkdir -p "$W/bin"
root="$(cd "$(dirname "$0")/.." && pwd)"
sudo apt-get update -q
sudo apt-get install -y -q socat nginx netcat-openbsd >/dev/null
sudo systemctl stop nginx || true
( cd "$W"
  f="lego_v${LEGO_VERSION}_linux_amd64.tar.gz"
  base="https://github.com/go-acme/lego/releases/download/v${LEGO_VERSION}"
  curl -sSfLO "$base/$f"; curl -sSfLO "$base/lego_${LEGO_VERSION}_checksums.txt"
  grep " $f\$" "lego_${LEGO_VERSION}_checksums.txt" | sha256sum -c -
  tar -xzf "$f" -C bin lego
  git clone -q https://github.com/acmesh-official/acme.sh; git -C acme.sh checkout -q "$ACMESH_REF"
  python3 -m venv certbot && certbot/bin/pip -q install certbot )
( cd "$root/tools/goclient" && go build -o "$W/bin/goclient" . )
{ "$W/bin/lego" --version; "$W/acme.sh/acme.sh" --version; "$W/certbot/bin/certbot" --version; } 2>&1 | tee "$RESULTS/client-versions.log"
