#!/usr/bin/env bash
# The driver. One CA per call:
#   1. start the CA inside this runner (never a public CA),
#   2. install every component and record its version,
#   3. every ACME client asks for an MTC and renews it,
#   4. the first client that got one hands it to every server; every verifier connects to every server,
#   5. negative controls (must fail), then scenarios.
# usage: bench/run.sh boulder|cactus      ONLY=<comma ids> limits the components (lego and openssl-mtcbranch always run).
set -uo pipefail
ca="${1:?usage: run.sh boulder|cactus}"
export CA="$ca"
BENCH="$(cd "$(dirname "$0")" && pwd)"; export BENCH
. "$BENCH/lib.sh"

only=",${ONLY:-},"
always=",lego,openssl-mtcbranch,"
want() { [ "$only" = ",," ] || [[ "$only" == *",$1,"* ]] || [[ "$always" == *",$1,"* ]]; }
SERVE_ORDER="lego acmesh"

# Ordered component files of one kind: SERVE_ORDER first for clients, then by name.
components() {
  local dir="$BENCH/$1" id f
  if [ "$1" = clients ]; then
    for id in $SERVE_ORDER; do [ -f "$dir/$id.sh" ] && echo "$dir/$id.sh"; done
  fi
  for f in "$dir"/*.sh; do
    [ -f "$f" ] || continue
    id="$(basename "$f" .sh)"
    if [ "$1" = clients ] && [[ " $SERVE_ORDER " == *" $id "* ]]; then continue; fi
    echo "$f"
  done
}

echo "::group::common packages"
sudo apt-get update -q >/dev/null
sudo apt-get install -y -q socat nginx netcat-openbsd psmisc jq >/dev/null
sudo systemctl stop nginx 2>/dev/null || true
sudo systemctl disable nginx 2>/dev/null || true
echo "::endgroup::"

# 1. The CA
PROBE_TIMEOUT=1200 probe "ca--$ca" kind=ca id="$ca" step=start -- "$BENCH/ca/$ca.sh" start || {
  echo "::error::the $ca CA did not start; no component was tested"; exit 1; }
. "$WORK/ca.env"
echo "CA $ca: DIR_URL=$DIR_URL PROFILE=${PROFILE:-<none>} SUFFIX=$SUFFIX CA_PEM=$CA_PEM"

# 2. Install every wanted component, once per id and kind
declare -A installed=()
for kind in clients servers verifiers scenarios; do
  k="${kind%s}"
  while read -r f; do
    [ -n "$f" ] || continue
    id="$(basename "$f" .sh)"; want "$id" || continue
    meta="$("$f" meta 2>/dev/null)" && echo "$meta" | jq -e . >/dev/null 2>&1 && record kind=meta id="$id" of="$k" meta="$meta"
    if PROBE_TIMEOUT=900 probe "install--$k--$id" kind=install of="$k" id="$id" -- "$f" install; then
      installed["$k:$id"]=1
      record kind=version of="$k" id="$id" version="$(tail -n 1 "$RESULTS/install--$k--$id.log")"
    fi
  done < <(components "$kind")
done

# 3. ACME clients: each on its own registered domain (Boulder's test config allows 2 certificates per domain)
while read -r f; do
  [ -n "$f" ] || continue
  id="$(basename "$f" .sh)"; [ -n "${installed[client:$id]:-}" ] || continue
  export DOMAIN="$id-$SUFFIX"
  for step in $("$f" steps); do
    free_port80
    before="$(sha256sum "$CERTS/$id.crt" 2>/dev/null | cut -c1-64)"
    if probe "client--$id--$step" kind=client id="$id" step="$step" -- "$f" "$step" && [ -s "$CERTS/$id.crt" ]; then
      # Exit 0 only says the client got A certificate: record what it got (an MTC has signature OID 1.3.6.1.5.5.7.6.67).
      after="$(sha256sum "$CERTS/$id.crt" | cut -c1-64)"
      record kind=cert id="$id" step="$step" sha256="$after" new="$([ "$after" != "$before" ] && echo yes || echo no)" \
        sig_alg="$(openssl x509 -in "$CERTS/$id.crt" -noout -text 2>/dev/null | awk '/Signature Algorithm/{print $3; exit}')" \
        pem_blocks="$(grep -c -- '-----BEGIN CERTIFICATE-----' "$CERTS/$id.crt")"
    fi
  done
  unset DOMAIN
done < <(components clients)
free_port80

# 4. The reference certificate: the first client (in SERVE_ORDER, then by name) that holds one
REF_ID=""
while read -r f; do
  id="$(basename "$f" .sh)"
  if [ -s "$CERTS/$id.crt" ] && [ -s "$CERTS/$id.key" ]; then REF_ID="$id"; break; fi
done < <(components clients)
if [ -z "$REF_ID" ]; then
  record kind=cert id=none
  echo "::warning::no client got a certificate from $ca; servers, verifiers and scenarios were not run"
  exit 0
fi
export REF_ID REF_CRT="$CERTS/$REF_ID.crt" REF_KEY="$CERTS/$REF_ID.key" REF_NAME="$REF_ID-$SUFFIX"
cp "$REF_CRT" "$RESULTS/served-$ca.pem"
record kind=cert id="$REF_ID" ref=yes name="$REF_NAME" \
  sha256="$(openssl x509 -in "$REF_CRT" -noout -fingerprint -sha256 2>/dev/null | cut -d= -f2)" \
  sig_alg="$(openssl x509 -in "$REF_CRT" -noout -text 2>/dev/null | awk '/Signature Algorithm/{print $3; exit}')"
"$OPENSSL_MTC/bin/openssl" x509 -in "$REF_CRT" -noout -text >"$RESULTS/served-$ca.txt" 2>&1 || true

# 5. Servers x verifiers
port=9440
endpoints=()
while read -r f; do
  [ -n "$f" ] || continue
  sid="$(basename "$f" .sh)"; [ -n "${installed[server:$sid]:-}" ] || continue
  for variant in $("$f" variants); do
    port=$((port + 1))
    if probe "server--$sid--$variant" kind=server id="$sid" variant="$variant" step=start -- \
        "$f" start "$variant" "$port" "$REF_CRT" "$REF_KEY" "$REF_NAME"; then
      endpoints+=("$sid:$variant:$port")
    fi
  done
done < <(components servers)

for ep in "${endpoints[@]}"; do
  IFS=: read -r sid variant p <<<"$ep"
  while read -r f; do
    [ -n "$f" ] || continue
    vid="$(basename "$f" .sh)"; [ -n "${installed[verifier:$vid]:-}" ] || continue
    probe "verify--$vid--$sid--$variant" kind=verifier id="$vid" server="$sid" variant="$variant" step=verify -- \
      "$f" verify "$p" "$REF_NAME" "$CA_PEM"
  done < <(components verifiers)
done

# 6. Negative controls: both must FAIL, or a "verified" above means nothing
mv_="$BENCH/verifiers/openssl-mtcbranch.sh"; ms_="$BENCH/servers/openssl-mtcbranch.sh"
python3 -I - "$REF_CRT" "$WORK/tampered.pem" <<'PY'
import base64, re, sys
b = bytearray(base64.b64decode(re.search(r"-----BEGIN CERTIFICATE-----(.*?)-----END", open(sys.argv[1]).read(), re.S).group(1)))
b[-200] ^= 1  # inside the last signature/proof bytes
open(sys.argv[2], "w").write("-----BEGIN CERTIFICATE-----\n" + base64.encodebytes(bytes(b)).decode() + "-----END CERTIFICATE-----\n")
PY
if "$ms_" start default 9601 "$WORK/tampered.pem" "$REF_KEY" "$REF_NAME" >/dev/null 2>&1; then
  probe "control--tampered" kind=control id=tampered expect=fail step=verify -- "$mv_" verify 9601 "$REF_NAME" "$CA_PEM"
fi
if [ -n "${OTHER_CA_PEM:-}" ] && "$ms_" start default 9602 "$REF_CRT" "$REF_KEY" "$REF_NAME" >/dev/null 2>&1; then
  probe "control--wrong-ca" kind=control id=wrong-ca expect=fail step=verify -- "$mv_" verify 9602 "$REF_NAME" "$OTHER_CA_PEM"
fi

# 7. Scenarios record their own probes
while read -r f; do
  [ -n "$f" ] || continue
  id="$(basename "$f" .sh)"; [ -n "${installed[scenario:$id]:-}" ] || continue
  echo "::group::scenario $id"
  PROBE_TIMEOUT=900 timeout 1200 "$f" run || echo "scenario $id ended with exit $?"
  echo "::endgroup::"
done < <(components scenarios)

"$BENCH/ca/$ca.sh" logs >"$RESULTS/ca-$ca-containers.log" 2>&1 || true
exit 0
