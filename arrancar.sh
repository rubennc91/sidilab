#!/usr/bin/env bash
cd "$(dirname "$0")"
export ZYBOLAB_CACHE="${ZYBOLAB_CACHE:-$HOME/.cache/zybolab}"
export RENODE="${RENODE:-$PWD/herramientas/renode}" EMBEDDEDSW="${EMBEDDEDSW:-$PWD/herramientas/embeddedsw}"
exec python3 app/servidor.py "$@"
