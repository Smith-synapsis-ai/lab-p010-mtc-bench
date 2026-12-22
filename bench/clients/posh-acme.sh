#!/usr/bin/env bash
# Posh-ACME (PowerShell module) on the runner's PowerShell 7, from the PowerShell Gallery, checked against a pinned SHA-512.
# posh-acme-beta.sh runs this same file with the pre-release that adds ML-DSA keys.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
ID="${POSH_ID:-posh-acme}"
V="${POSH_VERSION:-4.37.1}"
SHA="${POSH_SHA512:-90NT+oTF4RwO7vFmCWZ7AcJGIZyWbyyjYfN91wtrOnk6DzIHvgwL5Ijf0LXKxDcIDYeML62/X9xQrtgW55ECWg==}"
KEYLEN="${POSH_KEYLENGTH:-}"   # empty = the module's default certificate key (RSA 3072)
M="$WORK/$ID"

# WSHDelayAfterStart: without it the CA can connect before the module's background web server listens.
# posh <PowerShell code>: run it with the module loaded and the bench CA selected; errors are printed as text.
posh() {
  cat >"$M/step.ps1" <<P
\$ErrorActionPreference = 'Stop'; \$PSStyle.OutputRendering = 'PlainText'; \$ProgressPreference = 'SilentlyContinue'
try {
  Import-Module '$M/module/Posh-ACME.psd1'
  Set-PAServer -DirectoryUrl '$DIR_URL'
  $1
  \$c = Get-PACertificate
  if (-not \$c) { throw 'Posh-ACME returned no certificate' }
  \$c | Format-List Subject, NotAfter, KeyLength, Thumbprint | Out-String | Write-Host
  Set-Content '$M/paths' (\$c.CertFile, \$c.KeyFile)
} catch { Write-Host "ERROR: \$(\$_.Exception.Message)"; Write-Host \$_.ScriptStackTrace; exit 1 }
P
  rm -f "$M/paths"
  sudo POSHACME_HOME="$M/home" POWERSHELL_TELEMETRY_OPTOUT=1 pwsh -NoLogo -NoProfile -NonInteractive -File "$M/step.ps1"
}
paths() { crt="$(sed -n 1p "$M/paths")"; key="$(sed -n 2p "$M/paths")"; }
common="-AcceptTOS -Contact 'bench@${SUFFIX:-}' -Plugin WebSelfHost -PluginArgs @{WSHDelayAfterStart=5} -Force"
[ -n "${PROFILE:-}" ] && common+=" -Profile '$PROFILE'"

case "${1:-}" in
  meta) echo "{\"name\":\"${POSH_NAME:-Posh-ACME}\",\"homepage\":\"https://poshac.me/\",\"kind\":\"client\"}" ;;
  install)
    set -e; block_public_cas; mkdir -p "$M/home" "$M/module"
    command -v pwsh >/dev/null || { echo "no PowerShell on this runner"; exit 1; }
    curl -sSfL -o "$M/m.zip" "https://www.powershellgallery.com/api/v2/package/Posh-ACME/$V"
    test "$(openssl dgst -sha512 -binary "$M/m.zip" | base64 -w0)" = "$SHA" || { echo "checksum mismatch"; exit 1; }
    unzip -q "$M/m.zip" -d "$M/module"
    pwsh --version
    echo "$V"
    ;;
  steps)
    if [ -n "$KEYLEN" ]; then echo "issue renew"
    elif [ "${CA:-}" = boulder ]; then echo "issue issue-own-csr"
    else echo "issue renew issue-own-csr"; fi ;;
  issue)
    posh "New-PACertificate '$DOMAIN' $common ${KEYLEN:+-CertKeyLength $KEYLEN} | Out-Null" || exit $?
    paths; keep_mtc "$crt" "$key" "$ID" ;;
  renew)
    need_cert "$ID"
    posh "Submit-Renewal '$DOMAIN' -Force | Out-Null" || exit $?
    paths; keep_mtc "$crt" "$key" "$ID" new ;;
  issue-own-csr)
    own_csr "$ID" || exit 1
    posh "New-PACertificate -CSRPath '$WORK/$ID-own.csr' $common | Out-Null" || exit $?
    paths; keep_mtc "$crt" "$WORK/$ID-own.key" "$ID" ;;
  *) usage_error "${1:-}" ;;
esac
