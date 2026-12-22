#!/usr/bin/env bash
# Posh-ACME's pre-release: its change log says it adds ML-DSA keys and starts Merkle Tree Certificate handling.
set -uo pipefail
export POSH_ID=posh-acme-beta POSH_NAME="Posh-ACME (pre-release)" POSH_VERSION=4.38.0-beta2 POSH_KEYLENGTH=ml-dsa-44
export POSH_SHA512="temKAj2dnV1MQZ0cL/sso8CtOCyfzWGtXiujbYDFFZf3egwZi6VMUTSbHQKiuqtDlplnkQNwXrkShMxfm2q0Rg=="
exec "$(dirname "$0")/posh-acme.sh" "$@"
