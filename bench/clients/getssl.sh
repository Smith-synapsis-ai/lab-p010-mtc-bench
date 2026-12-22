#!/usr/bin/env bash
# getssl (bash), git checkout of the latest release pinned by commit. Key types: RSA and ECDSA only.
# It has no "use my CSR" option as such, but it uses a <domain>.key and <domain>.csr already present in its domain folder.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
GETSSL_TAG="${GETSSL_TAG:-v2.53}"
GETSSL_COMMIT="${GETSSL_COMMIT:-7d7bc89ca6d8eb63f53b89a1a121785f40526ccc}"
S="$WORK/getssl"

# On cactus every step ends with: curl "Link,https://..." failed with 3. That is not about MTCs: getssl 2.53 takes any
# response header containing "location", and cactus always sends "Access-Control-Expose-Headers: Link, ..., Location, ...".
# getssl reads DOMAIN and CA from its environment as if they came from its own command line, so unset the bench's variables
gs() { env -u DOMAIN -u CA -u PROFILE "$S/getssl" -U -w "$H" "$@" "$DOMAIN"; }
prepare() {   # prepare <working dir>
  H="$1"; mkdir -p "$H/$DOMAIN" "$CHALLENGES"; : >"$H/getssl.cfg"
  {
    echo "CA=\"$DIR_URL\""
    echo "ACCOUNT_EMAIL=\"bench@$SUFFIX\""
    echo "ACCOUNT_KEY=\"$H/account.key\""
    echo "SANS=\"\""
    echo "PROFILE=\"${PROFILE:-}\""
    echo "ACL=('$CHALLENGES')"
    echo "USE_SINGLE_ACL=\"true\""
    echo "SKIP_HTTP_TOKEN_CHECK=\"true\""
    echo "CHECK_REMOTE=\"false\""
  } >"$H/$DOMAIN/getssl.cfg"
}

case "${1:-}" in
  meta) echo '{"name":"getssl","homepage":"https://github.com/srvrco/getssl","kind":"client"}' ;;
  install)
    set -e; block_public_cas
    git clone -q --depth 1 -b "$GETSSL_TAG" https://github.com/srvrco/getssl "$S"
    test "$(git -C "$S" rev-parse HEAD)" = "$GETSSL_COMMIT"
    # getssl looks the name up itself first (dig/host/nslookup); the runner's resolver answers from /etc/hosts
    echo "127.0.0.1 getssl-$SUFFIX" | sudo tee -a /etc/hosts >/dev/null
    echo "${GETSSL_TAG#v}"
    ;;
  steps) if [ "${CA:-}" = boulder ]; then echo "issue issue-own-csr"; else echo "issue renew issue-own-csr"; fi ;;
  issue)
    prepare "$WORK/getssl-home"
    with_webroot gs || exit $?
    keep_mtc "$H/$DOMAIN/$DOMAIN.crt" "$H/$DOMAIN/$DOMAIN.key" getssl ;;
  renew)
    need_cert getssl
    prepare "$WORK/getssl-home"
    with_webroot gs -f || exit $?
    keep_mtc "$H/$DOMAIN/$DOMAIN.crt" "$H/$DOMAIN/$DOMAIN.key" getssl new ;;
  issue-own-csr)
    prepare "$WORK/getssl-own"
    own_csr getssl || exit $?
    cp "$WORK/getssl-own.key" "$H/$DOMAIN/$DOMAIN.key"; cp "$WORK/getssl-own.csr" "$H/$DOMAIN/$DOMAIN.csr"
    with_webroot gs || exit $?
    cmp -s "$WORK/getssl-own.key" "$H/$DOMAIN/$DOMAIN.key" || echo "bench: getssl replaced the ML-DSA-44 key it was given"
    keep_mtc "$H/$DOMAIN/$DOMAIN.crt" "$H/$DOMAIN/$DOMAIN.key" getssl ;;
  *) usage_error "${1:-}" ;;
esac
