#!/usr/bin/env bash
# ZyboLab para alumnos con Docker (macOS: doble clic; Linux: bash ZyboLab.command).
IMAGEN="ghcr.io/rubennc91/zybolab:latest"
PUERTO=8000
cd "$(dirname "$0")"
if ! command -v docker >/dev/null; then
  echo "Falta Docker Desktop: https://www.docker.com/products/docker-desktop/"; read -rp "Pulsa Intro para salir"; exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Arrancando Docker..."; [ "$(uname)" = Darwin ] && open -a Docker
  for _ in $(seq 60); do sleep 3; docker info >/dev/null 2>&1 && break; done
  docker info >/dev/null 2>&1 || { echo "Docker no arranca. Ábrelo a mano y vuelve a lanzar ZyboLab."; read -rp "Intro para salir"; exit 1; }
fi
echo "Buscando actualizaciones de ZyboLab (la primera vez tarda unos minutos)..."
docker pull --platform linux/amd64 "$IMAGEN" || echo "No se ha podido actualizar; se usa la versión ya descargada."
docker rm -f zybolab >/dev/null 2>&1
while [ "$PUERTO" -lt 8020 ] && (echo >"/dev/tcp/127.0.0.1/$PUERTO") 2>/dev/null; do PUERTO=$((PUERTO + 1)); done
docker run -d --rm --platform linux/amd64 --name zybolab -p 127.0.0.1:$PUERTO:8000 "$IMAGEN" >/dev/null || { echo "No se ha podido arrancar ZyboLab. ¿Está ocupado el puerto $PUERTO?"; read -rp "Intro para salir"; exit 1; }
trap 'docker stop zybolab >/dev/null 2>&1' EXIT
for _ in $(seq 30); do curl -fs "http://localhost:$PUERTO/api/catalogo" >/dev/null 2>&1 && break; sleep 1; done
URL="http://localhost:$PUERTO"; (open "$URL" 2>/dev/null || xdg-open "$URL" 2>/dev/null) &
echo; echo "ZyboLab está abierto en $URL. Guarda tu trabajo con «Guardar proyecto» antes de cerrar."
read -rp "Pulsa Intro aquí para cerrar ZyboLab."
