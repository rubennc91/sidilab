---
titulo: Un periférico para el visualizador (Pmod SSD)
tipo: guia
itinerario: mixto
codigo: M2
nivel: Intermedio
duracion: 2 sesiones
partida: sí
resumen: Tu primer periférico AXI completo: registros, decodificador y multiplexado en la PL, y un contador en C.
---
# M2. Un periférico para el visualizador

## Qué es y para qué sirve

En el itinerario de software (S5) el procesador multiplexaba los dos dígitos del SSD y no podía hacer nada lento sin que se notara. Lo habitual es dejar ese trabajo repetitivo a un **periférico** en la PL: el procesador escribe el número en un registro y se olvida. Así se hacen los controladores de pantallas, de motores o de comunicaciones de cualquier SoC.

## Cómo funciona

El proyecto de partida tiene el bloque `axi_ssd_0`, creado con el asistente «Nuevo componente» (plantilla AXI4-Lite de Vivado, 4 registros), con las salidas `seg` y `c` hacia el SSD en JC.

| Registro | Desplazamiento | Uso |
|---|---|---|
| REG0 | 0x0 | Bits 7-4: cifra del dígito izquierdo; bits 3-0: del derecho (0 a F) |
| REG1 | 0x4 | Bit 0 a 1: SSD apagado |

En el VHDL de la plantilla (`axi_ssd_v1_0_S00_AXI.vhd`) los registros se llaman `slv_reg0`… y la lógica propia va entre «Add user logic here» y «User logic ends». El reloj es `S_AXI_ACLK` (50 MHz).

Desde C, con el driver que genera ZyboLab (`axi_ssd.h`):

```c
#define SSD XPAR_AXI_SSD_0_S00_AXI_BASEADDR
axi_ssd_mWriteReg(SSD, axi_ssd_S00_AXI_SLV_REG0_OFFSET, 0x42);
```

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**.

### Paso 1. Un dígito

En la lógica de usuario: `c <= '0';` y el decodificador de H3 sobre `slv_reg0(3 downto 0)`. Desde C, escribe 7 en REG0.

**Qué tiene que verse:** un 7 en el dígito derecho.

### Paso 2. Multiplexado

Añade un contador de refresco (50 µs por dígito en la simulación, 1 ms en la placa) que alterne `c` y elija la cifra de REG0.

**Qué tiene que verse:** con 0x42 en REG0, «42».

### Paso 3. Apagado y contador

Haz que REG1 bit 0 apague los segmentos. En C, cuenta de 00 a 42 en decimal (escribe las cifras en BCD: `(n / 10) << 4 | n % 10`) con `usleep(50)` entre valores.

**Qué tiene que verse:** el SSD acaba en «42».

:::nota Nombres de señales
Evita nombres que sean palabras reservadas de VHDL (`signal out`, `signal in`…). ZyboLab ya traduce bien nombres como `ref` o `logic`, que lo son de SystemVerilog.
:::

:::test Cuestionario
? ¿Qué valor hay que escribir en REG0 para ver «9F»? Escríbelo en decimal.
= 159 ±0
? ¿Qué gana el procesador con este periférico frente a la guía S5?
- [x] No tiene que refrescar los dígitos: escribe el número una vez y sigue con otras cosas
- [ ] El SSD gasta menos
- [ ] Puede mostrar más cifras
? ¿Dónde se escribe la lógica propia en la plantilla de Vivado?
- [x] Entre «Add user logic here» y «User logic ends», en el fichero S00_AXI
- [ ] En el proceso de escritura de los registros
- [ ] En el fichero del nivel superior
:::

## Para ir más allá

- Añade un registro con el punto decimal.
- Haz que el periférico cuente solo y que REG2 diga cada cuánto.

## Referencias

- Guía H4 (multiplexado en VHDL) y S5 (en C). AMBA AXI4-Lite (ARM IHI 0022).
