# Shared by the chrome-*.sh verifiers; they set PACKAGE, BIN, NAME and FLAGS (array), then source this file.
# Chrome updates itself on people's machines, so the bench installs what Google's own Linux repository offers for the
# channel on that day (apt checks Google's signature) and prints the exact version. How Chrome is asked: chrome.py.
. "$(dirname "$0")/../lib.sh"

chrome_py() {
  local f args=()
  for f in "${FLAGS[@]}"; do args+=(--flag="$f"); done
  python3 -I "$BENCH/verifiers/src/chrome.py" --bin "$BIN" --dir "$WORK/chrome" "${args[@]}" "$@"
}

case "${1:-}" in
  meta) echo "{\"name\":\"$NAME\",\"homepage\":\"https://www.google.com/chrome/\",\"kind\":\"verifier\"}" ;;
  install)
    set -e
    list=/etc/apt/sources.list.d/mtc-bench-chrome.list
    if [ ! -f "$list" ]; then
      sudo rm -f /etc/apt/sources.list.d/google-chrome*
      curl -fsSL https://dl.google.com/linux/linux_signing_key.pub | sudo gpg --batch --yes --dearmor -o /usr/share/keyrings/mtc-bench-chrome.gpg
      echo "deb [arch=amd64 signed-by=/usr/share/keyrings/mtc-bench-chrome.gpg] https://dl.google.com/linux/chrome/deb/ stable main" | sudo tee "$list" >/dev/null
      sudo apt-get update -q >/dev/null
    fi
    sudo apt-get install -y -q "$PACKAGE" >/dev/null
    chrome_py --self-check   # policy loaded, control certificate accepted, untrusted one refused; if not, nothing is tested
    "$BIN" --version | grep -oE '[0-9]+(\.[0-9]+){3}'
    ;;
  verify) chrome_py "$2" "$3" "$4" ;;
  *) usage_error "${1:-}" ;;
esac
