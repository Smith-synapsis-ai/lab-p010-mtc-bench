#!/usr/bin/env bash
# Node.js tls.connect (official LTS binary with its bundled OpenSSL), trusting only the MTC CA certificate.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
VERSION=26.15.1
SHA256=382e7f8a496c242fcfa2063d23d7904cb5b0629a6cb059e26548f047511e41ae
N="$WORK/verifier-node"

case "${1:-}" in
  meta) echo '{"name":"Node.js tls","homepage":"https://nodejs.org/api/tls.html","kind":"verifier"}' ;;
  install)
    set -e
    mkdir -p "$N"
    curl -fsSL -o "$N.tar.xz" "https://nodejs.org/dist/v$VERSION/node-v$VERSION-linux-x64.tar.xz"
    echo "$SHA256  $N.tar.xz" | sha256sum -c -
    tar -xJf "$N.tar.xz" -C "$N" --strip-components=1
    "$N/bin/node" -p '`${process.versions.node} (OpenSSL ${process.versions.openssl})`'
    ;;
  verify)
    "$N/bin/node" - "$2" "$3" "$4" <<'JS'
const tls = require('node:tls'), fs = require('node:fs');
const [port, name, ca] = process.argv.slice(2);
const s = tls.connect({ host: 'localhost', port: Number(port), servername: name, ca: fs.readFileSync(ca), timeout: 20000 }, () => {
  console.log('verified: yes', s.getProtocol(), s.getCipher().name);
  s.end();
  process.exit(0);
});
s.on('timeout', () => { console.log('timeout'); process.exit(124); });
s.on('error', (e) => { console.log(`${e.name} [${e.code}]: ${e.message}`); process.exit(1); });
JS
    ;;
  *) usage_error "${1:-}" ;;
esac
