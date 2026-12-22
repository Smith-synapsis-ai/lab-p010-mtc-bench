#!/usr/bin/env bash
# Certbot (EFF), latest pinned release from PyPI in a virtual environment.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
CERTBOT_VERSION="${CERTBOT_VERSION:-5.12.1}"
CB="$WORK/certbot/bin/certbot"

case "${1:-}" in
  meta) echo '{"name":"Certbot","homepage":"https://certbot.eff.org/","kind":"client"}' ;;
  install)
    set -e
    python3 -m venv "$WORK/certbot"
    "$WORK/certbot/bin/pip" -q install "certbot==$CERTBOT_VERSION"
    "$CB" --version 2>&1 | tail -n 1 | sed 's/^certbot //'
    ;;
  steps) echo "issue" ;;
  issue)
    pp=(); [ -n "${PROFILE:-}" ] && pp=(--preferred-profile "$PROFILE")
    rc=0
    sudo REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt "$CB" certonly --standalone -n --agree-tos \
      -m "bench@$SUFFIX" --server "$DIR_URL" -d "$DOMAIN" "${pp[@]}" \
      --config-dir "$WORK/cb" --work-dir "$WORK/cb" --logs-dir "$WORK/cb" || rc=$?
    if [ "$rc" -eq 0 ]; then save_cert "$WORK/cb/live/$DOMAIN/fullchain.pem" "$WORK/cb/live/$DOMAIN/privkey.pem" certbot; fi
    exit "$rc" ;;
  *) usage_error "${1:-}" ;;
esac
