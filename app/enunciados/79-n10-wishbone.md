---
titulo: Tu periférico en el bus del procesador (Wishbone)
tipo: guia
itinerario: nexys
codigo: N10
nivel: Avanzado
duracion: 1-2 sesiones
partida: sí
placas: nexys4, nexys4ddr
resumen: Un periférico propio en VHDL para el bus externo del NEORV32: registros con interfaz Wishbone, el display de 8 dígitos y el programa en C que lo maneja.
---
# N10. Tu periférico en el bus del procesador

## Qué es y para qué sirve

Lo más potente de un procesador dentro de la FPGA es que puedes **añadirle tus propios periféricos**: un circuito en VHDL que el programa ve como unas pocas direcciones de memoria. Escribir en una dirección cambia un registro de tu periférico, y leerla te da su valor. Es lo mismo que hacen el GPIO o la UART del NEORV32, y lo mismo que un periférico AXI con el ZYNQ de la Zybo.

El NEORV32 saca su **bus externo**, **XBUS**, con el protocolo **Wishbone**: un bus abierto y sencillo, muy usado en diseños libres. En esta guía haces un periférico que maneja el display de 8 dígitos y lo controlas desde C.

## Cómo funciona

### Las señales de Wishbone

Tu periférico es el **esclavo**; el procesador, el **maestro**. Estas son las señales, vistas desde tu periférico:

| Señal | Dirección | Qué es |
|---|---|---|
| `wb_clk_i`, `wb_rst_i` | entrada | reloj y reset (activo a 1) |
| `wb_adr_i` | entrada | dirección dentro de tu periférico, en bytes |
| `wb_dat_i` | entrada | dato que escribe el procesador (32 bits) |
| `wb_dat_o` | salida | dato que lee el procesador |
| `wb_we_i` | entrada | 1 escritura, 0 lectura |
| `wb_sel_i` | entrada | qué bytes se escriben: bit 0 para los bits 7-0, ..., bit 3 para los bits 31-24 |
| `wb_cyc_i`, `wb_stb_i` | entrada | hay un acceso para ti |
| `wb_ack_o` | salida | acceso hecho: a 1 durante un ciclo |

Un acceso empieza con `wb_cyc_i` y `wb_stb_i` a 1. Tu periférico hace la escritura o prepara el dato leído y pone `wb_ack_o` a 1 **en el ciclo siguiente**. El procesador espera hasta ese ack: si no llega nunca, a los 255 ciclos el acceso termina con un **error de bus** (una excepción en el procesador).

Con esos nombres, SiDiLab reconoce la interfaz: tu bloque tiene un puerto **WB**, y se une a **XBUS** del NEORV32.

### Las direcciones

Como el *Address Editor* de Vivado, SiDiLab da a cada periférico del XBUS un bloque de 64 KB desde `0x90000000`, y lo escribe en `xbus.h` (en **Código → Software**): `XBUS_DISPLAY_BASE`. Desde C, un registro es un puntero `volatile` a esa dirección:

```c
#define DISPLAY ((volatile uint32_t *)XBUS_DISPLAY_BASE)
DISPLAY[0] = 0x1234ABCD;     // escribe el registro 0 (dirección + 0)
uint32_t v = DISPLAY[1];     // lee el registro 1 (dirección + 4)
```

Tu periférico tiene dos registros de 32 bits:

| Dirección | Registro | Qué hace |
|---|---|---|
| +0x0 | VALOR | los 8 dígitos en hexadecimal: bits 3-0 en AN0, ..., bits 31-28 en AN7 |
| +0x4 | PUNTOS | bit *i*: el punto decimal del dígito *i* |

Con `wb_adr_i` de 4 bits, el bit 2 elige el registro.

### Los pines

El proyecto de partida trae {{|`nexys4.xdc`|`nexys4ddr.xdc`}} ya preparado: los del procesador, como en N9, y los del display para tu periférico:

