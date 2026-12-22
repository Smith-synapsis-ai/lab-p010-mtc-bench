# Shared helpers. Source this file; do not run it.
# RESULTS is the folder that becomes the workflow artifact.
: "${RESULTS:?set RESULTS}"
mkdir -p "$RESULTS"

# probe <name> <command...>: run a command, keep its full output, and record the exit code.
# It never stops the script: a failure is a result.
probe() {
  local name="$1"; shift
  echo "::group::probe $name"
  echo "+ $*" | tee "$RESULTS/$name.log"
  local rc=0
  timeout 180 "$@" >>"$RESULTS/$name.log" 2>&1 </dev/null || rc=$?
  cat "$RESULTS/$name.log"
  echo "::endgroup::"
  echo "RESULT $name exit=$rc"
  jq -cn --arg name "$name" --argjson rc "$rc" '{name:$name,exit:$rc}' >>"$RESULTS/results.jsonl"
  return 0
}
