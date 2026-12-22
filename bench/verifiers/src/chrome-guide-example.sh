#!/usr/bin/env bash
# The commands of the guide "Test Merkle Tree Certificates in Chrome with your own CA", as one script for Ubuntu 26.04.
# In: NAME (the name in the certificate), CRT and KEY (an MTC and its key), MTC_CA_PEM (the MTC CA, output mtc-ca-pem of ca/).
# It asks Chrome Beta twice, without and with the CA in the policy: only the second answer may be a page.
# For a throwaway machine: it installs Chrome Beta and writes a policy for the whole computer.
# Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
set -euo pipefail
: "${NAME:?}" "${CRT:?}" "${KEY:?}" "${MTC_CA_PEM:?}"

ask() {   # prints what Chrome says; page.html holds the page, or nothing if Chrome refused the certificate
  rm -f netlog.json page.html
  timeout 60 google-chrome-beta --headless=new --user-data-dir="$(mktemp -d)" --host-resolver-rules="MAP $NAME 127.0.0.1, MAP * ~NOTFOUND" --log-net-log=netlog.json --dump-dom "https://$NAME:8443/" >page.html 2>chrome.log || true
  grep -m1 -o 'New, TLSv1.3' page.html || true
  grep -oE 'VerifyMTC: [^"\\]*|locally trusted anchor|No matching issuer found|Unconsumed critical extension|"net_error":-20[0-9]' netlog.json | sort -u || true
}

echo "== server"
openssl s_server -accept 8443 -cert "$CRT" -key "$KEY" -cipher DEFAULT:@SECLEVEL=0 -www >server.log 2>&1 &
trap 'kill %1' EXIT
sleep 2

echo "== Chrome Beta"
curl -fsSLO https://dl.google.com/linux/direct/google-chrome-beta_current_amd64.deb
sudo apt-get install -y -q ./google-chrome-beta_current_amd64.deb >/dev/null
google-chrome-beta --version

echo "== without the policy"
sudo rm -f /etc/opt/chrome/policies/managed/mtc-test-ca.json
without="$(ask)"; echo "$without"; cp page.html page-without.html

echo "== with the policy"
sudo mkdir -p /etc/opt/chrome/policies/managed
openssl x509 -in "$MTC_CA_PEM" -outform DER | base64 -w0 | jq -R '{CACertificates: [.]}' | sudo tee /etc/opt/chrome/policies/managed/mtc-test-ca.json
with="$(ask)"; echo "$with"

# -202 is net::ERR_CERT_AUTHORITY_INVALID
grep -q -- '"net_error":-202' <<<"$without" && ! grep -q 'TLSv1.3' <<<"$without" || { echo "the control did not hold: without the policy Chrome must refuse the certificate"; exit 1; }
grep -q 'locally trusted anchor' <<<"$with" && grep -q 'TLSv1.3' <<<"$with" && ! grep -q 'net_error' <<<"$with" || { echo "Chrome did not accept the certificate"; exit 1; }
echo "== passed: Chrome refused the certificate without the policy and accepted it with the policy"
