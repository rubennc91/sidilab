#!/usr/bin/env bash
cd "$(dirname "$0")"
export SIDILAB_CACHE="${SIDILAB_CACHE:-$HOME/.cache/sidilab}"
export RENODE="${RENODE:-$PWD/herramientas/renode}" EMBEDDEDSW="${EMBEDDEDSW:-$PWD/herramientas/embeddedsw}" NEORV32="${NEORV32:-$PWD/herramientas/neorv32}"
exec python3 app/servidor.py "$@"
