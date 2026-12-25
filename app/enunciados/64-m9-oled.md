---
titulo: Gráficos en una pantalla OLED (Pmod OLED)
tipo: guia
itinerario: mixto
codigo: M9
nivel: Avanzado
duracion: 3 sesiones
partida: sí
resumen: Un SPI rápido con D/C en la PL; secuencia de encendido e imagen en memoria en C.
---
# M9. Gráficos en una pantalla OLED

## Qué es y para qué sirve

Una pantalla gráfica se maneja casi siempre así: el periférico envía bytes deprisa y el programa mantiene una **imagen en memoria** (*framebuffer*) donde dibuja con funciones como `pixel` o `linea`, y la envía entera cuando cambia. Es lo que hacen los relojes inteligentes y los paneles de los electrodomésticos.

## Cómo funciona

`axi_oled_0` tiene las siete salidas del Pmod OLED en JC.

| Registro | Acceso | Uso |
|---|---|---|
| REG0 | Escritura | Bits 7-0: byte; bit 8: D/C (0 orden, 1 dato). Se envía al escribirlo |
| REG1 | Lectura | Bit 0: ocupado |
| REG2 | Escritura | Bit 0 a 1: RES a 0; bit 1 a 1: panel encendido (VBATC a 0); bit 2 a 1: lógica encendida (VDDC a 0) |

El SPI va a 8,3 MHz (3 ciclos de 50 MHz por semiperiodo). Tras el reset todo queda apagado.

En C, la secuencia de encendido de la guía H14 (con `usleep` para las esperas) y una imagen `u8 imagen[4][128]`: 4 páginas de 8 filas; el bit `y % 8` del byte `imagen[y / 8][x]` es el píxel (x, y). Para enviarla: modo horizontal (`20 00`), columnas 0-127 (`21 00 7F`), páginas 0-3 (`22 00 03`) y 512 datos.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**.

### Paso 1. El periférico

Haz el transmisor SPI con D/C y las tres salidas de control.

### Paso 2. Encender

En C: VDDC, 1 ms, `AE`, pulso de RES, `8D 14 D9 F1`, VBATC, espera, `81 0F A1 C8 DA 20 AF`. En la simulación, la espera de 100 ms se puede acortar a 1 ms con un `#define`.

### Paso 3. Dibujar

Escribe `pixel(x, y)`, dibuja un marco alrededor de la pantalla y una línea en zigzag, y envía la imagen.

**Qué tiene que verse:** el marco y el zigzag; «Imagen enviada» en el terminal y ningún aviso del OLED en la consola.

:::test Cuestionario
? ¿Qué byte y qué bit tiene el píxel (10, 20)?
- [x] imagen[2][10], bit 4
- [ ] imagen[1][20], bit 2
- [ ] imagen[2][20], bit 2
? ¿Cuántos bytes ocupa la imagen en memoria?
= 512 ±0
? A 8,3 MHz, ¿cuánto tarda en salir la imagen entera (512 bytes · 8 bits), en us, sin contar las esperas?
= 493 ±5 us
:::

## Para ir más allá

- Una función `linea(x0, y0, x1, y1)` (algoritmo de Bresenham).
- Texto con una tabla de caracteres de 5 × 7.
- Dibuja la señal que lee el AD1 (M6).

## Referencias

- Guías H14 y H15; [Pmod OLED](https://digilent.com/reference/pmod/pmodoled/reference-manual) y hoja del SSD1306.
