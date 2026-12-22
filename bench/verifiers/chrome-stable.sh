#!/usr/bin/env bash
# Google Chrome Stable for Linux with default settings; the CA is trusted through the enterprise policy CACertificates.
set -uo pipefail
PACKAGE=google-chrome-stable BIN=/opt/google/chrome/chrome NAME="Google Chrome Stable"
FLAGS=()
. "$(dirname "$0")/src/chrome-common.sh"
