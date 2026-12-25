---
titulo: El terminal serie (UART)
tipo: guia
itinerario: sw
codigo: S1
nivel: Básico
duracion: 1 sesión
partida: sí
resumen: Primer programa en C para la PS: escribir y leer por el terminal serie sin bloquear el programa.
---
# S1. El terminal serie

## Qué es y para qué sirve

En este itinerario el hardware ya está hecho: el procesador ARM de la Zybo (la **PS**) y un bloque **AXI GPIO** cerrado en la PL, como los IP del catálogo de Vivado. Tú solo escribes C. El primer periférico es la **UART**, el puerto serie que une la placa con el terminal del ordenador. Es la herramienta básica para depurar y configurar un sistema empotrado.

## Cómo funciona

- La UART1 de la PS va al terminal del banco a 115 200 baudios: cada carácter tarda unos 87 µs.
- `printf` y `xil_printf` escriben en ella. `\r\n` salta de línea en el terminal.
- Para leer sin quedarse esperando:

```c
#include "xuartps_hw.h"
#define UART STDIN_BASEADDRESS
if (XUartPs_IsReceiveData(UART)) {      /* ¿ha llegado algo? */
    char c = XUartPs_RecvByte(UART);    /* entonces sí, léelo */
}
```

`XUartPs_RecvByte` sin comprobar antes **bloquea** el programa hasta que llega un carácter: nada más funcionaría mientras tanto.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**. El diagrama tiene el procesador, el AXI GPIO y los pines; abre la pestaña «Software (Vitis)».

### Paso 1. Hola

Simula el programa de partida y mira el terminal.

**Qué tiene que verse:** «Hola».

### Paso 2. Eco

Escribe un bucle que, por cada carácter que llegue, escriba «Tecla *n*: *C* (*código*)», con el carácter en mayúsculas (`toupper`, de `ctype.h`) y su código ASCII.

**Qué tiene que verse:** escribe «ab» en el terminal (se envía a 1 ms) y simula: «Tecla 1: A (97)» y «Tecla 2: B (98)».

:::test Cuestionario
? ¿Cuántos bits se envían por la UART por cada carácter (8N1: inicio, 8 de datos y parada)?
= 10 ±0
? A 115 200 baudios, ¿cuántos caracteres por segundo, como mucho?
= 11520 ±0
? ¿Qué pasa si se llama a XUartPs_RecvByte sin comprobar XUartPs_IsReceiveData?
- [x] El programa se para hasta que llega un carácter
- [ ] Devuelve 0 si no hay nada
- [ ] Da un error
:::

## Para ir más allá

- Cuenta las vocales recibidas.
- Escribe una calculadora: «3+4» y Intro dan «7».

## Referencias

- Zynq-7000 TRM (UG585), capítulo de la UART; drivers `xuartps_hw.h` de Xilinx.
