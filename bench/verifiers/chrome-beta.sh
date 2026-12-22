#!/usr/bin/env bash
# Google Chrome Beta for Linux with default settings; the CA is trusted through the enterprise policy CACertificates.
set -uo pipefail
PACKAGE=google-chrome-beta BIN=/opt/google/chrome-beta/chrome NAME="Google Chrome Beta"
FLAGS=()
. "$(dirname "$0")/src/chrome-common.sh"
