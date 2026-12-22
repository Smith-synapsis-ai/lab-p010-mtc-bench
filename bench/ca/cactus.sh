#!/usr/bin/env bash
# cactus, a test-only MTC CA (validation switched off), built from a pinned commit, behind an HTTPS front.
# It also issues landmark-relative certificates, which Boulder does not implement yet.
# usage: cactus.sh start | logs       Optional environment: CACTUS_REF, FRONT_PORT, FRONT_TRUST (see tls-front.sh)
set -euo pipefail
. "$(dirname "$0")/../lib.sh"
wanted_ref="${CACTUS_REF:-}"
. "$BENCH/pins.env"
CACTUS_REF="${wanted_ref:-$CACTUS_REF}"
C="$WORK/cactus"

case "${1:-}" in
  start)
    git clone -q https://github.com/mcpherrinm/cactus "$C"
    cd "$C" && git checkout -q "$CACTUS_REF"
    make build
    jq '.landmarks.time_between_landmarks_ms=10000 | .data_dir="'"$WORK"'/cactus-data" | .acme.external_url="https://localhost:'"${FRONT_PORT:-14443}"'"' \
      config-example.json >config.json
    mkdir -p "$WORK/cactus-data/keys"
    setsid -f ./bin/cactus -config config.json >"$RESULTS/cactus-server.log" 2>&1 </dev/null
    timeout 30 sh -c 'until curl -sf http://localhost:14000/directory; do sleep 1; done'
    curl -sf http://localhost:14080/ca-certificate -o "$WORK/mtc-ca-cactus.pem"
    cp "$WORK/mtc-ca-cactus.pem" "$RESULTS/mtc-ca-cactus.pem"
    "$BENCH/ca/tls-front.sh" localhost:14000
    cat >"$WORK/ca.env" <<E
export DIR_URL=https://localhost:${FRONT_PORT:-14443}/directory PROFILE= SUFFIX=cactus-bench.com
export CA_PEM=$WORK/mtc-ca-cactus.pem OTHER_CA_PEM=
export CA_VERSION="cactus ${CACTUS_REF:0:7}"
# cactus refuses ML-DSA-44 ACME account keys (badSignatureAlgorithm); clients that sign with the certificate key type need an EC account
export ACCOUNT_KEY_EC=1
export CACTUS_CLI=$C/bin/cactus-cli CACTUS_LOG_URL=http://localhost:14080/1
E
    echo "cactus ${CACTUS_REF}"
    ;;
  logs) cat "$RESULTS/cactus-server.log" ;;
  *) usage_error "${1:-}" ;;
esac
