#!/usr/bin/env bash
# dehydrated (bash), git checkout of the latest release pinned by commit. No ML-DSA key option; --signcsr takes any CSR.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
DEHYDRATED_TAG="${DEHYDRATED_TAG:-v0.7.2}"
DEHYDRATED_COMMIT="${DEHYDRATED_COMMIT:-fcca67b53c199d00463f3bc1a010c0a332d948f2}"
D="$WORK/dehydrated"; B="$WORK/dehydrated-home"

dh() { "$D/dehydrated" "$@" --config "$B/config"; }
prepare() {
  mkdir -p "$B" "$CHALLENGES"
  {
    echo "CA=\"$DIR_URL\""
    echo "BASEDIR=\"$B\""
    echo "WELLKNOWN=\"$CHALLENGES\""
    echo "CONTACT_EMAIL=\"bench@$SUFFIX\""
    [ -n "${PROFILE:-}" ] && echo "ACME_PROFILE=\"$PROFILE\""
  } >"$B/config"
  [ -d "$B/accounts" ] || dh --register --accept-terms
}
signcsr() { dh --signcsr "$WORK/dehydrated-own.csr" >"$B/own.out"; }

case "${1:-}" in
  meta) echo '{"name":"dehydrated","homepage":"https://dehydrated.io/","kind":"client"}' ;;
  install)
    set -e; block_public_cas
    git clone -q --depth 1 -b "$DEHYDRATED_TAG" https://github.com/dehydrated-io/dehydrated "$D"
    test "$(git -C "$D" rev-parse HEAD)" = "$DEHYDRATED_COMMIT"
    echo "${DEHYDRATED_TAG#v}"
    ;;
  steps) if [ "${CA:-}" = boulder ]; then echo "issue issue-own-csr"; else echo "issue renew issue-own-csr"; fi ;;
  issue)
    prepare || exit $?
    with_webroot dh --cron --domain "$DOMAIN" || exit $?
    keep_mtc "$B/certs/$DOMAIN/fullchain.pem" "$B/certs/$DOMAIN/privkey.pem" dehydrated ;;
  renew)
    need_cert dehydrated
    prepare || exit $?
    with_webroot dh --cron --force --domain "$DOMAIN" || exit $?
    keep_mtc "$B/certs/$DOMAIN/fullchain.pem" "$B/certs/$DOMAIN/privkey.pem" dehydrated new ;;
  issue-own-csr)
    prepare || exit $?
    own_csr dehydrated || exit $?
    with_webroot signcsr || exit $?
    sed -n '/BEGIN CERTIFICATE/,/END CERTIFICATE/p' "$B/own.out" >"$B/own.crt"
    keep_mtc "$B/own.crt" "$WORK/dehydrated-own.key" dehydrated ;;
  *) usage_error "${1:-}" ;;
esac
