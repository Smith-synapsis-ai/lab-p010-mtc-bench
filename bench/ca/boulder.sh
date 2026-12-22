#!/usr/bin/env bash
# Boulder, Let's Encrypt's CA software, with its own test/config-next settings (profile mtcshortlived, real HTTP-01),
# started inside this runner from the pinned tag, behind an HTTPS front. This is a test set-up, not what Let's Encrypt runs.
# usage: boulder.sh start | logs
set -euo pipefail
. "$(dirname "$0")/../lib.sh"
: "${BOULDER_TAG:?}" "${BOULDER_COMMIT:?}" "${BOULDER_TOOLS_TAG:?}"
export COMPOSE_FILE="docker-compose.yml:docker-compose.next.yml:$BENCH/ca/boulder.override.yml"
B="$WORK/boulder"

case "${1:-}" in
  start)
    git clone -q --depth 1 -b "$BOULDER_TAG" https://github.com/letsencrypt/boulder "$B"
    cd "$B"
    test "$(git rev-parse HEAD)" = "$BOULDER_COMMIT"
    grep -q "$BOULDER_TOOLS_TAG" .github/workflows/boulder-ci.yml   # the image tags Boulder's own CI uses at this tag
    docker compose pull --quiet || docker compose pull --quiet
    docker compose run --rm bsetup
    docker compose up -d
    timeout 420 sh -c 'until docker compose logs boulder 2>/dev/null | grep -q "All servers running"; do sleep 3; done' || {
      docker compose ps -a; docker compose logs --tail 80 boulder; exit 1; }
    curl -sf http://localhost:4001/directory | tee "$RESULTS/directory-boulder.json"
    "$BENCH/ca/tls-front.sh" localhost:4001
    cp test/certs/webpki/mtca-1.cert.pem "$RESULTS/mtc-ca-boulder.pem"
    cat >"$WORK/ca.env" <<E
export DIR_URL=https://localhost:14443/directory PROFILE=mtcshortlived SUFFIX=boulder-bench.com
export CA_PEM=$B/test/certs/webpki/mtca-1.cert.pem OTHER_CA_PEM=$B/test/certs/webpki/mtca-2.cert.pem
export CA_VERSION="Boulder $BOULDER_TAG (test/config-next)"
E
    echo "Boulder $BOULDER_TAG ($BOULDER_COMMIT), config-next"
    ;;
  logs) cd "$B" && docker compose logs --no-color ;;
  *) usage_error "${1:-}" ;;
esac
