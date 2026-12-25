# ZyboLab

Laboratorio virtual de la placa **Zybo Z7-10** (Zynq-7000): diseña en VHDL la parte de la FPGA (PL), programa en C el procesador ARM (PS) y pruébalo todo en un banco de laboratorio simulado, con Pmods, osciloscopio, generador de señales, multímetro, analizador lógico y terminal serie.

Incluye tres itinerarios de guías: solo hardware, solo software y diseño mixto hardware/software.

## Instalar en Windows

1. Descarga `ZyboLab-instalador.exe` de la [última versión](https://github.com/rubennc91/zybolab/releases/latest).
2. Ábrelo. Windows puede avisar con «Windows protegió su PC», porque el instalador no está firmado: pulsa **Más información** y después **Ejecutar de todas formas**.
3. Sigue los pasos. Si el equipo no tiene activado el Subsistema de Windows para Linux (WSL), el instalador lo activa: pedirá permiso de administrador y tendrás que reiniciar y volver a abrir el instalador.
4. Abre **ZyboLab** desde el menú Inicio o el escritorio. Se abre una ventana negra y, en unos segundos, el navegador en `http://localhost:8000`. Deja la ventana abierta mientras lo uses; para salir, ciérrala.

**Requisitos:** Windows 10 (22H2) u 11 de 64 bits con procesador Intel o AMD, la virtualización activada en la BIOS (casi todos los portátiles la traen activada), unos 3 GB libres en disco y 8 GB de RAM recomendados.

**Tus proyectos** se guardan en el navegador. Usa también «Guardar proyecto» para tener una copia en un fichero.

**Actualizaciones:** al abrir ZyboLab se comprueba si hay una versión nueva. Si la hay, aparece un aviso con el botón «Actualizar ahora»: tarda unos segundos y no se pierde nada. Si la versión nueva cambia también las herramientas, el aviso enlaza al instalador nuevo.

**Desinstalar:** Configuración → Aplicaciones → ZyboLab → Desinstalar. Se borra todo menos los proyectos guardados en el navegador o en ficheros.

## macOS y Linux

Con [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado, descarga `reparto/ZyboLab.command` y ábrelo (en Linux: `bash ZyboLab.command`). Descarga la imagen `ghcr.io/rubennc91/zybolab` y abre el navegador. En los Mac con procesador Apple funciona emulado y va más lento.

En Windows también se puede usar así, con `reparto/ZyboLab.bat`, en lugar del instalador.

## Privacidad

ZyboLab funciona en tu equipo: tu código y tus proyectos no salen de él. Solo se conecta a Internet para buscar actualizaciones en `ghcr.io` (GitHub) al arrancar y al actualizar; GitHub ve la dirección IP de esas peticiones, como en cualquier descarga.

## Cómo está hecho

- `app/`: la aplicación. `motor.py` genera y simula los diseños (GHDL y Verilator para la PL, GCC ARM y Renode para la PS), `servidor.py` sirve la interfaz web (`app/web/`) solo a la propia máquina.
- `Dockerfile`: la imagen de los alumnos (`ghcr.io/rubennc91/zybolab`).
- `instalador/`: el instalador de Windows. `construye.py` exporta la imagen publicada como distribución WSL y la empaqueta con [Inno Setup](https://jrsoftware.org/isinfo.php) (`zybolab.iss`); `ZyboLab.cmd` es el lanzador y `app/windows/actualiza.py`, el actualizador.

## Licencia

© 2026 Rubén Nieto, Universidad Rey Juan Carlos.

- El código de ZyboLab se distribuye con la licencia [GNU AGPL-3.0](LICENSE): puedes usarlo, estudiarlo, modificarlo y redistribuirlo, pero si repartes una versión modificada, o la ofreces como servicio web, debes publicar su código con esta misma licencia.
- Los enunciados y guías de `app/enunciados/` usan [CC BY-SA 4.0](app/enunciados/LICENSE): puedes reutilizarlos y adaptarlos citando la fuente y compartiendo tus cambios con la misma licencia.

## Componentes de terceros

La imagen y el instalador incluyen, sin modificar, programas de otros autores con sus propias licencias:

| Componente | Versión | Licencia | Código fuente |
|---|---|---|---|
| Ubuntu (sistema base y paquetes) | 24.04 | Varias (principalmente GPL) | `apt-get source <paquete>`, [launchpad.net/ubuntu](https://launchpad.net/ubuntu) |
| GHDL | 4.1.0 | GPL-2.0 o posterior | [github.com/ghdl/ghdl](https://github.com/ghdl/ghdl) |
| Verilator | 5.020 | LGPL-3.0 o Artistic-2.0 | [github.com/verilator/verilator](https://github.com/verilator/verilator) |
| GCC ARM (`gcc-arm-none-eabi`), newlib, GDB | 13.2 | GPL-3.0 con excepciones; newlib, BSD y similares | paquetes de Ubuntu 24.04 |
| Renode | 1.16.0 | MIT | [github.com/renode/renode](https://github.com/renode/renode) |
| Xilinx embeddedsw (BSP standalone y drivers) | xilinx-v2019.2 | Indicada en cada fichero | [github.com/Xilinx/embeddedsw](https://github.com/Xilinx/embeddedsw) |

Zybo y Pmod son marcas de Digilent; Zynq y Vivado, de AMD/Xilinx. Este proyecto no está afiliado a esas empresas.
