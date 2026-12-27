---
titulo: Sensor de temperatura (I²C)
tipo: guia
itinerario: nexys
codigo: N7
nivel: Avanzado
duracion: 2 sesiones
partida: sí
placas: nexys4, nexys4ddr
resumen: Un maestro I²C con SDA bidireccional: START, dirección, ACK, lectura del ADT7420 y la temperatura en el display.
---
# N7. El sensor de temperatura

## Qué es y para qué sirve

La Nexys lleva un sensor de temperatura ADT7420 que se lee por **I²C**, el bus de dos hilos de casi todos los sensores pequeños: temperatura, humedad, presión, relojes, memorias. A diferencia del SPI, un mismo hilo de datos, SDA, va **en los dos sentidos**, y cada chip tiene una **dirección**. Es el primer diseño del itinerario con un pin bidireccional (`inout`). En SiDiLab, la temperatura se cambia en el panel **Sensores**.

## Cómo funciona

### Colector abierto

SCL y SDA tienen una resistencia de *pull-up*: en reposo valen 1. Nadie da nunca un 1: cada chip **tira a 0** o **suelta** la línea. En VHDL, «soltar» es dar `'Z'` (alta impedancia):

```vhdl
tmp_sda : inout std_logic;
...
tmp_sda <= '0' when sda_o = '0' else 'Z';   -- tirar a 0 o soltar
leido   <= tmp_sda;                          -- lo que hay en la línea
```

Así dos chips nunca se pelean: si uno suelta y otro tira, la línea vale 0.

### La transacción

- **START**: SDA baja con SCL a 1. **STOP**: SDA sube con SCL a 1. Fuera de eso, SDA solo cambia con SCL a 0.
- Cada byte son 8 bits, del más significativo al menos, y un noveno bit de **ACK**: el que recibe tira de SDA a 0 si lo ha entendido. Si nadie tira, es un NACK.
- El primer byte es la dirección de 7 bits y un bit de lectura (1) o escritura (0). El ADT7420 de la Nexys está en x"4B": se escribe con x"96" y se lee con x"97".

Para leer la temperatura (registros x"00" y x"01"):

```
START  96 A  00 A  START  97 A  MSB A  LSB N  STOP
       ↑escribe  ↑puntero      ↑lee   ↑ACK del maestro   ↑NACK: ya no quiero más
```

### El dato

Los 13 bits altos de MSB y LSB son la temperatura con signo, en pasos de 0,0625 °C (1/16): 25 °C son 400 = x"190", es decir, MSB = x"0C" y LSB = x"80".

### Los pines

| Tu puerto | En la plantilla |
|---|---|
| `clk` | {{|`clk`|`CLK100MHZ`}} |
| `tmp_scl` | {{|`tmpSCL` (F16)|`TMP_SCL` (C14)}} |
| `tmp_sda` | {{|`tmpSDA` (G16)|`TMP_SDA` (C15)}} |
| display | como en N1 |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el módulo `termometro`, con `tmp_sda` ya declarado `inout` y suelto, y 25 °C en el sensor; simula 6 ms. Usa unos 400 kHz: cada bit en cuatro cuartos de 63 ciclos.

### Paso 1. ¿Hay alguien?

1. Haz una máquina de estados que dé START, la dirección x"96" y STOP.
2. En el noveno bit, suelta SDA y léela con SCL a 1: si vale 0, el sensor ha contestado.
3. Si no contesta, muestra «Err» en el display.

**Qué tiene que verse:** en el analizador lógico, SDA a 0 en el noveno pulso de SCL (el ACK) y sin avisos de I²C en los mensajes. Cambia la dirección a x"90" y mira qué pasa.

### Paso 2. Leer los dos bytes

Completa la secuencia: puntero x"00", START repetido, x"97", MSB con ACK y LSB con NACK, STOP. Repítela cada 200 µs.

**Qué tiene que verse:** en los mensajes, las lecturas del sensor sin NACK; en el analizador lógico, x"0C" y x"80" en SDA.

### Paso 3. La temperatura en el display

Convierte el dato a grados con una décima y muéstralo: el signo en AN4, decenas en AN3, unidades con el punto en AN2, décimas en AN1 y una «C» en AN0.

**Qué tiene que verse:** **25.0C**. Pon 36,6 °C y −5,3 °C en el panel Sensores y vuelve a simular.

:::test Cuestionario
? ¿Qué byte se envía para escribir al chip de dirección x"4B"?
- [ ] x"4B"
- [x] x"96"
- [ ] x"97"
> La dirección va en los 7 bits altos y el bit 0 es lectura (1) o escritura (0).
? ¿Qué valor de 13 bits da el ADT7420 a 25 °C?
= 400 ±0
> 25 / 0,0625.
? ¿Por qué SDA se suelta (`'Z'`) en vez de dar un 1?
- [x] Porque en un bus de colector abierto nadie da un 1: si dos chips dieran valores distintos habría un cortocircuito
- [ ] Porque la FPGA no puede dar un 1 en ese pin
- [ ] Para que el bus vaya más rápido
? ¿Qué indica un START?
- [x] SDA baja mientras SCL está a 1
- [ ] SCL baja mientras SDA está a 1
- [ ] SDA y SCL a 0 a la vez
:::

## Para ir más allá

- Envía la temperatura por el UART de N2 una vez por segundo.
- Enciende LD15 si pasa de 30 °C, con 1 °C de histéresis.
- Escribe en el registro de configuración (x"03") el modo de 16 bits y muestra dos decimales.

## Referencias

- [ADT7420](https://www.analog.com/en/products/adt7420.html), Analog Devices: hoja de datos.
- [Especificación del bus I²C (UM10204)](https://www.nxp.com/docs/en/user-guide/UM10204.pdf), NXP.
