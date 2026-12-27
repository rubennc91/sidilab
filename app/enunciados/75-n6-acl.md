---
titulo: Acelerómetro (SPI)
tipo: guia
itinerario: nexys
codigo: N6
nivel: Intermedio+
duracion: 1-2 sesiones
partida: sí
placas: nexys4, nexys4ddr
resumen: El ADXL362 de la placa por SPI: escribir un registro, leer varios seguidos y un nivel de burbuja con los LEDs.
---
# N6. El acelerómetro

## Qué es y para qué sirve

La Nexys lleva un **acelerómetro** de tres ejes, el ADXL362, como los que giran la pantalla del móvil o detectan una caída. Mide la aceleración en X, Y y Z; en reposo solo mide la gravedad, así que sabe **cuánto está inclinada** la placa. Se lee por **SPI**, el bus de los conversores de H10 y H12, pero ahora con órdenes y registros. En SiDiLab, la inclinación se cambia en el panel **Sensores** del banco.

## Cómo funciona

### SPI con órdenes

El ADXL362 usa SPI modo 0: SCLK en reposo a 0, el chip lee MOSI en el flanco de **subida** y cambia MISO en el de bajada. Admite SCLK hasta 8 MHz; aquí bastan 1 MHz (50 ciclos por medio periodo). Cada transacción va con CSN a 0 y empieza con dos bytes: la orden y la dirección del registro.

| Orden | Bytes que siguen |
|---|---|
| x"0A" escribir | los valores que se escriben, desde esa dirección |
| x"0B" leer | ceros por MOSI; por MISO llegan los registros, desde esa dirección |

Leyendo varios bytes seguidos se leen registros consecutivos: la dirección avanza sola.

### Registros que usarás

| Dirección | Registro | Qué es |
|---|---|---|
| x"00" | DEVID_AD | identificador: siempre x"AD" |
| x"08", x"09", x"0A" | XDATA, YDATA, ZDATA | aceleración en 8 bits con signo, unos 16 mg por unidad (±2 g) |
| x"2D" | POWER_CTL | x"02": modo medida |

Al arrancar, el ADXL362 **no mide**: hay que escribir x"02" en POWER_CTL. Con la placa horizontal, X = Y = 0 y Z = 1 g ≈ 64.

### Los pines

| Tu puerto | En la plantilla |
|---|---|
| `clk` | {{|`clk`|`CLK100MHZ`}} |
| `acl_csn`, `acl_sclk` | {{|`aclSS`, `aclSCK`|`ACL_CSN`, `ACL_SCLK`}} |
| `acl_mosi`, `acl_miso` | {{|`aclMOSI`, `aclMISO`|`ACL_MOSI`, `ACL_MISO`}} |
| `led[0]`…`led[15]` | {{|`led[0]`…`led[15]`|`LED[0]`…`LED[15]`}} |
| display | como en N1 |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el módulo `burbuja` con la placa inclinada 30° en X y −15° en Y; simula 6 ms.

### Paso 1. Modo medida e identificador

1. Haz un maestro SPI que envíe y reciba bytes: SCLK de 1 MHz, MOSI cambia en la bajada y MISO se lee en la subida, del bit 7 al 0.
2. Encadena dos transacciones, con CSN a 1 un rato entre ellas: escribir x"0A" x"2D" x"02" y leer x"0B" x"00" x"00".
3. Muestra el tercer byte de la lectura en AN7-AN6.

**Qué tiene que verse:** **AD** en AN7-AN6. En los mensajes, el acelerómetro en modo medida.

### Paso 2. Los tres ejes

Añade una lectura de cinco bytes, x"0B" x"08" y tres ceros, y repítela sin parar. Muestra X en AN5-AN4, Y en AN3-AN2 y Z en AN1-AN0.

**Qué tiene que verse:** **AD1FEF34**: X = x"1F" (31 · 16 mg ≈ 0,5 g, el seno de 30°), Y = x"EF" (−17) y Z = x"34" (52). Mueve los deslizadores del panel Sensores.

### Paso 3. Nivel de burbuja

Enciende un solo LED: LD(8 + X / 8), limitado entre LD0 y LD15. Ojo: X tiene signo (`signed`).

**Qué tiene que verse:** LD11 con 30°. Con −30° en X, X = x"E0" (−32) y luce LD4; horizontal, LD8.

:::test Cuestionario
? ¿Qué aceleración mide el eje X, en mg, con la placa inclinada 30°?
= 500 ±5 mg
> 1 g · sen 30°.
? ¿Qué orden y qué dirección hay que enviar para leer YDATA?
- [ ] x"0A" x"09"
- [x] x"0B" x"09"
- [ ] x"0B" x"08"
? ¿Por qué el display muestra 00 en los tres ejes si se olvida escribir POWER_CTL?
- [x] Porque al arrancar el ADXL362 está en reposo y no mide
- [ ] Porque falta leer DEVID
- [ ] Porque SCLK va demasiado rápido
? ¿Cuánto vale X / 8 en VHDL si X = −31?
= -3 ±0
> La división entera de VHDL redondea hacia el cero.
:::

## Para ir más allá

- Usa la lectura de 12 bits (XDATA_L y XDATA_H, desde x"0E") para que la burbuja se mueva más suave.
- Haz la burbuja en dos dimensiones con un cuadrado en el monitor VGA de N5.
- Detecta un golpe: si Z cambia mucho de una lectura a la siguiente, enciende todos los LEDs.

## Referencias

- [ADXL362](https://www.analog.com/en/products/adxl362.html), Analog Devices: hoja de datos.
- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: acelerómetro.
