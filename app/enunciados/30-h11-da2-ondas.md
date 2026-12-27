---
titulo: Generar ondas (Pmod DA2)
tipo: guia
itinerario: hw
codigo: H11
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Generador de funciones: diente de sierra, triangular y frecuencia de muestreo.
---
# H11. Generar ondas

## Qué es y para qué sirve

Si el número que recibe el DAC cambia con el tiempo, la tensión también: así se generan el sonido, las señales de prueba de un laboratorio o las referencias de un control. Es un **generador de funciones** digital: cada cierto tiempo (el **periodo de muestreo**) se calcula una muestra y se envía.

## Cómo funciona

- **Frecuencia de muestreo**: muestras por segundo. Con una trama cada 10 µs, 100 kHz. No conviene ir más rápido que el tiempo de asentamiento del DAC (8 µs).
- **Diente de sierra**: un contador que suma un paso fijo en cada muestra y vuelve a 0 al desbordar. Con 12 bits y paso 64 hay 4096 / 64 = 64 muestras por periodo: 100 kHz / 64 = 1,5625 kHz.
- **Triangular**: sube con un paso hasta arriba y baja con el mismo paso.

Parte del generador de tramas de H10 (pulsa **«Abrir el proyecto de partida»** y cópialo).

## Pasos guiados

### Paso 1. Diente de sierra en OA

Haz un `unsigned(11 downto 0)` que sume 64 en cada muestra y envíalo por DINA.

**Qué tiene que verse:** en el osciloscopio, una rampa de 0 a 3,25 V que se repite cada 0,64 ms. Mide la frecuencia con los cursores.

### Paso 2. Triangular en OB

Añade una señal de sentido: sube de 128 en 128 hasta llegar arriba y entonces baja.

**Qué tiene que verse:** un triángulo de la misma frecuencia en OB. Pon OA y OB a la vez en el osciloscopio.

### Paso 3. Frecuencia variable

Haz que SW elija el paso (de 16 a 256) y comprueba cómo cambia la frecuencia.

:::test Cuestionario
? Con muestras a 100 kHz y paso 128 en un contador de 12 bits, ¿cuál es la frecuencia del diente de sierra, en Hz?
= 3125 ±1 Hz
? Para una onda de 1 kHz con 100 muestras por periodo, ¿qué frecuencia de muestreo hace falta, en kHz?
= 100 ±0 kHz
? ¿Por qué el diente de sierra vuelve a 0 solo, sin comparar?
- [x] Porque el contador de 12 bits desborda: 4032 + 64 = 4096, que en 12 bits es 0
- [ ] Porque el DAC no admite valores mayores
:::

## Para ir más allá

- Una onda **senoidal** con una tabla de 64 valores calculados con `ieee.math_real` en una función (la tabla se calcula al compilar).
- Una cuadrada con ciclo de trabajo elegido por SW.

## Referencias

- [Pmod DA2](https://digilent.com/reference/pmod/pmodda2/reference-manual), Digilent.
