#!/usr/bin/env bash
cd "$(dirname "$0")"
export SIDILAB_CACHE="${SIDILAB_CACHE:-$HOME/.cache/sidilab}"
export RENODE="${RENODE:-$PWD/herramientas/renode}" EMBEDDEDSW="${EMBEDDEDSW:-$PWD/herramientas/embeddedsw}"
exec python3 app/servidor.py "$@"
