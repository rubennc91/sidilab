#!/usr/bin/env bash
# Instala lo necesario en Ubuntu 24.04 (o WSL2). Si ya esta todo, no hace nada.
set -euo pipefail
cd "$(dirname "$0")"
case "$PWD" in *" "*) echo "Copia la carpeta a una ruta sin espacios, por ejemplo ~/sidilab"; exit 1;; esac
. /etc/os-release
if [ "${ID:-}" = ubuntu ] && [ "${VERSION_ID%%.*}" -lt 24 ]; then echo "Hace falta Ubuntu 24.04 o posterior; tienes $VERSION_ID"; exit 1; fi
falta=""
for c in curl git python3 make g++ ghdl verilator arm-none-eabi-gcc riscv64-unknown-elf-gcc; do command -v $c >/dev/null || falta="$falta $c"; done
[ -e /usr/lib/arm-none-eabi/newlib ] || [ -e /usr/lib/arm-none-eabi/lib/libc.a ] || falta="$falta newlib"
[ -e /usr/lib/picolibc/riscv64-unknown-elf/include/stdio.h ] || falta="$falta picolibc"
if [ -n "$falta" ]; then
  echo "Instalando herramientas:$falta (te pedira tu clave de Ubuntu)"
  sudo apt-get update
  sudo apt-get install -y curl git python3 make g++ ghdl verilator gcc-arm-none-eabi libnewlib-arm-none-eabi gdb-multiarch iproute2 gcc-riscv64-unknown-elf picolibc-riscv64-unknown-elf
fi
mkdir -p herramientas
if [ ! -x herramientas/renode/renode ]; then
  echo "Descargando Renode 1.16.0..."
  rm -rf herramientas/renode.tmp; mkdir herramientas/renode.tmp
  curl -fL https://github.com/renode/renode/releases/download/v1.16.0/renode-1.16.0.linux-portable-dotnet.tar.gz | tar xz -C herramientas/renode.tmp --strip-components=1
  mv herramientas/renode.tmp herramientas/renode
fi
if [ ! -d herramientas/embeddedsw ]; then
  echo "Descargando las librerias de Xilinx 2019.2..."
  rm -rf herramientas/esw.tmp
  git clone -q --depth 1 --branch xilinx-v2019.2 --filter=blob:none --sparse https://github.com/Xilinx/embeddedsw.git herramientas/esw.tmp
  git -C herramientas/esw.tmp sparse-checkout set lib/bsp/standalone XilinxProcessorIPLib/drivers/scugic XilinxProcessorIPLib/drivers/uartps XilinxProcessorIPLib/drivers/gpio XilinxProcessorIPLib/drivers/scutimer
  mv herramientas/esw.tmp herramientas/embeddedsw
fi
# Instalaciones anteriores: añadir los controladores de GPIO y del temporizador (guías del itinerario de software)
if [ ! -d herramientas/embeddedsw/XilinxProcessorIPLib/drivers/gpio ]; then
  git -C herramientas/embeddedsw sparse-checkout add XilinxProcessorIPLib/drivers/gpio XilinxProcessorIPLib/drivers/scutimer
fi
if [ ! -d herramientas/neorv32/rtl/core ]; then
  echo "Descargando NEORV32 v1.14.0 (procesador RISC-V)..."
  rm -rf herramientas/neorv32.tmp
  git clone -q --depth 1 --branch v1.14.0 --filter=blob:none --sparse https://github.com/stnolting/neorv32.git herramientas/neorv32.tmp
  git -C herramientas/neorv32.tmp sparse-checkout set rtl/core rtl/verilog/modules sw/lib sw/common
  mv herramientas/neorv32.tmp herramientas/neorv32
fi
echo "Herramientas listas."