| Puerto | En la placa |
|---|---|
| `seg[0]`…`seg[6]` | {{|`seg[0]`…`seg[6]`|`CA`…`CG`}}, activos a 0 |
| `dp` | {{|`dp`|`DP`}}, activo a 0 |
| `an[0]`…`an[7]` | {{|`an[0]`…`an[7]`|`AN[0]`…`AN[7]`}}, activos a 0 |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el NEORV32 unido a `display` (entidad `display_wb`, con sus puertos y nada más) y un `main.c` que solo configura la UART0. SW = 0010101101101100; la simulación dura 8 ms.

### Paso 1. Los registros

En `display_wb`, un proceso con `wb_clk_i` que:

1. Pone `wb_ack_o` a 0 en cada ciclo y a 1 cuando ve `wb_cyc_i` y `wb_stb_i` a 1.
2. En una escritura, copia en VALOR o PUNTOS (según `wb_adr_i(2)`) los bytes de `wb_dat_i` que marca `wb_sel_i`.
3. En una lectura, pone en `wb_dat_o` el registro pedido.
4. Con `wb_rst_i` a 1, pone los dos registros a 0.

En el C, escribe 0x1234ABCD en VALOR, vuelve a leerlo y escríbelo con `printf("VALOR = %08lx\n", ...)`.

**Qué tiene que verse:** **VALOR = 1234abcd** en la terminal. Si sale 00000000, la lectura no devuelve el registro; si el programa se para sin escribir nada, falta el ack.

### Paso 2. El display

Multiplexa el display como en N1: un contador elige el dígito encendido cada `REFRESCO` ciclos (16 384 en la simulación) y su cifra sale de los 4 bits de VALOR que le tocan. El punto de cada dígito es el bit de PUNTOS.

**Qué tiene que verse:** **1234ABCD** en el display (simula 3 ms, que con 8 dígitos de 164 µs da para ver dos vueltas).

### Paso 3. Desde C

Pon a 1 el bit 4 de PUNTOS. En el bucle, cuenta milisegundos con `mtime` como en N9 y escribe en VALOR la cuenta en los bits 31-16 y los interruptores en los bits 15-0.

**Qué tiene que verse:** **2B6C** en AN3-AN0 y, en AN4, con el punto, la cuenta: 5, 6 o 7 a los 8 ms. Cambia los interruptores y vuelve a simular: solo se recompila el C.

:::test Cuestionario
? Si el display es el único periférico del XBUS, ¿en qué dirección está el registro PUNTOS?
- [ ] 0x90000001
- [x] 0x90000004
- [ ] 0x80000004
> Los registros son de 32 bits (4 bytes): PUNTOS está en XBUS_DISPLAY_BASE + 4.
? ¿Qué pasa si tu periférico no pone nunca wb_ack_o a 1?
- [ ] El procesador sigue como si nada
- [x] El acceso termina a los 255 ciclos con un error de bus
- [ ] La escritura se hace igual
? Con wb_sel_i = "0001", ¿qué bits del registro se escriben?
- [x] Los bits 7-0
- [ ] Los bits 31-24
- [ ] Todos
> Así se escribe un solo byte, por ejemplo con un puntero a uint8_t.
? ¿Por qué el puntero a los registros es volatile?
- [ ] Para que el programa ocupe menos
- [x] Para que el compilador haga cada lectura y escritura, aunque parezca que no cambia nada
- [ ] Porque el bus es de 32 bits
:::

## Para ir más allá

- Añade un registro APAGA (+0x8) que apague los dígitos con su bit a 1.
- Añade un registro de solo lectura (+0xC) con los ciclos desde el reset y mide desde C cuánto tarda una vuelta del bucle.
- Haz un segundo periférico (por ejemplo, un PWM para LD16) y únelo también a XBUS: mira en `xbus.h` qué dirección le toca.

## Referencias

- [NEORV32: guía de datos (*Data Sheet*)](https://stnolting.github.io/neorv32/), S. Nolting: bus externo XBUS y mapa de memoria.
- [Wishbone B4](https://cdn.opencores.org/downloads/wbspec_b4.pdf), OpenCores: la especificación del bus.
- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: display de 7 segmentos.
