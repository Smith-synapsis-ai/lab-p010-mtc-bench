#!/usr/bin/env bash
# acme.sh, git checkout pinned by commit (not installed into the system).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
ACMESH_REF="${ACMESH_REF:-f5e0d74f8472e1088ee9c9b116da1e1ef609fe75}"
A="$WORK/acme.sh/acme.sh"

run_acmesh() {
  local rc=0
  sudo "$A" --home "$WORK/acmesh-home" --server "$DIR_URL" -d "$DOMAIN" "$@" || rc=$?
  sudo chown -R "$(id -u)" "$WORK/acmesh-home" 2>/dev/null
  local d="$WORK/acmesh-home/${DOMAIN}_mldsa"
  if [ "$rc" -eq 0 ]; then save_cert "$d/$DOMAIN.cer" "$d/$DOMAIN.key" acmesh; fi
  return "$rc"
}

case "${1:-}" in
  meta) echo '{"name":"acme.sh","homepage":"https://github.com/acmesh-official/acme.sh","kind":"client"}' ;;
  install)
    set -e
    git clone -q https://github.com/acmesh-official/acme.sh "$WORK/acme.sh"
    git -C "$WORK/acme.sh" checkout -q "$ACMESH_REF"
    echo "$("$A" --version | tail -n 1 | sed 's/^v//') (git ${ACMESH_REF:0:7})"
    ;;
  steps) echo "issue renew" ;;
  issue)
    ap=(); [ -n "${PROFILE:-}" ] && ap=(--cert-profile "$PROFILE")
    run_acmesh --issue --standalone --keylength mldsa-44 "${ap[@]}" ;;
  renew) run_acmesh --renew --force --mldsa ;;
  *) usage_error "${1:-}" ;;
esac
