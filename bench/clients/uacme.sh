#!/usr/bin/env bash
# uacme (C), built with OpenSSL from the latest release tag, pinned by commit, with its own uacme.sh HTTP-01 hook.
# uacme-git.sh runs this same file with a later commit that adds ML-DSA keys.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
ID="${UACME_ID:-uacme}"
UACME_COMMIT="${UACME_COMMIT:-b024743546c3f85d51228e6447095c83fa2800dc}"   # v1.8.1
UACME_LABEL="${UACME_LABEL:-1.8.1}"
KT="${UACME_KEYTYPE:-}"   # empty = uacme's default certificate key (RSA 2048 in 1.8.1)
S="$WORK/$ID-src"; H="$WORK/$ID-home"

ua() {
  local a=(-v -a "$DIR_URL" -c "$H" -h "$S/uacme.sh")
  [ -n "${PROFILE:-}" ] && a+=(-p "$PROFILE")
  UACME_CHALLENGE_PATH="$CHALLENGES" "$S/uacme" "${a[@]}" "$@"
}
account() {
  [ -f "$H/private/key.pem" ] && return 0
  local t="${KT:-RSA}"
  [ -n "${ACCOUNT_KEY_EC:-}" ] && t=EC   # this CA refuses ML-DSA-44 account keys
  "$S/uacme" -v -y -a "$DIR_URL" -c "$H" -t "$t" new "bench@$SUFFIX"
}

case "${1:-}" in
  meta) echo "{\"name\":\"${UACME_NAME:-uacme}\",\"homepage\":\"https://github.com/ndilieto/uacme\",\"kind\":\"client\"}" ;;
  install)
    set -e; block_public_cas
    sudo apt-get install -y -q build-essential autoconf automake autoconf-archive pkg-config libcurl4-openssl-dev libssl-dev >/dev/null
    git init -q "$S"; cd "$S"
    git fetch -q --depth 1 https://github.com/ndilieto/uacme "$UACME_COMMIT"
    git checkout -q FETCH_HEAD
    [ -x ./configure ] || autoreconf -fi
    ./configure --with-openssl --disable-docs --without-ualpn >/dev/null
    make >/dev/null
    chmod +x uacme.sh
    ./uacme --version 2>&1 || true
    echo "$UACME_LABEL"
    ;;
  steps)
    if [ -n "$KT" ]; then echo "issue renew"
    elif [ "${CA:-}" = boulder ]; then echo "issue issue-own-csr"
    else echo "issue renew issue-own-csr"; fi ;;
  issue)
    account || exit $?
    with_webroot ua ${KT:+-t "$KT"} issue "$DOMAIN" || exit $?
    keep_mtc "$H/$DOMAIN/cert.pem" "$H/private/$DOMAIN/key.pem" "$ID" ;;
  renew)
    need_cert "$ID"
    with_webroot ua -f issue "$DOMAIN" || exit $?
    keep_mtc "$H/$DOMAIN/cert.pem" "$H/private/$DOMAIN/key.pem" "$ID" new ;;
  issue-own-csr)
    account || exit $?
    own_csr "$ID" || exit $?
    with_webroot ua issue "$WORK/$ID-own.csr" || exit $?
    keep_mtc "$WORK/$ID-own-cert.pem" "$WORK/$ID-own.key" "$ID" ;;
  *) usage_error "${1:-}" ;;
esac
