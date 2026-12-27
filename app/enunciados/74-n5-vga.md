---
titulo: Monitor VGA
tipo: guia
itinerario: nexys
codigo: N5
nivel: Intermedio
duracion: 1-2 sesiones
partida: sí
placas: nexys4, nexys4ddr
resumen: 640 × 480 a 60 Hz: contadores de píxel y de línea, sincronismos, barras de color y un cuadrado que se mueve.
---
# N5. El monitor VGA

## Qué es y para qué sirve

El conector **VGA** de la Nexys lleva una imagen a un monitor con solo cinco señales: rojo, verde, azul y dos sincronismos. La FPGA dibuja la imagen **píxel a píxel**, al ritmo al que el monitor la recorre: no hace falta memoria de vídeo para dibujar figuras sencillas. Así se hacen marcadores, osciloscopios y juegos. En SiDiLab, el monitor del banco muestra la última imagen completa.

## Cómo funciona

### Barrer la pantalla

El monitor recorre la imagen línea a línea, de izquierda a derecha y de arriba abajo. En el modo **640 × 480 a 60 Hz** cada píxel dura 40 ns (25 MHz) y, además de la zona visible, cada línea y cada imagen tienen un tiempo en negro con el pulso de sincronismo:

| | Visible | Pórtico delantero | Sincronismo | Pórtico trasero | Total |
|---|---|---|---|---|---|
| Horizontal (píxeles) | 640 | 16 | 96 | 48 | 800 |
| Vertical (líneas) | 480 | 10 | 2 | 33 | 525 |

Dos contadores, `h` (de 0 a 799) y `v` (de 0 a 524), dicen qué píxel toca. `h` avanza una vez cada cuatro ciclos de 100 MHz; al llegar a 799 vuelve a 0 y `v` avanza.

- `vga_hs` vale 0 cuando 656 ≤ `h` < 752, y 1 el resto del tiempo.
- `vga_vs` vale 0 en las líneas 490 y 491.
- Fuera de la zona visible (`h` ≥ 640 o `v` ≥ 480), el color debe ser **negro**.

### El color

Cada color tiene 4 bits, que una red de resistencias convierte en tensión: 16 niveles por color y 4096 colores. Rojo puro es `vga_r = "1111"`, `vga_g = "0000"`, `vga_b = "0000"` (x"F00").

### Los pines

| Tu puerto | En la plantilla |
|---|---|
| `clk` | {{|`clk`|`CLK100MHZ`}} |
| `vga_r[0]`…`vga_r[3]` | {{|`vgaRed[0]`…`vgaRed[3]`|`VGA_R[0]`…`VGA_R[3]`}} |
| `vga_g[0]`…`vga_g[3]` | {{|`vgaGreen[0]`…`vgaGreen[3]`|`VGA_G[0]`…`VGA_G[3]`}} |
| `vga_b[0]`…`vga_b[3]` | {{|`vgaBlue[0]`…`vgaBlue[3]`|`VGA_B[0]`…`VGA_B[3]`}} |
| `vga_hs`, `vga_vs` | {{|`Hsync`, `Vsync`|`VGA_HS`, `VGA_VS`}} |
| `sw[0]`…`sw[15]` | {{|`sw[0]`…`sw[15]`|`SW[0]`…`SW[15]`}} |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el módulo `vga_barras` con SW = x"6432"; simula 36 ms. Cada imagen tarda 16,7 ms y la primera empieza con el primer VSYNC, así que con menos de 35 ms el monitor no recibe ninguna completa.

### Paso 1. Sincronismos y un color

1. Haz los contadores `h` y `v` y los dos sincronismos.
2. En la zona visible, pinta el color de SW11-SW0: rojo SW11-SW8, verde SW7-SW4 y azul SW3-SW0. Fuera, negro.

**Qué tiene que verse:** el monitor entero de un color (con x"432", un marrón oscuro). En los mensajes, 525 líneas por imagen.

### Paso 2. Barras de color

Divide la pantalla en ocho barras de 80 píxeles: blanco, amarillo, cian, verde, magenta, rojo, azul y negro. El número de barra es `h / 80`.

**Qué tiene que verse:** las ocho barras, como la carta de ajuste de la televisión.

### Paso 3. Un cuadrado

Dibuja encima un cuadrado negro de 64 × 64 píxeles con la esquina superior izquierda en x = 2 · SW7-SW0 e y = SW15-SW8.

**Qué tiene que verse:** con SW = x"6432", el cuadrado con la esquina en (100, 100), sobre la barra amarilla. Cambia los interruptores y vuelve a simular.

:::test Cuestionario
? ¿Cuántas líneas por segundo dibuja el monitor, en kHz? (25 MHz y 800 píxeles por línea)
= 31.25 ±0.01 kHz
? ¿Y cuántas imágenes por segundo? (525 líneas por imagen)
= 59.5 ±0.1
? ¿Cuántos ciclos del reloj de 100 MHz dura un píxel?
= 4 ±0
? ¿Cuántos colores distintos da la Nexys con 4 bits por color?
= 4096 ±0
? ¿Por qué hay que dar negro fuera de la zona visible?
- [x] Porque el monitor usa esos tiempos para medir el nivel de negro y volver al principio de la línea
- [ ] Porque si no la imagen sale más grande
- [ ] Para gastar menos
:::

## Para ir más allá

- Mueve el cuadrado con BTNU, BTND, BTNL y BTNR: un píxel por imagen mientras el botón esté pulsado.
- Haz que rebote solo contra los bordes, como en los primeros videojuegos.
- Dibuja una cuadrícula de 8 × 8 casillas, como un tablero de ajedrez.

## Referencias

- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: puerto VGA y tiempos de 640 × 480.
