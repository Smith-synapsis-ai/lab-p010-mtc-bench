#!/usr/bin/env bash
# The "MTC test CA" action: checks the runner, starts the CA with the bench's own scripts (bench/ca/), writes the outputs.
set -euo pipefail
fail() { echo "::error title=MTC test CA::$1"; exit 1; }

ca="$MTC_CA" port="$MTC_PORT"
case "$ca" in boulder|cactus) ;; *) fail "Input 'ca' must be boulder or cactus, not '$ca'." ;; esac
case "$MTC_TRUST_SYSTEM" in true|false) ;; *) fail "Input 'trust-system' must be true or false, not '$MTC_TRUST_SYSTEM'." ;; esac
case "$MTC_RATE_LIMITS" in raised|boulder) ;; *) fail "Input 'rate-limits' must be raised or boulder, not '$MTC_RATE_LIMITS'." ;; esac
[[ "$port" =~ ^[1-9][0-9]{0,4}$ ]] || fail "Input 'port' must be a port number, not '$port'."
command -v sudo >/dev/null || fail "This action needs sudo. It is made for GitHub-hosted runners, not for jobs with 'container:'."

base="$RUNNER_TEMP/mtc-test-ca"
[ ! -e "$base" ] || fail "An MTC test CA was already started in this job. Use one job per CA."
bench="$(cd "$(dirname "${BASH_SOURCE[0]}")/../bench" && pwd)"

ports=("$port")
if [ "$ca" = boulder ]; then
  [ "${RUNNER_ARCH:-}" = X64 ] || fail "Boulder's test images exist only for x86-64 (this runner: ${RUNNER_ARCH:-unknown}). Use an x86-64 runner or ca: cactus."
  docker compose version >/dev/null 2>&1 || fail "ca: boulder needs Docker with 'docker compose'."
  ports+=(4001 4003)
else
  command -v go >/dev/null || fail "ca: cactus is built from source and needs Go. GitHub's Ubuntu runners have it; or run actions/setup-go first."
  ports+=(14000 14080 14090)
fi
for p in "${ports[@]}"; do
  if (exec 3<>"/dev/tcp/127.0.0.1/$p") 2>/dev/null; then fail "Port $p is in use, and the CA needs it."; fi
done

packages=()
command -v nginx >/dev/null || packages+=(nginx)
command -v jq >/dev/null || packages+=(jq)
if [ "${#packages[@]}" -gt 0 ]; then
  echo "::group::Install ${packages[*]}"
  sudo apt-get update -q >/dev/null
  sudo apt-get install -y -q "${packages[@]}" >/dev/null
  # A new nginx package starts a web server on port 80. HTTP-01 needs that port for the ACME client.
  if command -v systemctl >/dev/null && [[ " ${packages[*]} " == *" nginx "* ]]; then
    sudo systemctl disable --now nginx >/dev/null 2>&1 || true
  fi
  echo "::endgroup::"
fi

export WORK="$base/work" RESULTS="$base/info" BENCH="$bench" CERTS="$base/work/certs" CA="$ca"
export FRONT_PORT="$port" FRONT_TRUST="$MTC_TRUST_SYSTEM"
export BOULDER_TAG="$MTC_BOULDER_TAG" CACTUS_REF="$MTC_CACTUS_REF"
export GOTOOLCHAIN=auto   # cactus needs a newer Go than the runner may have; actions/setup-go switches the download off
if [ "$MTC_RATE_LIMITS" = raised ]; then export RAISE_RATE_LIMITS=true; else export RAISE_RATE_LIMITS=false; fi
mkdir -p "$WORK" "$RESULTS"

cat >"$base/logs.sh" <<L
#!/usr/bin/env bash
# Prints the logs of the MTC test CA. For Boulder: of its main container, or of the Docker Compose services you name.
export WORK='$WORK' RESULTS='$RESULTS' BENCH='$BENCH' CERTS='$CERTS' CA='$CA' BOULDER_TAG='$BOULDER_TAG' CACTUS_REF='$CACTUS_REF'
exec '$bench/ca/$ca.sh' logs "\${@:-boulder}"
L
chmod +x "$base/logs.sh"

echo "::group::Start $ca"
if ! "$bench/ca/$ca.sh" start; then
  echo "::endgroup::"
  echo "::group::Logs of $ca"; "$base/logs.sh" 2>&1 | tail -n 100 || true; echo "::endgroup::"
  fail "$ca did not start. The step log above says why."
fi
echo "::endgroup::"
. "$WORK/ca.env"

# The ACME client needs port 80 for HTTP-01 and port 443 for TLS-ALPN-01. Say so now if something else listens there.
if [ "$ca" = boulder ] && command -v ss >/dev/null; then
  for p in 80 443; do
    who="$(sudo ss -Hltnp "sport = :$p" || true)"
    [ -z "$who" ] || echo "::warning title=MTC test CA::Something already listens on port $p: $(tr -s ' ' <<<"$who" | head -n 1). If your ACME client cannot listen there, let it listen on 64.112.117.1:$p, the address that Boulder connects to."
  done
fi

suffix=example.com dns_api=""
if [ "$ca" = boulder ]; then dns_api=http://10.77.77.77:8055; fi
{
  echo "directory-url=$DIR_URL"
  echo "profile=$PROFILE"
  echo "front-ca-pem=$WORK/front/ca.pem"
  echo "mtc-ca-pem=$CA_PEM"
  echo "domain-suffix=$suffix"
  echo "dns-api=$dns_api"
  echo "ca-version=$CA_VERSION"
  echo "logs-command=bash $base/logs.sh"
} | tee -a "$GITHUB_OUTPUT"
echo "$CA_VERSION is ready after ${SECONDS}s: $DIR_URL${PROFILE:+ (ACME profile: $PROFILE)}"
