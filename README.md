# SiDiLab URJC

Laboratorio virtual de diseño digital con FPGA. Con la **Zybo Z7-10** (Zynq-7000) diseñas en VHDL la parte de la FPGA (PL) y programas en C el procesador ARM (PS); con la **Nexys 4** y la **Nexys 4 DDR** (Artix-7), diseños en la FPGA con LEDs, interruptores, display de 7 segmentos, UART, monitor VGA, teclado PS/2, sensores y audio, y también C en un procesador RISC-V (NEORV32). Todo se prueba en un banco de laboratorio simulado, con Pmods, osciloscopio, generador de señales, multímetro, analizador lógico y terminal serie.

## Qué incluye

- **Cuatro itinerarios de guías** con cuestionarios autocorregidos: solo hardware (H1 a H15), solo software (S1 a S12), diseño mixto hardware/software (M1 a M10) y Nexys 4 (N1 a N10). El menú marca el progreso de cada guía, y los bloques de código tienen un botón para copiarlos.
- **Pmods simulados:** AD1 (ADC), DA2 (DAC), SSD (display), 8LD (LEDs), BTN (pulsadores), SWT (interruptores), KYPD (teclado), ENC (encoder), HB5 (motor), CLS y OLED (pantallas) y ACL2 (acelerómetro).
- **«Encuentra el error»:** diez ejercicios que se corrigen solos. En seis hay que localizar los fallos de un VHDL, corregirlo y completar su cronograma; en cuatro, averiguar midiendo por qué no funciona un montaje.
- **Comprobar las prácticas:** en las del AD1 y el DA2, un botón simula tu proyecto y dice qué cumple y qué ha medido en cada uno de los tres primeros hitos.
- **Como en la placa:** si quieres, el AD1 y el DA2 simulan también el ruido y los errores de los convertidores reales. SiDiLab avisa si no se respeta su protocolo y si tu VHDL crea un latch.
- **Periféricos de la placa:** salida HDMI en la Zybo; monitor VGA, teclado PS/2, sensores y audio en las Nexys.
- **Trazas:** el analizador lógico descarga las señales en VCD (para GTKWave y otros visores) o en CSV.
- **Importar de Vivado:** convierte un proyecto de Vivado, con block design o RTL, en un proyecto de SiDiLab. La aplicación da el script `exportar_sidilab.tcl` que prepara los ficheros. De los IP de Xilinx, admite el procesador, los de interconexión y reset, el AXI GPIO y el AXI Timer.
- **Llevarlo a la placa real:** «Llevar a Vivado» descarga tus ficheros con un script Tcl que monta en Vivado el mismo diseño; «Descargar ficheros» deja el VHDL, el XDC y el C sueltos.

## Instalar en Windows

