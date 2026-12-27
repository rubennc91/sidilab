---
titulo: Audio por PWM
tipo: guia
itinerario: nexys
codigo: N8
nivel: Intermedio+
duracion: 1-2 sesiones
partida: sí
placas: nexys4, nexys4ddr
resumen: Un tono con PWM y el filtro de la placa, una senoide con un acumulador de fase (DDS) y una escala musical.
---
# N8. Audio por PWM

## Qué es y para qué sirve

La Nexys tiene una salida de **audio** mono (el conector de auriculares) sin conversor digital-analógico: la FPGA da una señal **PWM** y un filtro paso bajo de la placa se queda con su valor medio. Así suenan muchos juguetes, electrodomésticos y alarmas. En esta guía harás sonar notas musicales. En SiDiLab, el altavoz del banco reproduce lo que sale y el osciloscopio lo enseña.

## Cómo funciona

### PWM y filtro

Con una PWM muy rápida (cientos de kHz), el filtro deja pasar solo el valor medio, que es proporcional al ciclo de trabajo. Si el ciclo de trabajo cambia despacio siguiendo un seno, a la salida hay un seno. Con un contador de 8 bits a 100 MHz, la PWM va a 100 MHz / 256 = 390 kHz y cada muestra tiene 256 niveles.

`aud_sd` enciende el amplificador: si vale 0, no suena nada.

### Acumulador de fase (DDS)

Para dar cualquier frecuencia con una tabla de un periodo de seno (64 muestras), se suma en cada ciclo un **paso de fase** a un acumulador de 32 bits y se usan sus 6 bits altos como índice de la tabla:

```
paso = f · 2³² / 100 MHz          fase <= fase + paso;   muestra = SENO(fase(31 downto 26))
```

El acumulador da la vuelta *f* veces por segundo. Un paso mayor recorre la tabla más deprisa: más frecuencia.

### Las notas

| Nota | do4 | re | mi | fa | sol | la | si | do5 |
|---|---|---|---|---|---|---|---|---|
| Hz | 262 | 294 | 330 | 349 | 392 | 440 | 494 | 523 |
| Paso | 11 253 | 12 627 | 14 173 | 14 989 | 16 836 | 18 898 | 21 217 | 22 463 |

### Los pines

| Tu puerto | En la plantilla |
|---|---|
| `clk` | {{|`clk`|`CLK100MHZ`}} |
| `aud_pwm` | {{|`ampPWM` (A11)|`AUD_PWM` (A11)}} |
| `aud_sd` | {{|`ampSD` (D12)|`AUD_SD` (D12)}} |
| `sw[0]`…`sw[2]` | {{|`sw[0]`…`sw[2]`|`SW[0]`…`SW[2]`}} |
| `led[0]`…`led[7]` | {{|`led[0]`…`led[7]`|`LED[0]`…`LED[7]`}} |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el módulo `escala` con SW = 101; simula 10 ms.

### Paso 1. Un pitido

Haz una onda cuadrada de 440 Hz: invierte `aud_pwm` cada 113 636 ciclos. Pon `aud_sd` a 1.

**Qué tiene que verse:** en el altavoz y el osciloscopio, un la de 440 Hz: la cuadrada sale redondeada por el filtro. Prueba con `aud_sd` a 0.

### Paso 2. Una senoide

1. Haz la PWM de 8 bits: un contador `cnt` de 0 a 255; `aud_pwm` vale 1 mientras `cnt` < `duty`.
2. Escribe la tabla de 64 muestras de un seno entre x"00" y x"FE" y el acumulador de fase con el paso de 440 Hz.
3. Toma una muestra nueva cada vez que `cnt` vuelva a 0.

**Qué tiene que verse:** una senoide de 440 Hz y unos 3 V pico a pico. Suena más suave que la cuadrada: no tiene armónicos.

### Paso 3. La escala

Guarda los ocho pasos de la tabla de notas en una constante y elige uno con SW2-SW0. Enciende el LED de la nota.

**Qué tiene que verse:** con SW = 101, el la (440 Hz) y LD5. Prueba 111 (do5, 523 Hz) y 010 (mi, 330 Hz).

:::test Cuestionario
? ¿Qué paso de fase da 1 kHz?
= 42950 ±1
> 1000 · 2³² / 10⁸ = 42 949,7.
? ¿A qué frecuencia va la PWM de 8 bits con el reloj de 100 MHz, en kHz?
= 390.6 ±0.5 kHz
? ¿Cuántos ciclos de 100 MHz dura medio periodo de una onda de 440 Hz?
= 113636 ±1
? ¿Qué pasa con la frecuencia si se duplica el paso de fase?
- [x] Se duplica: sube una octava
- [ ] Se reduce a la mitad
- [ ] No cambia, solo el volumen
:::

## Para ir más allá

- Haz una melodía: una tabla de notas y duraciones que se toca sola.
- Controla el volumen multiplicando la muestra por un valor de los interruptores.
- Toca las notas con el teclado PS/2 de N4, como un piano.

## Referencias

- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: salida de audio mono.
