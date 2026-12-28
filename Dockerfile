# SiDiLab en un contenedor: Windows, macOS (Intel) o Linux con Docker.
#   docker build -t sidilab .                                  (imagen de alumno: sin soluciones)
#   docker build --target profesor -t sidilab-profesor .       (con soluciones y pruebas)
#   docker run --rm -p 127.0.0.1:8000:8000 sidilab
#   docker run --rm -p 127.0.0.1:8000:8000 sidilab-profesor --profesor
# Ubuntu fijado por su huella: si cambiara, se rehacen todas las capas de herramientas y quien tenga SiDiLab instalado
# tendría que reinstalar en vez de pulsar «Actualizar ahora» (instalador/github/imagen.yml lo comprueba).
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09 AS profesor
# Sin paquetes recomendados y solo con la biblioteca ARM del Cortex-A9 (thumb/v7-a+fp/hard): de 5 GB a una fracción.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git python3 make g++ ghdl ghdl-mcode verilator gcc-arm-none-eabi libnewlib-arm-none-eabi gdb-multiarch iproute2 libicu74 \
 && rm -rf /var/lib/apt/lists/* /usr/share/doc/* /usr/share/man/* \
 && for b in /usr/lib/arm-none-eabi/lib /usr/lib/gcc/arm-none-eabi/*; do \
      rm -rf "$b/arm"; \
      find "$b/thumb" -mindepth 1 -maxdepth 1 ! -name 'v7-a+fp' -exec rm -rf {} +; \
      find "$b/thumb/v7-a+fp" -mindepth 1 -maxdepth 1 ! -name hard -exec rm -rf {} +; \
    done \
 && test -f /usr/lib/arm-none-eabi/lib/thumb/v7-a+fp/hard/libc.a
# Procesador RISC-V NEORV32 (fase N6): GCC 13 de RISC-V con picolibc, solo con la variante rv32im/ilp32 que usa SiDiLab
# (de más de 1 GB a unos 20 MB), y NEORV32 v1.14.0 (BSD-3-Clause): el VHDL del núcleo, la IMEM en Verilog y la biblioteca C.
RUN apt-get update && apt-get install -y --no-install-recommends gcc-riscv64-unknown-elf picolibc-riscv64-unknown-elf \
 && rm -rf /var/lib/apt/lists/* /usr/share/doc/* /usr/share/man/* /usr/lib/picolibc/riscv64-unknown-elf/lib/release \
 && for b in /usr/lib/picolibc/riscv64-unknown-elf/lib /usr/lib/gcc/riscv64-unknown-elf/*; do \
      find "$b" -mindepth 1 -maxdepth 1 -type d -name 'rv*' ! -name rv32im -exec rm -rf {} +; \
      find "$b/rv32im" -mindepth 1 -maxdepth 1 -type d ! -name ilp32 -exec rm -rf {} +; \
    done \
 && rm -f /usr/lib/gcc/riscv64-unknown-elf/*/cc1plus \
 && test -f /usr/lib/picolibc/riscv64-unknown-elf/lib/rv32im/ilp32/libc.a
RUN git clone -q --depth 1 --branch v1.14.0 --filter=blob:none --sparse https://github.com/stnolting/neorv32.git /opt/neorv32 \
 && cd /opt/neorv32 && git sparse-checkout set rtl/core rtl/verilog/modules sw/lib sw/common && rm -rf .git
RUN mkdir -p /opt/renode && curl -fsSL https://github.com/renode/renode/releases/download/v1.16.0/renode-1.16.0.linux-portable-dotnet.tar.gz | tar xz -C /opt/renode --strip-components=1
RUN git clone -q --depth 1 --branch xilinx-v2019.2 --filter=blob:none --sparse https://github.com/Xilinx/embeddedsw.git /opt/embeddedsw \
 && cd /opt/embeddedsw && git sparse-checkout set lib/bsp/standalone XilinxProcessorIPLib/drivers/scugic XilinxProcessorIPLib/drivers/uartps XilinxProcessorIPLib/drivers/gpio XilinxProcessorIPLib/drivers/scutimer
RUN useradd -m lab && mkdir /cache && chown lab /cache
COPY app /app
ENV RENODE=/opt/renode EMBEDDEDSW=/opt/embeddedsw NEORV32=/opt/neorv32 SIDILAB_CACHE=/cache PYTHONDONTWRITEBYTECODE=1
USER lab
WORKDIR /app
RUN python3 -c "import motor; motor.bsp(); motor.lib_neorv32()"
EXPOSE 8000
ENTRYPOINT ["python3", "servidor.py", "--escucha", "0.0.0.0"]

# Imagen para repartir: la misma, sin las soluciones del profesor.
FROM profesor AS alumno
# Enlaza el paquete de ghcr.io con su repositorio de GitHub
LABEL org.opencontainers.image.source="https://github.com/rubennc91/sidilab" \
      org.opencontainers.image.description="SiDiLab URJC: laboratorio virtual de diseño digital con FPGA" \
      org.opencontainers.image.licenses="AGPL-3.0-or-later"
USER root
RUN rm -rf /app/soluciones
USER lab
