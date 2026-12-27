---
titulo: Recibir por el puerto serie (UART)
tipo: guia
itinerario: nexys
codigo: N3
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: nexys4, nexys4ddr
resumen: Un receptor UART que muestrea en el centro de cada bit, con eco en mayúsculas y el código en el display.
---
# N3. Recibir por el puerto serie

## Qué es y para qué sirve

En N2 enviaste. Ahora la FPGA **recibe** lo que escribes en la terminal: así se le dan órdenes a un diseño, se cambian parámetros o se cargan datos sin botones. Recibir es más delicado que enviar, porque el reloj del ordenador y el de la FPGA no son el mismo: hay que saber **cuándo** leer cada bit.

## Cómo funciona

### Muestrear en el centro

El receptor espera en reposo hasta ver la línea a 0, el bit de inicio. Entonces:

1. Espera **medio bit** (`BITC / 2` ciclos) y vuelve a mirar: si la línea sigue a 0, era un inicio de verdad; si está a 1, era un pico y vuelve al reposo.
2. Espera un bit entero (`BITC` ciclos) y lee el bit 0, en su centro; así, siete veces más.
3. Tras otro bit lee la parada: si vale 1, el carácter es bueno.

Leer en el centro deja medio bit de margen a cada lado: aguanta pequeñas diferencias de velocidad entre los dos relojes.

```
uart_rx ──┐     ┌─────┬─────┬── … ──┬─────┐
          └─────┴─────┴─────┴── … ──┴─────┘
             ↑     ↑     ↑            ↑
          medio  bit 0  bit 1      parada
```

La línea llega de fuera, sin relación con el reloj: pásala antes por **dos biestables** (sincronizador, como en H2).

### Los pines

| Tu puerto | En la plantilla |
|---|---|
| `clk` | {{|`clk`|`CLK100MHZ`}} |
| `uart_rx` | {{|`RsRx` (C4)|`UART_TXD_IN` (C4)}} |
| `uart_tx` | {{|`RsTx` (D4)|`UART_RXD_OUT` (D4)}} |
| `led[0]`…`led[7]` | {{|`led[0]`…`led[7]`|`LED[0]`…`LED[7]`}} |
| display | como en N1 |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el módulo `receptor`. La terminal envía «Hola» a los 0,2 ms; también puedes escribir en ella durante la simulación continua.

### Paso 1. El receptor

1. Descomenta el reloj, `uart_rx`, `uart_tx` y LD0-LD7.
2. Haz el receptor con un sincronizador, un contador de tiempo y un contador de bits. Al recibir un carácter bueno, da un pulso `listo` de un ciclo y guárdalo.
3. Saca el último carácter por LD7-LD0.

**Qué tiene que verse:** LD7-LD0 = **01100001**, la «a» de «Hola» (x"61").

### Paso 2. El display

Copia el multiplexado de N1. Muestra el último carácter en AN1-AN0 y, en AN5-AN4, cuántos van recibidos.

**Qué tiene que verse:** **04** y **61** en el display.

### Paso 3. Eco en mayúsculas

Añade el transmisor de N2 y devuelve cada carácter recibido. Si es una minúscula (de x"61" a x"7A"), pásala a mayúscula poniendo a 0 el bit 5. Si llega un carácter mientras el transmisor está ocupado, guárdalo hasta que quede libre.

**Qué tiene que verse:** **HOLA** en la terminal. Prueba a poner la terminal a 230 400 baudios: SiDiLab avisa de errores de trama.

:::test Cuestionario
? ¿Cuántos ciclos de 100 MHz se espera tras ver el bit de inicio para comprobarlo en su centro?
= 434 ±1
> Medio bit: 868 / 2.
? ¿Por qué se lee cada bit en su centro?
- [x] Porque deja medio bit de margen si los relojes de los dos extremos no van exactamente igual
- [ ] Porque el bit solo vale en el centro
- [ ] Para gastar menos
? ¿Qué carácter da «m» (x"6D") con el bit 5 a 0?
- [x] M (x"4D")
- [ ] m
- [ ] -
? ¿Qué pasa si la terminal envía a 230 400 baudios y el receptor espera 115 200?
- [ ] Recibe cada carácter dos veces
- [x] Lee los bits en mal sitio: caracteres equivocados y errores de trama
- [ ] Funciona igual
:::

## Para ir más allá

- Haz un intérprete de órdenes: «L» seguido de una cifra hexadecimal enciende ese LED.
- Detecta errores de trama (parada a 0) y enciende un LED.
- Guarda los caracteres en una memoria y devuélvelos todos al recibir un retorno de carro.

## Referencias

- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: puente USB-UART.
