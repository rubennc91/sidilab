#!/usr/bin/env bash
# Lo llama SiDiLab.bat. Copia el programa a la carpeta de Linux (sin espacios ni OneDrive), instala lo que falte y lo arranca.
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
D="$HOME/zybolab"   # carpeta de trabajo en Linux (nombre antiguo, con las herramientas ya instaladas)
mkdir -p "$D"
rm -rf "$D/app"
cp -r "$AQUI/app" "$AQUI/instalar.sh" "$AQUI/arrancar.sh" "$D/"
sed -i 's/\r$//' "$D"/*.sh
cd "$D"
bash ./instalar.sh
( for _ in $(seq 180); do
    if curl -fs http://localhost:8000/api/catalogo >/dev/null 2>&1; then
      command -v cmd.exe >/dev/null && (cd /mnt/c && cmd.exe /c start http://localhost:8000 >/dev/null 2>&1) || true
      break
    fi; sleep 1
  done ) &
echo "Para cerrar SiDiLab pulsa Ctrl+C o cierra esta ventana."
bash ./arrancar.sh "$@"
