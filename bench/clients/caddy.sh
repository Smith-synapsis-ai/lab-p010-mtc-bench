#!/usr/bin/env bash
# Caddy as an ACME client (its ACME code is CertMagic + acmez), official release binary checked against its checksums file.
# Caddy has no "use my CSR" option, so there is no issue-own-csr step.
#   issue          default key type (ECDSA P-256)
#   issue-mldsa44  key_type mldsa44, what a user would try for a profile that takes only ML-DSA-44 keys
#   renew          Caddy has no "renew now" command: restart it with a renewal window that starts at once
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
CADDY_VERSION="${CADDY_VERSION:-2.11.9}"
bin="$WORK/bin/caddy-client"; D="$WORK/caddy-client"

caddyfile() {   # caddyfile <key type or empty> <renewal_window_ratio or empty>
  echo "{"
  echo "  admin off"
  echo "  storage file_system $D/data"
  echo "  http_port 80"
  echo "  https_port 18443"
  [ -n "$2" ] && echo "  renewal_window_ratio $2"
  echo "}"
  echo "$DOMAIN {"
  echo "  tls {"
  [ -n "$1" ] && echo "    key_type $1"
  echo "    issuer acme {"
  echo "      dir $DIR_URL"
  echo "      email bench@$SUFFIX"
  echo "      trusted_roots $FRONT_CA"
  echo "      disable_tlsalpn_challenge"
  [ -n "${PROFILE:-}" ] && echo "      profile $PROFILE"
  echo "    }"
  echo "  }"
  echo "  respond ok"
  echo "}"
}
stored_crt() { sudo find "$D/data" -name "$DOMAIN.crt" 2>/dev/null | head -n 1; }

# run_caddy <key type> <ratio> [new]: start Caddy, wait for a (new) certificate or an error, stop it.
run_caddy() {
  local crt old="" rc=1
  mkdir -p "$D"
  caddyfile "$1" "$2" >"$D/Caddyfile"; cat "$D/Caddyfile"
  if ! sudo "$bin" validate --config "$D/Caddyfile" >"$D/validate.log" 2>&1; then grep '"level":"error"\|^Error' "$D/validate.log"; return 1; fi
  crt="$(stored_crt)"; [ -n "$crt" ] && old="$(sudo sha256sum "$crt")"
  sudo setsid -f "$bin" run --config "$D/Caddyfile" >"$D/run.log" 2>&1 </dev/null
  for _ in $(seq 1 60); do
    sleep 1
    crt="$(stored_crt)"
    if [ -n "$crt" ] && [ "$(sudo sha256sum "$crt")" != "$old" ]; then rc=0; break; fi
    if grep -qE '"level":"error"|^Error' "$D/run.log"; then sleep 1; break; fi
  done
  cat "$D/run.log"
  sudo pkill -f '[c]addy-client run'; sleep 1
  [ "$rc" -eq 0 ] || return 1
  keep_mtc "$crt" "${crt%.crt}.key" caddy ${3:+"$3"}
}

case "${1:-}" in
  meta) echo '{"name":"Caddy","homepage":"https://caddyserver.com/","kind":"client"}' ;;
  install)
    set -e; block_public_cas; mkdir -p "$D"; cd "$D"
    f="caddy_${CADDY_VERSION}_linux_amd64.tar.gz"; base="https://github.com/caddyserver/caddy/releases/download/v${CADDY_VERSION}"
    curl -sSfLO "$base/$f"; curl -sSfLO "$base/caddy_${CADDY_VERSION}_checksums.txt"
    grep " $f\$" "caddy_${CADDY_VERSION}_checksums.txt" | sha512sum -c -
    tar -xzf "$f" caddy && mv caddy "$bin"
    "$bin" version | awk '{print $1}' | sed 's/^v//'
    ;;
  steps) if [ "${CA:-}" = boulder ]; then echo "issue issue-mldsa44"; else echo "issue renew issue-mldsa44"; fi ;;
  issue) run_caddy "" "" ;;
  issue-mldsa44) run_caddy mldsa44 "" ;;
  renew) need_cert caddy; run_caddy "" 0.999999 new ;;
  *) usage_error "${1:-}" ;;
esac
