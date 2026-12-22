#!/usr/bin/env bash
# Runs inside the throwaway virtual machine (vm.sh): packages, the CA, the clients, then the walk through time.
# usage: guest.sh <last day> [days]      LIFETIME_DAYS=64
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; cd "$HERE"
export WORK=/srv/renew64/work RESULTS=/srv/renew64/results CA=boulder LIFETIME_DAYS="${LIFETIME_DAYS:-64}" DEBIAN_FRONTEND=noninteractive
mkdir -p "$WORK" "$RESULTS"
say() { echo "renew64: $* ($(date -u +%T))"; }

# Nothing on this machine may run because "days went by", and nothing may set the clock back.
systemctl disable --now systemd-timesyncd chrony ntpsec 2>/dev/null || true
for t in $(systemctl list-unit-files --type=timer --no-legend | awk '{print $1}'); do systemctl mask --now "$t" >/dev/null 2>&1 || true; done
systemctl disable --now snapd snapd.socket unattended-upgrades >/dev/null 2>&1 || true

say "packages"
apt-get update -q >/dev/null
apt-get install -y -q docker.io docker-compose-v2 nginx jq psmisc netcat-openbsd git curl openssl python3-venv dnsutils \
  build-essential autoconf automake autoconf-archive pkg-config libcurl4-openssl-dev libssl-dev >/dev/null
systemctl disable --now nginx >/dev/null 2>&1 || true
# Clients that fall back to a public CA when a setting is missing must never reach one from here.
printf '127.0.0.1 %s\n' acme-v02.api.letsencrypt.org acme-staging-v02.api.letsencrypt.org acme.zerossl.com >>/etc/hosts
PROXIED="$(python3 run.py proxied)"; export PROXIED
python3 run.py hosts >>/etc/hosts
setsid -f python3 -I retryproxy.py $(python3 run.py retry) >"$RESULTS/retryproxy.log" 2>&1 </dev/null

say "clients (pinned releases)"; ./install.sh vm
say "CA"; ./ca64.sh start
say "clients (distribution packages)"; ./install.sh distros
say "walk"
rc=0; python3 -u run.py "$@" || rc=$?
(cd "$WORK/boulder" && docker compose logs --no-color boulder 2>/dev/null | grep -i 'renewal-info\|"replaces"\|panic\|\[AUDIT\] .*rror' | tail -n 400) >"$RESULTS/boulder-excerpt.log" || true
exit "$rc"
