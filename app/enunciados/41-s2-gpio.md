---
titulo: Entradas y salidas con el AXI GPIO
tipo: guia
itinerario: sw
codigo: S2
nivel: Básico
duracion: 1 sesión
partida: sí
resumen: El bloque AXI GPIO desde C: el driver xgpio.h y sus registros, con el 8LD, los interruptores y los botones.
---
# S2. Entradas y salidas con el AXI GPIO

## Qué es y para qué sirve

El procesador no tiene pines propios en los conectores Pmod: llega a ellos a través de la PL. El bloque **AXI GPIO** (General Purpose Input/Output) le da 8 salidas y 8 entradas que el procesador lee y escribe como si fueran memoria. Es el mismo IP de Xilinx que se usa en Vivado, con el mismo driver.

## Cómo funciona

### El bloque

| Canal | Dirección | En este proyecto |
|---|---|---|
| 1 | 8 salidas (`gpio_o[7:0]`) | 8LD en JC (LD0 = bit 0) |
| 2 | 8 entradas (`gpio_i[7:0]`) | SW3-SW0 (bits 3-0) y BTN3-BTN0 de la placa (bits 7-4) |

Su VHDL no se muestra: es un IP cerrado. Lo que importa es su **mapa de registros**, a partir de `XPAR_GPIO_0_BASEADDR` (0x43C30000):

| Desplazamiento | Registro |
|---|---|
| 0x000 | DATA: el valor de las salidas |
| 0x004 | TRI: dirección del canal 1 (0 salida) |
| 0x008 | DATA2: el valor de las entradas |
| 0x00C | TRI2: dirección del canal 2 (1 entrada) |

### El driver

```c
#include "xgpio.h"
XGpio g;
XGpio_Initialize(&g, XPAR_GPIO_0_DEVICE_ID);
XGpio_SetDataDirection(&g, 1, 0x00);        /* canal 1: salidas */
XGpio_SetDataDirection(&g, 2, 0xFF);        /* canal 2: entradas */
XGpio_DiscreteWrite(&g, 1, 0xA5);
u32 e = XGpio_DiscreteRead(&g, 2);
```

## Pasos guiados

### Paso 1. Escribir

Escribe 0xA5 en el canal 1.

**Qué tiene que verse:** LD7, LD5, LD2 y LD0 encendidos (10100101).

### Paso 2. Leer y copiar

En un bucle, lee el canal 2 y escríbelo en el canal 1.

**Qué tiene que verse:** con SW = 0101 y BTN1 pulsado (como en el proyecto de partida), 00100101.

### Paso 3. Sin driver

Haz lo mismo con `Xil_In32` y `Xil_Out32` (de `xil_io.h`) sobre los registros DATA2 y DATA.

:::test Cuestionario
? ¿En qué registro se leen las entradas del canal 2 (desplazamiento en decimal)?
= 8 ±0
? Con SW = 0011 y BTN2 pulsado, ¿qué valor lee XGpio_DiscreteRead(&g, 2), en decimal?
= 67 ±0
> BTN2 es el bit 6 (64) y SW = 3.
? ¿Qué hace XGpio_SetDataDirection(&g, 1, 0x00)?
- [x] Pone las 8 líneas del canal 1 como salidas
- [ ] Apaga las salidas del canal 1
- [ ] Borra el registro DATA
:::

## Para ir más allá

- Haz que cada botón invierta un LED distinto.
- Muestra en el 8LD el número de interruptores encendidos.

## Referencias

- AXI GPIO, PG144 (Xilinx); driver `xgpio.h`.
