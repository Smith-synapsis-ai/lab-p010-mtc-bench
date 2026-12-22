#!/usr/bin/env bash
# Ask an ACME CA for a certificate with each client, then ask again (forced renewal).
# usage: clients.sh <directory-url> <domain-suffix> <profile or "">
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; . "$here/lib.sh"
dir="$1"; suffix="$2"; profile="$3"
W="${WORK:?}"; mkdir -p "$W"

# The bench only ever talks to a CA inside this runner.
case "$dir" in https://localhost:*) ;; *) echo "refusing non-local CA: $dir"; exit 2;; esac

# --- lego (release binary) ---
lp=(); [ -n "$profile" ] && lp=(--profile "$profile")
# One registered domain per client: Boulder's test config allows 2 certificates per domain.
d="lego-$suffix"
lego_cmd=(sudo "$W/bin/lego" run --server "$dir" --accept-tos --email "bench@$suffix"
  --path "$W/lego" --http --key-type MLDSA44 --domains "$d" "${lp[@]}")
if [ -n "${LEGO_EC_ACCOUNT:-}" ]; then # cactus refuses ML-DSA-44 account keys, lego's default with MLDSA44
  probe lego-register-ec384 sudo "$W/bin/lego" accounts register --server "$dir" --accept-tos \
    --email "bench@$suffix" --path "$W/lego" --key-type EC384
fi
probe lego-issue "${lego_cmd[@]}"
probe lego-renew "${lego_cmd[@]}" --renew-force --no-random-sleep
probe lego-renew-ari-disabled "${lego_cmd[@]}" --renew-force --no-random-sleep --ari-disable
sudo chown -R "$(id -u)" "$W/lego" 2>/dev/null
[ -f "$W/lego/certificates/$d.crt" ] && cp "$W/lego/certificates/$d.crt" "$RESULTS/"

# --- acme.sh (git checkout, not installed) ---
ap=(); [ -n "$profile" ] && ap=(--cert-profile "$profile")
a="acmesh-$suffix"
ash=(sudo "$W/acme.sh/acme.sh" --home "$W/acmesh-home" --server "$dir" -d "$a")
probe acmesh-issue "${ash[@]}" --issue --standalone --keylength mldsa-44 "${ap[@]}"
probe acmesh-renew "${ash[@]}" --renew --force --mldsa
sudo chown -R "$(id -u)" "$W/acmesh-home" 2>/dev/null
[ -f "$W/acmesh-home/${a}_mldsa/$a.cer" ] && cp "$W/acmesh-home/${a}_mldsa/$a.cer" "$RESULTS/"

# --- certbot (runner's Python, latest release) ---
if [ -x "$W/certbot/bin/certbot" ]; then
  cp_=(); [ -n "$profile" ] && cp_=(--preferred-profile "$profile")
  probe certbot-issue sudo REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt "$W/certbot/bin/certbot" certonly --standalone -n --agree-tos \
    -m "bench@$suffix" --server "$dir" -d "certbot-$suffix" "${cp_[@]}" \
    --config-dir "$W/cb" --work-dir "$W/cb" --logs-dir "$W/cb"
fi
exit 0
