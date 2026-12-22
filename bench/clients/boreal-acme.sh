#!/usr/bin/env bash
# Boreal ACME (Go), official release archive checked against its signed checksums and its own signature (steps of its release notes).
# For an MTC it always takes a CSR made elsewhere ("acme issue --mtc --csr"), and it leaves the challenge to the operator: prepare, activate, resume.
# Without a trust policy file for the CA it runs in its "issuance-only" mode, as in its own Let's Encrypt staging example:
# it checks the form of the certificate and its CSR, not the signatures in it, and that mode cannot renew.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
. "$BENCH/pins.env"
ID=boreal-acme
B="$WORK/bin/mtc-acme-cli"; OUT="$WORK/boreal-out"
ETC=/etc/mtc-acme-cli; STATE=/var/lib/mtc-acme-bench; CFG="$ETC/bench.json"   # it wants private folders below folders that only root can change
WEBROOT="$WORK/boreal-webroot"; CHALLENGES="$WEBROOT/.well-known/acme-challenge"   # and a webroot of its own user

# bo <name> <acme arguments ...>: run it, keep its JSON answer in $OUT/<name>.json, print it without the certificate.
bo() {
  local name="$1" rc=0; shift
  echo "+ mtc-acme-cli acme $* --mtc --config=$CFG"
  "$B" acme "$@" --mtc --config="$CFG" >"$OUT/$name.json" 2>"$OUT/$name.err" || rc=$?
  echo "# exit $rc, $(jq -c 'del(.mtcUnverifiedPEM)' "$OUT/$name.json" 2>/dev/null)"
  return "$rc"
}
get() { jq -r "$2 // empty" "$OUT/$1.json" 2>/dev/null; }
stop() { echo "bench: Boreal ACME stopped at: $2"; cat "$OUT/$1.err"; return 1; }

account() {
  [ -f "$CFG" ] && return 0
  sudo install -d -m 0700 -o "$(id -un)" -g "$(id -gn)" "$ETC" "$STATE" && mkdir -p "$OUT" || return 1
  local terms; terms="$(curl -sSf "$DIR_URL" | jq -r '.meta.termsOfService // ""')" || return 1
  (umask 077; jq -n --arg d "$DIR_URL" --arg s "$STATE" --arg t "$terms" '{directoryURL: $d, allowedOrigins: [], stateDirectory: $s,
    timeout: "30s", termsOfServiceURL: $t, contacts: [], mtcIssuanceOnly: true, mtcMaxBundleBytes: 1048576}' >"$CFG")
  bo register account register || stop register "account register"
}

# One order. A non-zero exit with the state "pending" or "processing" is how it says "not finished yet".
order() {
  local op auth url ch state i
  bo issue issue ${PROFILE:+--cert-profile="$PROFILE"} --csr="$ETC/request.csr"
  op="$(get issue .operationID)"; state="$(get issue .remoteStatus)"
  [ -n "$op" ] && [ -n "$state" ] || { stop issue issue; return 1; }
  if [ "$state" = pending ]; then
    auth="$(get issue '.authorizations[0].authorizationURL')"
    url="$(get issue '.authorizations[0].challenges[] | select(.type == "http-01") | .url')"
    bo prepare challenge prepare --operation-id="$op" --authorization-url="$auth" --challenge-url="$url" --type=http-01 --webroot="$WEBROOT" || {
      stop prepare "challenge prepare"; return 1; }
    ch="$(get prepare .challengeID)"
    bo show challenge activate --challenge-id="$ch"
    for i in $(seq 1 30); do
      [ "$(get show .remoteAuthorizationStatus)" = valid ] && break
      sleep 1; bo show challenge show --challenge-id="$ch"
    done
    [ "$(get show .remoteAuthorizationStatus)" = valid ] || { stop show "challenge show"; return 1; }
    bo cleanup challenge cleanup --challenge-id="$ch"
  elif [ "$state" = valid ]; then
    cp "$OUT/issue.json" "$OUT/resume.json"
  fi
  for i in $(seq 1 30); do
    [ -n "$(get resume .mtcUnverifiedPEM)" ] && return 0
    bo resume resume --operation-id="$op" && continue
    case "$(get resume .remoteStatus)" in processing|valid) sleep 2 ;; *) break ;; esac
  done
  [ -n "$(get resume .mtcUnverifiedPEM)" ] || { stop resume resume; return 1; }
}

case "${1:-}" in
  meta) echo '{"name":"Boreal ACME","homepage":"https://github.com/BorealCryptosystems/boreal-acme","kind":"client"}' ;;
  install)
    set -e; block_public_cas
    sudo apt-get install -y -q gnupg gpgv >/dev/null
    D="$WORK/boreal-download"; mkdir -p "$D"; cd "$D"
    f="boreal-acme-$BOREAL_ACME_VERSION-linux-amd64.tar.gz"
    for x in "$f" "$f.asc" boreal-packages.asc SHA256SUMS SHA256SUMS.asc; do
      curl -sSfLO "https://github.com/BorealCryptosystems/boreal-acme/releases/download/v$BOREAL_ACME_VERSION/$x"
    done
    export GNUPGHOME="$D/gpg"; mkdir -m 700 "$GNUPGHOME"
    gpg --batch --dearmor --output "$D/boreal.gpg" boreal-packages.asc
    test "$(gpg --batch --with-colons --show-keys "$D/boreal.gpg" | awk -F: '$1 == "fpr" {print $10}')" = "$BOREAL_ACME_KEY"
    gpgv --keyring "$D/boreal.gpg" SHA256SUMS.asc SHA256SUMS
    gpgv --keyring "$D/boreal.gpg" "$f.asc" "$f"
    grep " $f\$" SHA256SUMS | sha256sum --check --strict -
    echo "$BOREAL_ACME_SHA256  $f" | sha256sum --check --strict -
    tar -xzf "$f"
    install -m 0755 "${f%.tar.gz}/mtc-acme-cli" "$B"
    "$B" --help | head -5
    echo "$BOREAL_ACME_VERSION"
    ;;
  steps) echo "issue issue-own-csr renew" ;;
  issue) echo "For an MTC, Boreal ACME always takes a certificate request (CSR) that you made: see the step with our own key"; exit 77 ;;
  issue-own-csr)
    account || exit $?
    own_csr "$ID" || exit $?
    install -m 0600 "$WORK/$ID-own.csr" "$ETC/request.csr" || exit $?
    with_webroot order || exit $?
    jq -r .mtcUnverifiedPEM "$OUT/resume.json" >"$WORK/$ID-own.crt"
    echo "verificationStatus of Boreal ACME: $(get resume .verificationStatus)"
    keep_mtc "$WORK/$ID-own.crt" "$WORK/$ID-own.key" "$ID" ;;
  renew) echo "Boreal ACME renews an MTC only with a trust policy file for the CA. We did not make one"; exit 77 ;;
  *) usage_error "${1:-}" ;;
esac
