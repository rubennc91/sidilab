---
titulo: Una tensión con el conversor D/A (Pmod DA2)
tipo: guia
itinerario: hw
codigo: H10
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Protocolo serie del DAC121S101 y primera tensión fija, medida con el osciloscopio y el multímetro.
---
# H10. Una tensión con el conversor D/A

## Qué es y para qué sirve

Un **conversor digital-analógico** (DAC) convierte un número en una tensión. Está en la salida de audio de cualquier aparato, en los generadores de señales y en los controles de motores y válvulas. El Pmod DA2 tiene dos DAC121S101 de 12 bits: 4096 tensiones entre 0 y 3,3 V.

## Cómo funciona

V = 3,3 V · D / 4096, con D entre 0 y 4095.

| Pin | Señal |
|---|---|
| 1 | SYNC |
| 2 | DINA (dato del DAC A, salida OA) |
| 3 | DINB (dato del DAC B, salida OB) |
| 4 | SCLK |

Cada dato es una **trama** de 16 bits:

```
SYNC ‾‾\_________________________________________/‾‾‾
SCLK ‾‾‾‾\_/‾\_/‾\_/ ... ‾\_/‾\_/‾‾‾‾‾‾‾
DIN      0   0   0   0  D11 ... D1  D0
         └ 2 bits a 0 y 2 de modo (00: normal) ┘
```

- SYNC a 0 empieza la trama; el DAC lee DIN en cada **flanco de bajada** de SCLK, primero el bit de más peso.
- Tras el bit 16, SYNC vuelve a 1 y la tensión cambia. Tarda unos **8 µs** en asentarse.
- SCLK como mucho a **30 MHz**; con el reloj de {{125|100}} MHz, 3 ciclos a 1 y 3 a 0 dan {{20,8|16,7}} MHz.

El proyecto de partida tiene el DA2 en JA y las sondas del osciloscopio en OA y OB.

## Pasos guiados

### Paso 1. El generador de tramas

1. Haz un contador `t` de 0 a `PERIODO` – 1 = {{1 249|999}} (una trama cada 10 µs).
2. Con `t` entre 1 y 96: SYNC a 0; el bit `k = (t - 1) / 6` se envía con SCLK a 1 en la primera mitad y a 0 en la segunda.
3. Fuera de la trama: SYNC y SCLK a 1.

:::nota Registra las salidas
Calcula SYNC, SCLK y DIN dentro del proceso con reloj, no con asignaciones concurrentes: así no tienen picos espurios.
:::

### Paso 2. Una tensión fija

Envía `"0000" & sw & "00000000"` por los dos canales, fijado al empezar cada trama.

**Qué tiene que verse:** con SW = 1000, 1,65 V en OA y en OB (osciloscopio o multímetro). En la consola, el protocolo del DA2 sin avisos y SCLK a {{20,8|16,7}} MHz.

### Paso 3. Dos tensiones

Manda a OB el complemento: `not sw`. Comprueba que OA + OB ≈ 3,1 V para cualquier SW.

:::test Cuestionario
? ¿Qué tensión da el código 1024, en V?
= 0.825 ±0.005 V
? ¿Cuántos bits tiene una trama del DA2?
= 16 ±0
? ¿En qué flanco de SCLK lee el DAC el dato?
- [ ] Subida
- [x] Bajada
? Si SCLK va a {{20,8|16,7}} MHz, ¿cuántos µs dura una trama (sin contar SYNC)?
= {{0.77|0.96}} ±0.02 µs
:::

## Para ir más allá

- Cambia la tensión con el ENC (H5) en pasos de 1/4096.
- Pon `MEDIO` = 1 ({{62,5|50}} MHz) y mira qué dice SiDiLab.

## Referencias

- [Pmod DA2](https://digilent.com/reference/pmod/pmodda2/reference-manual) y hoja del DAC121S101 (Texas Instruments).
