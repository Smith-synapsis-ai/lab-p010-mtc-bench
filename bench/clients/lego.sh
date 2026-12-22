#!/usr/bin/env bash
# lego (go-acme/lego), official release binary checked against its checksums file.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
LEGO_VERSION="${LEGO_VERSION:-5.10.3}"
bin="$WORK/bin/lego"

run_lego() {
  local lp=() rc=0
  [ -n "${PROFILE:-}" ] && lp=(--profile "$PROFILE")
  sudo "$bin" run --server "$DIR_URL" --accept-tos --email "bench@$SUFFIX" --path "$WORK/lego" \
    --http --key-type MLDSA44 --domains "$DOMAIN" "${lp[@]}" "$@" || rc=$?
  sudo chown -R "$(id -u)" "$WORK/lego" 2>/dev/null
  if [ "$rc" -eq 0 ]; then save_cert "$WORK/lego/certificates/$DOMAIN.crt" "$WORK/lego/certificates/$DOMAIN.key" lego; fi
  return "$rc"
}

case "${1:-}" in
  meta) echo '{"name":"lego","homepage":"https://go-acme.github.io/lego/","kind":"client"}' ;;
  install)
    set -e; cd "$WORK"
    f="lego_v${LEGO_VERSION}_linux_amd64.tar.gz"; base="https://github.com/go-acme/lego/releases/download/v${LEGO_VERSION}"
    curl -sSfLO "$base/$f"; curl -sSfLO "$base/lego_${LEGO_VERSION}_checksums.txt"
    grep " $f\$" "lego_${LEGO_VERSION}_checksums.txt" | sha256sum -c -
    tar -xzf "$f" -C bin lego
    "$bin" --version
    echo "$LEGO_VERSION"
    ;;
  steps) echo "issue renew renew-ari-disabled" ;;
  issue)
    if [ -n "${ACCOUNT_KEY_EC:-}" ]; then
      echo "# this CA refuses ML-DSA-44 account keys: register an EC P-384 account first"
      sudo "$bin" accounts register --server "$DIR_URL" --accept-tos --email "bench@$SUFFIX" --path "$WORK/lego" --key-type EC384 || exit $?
    fi
    run_lego ;;
  renew) run_lego --renew-force --no-random-sleep ;;
  renew-ari-disabled) run_lego --renew-force --no-random-sleep --ari-disable ;;
  *) usage_error "${1:-}" ;;
esac
