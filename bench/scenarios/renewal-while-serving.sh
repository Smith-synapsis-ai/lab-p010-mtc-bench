#!/usr/bin/env bash
# Renewal on a live site: nginx serves the client's MTC from the client's own path, port 80 answers HTTP-01 from a
# webroot, the client renews while nginx keeps running, nginx reloads. Is the new certificate served, and does it verify?
# Each client uses its own registered domain (Boulder's test config allows 2 certificates per registered domain).
# Last step, no client: what a reload does when a site at the default security level moves from ECDSA to an MTC.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
D="$WORK/rws"
O="$OPENSSL_MTC/bin/openssl"

# Everything about one client: domain, webroot, live certificate paths, port.
setup() {
  id="$1"; dom="rws-$id-$SUFFIX"; www="/var/www/rws-$id"; c="$D/$id"
  case "$id" in
    lego) port=9801; crt="$D/lego-home/certificates/$dom.crt"; key="$D/lego-home/certificates/$dom.key" ;;
    acmesh) port=9802; crt="$D/acmesh-live/fullchain.pem"; key="$D/acmesh-live/key.pem" ;;
  esac
}

conf() {   # conf http|https : port 80 for HTTP-01, plus the TLS site once there is a certificate
  local tls=""
  [ "$1" = https ] && tls="server { listen $port ssl; server_name $dom; ssl_ciphers DEFAULT:@SECLEVEL=0;
    ssl_certificate $crt; ssl_certificate_key $key; location / { return 200 \"ok\n\"; } }"
  cat >"$c.conf" <<C
pid $c.pid;
error_log $c.err;
events {}
http { access_log off;
  server { listen 80; listen [::]:80; server_name $dom; location /.well-known/acme-challenge/ { root $www; } }
  $tls
}
C
}

lego() {
  local lp=()
  [ -n "${PROFILE:-}" ] && lp=(--profile "$PROFILE")
  sudo "$WORK/bin/lego" run --server "$DIR_URL" --accept-tos --email "bench@$SUFFIX" --path "$D/lego-home" \
    --http --http.webroot "$www" --key-type MLDSA44 --domains "$dom" "${lp[@]}" "$@"
}
acmesh() { sudo "$WORK/acme.sh/acme.sh" --home "$D/acmesh-home" --server "$DIR_URL" -d "$dom" "$@"; }

issue() {
  case "$id" in
    lego)
      if [ -n "${ACCOUNT_KEY_EC:-}" ]; then
        sudo "$WORK/bin/lego" accounts register --server "$DIR_URL" --accept-tos --email "bench@$SUFFIX" --path "$D/lego-home" --key-type EC384 || return $?
      fi
      lego ;;
    acmesh)
      local ap=(); [ -n "${PROFILE:-}" ] && ap=(--cert-profile "$PROFILE")
      acmesh --issue -w "$www" --keylength mldsa-44 "${ap[@]}" || return $?
      # The documented way to hand files to a web server: --install-cert with a reload command, repeated on every renewal.
      mkdir -p "$D/acmesh-live"
      acmesh --install-cert --mldsa --key-file "$key" --fullchain-file "$crt" \
        --reloadcmd "if [ -s $c.pid ]; then nginx -c $c.conf -s reload; fi" ;;
  esac
}

fp() { sudo cat "$1" | openssl x509 -noout -fingerprint -sha256 | cut -d= -f2; }
served() { openssl s_client -connect "localhost:$1" -servername "$2" </dev/null 2>/dev/null | openssl x509 -noout -fingerprint -sha256 2>/dev/null | cut -d= -f2; }

# The certificate on disk is the one served, and the OpenSSL MTC branch verifies it.
site_ok() {
  local s; s="$(served "$port" "$dom")"
  echo "on disk: $(fp "$crt")"; echo "served:  ${s:-<nothing>}"
  [ "$s" = "$(fp "$crt")" ] || { echo "the server does not serve the certificate on disk"; return 1; }
  "$O" s_client -connect "localhost:$port" -servername "$dom" -verify_hostname "$dom" -mtc_cas "$CA_PEM" -verify_return_error </dev/null
}

