---
titulo: Generador de frecuencia fina por acumulador de fase (DDS)
tipo: reto
itinerario: mixto
nivel: Intermedio
duracion: 1 sesión
resumen: Genera un seno de cualquier frecuencia con una tabla fija y un acumulador de fase.
---
# Reto: generador por acumulador de fase (DDS)

## Contexto

Con una tabla de N muestras emitida a fs, solo salen frecuencias fs/N, fs/(N−1)… La síntesis digital directa (DDS) resuelve esto: es la técnica de los generadores de funciones comerciales.

## Objetivo

Generar por el Pmod DA2 un seno de frecuencia elegida con resolución de milihercios, usando una tabla de 256 muestras.

## Punto de partida

La práctica del Pmod DA2 (hito 3) o el ejemplo del menú.

## Especificación

- Un **acumulador de fase** de 32 bits suma en cada muestra un **incremento** Δ.
- Los 8 bits altos del acumulador son la dirección de la tabla de 256 muestras.
- La frecuencia de salida es **f = Δ · fs / 2³²**.
- La frecuencia se elige desde el terminal.

## Pistas

1. Δ = f · 2³² / fs. Calcúlalo con enteros de 64 bits (`u64`) para no desbordar.
2. El desbordamiento del acumulador de 32 bits es justo lo que se busca: la fase da la vuelta sola.
3. Si lo haces en VHDL, el acumulador es un `unsigned(31 downto 0)` y la tabla una ROM.

## Cómo se comprueba

Mide con el osciloscopio la frecuencia para tres valores pedidos y compárala con la teórica.

:::test Cuestionario
? Con fs = 50 kS/s, ¿qué incremento Δ da 1 kHz? Redondea al entero.
= 85899346 ±1
> Δ = 1000 · 2³² / 50 000 ≈ 85 899 345,9.
? ¿Qué resolución en frecuencia tiene un DDS de 32 bits con fs = 50 kS/s?
= 0.0000116 ±0.0000002 Hz
> fs / 2³² = 50 000 / 4 294 967 296 ≈ 11,6 µHz.
? ¿Qué pasa si Δ es mayor que 2³¹ (frecuencia por encima de fs/2)?
- [ ] La salida se satura
- [x] Aparece una frecuencia reflejada (aliasing)
- [ ] El acumulador se detiene
> Por encima de fs/2 la señal muestreada no se distingue de otra de frecuencia fs − f.
:::

## Para ir más allá

Interpola linealmente entre dos muestras de la tabla usando los bits siguientes del acumulador y compara la forma de onda con la del DDS sin interpolar.