1. Descarga `SiDiLab-URJC-instalador.exe` de la [última versión](https://github.com/rubennc91/sidilab/releases/latest).
2. Ábrelo. Windows puede avisar con «Windows protegió su PC», porque el instalador no está firmado: pulsa **Más información** y después **Ejecutar de todas formas**.
3. Sigue los pasos. El instalador necesita el Subsistema de Windows para Linux (WSL) al día y se encarga de él, pidiendo permiso de administrador:
   - si el equipo no tiene WSL, lo activa; reinicia y vuelve a abrir el instalador;
   - si tiene el WSL antiguo que traía Windows, lo actualiza y sigue.

   Si aun así falla, abre PowerShell como administrador, escribe `wsl --install --no-distribution` (o `wsl --update` si ya lo tenías), reinicia y vuelve a abrir el instalador.
4. Abre **SiDiLab URJC** desde el menú Inicio o el escritorio. Se abre una ventana negra y, en unos segundos, el navegador en `http://localhost:8000`. Deja la ventana abierta mientras lo uses; para salir, ciérrala.

**Requisitos:** Windows 10 (22H2) u 11 de 64 bits con procesador Intel o AMD, la virtualización activada en la BIOS (casi todos los portátiles la traen activada), unos 3 GB libres en disco y 8 GB de RAM recomendados.

**Tus proyectos** se guardan en el navegador. Usa también «Guardar proyecto» para tener una copia en un fichero.

**Actualizaciones:** al abrir SiDiLab se comprueba si hay una versión nueva. Si la hay, aparece un aviso con el botón «Actualizar ahora»: tarda unos segundos y no se pierde nada. Si la versión nueva cambia también las herramientas, el aviso enlaza al instalador nuevo.

**Desinstalar:** Configuración → Aplicaciones → SiDiLab → Desinstalar. Se borra todo menos los proyectos guardados en el navegador o en ficheros.

## macOS y Linux

Con [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado, descarga `reparto/SiDiLab.command` y ábrelo (en Linux: `bash SiDiLab.command`). Descarga la imagen `ghcr.io/rubennc91/sidilab` y abre el navegador. En los Mac con procesador Apple funciona emulado y va más lento.

En Windows también se puede usar así, con `reparto/SiDiLab.bat`, en lugar del instalador.

## Privacidad

SiDiLab funciona en tu equipo: tu código y tus proyectos no salen de él. Solo se conecta a Internet para buscar actualizaciones en `ghcr.io` (GitHub) al arrancar y al actualizar; GitHub ve la dirección IP de esas peticiones, como en cualquier descarga.

## Cómo está hecho

- `app/`: la aplicación. `motor.py` genera y simula los diseños (GHDL y Verilator para la PL, GCC ARM y Renode para la PS; en las Nexys, el procesador RISC-V NEORV32 con GCC RISC-V), `servidor.py` sirve la interfaz web (`app/web/`) solo a la propia máquina.
- `app/enunciados/`: las prácticas y guías en Markdown. Para escribir las tuyas, lee [la guía para el profesorado](app/enunciados/README.md): estructura de cada tipo de enunciado, cabecera, itinerarios y cuestionarios autocorregidos.
- `Dockerfile`: la imagen de los alumnos (`ghcr.io/rubennc91/sidilab`).
- `instalador/`: el instalador de Windows. `construye.py` exporta la imagen publicada como distribución WSL y la empaqueta con [Inno Setup](https://jrsoftware.org/isinfo.php) (`sidilab.iss`); `SiDiLab.cmd` es el lanzador y `app/windows/actualiza.py`, el actualizador.

## Licencia

© 2026 Rubén Nieto, Universidad Rey Juan Carlos.

- El código de SiDiLab se distribuye con la licencia [GNU AGPL-3.0](LICENSE): puedes usarlo, estudiarlo, modificarlo y redistribuirlo, pero si repartes una versión modificada, o la ofreces como servicio web, debes publicar su código con esta misma licencia.
- Los enunciados y guías de `app/enunciados/` usan [CC BY-SA 4.0](app/enunciados/LICENSE): puedes reutilizarlos y adaptarlos citando la fuente y compartiendo tus cambios con la misma licencia.

## Componentes de terceros

La imagen y el instalador incluyen, sin modificar, programas de otros autores con sus propias licencias:

| Componente | Versión | Licencia | Código fuente |
|---|---|---|---|
| Ubuntu (sistema base y paquetes) | 24.04 | Varias (principalmente GPL) | `apt-get source <paquete>`, [launchpad.net/ubuntu](https://launchpad.net/ubuntu) |
| GHDL | 4.1.0 | GPL-2.0 o posterior | [github.com/ghdl/ghdl](https://github.com/ghdl/ghdl) |
| Verilator | 5.020 | LGPL-3.0 o Artistic-2.0 | [github.com/verilator/verilator](https://github.com/verilator/verilator) |
| GCC ARM (`gcc-arm-none-eabi`), newlib, GDB | 13.2 | GPL-3.0 con excepciones; newlib, BSD y similares | paquetes de Ubuntu 24.04 |
| GCC RISC-V (`gcc-riscv64-unknown-elf`) y picolibc | 13.2 y 1.8.6 | GPL-3.0 con excepciones; picolibc, BSD y similares | paquetes de Ubuntu 24.04 |
| NEORV32 (procesador RISC-V: VHDL del núcleo y biblioteca C) | 1.14.0 | BSD-3-Clause | [github.com/stnolting/neorv32](https://github.com/stnolting/neorv32) |
| Renode | 1.16.0 | MIT | [github.com/renode/renode](https://github.com/renode/renode) |
| Xilinx embeddedsw (BSP standalone y drivers) | xilinx-v2019.2 | Indicada en cada fichero | [github.com/Xilinx/embeddedsw](https://github.com/Xilinx/embeddedsw) |

Zybo y Pmod son marcas de Digilent; Zynq y Vivado, de AMD/Xilinx. Este proyecto no está afiliado a esas empresas.
