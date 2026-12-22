# Shared helpers for the bench. Source this file; do not run it.
# The contract every component follows is in bench/README.md.
: "${RESULTS:?set RESULTS}"
: "${WORK:?set WORK}"
BENCH="${BENCH:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
CERTS="${CERTS:-$WORK/certs}"
OPENSSL_MTC="${OPENSSL_MTC:-/opt/openssl-mtc}"
export RESULTS WORK BENCH CERTS OPENSSL_MTC
export LD_LIBRARY_PATH=   # each openssl finds its own libraries (rpath)
mkdir -p "$RESULTS" "$WORK/bin" "$CERTS"
# What the CA start script wrote: DIR_URL PROFILE SUFFIX CA_PEM OTHER_CA_PEM and CA-specific notes.
if [ -f "$WORK/ca.env" ]; then . "$WORK/ca.env"; fi

# record key=value ... : append one record to results.jsonl.
# exit, secs and meta are JSON values; everything else is a string. "ca" is added from $CA.
record() {
  local args=(--arg ca "${CA:-}") expr='{ca:$ca' f k v
  for f in "$@"; do
    k="${f%%=*}"; v="${f#*=}"
    case "$k" in exit|secs|meta) args+=(--argjson "$k" "$v") ;; *) args+=(--arg "$k" "$v") ;; esac
    expr+=",$k:\$$k"
  done
  jq -cn "${args[@]}" "$expr}" >>"$RESULTS/results.jsonl"
}

# probe <log-name> <field=value ...> -- <command ...>
# Run a command with a timeout, keep its full output in $RESULTS/<log-name>.log, record the exit code.
# A failure is a result: probe never stops the caller. It returns the command's exit code.
probe() {
  local log="$1"; shift
  local fields=()
  while [ $# -gt 0 ] && [ "$1" != "--" ]; do fields+=("$1"); shift; done
  shift
  echo "::group::$log"
  echo "+ $*" >"$RESULTS/$log.log"
  local rc=0 t0=$SECONDS
  timeout "${PROBE_TIMEOUT:-180}" "$@" >>"$RESULTS/$log.log" 2>&1 </dev/null || rc=$?
  cat "$RESULTS/$log.log"
  echo "::endgroup::"
  echo "RESULT $log exit=$rc"
  record "${fields[@]}" exit="$rc" secs="$((SECONDS - t0))" log="$log.log"
  return "$rc"
}

# wait_port <port> [seconds]: wait until something listens on localhost:<port>.
wait_port() {
  local i
  for i in $(seq 1 "${2:-15}"); do nc -z localhost "$1" 2>/dev/null && return 0; sleep 1; done
  return 1
}

# free_port80: HTTP-01 standalone clients need port 80; stop whatever a previous client left there.
free_port80() { sudo fuser -k -n tcp 80 >/dev/null 2>&1 || true; sleep 1; }

# make_mldsa_key <out.key>  /  make_csr <domain> <key> <out.csr>   (distro OpenSSL 3.5 knows ML-DSA)
make_mldsa_key() { openssl genpkey -algorithm ML-DSA-44 -out "$1"; }
make_csr() { openssl req -new -key "$2" -subj "/CN=$1" -addext "subjectAltName=DNS:$1" -out "$3"; }

# save_cert <crt.pem> <key.pem> <id>: keep a client's certificate for the servers. Keys never go to $RESULTS.
save_cert() {
  sudo cat "$1" >"$CERTS/$3.crt" && sudo cat "$2" >"$CERTS/$3.key" && chmod 600 "$CERTS/$3.key"
}

# usage_error: for unknown subcommands.
usage_error() { echo "unknown subcommand: ${1:-<none>}" >&2; exit 2; }
