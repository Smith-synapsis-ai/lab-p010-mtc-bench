#!/usr/bin/env bash
# Node.js https.createServer, official release (it bundles its own OpenSSL, newer than Ubuntu's).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
NODE_SERVER_VERSION="${NODE_SERVER_VERSION:-24.24.0}"
D="$WORK/nodejs-server"; bin="$D/node-v$NODE_SERVER_VERSION-linux-x64/bin/node"

case "${1:-}" in
  meta) echo '{"name":"Node.js https server","homepage":"https://nodejs.org/","kind":"server"}' ;;
  install)
    set -e; mkdir -p "$D"; cd "$D"
    f="node-v$NODE_SERVER_VERSION-linux-x64.tar.xz"; base="https://nodejs.org/dist/v$NODE_SERVER_VERSION"
    curl -sSfLO "$base/$f"; curl -sSfLO "$base/SHASUMS256.txt"
    grep " $f\$" SHASUMS256.txt | sha256sum -c -
    tar -xJf "$f"
    echo "$NODE_SERVER_VERSION with OpenSSL $("$bin" -p process.versions.openssl)"
    ;;
  variants) echo "default seclevel0" ;;
  start)
    variant="$2" port="$3" crt="$4" key="$5"
    b="$D/$variant-$port"
    cat >"$b.js" <<'J'
const https = require('https'), fs = require('fs');
const [port, crt, key, ciphers] = process.argv.slice(2);
const options = { cert: fs.readFileSync(crt), key: fs.readFileSync(key) };
if (ciphers) options.ciphers = ciphers;
https.createServer(options, (req, res) => res.end('ok\n')).listen(Number(port));
J
    extra=(); [ "$variant" = seclevel0 ] && extra=("DEFAULT:@SECLEVEL=0")
    echo "# variant $variant: ciphers ${extra[*]:-Node defaults}"
    setsid "$bin" "$b.js" "$port" "$crt" "$key" "${extra[@]}" >"$b.log" 2>&1 </dev/null &
    echo $! >"$b.pid"
    sleep 1
    wait_port "$port" || { echo "Node.js is not listening on $port"; cat "$b.log"; exit 1; }
    ;;
  stop) kill "$(cat "$D/$2-$3.pid" 2>/dev/null)" 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
