#!/usr/bin/env bash
# Boulder, Let's Encrypt's CA software, with its own test/config-next settings (profile mtcshortlived, real HTTP-01),
# started inside this runner from the pinned tag, behind an HTTPS front. This is a test set-up, not what Let's Encrypt runs.
# usage: boulder.sh start | logs [docker compose service ...]
# Optional environment: BOULDER_TAG (another tag than bench/pins.env: the image tags are then read from that tag's own CI file),
# FRONT_PORT, FRONT_TRUST (see tls-front.sh), RAISE_RATE_LIMITS=true (Boulder's test limits, such as 2 certificates per
# registered domain, become 10000; the bench keeps Boulder's own values).
set -euo pipefail
. "$(dirname "$0")/../lib.sh"
wanted_tag="${BOULDER_TAG:-}"
. "$BENCH/pins.env"
if [ -n "$wanted_tag" ] && [ "$wanted_tag" != "$BOULDER_TAG" ]; then
  BOULDER_TAG="$wanted_tag"; BOULDER_COMMIT=""; BOULDER_TOOLS_TAG=""; BOULDER_VTCOMBOSERVER_TAG=""; BOULDER_SUNLIGHT_TAG=""
fi
B="$WORK/boulder"
phase() { echo "bench: $1 after ${SECONDS}s"; }

# ci_tag <name>: the value of <name> in the CI file of the checked-out tag, written as "NAME: value" or as a one-item list.
ci_tag() {
  awk -v n="$1:" '$1 == n && NF > 1 { print $2; exit } $1 == n { list = 1; next } list && $1 == "-" { print $2; exit }' \
    "$B/.github/workflows/boulder-ci.yml"
}
image_tags() {
  : "${BOULDER_TOOLS_TAG:=$(ci_tag BOULDER_TOOLS_TAG)}" "${BOULDER_VTCOMBOSERVER_TAG:=$(ci_tag BOULDER_VTCOMBOSERVER_TAG)}"
  : "${BOULDER_SUNLIGHT_TAG:=$(ci_tag BOULDER_SUNLIGHT_TAG)}"
  export BOULDER_TOOLS_TAG BOULDER_VTCOMBOSERVER_TAG BOULDER_SUNLIGHT_TAG
}
export COMPOSE_FILE="docker-compose.yml:docker-compose.next.yml:$BENCH/ca/boulder.override.yml"

case "${1:-}" in
  start)
    git -c advice.detachedHead=false clone -q --depth 1 -b "$BOULDER_TAG" https://github.com/letsencrypt/boulder "$B"
    cd "$B"
    commit="$(git rev-parse HEAD)"
    if [ -n "$BOULDER_COMMIT" ]; then test "$commit" = "$BOULDER_COMMIT"; fi
    image_tags
    grep -q "$BOULDER_TOOLS_TAG" .github/workflows/boulder-ci.yml   # the image tags Boulder's own CI uses at this tag
    if [ "${RAISE_RATE_LIMITS:-}" = true ]; then
      python3 -I - test/config-next/ratelimit-defaults.yml <<'PY'
import re, sys
text = open(sys.argv[1]).read()
for name in ("CertificatesPerDomain", "CertificatesPerFQDNSet", "FailedAuthorizationsPerDomainPerAccount", "NewOrdersPerAccount"):
    text, n = re.subn(rf"(?m)^({name}:\n  count: )\d+(\n  burst: )\d+$", r"\g<1>10000\g<2>10000", text)
    if n != 1:
        sys.exit(f"bench: rate limit {name} not found in {sys.argv[1]}")
open(sys.argv[1], "w").write(text)
PY
      echo "bench: Boulder's rate limits raised to 10000"
    fi
    phase "source checked out"
    docker compose pull --quiet || docker compose pull --quiet
    phase "images pulled"
    docker compose run --rm bsetup
    phase "keys and CA certificates generated"
    docker compose up -d
    phase "containers started"
    timeout 420 sh -c 'until docker compose logs boulder 2>/dev/null | grep -q "All servers running"; do sleep 3; done' || {
      docker compose ps -a; docker compose logs --tail 80 boulder; exit 1; }
    phase "Boulder answers"
    curl -sf http://localhost:4001/directory | tee "$RESULTS/directory-boulder.json"
    "$BENCH/ca/tls-front.sh" localhost:4001
    cp test/certs/webpki/mtca-1.cert.pem "$RESULTS/mtc-ca-boulder.pem"
    cat >"$WORK/ca.env" <<C
export DIR_URL=https://localhost:${FRONT_PORT:-14443}/directory PROFILE=mtcshortlived SUFFIX=boulder-bench.com
export CA_PEM=$B/test/certs/webpki/mtca-1.cert.pem OTHER_CA_PEM=$B/test/certs/webpki/mtca-2.cert.pem
export CA_VERSION="Boulder $BOULDER_TAG (test/config-next)"
C
    echo "Boulder $BOULDER_TAG ($commit), config-next"
    ;;
  logs) cd "$B" && image_tags && docker compose logs --no-color "${@:2}" ;;
  *) usage_error "${1:-}" ;;
esac
