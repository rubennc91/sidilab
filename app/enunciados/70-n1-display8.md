---
titulo: Display de 8 dígitos
tipo: guia
itinerario: nexys
codigo: N1
nivel: Básico+
duracion: 1 sesión
partida: sí
placas: nexys4, nexys4ddr
resumen: Los ocho dígitos de la placa multiplexados: ánodos y segmentos activos a 0, refresco y punto decimal.
---
# N1. El display de 8 dígitos

## Qué es y para qué sirve

La Nexys lleva un display de **ocho dígitos** de siete segmentos. Con él muestras números, códigos y mensajes cortos sin conectar nada más, y lo usarás en el resto de guías del itinerario para ver lo que hace tu diseño. Esta guía da por hecho que conoces el decodificador de siete segmentos y el multiplexado (H3 y H4).

## Cómo funciona

### Ánodos y segmentos

Los ocho dígitos comparten los mismos segmentos: `seg(0)` es el segmento *a* (CA) y `seg(6)` el *g* (CG), y `dp` es el punto. Cada dígito tiene su ánodo, `an(0)` (el de la derecha) a `an(7)` (el de la izquierda). En la placa hay un transistor PNP por ánodo, así que **todo es activo a 0**: un segmento luce si su señal vale 0 y su dígito tiene el ánodo a 0.

```
an  = 1111 1110   → solo luce AN0, el de la derecha
seg = 1000000     → lucen a…f: un 0
```

### Multiplexado de ocho dígitos

Como en H4, se enciende un dígito cada vez y se cambia muy deprisa: un contador `k` de 3 bits elige el dígito, pone su ánodo a 0 y envía su cifra a los segmentos. Para que no parpadee, cada dígito debe repetirse al menos 60 veces por segundo: con 1 ms por dígito, el display entero tarda 8 ms (125 Hz).

| Genérico | En la placa | En la simulación |
|---|---|---|
| `REFRESCO` (ciclos por dígito) | 100 000 (1 ms) | 16 384 (164 µs) |
| `PASO` (la cuenta sube) | 10 000 000 (0,1 s) | 100 000 (1 ms) |

### Los pines

La plantilla `{{|nexys4.xdc|nexys4ddr.xdc}}` tiene todos los pines de la placa comentados. Descomenta los que uses y pon el nombre de tu puerto:

| Tu puerto | En la plantilla |
|---|---|
| `clk` | {{|`clk` (E3)|`CLK100MHZ` (E3)}} |
| `btnc` | {{|`btnC`|`BTNC`}} |
| `sw[0]`…`sw[15]` | {{|`sw[0]`…`sw[15]`|`SW[0]`…`SW[15]`}} |
| `seg[0]`…`seg[6]` | {{|`seg[0]`…`seg[6]`|`CA`…`CG`}} |
| `dp` | {{|`dp`|`DP`}} |
| `an[0]`…`an[7]` | {{|`an[0]`…`an[7]`|`AN[0]`…`AN[7]`}} |

::: nexys4
En el XDC de la Nexys 4 cada pin lleva dos líneas, una con la patilla y otra con el estándar: quita el `#` de las dos. El reloj lleva tres: la patilla, el estándar y `create_clock`.
:::
::: nexys4ddr
En el XDC de la Nexys 4 DDR cada pin va en una línea. El reloj lleva dos: la patilla y `create_clock`.
:::

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**. El módulo `display8` ya tiene los puertos, con el display apagado (todo a 1); los interruptores valen `A5C3`.

### Paso 1. Un dígito

1. Descomenta en el XDC los pines del display y de los interruptores.
2. Copia la tabla `CIFRA` de H3 y saca los cuatro interruptores de la derecha en AN0: `an <= "11111110"; seg <= not CIFRA(to_integer(unsigned(sw(3 downto 0))));`. El `not` convierte la tabla, escrita con 1 para encender, en activa a 0.

**Qué tiene que verse:** un **3** en el dígito de la derecha. Cambia los interruptores en el banco.

### Paso 2. Los ocho dígitos

1. Descomenta el reloj. Haz un contador que avance `k` (de 0 a 7) cada `REFRESCO` ciclos.
2. Pon a 0 solo el ánodo `k` y saca la cifra que le toca: en AN3-AN0, los 16 interruptores. Usa un `case` sobre `k` para elegir los cuatro bits.

**Qué tiene que verse:** **A5C3** en los cuatro dígitos de la derecha. En el analizador lógico, los ánodos se encienden de uno en uno.

### Paso 3. Una cuenta con punto

1. Añade una cuenta de 16 bits que suba cada `PASO` ciclos y sácala en AN7-AN4.
2. Enciende el punto decimal (`dp <= '0'`) solo cuando luce AN4, para separar las dos mitades.
3. Mientras BTNC esté pulsado, la cuenta vale 0.

**Qué tiene que verse:** a los 7 ms, **0006.A5C3** (la cuenta sube cada milisegundo). Programa una pulsación de BTNC y mira cómo vuelve a 0000.

:::test Cuestionario
? ¿Qué valor hay que dar a `an` para que solo luzca AN2?
- [ ] 00000100
- [x] 11111011
- [ ] 11111101
> Los ánodos son activos a 0 y `an(2)` es el tercer bit por la derecha.
? Con `REFRESCO` = 100 000 ciclos a 100 MHz, ¿cuánto tiempo luce cada dígito, en ms?
= 1 ±0 ms
? Y entonces, ¿cada cuántos ms vuelve a lucir el mismo dígito?
= 8 ±0 ms
> Ocho dígitos de 1 ms: 125 veces por segundo, sin parpadeo.
? ¿Por qué el display es activo a 0?
- [x] Porque cada ánodo lleva un transistor PNP y los segmentos van a los cátodos de los LEDs
- [ ] Porque la FPGA no puede dar un 1
- [ ] Porque así gasta menos
:::

## Para ir más allá

- Apaga los ceros de la izquierda de la cuenta.
- Muestra la cuenta en decimal (cuatro contadores BCD, como en H4).
- Haz un reloj de minutos y segundos con los puntos entre las cifras.

## Referencias

- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: display de siete segmentos.
