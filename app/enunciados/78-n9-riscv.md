---
titulo: Un procesador RISC-V en la FPGA (NEORV32)
tipo: guia
itinerario: nexys
codigo: N9
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: nexys4, nexys4ddr
resumen: El procesador NEORV32 dentro de la FPGA y tu primer programa en C: printf por el UART, los interruptores en los LEDs, un temporizador y el eco del terminal.
---
# N9. Un procesador RISC-V en la FPGA

## Qué es y para qué sirve

La Nexys no tiene un procesador como el ARM de la Zybo, pero una FPGA puede **llevar uno dentro**, hecho con su propia lógica: es un **procesador blando** (*soft core*). **NEORV32** es uno de ellos: un RISC-V de 32 bits escrito en VHDL, libre (licencia BSD) y muy usado en docencia. Con él, la parte que cambia mucho o que es secuencial (mensajes, menús, cálculos) se programa en **C**, y el VHDL queda para lo que necesita velocidad o tiempos exactos.

En SiDiLab es el bloque **NEORV32 (RISC-V)** del diagrama. Lleva la configuración de la tabla, que no se cambia:

| Parte | Qué es |
|---|---|
| CPU | rv32imc: enteros de 32 bits, multiplicación y división, instrucciones comprimidas |
| IMEM | 32 KB para el programa, en `0x00000000` |
| DMEM | 16 KB para los datos y la pila, en `0x80000000` |
| GPIO | 16 salidas (`gpio_o`) y 16 entradas (`gpio_i`) |
| UART0 | el puerto serie: `uart0_txd` y `uart0_rxd` |
| CLINT | el temporizador `mtime`, que cuenta ciclos de reloj |
| XBUS | el bus externo para tus periféricos (guía N10) |

## Cómo funciona

### El programa

El C se compila con el GCC de RISC-V y la biblioteca de NEORV32 (`neorv32.h`). Al simular, el programa se carga en la IMEM y el procesador arranca desde `0x00000000`. Si solo cambias el C, el procesador **no se vuelve a construir**: la simulación empieza en uno o dos segundos.

- `neorv32_uart0_setup(115200, 0, 0)` configura la UART0. Después, `printf`, `puts` y `putchar` escriben en la **terminal serie** del banco.
- `neorv32_gpio_port_get()` lee las 16 entradas y `neorv32_gpio_port_set(x)` escribe las 16 salidas.
- `neorv32_clint_time_get()` da `mtime`, un contador de 64 bits que sube **una vez por ciclo de reloj**. A 100 MHz, 1 ms son 100 000 ciclos; `neorv32_sysinfo_clockspeed()` te da la frecuencia.
- `neorv32_uart_rx_avail(NEORV32_UART0)` dice si ha llegado un carácter, y `neorv32_uart_rx_get(NEORV32_UART0)` lo lee.

### printf espera

`printf` no vuelve hasta que ha dejado el texto en la UART, y la UART lo envía a 115 200 baudios: cada carácter tarda 87 µs. Una línea de 10 caracteres son casi 0,9 ms en los que el bucle **no hace nada más**. Por eso, en un bucle que tiene que reaccionar deprisa, se escribe poco y se pregunta si hay algo con `neorv32_uart_rx_avail()`, en lugar de quedarse esperando con `getchar()`.

### Los pines

El proyecto de partida trae {{|`nexys4.xdc`|`nexys4ddr.xdc`}} ya preparado, con los puertos del procesador en los pines de la placa:

| Puerto del NEORV32 | En la placa |
|---|---|
| `clk` | reloj de 100 MHz (E3) |
| `gpio_o[0]`…`gpio_o[15]` | LD0…LD15 |
| `gpio_i[0]`…`gpio_i[15]` | SW0…SW15 |
| `uart0_txd` | {{|`RsTx` (D4)|`UART_RXD_OUT` (D4)}}, lo que llega al ordenador |
| `uart0_rxd` | {{|`RsRx` (C4)|`UART_TXD_IN` (C4)}}, lo que envía el ordenador |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el NEORV32 y los pines, con SW = 0000000010100101. La terminal envía «riscv» a los 6 ms y la simulación dura 7,5 ms. Escribe el programa en la pestaña **Código → Software (C del NEORV32)**, en `main.c`.

### Paso 1. Hola

Configura la UART0 a 115 200 baudios y escribe un saludo con `printf`.

**Qué tiene que verse:** **Hola desde el NEORV32** en la terminal serie.

### Paso 2. Los interruptores en los LEDs

Dentro del bucle, lee los interruptores y escribe SW7-SW0 en LD7-LD0.

**Qué tiene que verse:** LD7-LD0 = 10100101, como SW7-SW0. Cambia los interruptores en el banco y vuelve a simular.

### Paso 3. Un milisegundo

Guarda en una variable de 64 bits el instante en el que tiene que pasar el siguiente milisegundo: `mtime` de ahora más los ciclos de 1 ms. En el bucle, cuando `mtime` lo alcance, súmale otro milisegundo y aumenta una cuenta. Muestra la cuenta en LD15-LD8 y escribe «t = 1 ms», «t = 2 ms» y «t = 3 ms» las tres primeras veces.

**Qué tiene que verse:** las tres líneas en la terminal y, al final, una cuenta de 5 o 6 en LD15-LD8. No es 7, aunque hayan pasado 7,5 ms: el saludo y las líneas de printf retrasan el arranque de la cuenta.

### Paso 4. El eco

En el bucle, si ha llegado un carácter, devuélvelo en mayúsculas con `putchar` y `toupper` (de `ctype.h`).

**Qué tiene que verse:** **RISCV** en la terminal, después de las tres líneas. Escribe otro texto en la terminal del banco, elige cuándo se envía y vuelve a simular.

:::test Cuestionario
? ¿Cuántas veces sube mtime en 1 ms con el reloj de 100 MHz?
= 100000 ±0
? ¿Cuántos milisegundos tarda printf en enviar «t = 1 ms» y el salto de línea (10 caracteres, tramas 8N1) a 115 200 baudios?
= 0.87 ±0.03 ms
> 10 caracteres × 10 bits / 115 200 baudios.
? ¿En qué dirección empieza la memoria de datos (DMEM) del NEORV32 de SiDiLab?
- [ ] 0x00000000
- [x] 0x80000000
- [ ] 0x90000000
> En 0x00000000 está la IMEM, con el programa; desde 0x90000000, los periféricos del XBUS.
? En el paso 4, ¿qué pasa si usas getchar() en lugar de preguntar con neorv32_uart_rx_avail()?
- [ ] Nada: funciona igual
- [x] El bucle se para hasta que llega un carácter: los LEDs y la cuenta no se actualizan
- [ ] No compila
:::

## Para ir más allá

- Haz un menú: «1» enciende los LEDs, «2» los apaga, «3» escribe los interruptores en hexadecimal.
- Mide con `mtime` cuántos ciclos tarda un `printf` y compáralo con la cuenta del cuestionario.
- Cambia la cuenta para que sume cada 100 ms y simula 500 ms (el máximo con el procesador).

## Referencias

- [NEORV32: guía de datos (*Data Sheet*)](https://stnolting.github.io/neorv32/), S. Nolting: GPIO, UART0 y CLINT.
- [Repositorio de NEORV32](https://github.com/stnolting/neorv32), con la biblioteca C (`sw/lib`) y ejemplos.
- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: LEDs, interruptores y puente USB-UART.
