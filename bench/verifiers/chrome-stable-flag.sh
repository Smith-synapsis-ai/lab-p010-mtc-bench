#!/usr/bin/env bash
# Google Chrome Stable for Linux with MTC verification switched on by hand (chrome://flags/#verify-mtcs);
# the CA is trusted through the enterprise policy CACertificates.
set -uo pipefail
PACKAGE=google-chrome-stable BIN=/opt/google/chrome/chrome NAME="Google Chrome Stable with --enable-features=VerifyMTCs"
FLAGS=(--enable-features=VerifyMTCs)
. "$(dirname "$0")/src/chrome-common.sh"
