#!/usr/bin/env bash
# acme-client, the npm library many Node.js tools use, driven by a short script.
#   issue          client.auto() as in its README, with a CSR from its own createCsr(). auto() has no profile option.
#   issue-own-csr  its lower-level calls, which pass extra order fields through: profile + an ML-DSA-44 CSR made with OpenSSL.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
ACME_CLIENT_JS_VERSION="${ACME_CLIENT_JS_VERSION:-5.4.0}"
ACME_CLIENT_JS_INTEGRITY="${ACME_CLIENT_JS_INTEGRITY:-sha512-mORqg60S8iML6XSmVjqjGHJkINrCGLMj2QvDmFzI9vIlv1RGlyjmw3nrzaINJjkNsYXC41XhhD5pfy7CtuGcbA==}"
J="$WORK/acme-client-js"

run_js() {
  sudo env NODE_EXTRA_CA_CERTS="$FRONT_CA" DIR_URL="$DIR_URL" DOMAIN="$DOMAIN" PROFILE="${PROFILE:-}" EMAIL="bench@$SUFFIX" \
    "$(command -v node)" "$J/run.js" "$@"
}

case "${1:-}" in
  meta) echo '{"name":"acme-client (Node.js)","homepage":"https://github.com/publishlab/node-acme-client","kind":"client"}' ;;
  install)
    set -e; block_public_cas; mkdir -p "$J"; cd "$J"
    npm init -y >/dev/null
    npm install --no-audit --no-fund --ignore-scripts "acme-client@$ACME_CLIENT_JS_VERSION" >/dev/null
    test "$(jq -r '.packages["node_modules/acme-client"].integrity' package-lock.json)" = "$ACME_CLIENT_JS_INTEGRITY"
    cat >run.js <<'JS'
const acme = require('acme-client'), fs = require('fs'), http = require('http');
const { DIR_URL, DOMAIN, PROFILE, EMAIL } = process.env;
const [mode, out, ownCsr] = process.argv.slice(2);
const tokens = new Map();
const web = http.createServer((q, s) => { const t = tokens.get(q.url.split('/').pop()); s.writeHead(t ? 200 : 404); s.end(t || ''); });
(async () => {
  await new Promise((r) => web.listen(80, r));
  acme.setLogger((m) => console.log(m));
  const client = new acme.Client({ directoryUrl: DIR_URL, accountKey: await acme.crypto.createPrivateKey() });
  let cert;
  if (mode === 'auto') {
    const [key, csr] = await acme.crypto.createCsr({ altNames: [DOMAIN] });
    fs.writeFileSync(`${out}.key`, key, { mode: 0o600 });
    cert = await client.auto({
      csr, email: EMAIL, termsOfServiceAgreed: true, skipChallengeVerification: true, challengePriority: ['http-01'],
      challengeCreateFn: async (a, c, k) => { tokens.set(c.token, k); }, challengeRemoveFn: async () => {},
    });
  } else {
    await client.createAccount({ termsOfServiceAgreed: true, contact: [`mailto:${EMAIL}`] });
    const order = await client.createOrder({ identifiers: [{ type: 'dns', value: DOMAIN }], ...(PROFILE && { profile: PROFILE }) });
    for (const a of await client.getAuthorizations(order)) {
      if (a.status === 'valid') continue;
      const c = a.challenges.find((x) => x.type === 'http-01');
      tokens.set(c.token, await client.getChallengeKeyAuthorization(c));
      await client.completeChallenge(c); await client.waitForValidStatus(c);
    }
    cert = await client.getCertificate(await client.finalizeOrder(order, fs.readFileSync(ownCsr)));
  }
  fs.writeFileSync(`${out}.crt`, cert);
  process.exit(0);
})().catch((e) => { console.error(`${e.name}: ${e.message}`); process.exit(1); });
JS
    node --version
    echo "$ACME_CLIENT_JS_VERSION"
    ;;
  steps) echo "issue issue-own-csr" ;;
  issue)
    run_js auto "$J/auto" || exit $?
    keep_mtc "$J/auto.crt" "$J/auto.key" acme-client-js ;;
  issue-own-csr)
    own_csr acme-client-js || exit $?
    run_js own "$J/own" "$WORK/acme-client-js-own.csr" || exit $?
    keep_mtc "$J/own.crt" "$WORK/acme-client-js-own.key" acme-client-js ;;
  *) usage_error "${1:-}" ;;
esac