p() { local step="$1"; shift; probe "scenario--renewal-while-serving--$id--$(tr -c 'a-z0-9\n' '-' <<<"$step")" \
  kind=scenario id=renewal-while-serving client="$id" step="$id: $step" -- "$0" "$@"; }

run_client() {
  setup "$1"
  sudo mkdir -p "$www"; free_port80; conf http
  sudo nginx -c "$c.conf" || { echo "nginx did not start on port 80"; return; }
  p "issue" _issue "$id" || { sudo nginx -c "$c.conf" -s stop; return; }
  sudo cat "$crt" >"$c.first.pem"; conf https; sudo nginx -c "$c.conf" -s reload; sleep 2
  p "site serves the first certificate" _site_ok "$id"
  if ! p "renew" _renew "$id" && [ "$id" = lego ]; then p "renew with ari disabled" _renew "$id" --ari-disable; fi
  p "new certificate served after reload" _renewed "$id"
  sudo nginx -c "$c.conf" -s stop
}

# A site at the default security level, serving ECDSA, whose certificate files are replaced by the MTC, then reloaded.
switch() {
  local w="$D/switch" before after rc=0
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout "$w.key" -out "$w.crt" -days 2 \
    -subj "/CN=$REF_NAME" -addext "subjectAltName=DNS:$REF_NAME" 2>/dev/null
  cat >"$w.conf" <<C
pid $w.pid;
error_log $w.err;
events {}
http { access_log off; server { listen 9803 ssl; server_name $REF_NAME; ssl_certificate $w.crt; ssl_certificate_key $w.key;
  location / { return 200 "ok\n"; } } }
C
  sudo nginx -c "$w.conf" && wait_port 9803 || { sudo cat "$w.err"; return 1; }
  before="$(served 9803 "$REF_NAME")"
  cat "$REF_CRT" >"$w.crt"; cat "$REF_KEY" >"$w.key"
  echo "# nginx -t with the MTC in place"; sudo nginx -t -c "$w.conf"
  echo "# nginx -s reload"; sudo nginx -c "$w.conf" -s reload; sleep 2
  after="$(served 9803 "$REF_NAME")"
  if [ "$after" = "$(fp "$w.crt")" ]; then echo "after the reload: the MTC is served"
  elif [ -n "$after" ] && [ "$after" = "$before" ]; then echo "after the reload: nginx still runs and still serves the OLD ECDSA certificate"; rc=1
  else echo "after the reload: no usable answer"; rc=1; fi
  sudo cat "$w.err"
  sudo nginx -c "$D/switch.conf" -s stop 2>/dev/null || sudo kill "$(sudo cat "$w.pid")"
  return "$rc"
}

case "${1:-}" in
  meta) echo '{"name":"Renewal while the site is serving","homepage":"https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench","kind":"scenario"}' ;;
  install)
    set -e
    "$BENCH/servers/nginx.sh" install >/dev/null 2>&1
    [ -x "$WORK/bin/lego" ] || "$BENCH/clients/lego.sh" install
    [ -x "$WORK/acme.sh/acme.sh" ] || "$BENCH/clients/acmesh.sh" install
    nginx -v 2>&1 | sed 's|.*nginx/|nginx |'
    ;;
  run)
    mkdir -p "$D"
    for client in lego acmesh; do run_client "$client"; done
    id=nginx; p "switch from ecdsa to an mtc at the default security level" _switch
    free_port80
    ;;
  _issue) setup "$2"; issue ;;
  _site_ok) setup "$2"; site_ok ;;
  _renew)
    setup "$2"; shift 2
    case "$id" in
      lego) lego --renew-force --no-random-sleep "$@" && sudo nginx -c "$c.conf" -s reload ;;
      acmesh) acmesh --renew --force --mldsa ;;
    esac ;;
  _renewed)
    setup "$2"; sleep 2
    [ "$(fp "$crt")" != "$(fp "$c.first.pem")" ] || { echo "the certificate on disk is still the first one: nothing was renewed"; exit 1; }
    echo "first:   $(fp "$c.first.pem")"; site_ok ;;
  _switch) switch ;;
  *) usage_error "${1:-}" ;;
esac
