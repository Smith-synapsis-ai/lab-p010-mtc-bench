#!/usr/bin/env bash
# Caddy, official release binary checked against its checksums file, serving a certificate file (`tls <crt> <key>`).
# Caddy uses Go's crypto/tls, not OpenSSL: there is no security-level setting.
# fallback_sni: Caddy ends the handshake when a client asks for a name it has no certificate for. The Chrome verifiers
# check that Chrome refuses this certificate under a wrong name, so the server must send it then too, as the others do.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
CADDY_SERVER_VERSION="${CADDY_SERVER_VERSION:-2.11.9}"
D="$WORK/caddy-server"; bin="$D/caddy"

case "${1:-}" in
  meta) echo '{"name":"Caddy","homepage":"https://caddyserver.com/","kind":"server"}' ;;
  install)
    set -e; mkdir -p "$D"; cd "$D"
    f="caddy_${CADDY_SERVER_VERSION}_linux_amd64.tar.gz"; base="https://github.com/caddyserver/caddy/releases/download/v${CADDY_SERVER_VERSION}"
    curl -sSfLO "$base/$f"; curl -sSfLO "$base/caddy_${CADDY_SERVER_VERSION}_checksums.txt"
    grep " $f\$" "caddy_${CADDY_SERVER_VERSION}_checksums.txt" | sha512sum -c -
    tar -xzf "$f" caddy
    "$bin" version
    echo "$CADDY_SERVER_VERSION with $(go version "$bin" | awk '{print $2}')"
    ;;
  variants) echo "default" ;;
  start)
    variant="$2" port="$3" crt="$4" key="$5" name="$6"
    b="$D/$variant-$port"
    cat >"$b.caddyfile" <<C
{
  admin off
  auto_https off
  fallback_sni $name
}
https://$name:$port {
  tls $crt $key
  respond "ok"
}
C
    HOME="$D" setsid -f "$bin" run --config "$b.caddyfile" --adapter caddyfile --pidfile "$b.pid" >"$b.log" 2>&1 </dev/null
    sleep 1
    wait_port "$port" || { echo "Caddy is not listening on $port"; cat "$b.log"; exit 1; }
    ;;
  stop) kill "$(cat "$D/$2-$3.pid" 2>/dev/null)" 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
