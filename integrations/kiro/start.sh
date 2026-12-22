#!/usr/bin/env bash
set -eu
umask 077
cd -- "$(dirname -- "$0")"
. ./env.sh
if ! command -v python3 >/dev/null || ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
  echo 'Install Python 3.10 or newer as described in the README.' >&2
  exit 1
fi
exec python3 -B client.py "$@"
