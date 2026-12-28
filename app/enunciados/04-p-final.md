---
titulo: Generación y análisis de señales en un SoC
tipo: practica
itinerario: mixto
codigo: M10
nivel: Avanzado
duracion: 5 sesiones
resumen: Une el DAC y el ADC en un instrumento completo que genera, adquiere y mide señales (valor medio, RMS y frecuencia).
---
# Generación y análisis de señales en un SoC

## Introducción

Esta práctica une las dos anteriores en un instrumento completo sobre la Zybo Z7-10: el Pmod DA2 genera una señal, el Pmod AD1 la adquiere y el sistema la analiza (valor absoluto medio, valor eficaz y frecuencia). Es, en pequeño, lo que hay dentro de un osciloscopio digital o de un equipo de monitorización biomédica.

El reparto de tareas entre la lógica programable (PL) y el procesador (PS) es una decisión de diseño. Primero harás el procesamiento en C, que es más sencillo de escribir. Después lo llevarás a VHDL y compararás. La parte básica avanza por hitos; la avanzada propone retos abiertos, del estilo de un Trabajo Fin de Grado.

## Objetivos de aprendizaje

- Integrar varios periféricos propios en un mismo diseño hardware-software.
- Implementar algoritmos de medida (MAV, RMS, frecuencímetro) en software y en hardware.
- Justificar el reparto entre PS y PL con datos de tiempo y recursos.
- Aplicar el teorema de Nyquist al elegir las frecuencias de generación y de muestreo.

## Material

| En SiDiLab | En el laboratorio |
|---|---|
| Placa Zybo Z7-10 | La misma placa |
| Pmod DA2 y Pmod AD1, unidos con el puente de cable del banco (salida A del DA2 a la entrada 0 del AD1) | Los mismos Pmods y un cable |
| Osciloscopio, generador, multímetro y terminal | Los del laboratorio |

## Funcionamiento

### Arquitectura

| Bloque | Dónde | Función |
|---|---|---|
| Generador de muestras | PS (C) o PL (RAM + AddrCtrl) | Produce la señal digital |
| `axi_da2` + `da2_ctrl` | PL | Envía las muestras al DAC |
| `axi_ad1` + `muestreo` + `ad1_ctrl` | PL | Muestrea a fs = f(clk) / PERIODO y avisa por interrupción |
| Procesamiento | PS y después PL | Calcula MAV, RMS y frecuencia |
| Interfaz de usuario | PS | Menú y resultados por el terminal serie |

El reloj de la PL (FCLK_CLK0) se elige en el Diagrama. Cada controlador usa su divisor (`SEMIPERIODO`, `PERIODO`) para adaptar ese reloj a su periférico.

### Medidas

Para N muestras x[n] con el nivel medio m ya restado:

- **Valor absoluto medio (MAV):** MAV = (1/N) · Σ |x[n] − m|. Para un seno de amplitud A, MAV = 2A/π ≈ 0,637 A.
- **Valor eficaz (RMS):** RMS = √((1/N) · Σ (x[n] − m)²). Para un seno, RMS = A/√2 ≈ 0,707 A.
- **Frecuencia por cruces:** cuenta los cruces ascendentes por el nivel medio durante una ventana de tiempo T: f ≈ cruces / T. La resolución es 1/T. Usa histéresis (dos umbrales) para que el ruido no genere cruces falsos.

:::nota Elegir la ventana
Una ventana más larga mejora la resolución en frecuencia pero tarda más en dar el resultado. En SiDiLab se simulan milisegundos: con T = 10 ms la resolución es de 100 Hz.
:::

## Parte básica (hasta 7 puntos)

### Hito 1: lazo DAC → ADC (1,5 puntos)

Con los controladores de las prácticas anteriores, genera desde C un seno de 1 kHz por el DA2 y adquiérelo con el AD1 a 20 kS/s. Comprueba con el osciloscopio las dos señales y con el terminal que las muestras leídas siguen la forma generada.

### Hito 2: medidas en software (2 puntos)

Calcula en C el nivel medio, MAV, RMS y frecuencia sobre bloques de 512 muestras. Muestra los resultados por el terminal en milivoltios y hercios. Valida con al menos tres señales: seno, cuadrada y triangular, de frecuencias y amplitudes distintas, y compara con el cálculo teórico.

### Hito 3: medidas en hardware, en simulación (1,5 puntos)

Diseña en VHDL un componente propio con AXI que reciba las muestras del ADC y calcule el MAV y la frecuencia sobre una ventana configurable. Sus resultados deben poder leerse en registros. Valídalo con una simulación del sistema completo.

### Hito 4: sistema completo (2 puntos)

Integra todo y añade un menú por el terminal para elegir la forma de onda y la frecuencia, y para mostrar las medidas de la PL. Compara los resultados y el tiempo de cálculo de la PS (hito 2) y de la PL (hito 3).

## Parte avanzada (hasta 8,5 puntos)

Se puede hacer cualquiera, en cualquier orden:

| Reto | Hasta | Qué se pide |
|---|---|---|
| Generador configurable | 1,5 | 4 formas de onda, 16 amplitudes y 4 frecuencias, elegidas desde el menú |
| Procesamiento avanzado | 3 | Uno de: filtro FIR, media móvil, detección de picos o FFT, en la PL |
| Visualización y comunicación | 2 | Enviar las muestras por la UART en un formato que un programa del PC (Python con Matplotlib, por ejemplo) pueda dibujar |
| Rendimiento | 2 | Pasar bloques de muestras a memoria sin intervención del procesador (DMA, en la placa real) |

## Cuestionario

:::test Antes de empezar
? ¿Cuánto vale el MAV de un seno de amplitud 1 V, una vez restado el nivel medio?
= 0.637 ±0.005 V
> MAV = 2A/π = 2/π ≈ 0,637 V.
? ¿Y su valor eficaz (RMS)?
= 0.707 ±0.005 V
> RMS = A/√2 ≈ 0,707 V.
? Se cuentan 25 cruces ascendentes en una ventana de 10 ms. ¿Qué frecuencia tiene la señal?
= 2500 ±1 Hz
> f = 25 / 0,01 s = 2500 Hz.
? Se genera un seno de 4 kHz. ¿Qué frecuencias de muestreo del ADC permiten medirlo sin aliasing? (marca todas las correctas)
- [ ] 5 kS/s
- [x] 10 kS/s
- [x] 50 kS/s
- [ ] 8 kS/s
> Hace falta fs > 2 · 4 kHz = 8 kS/s; con exactamente 8 kS/s se está en el límite y no basta.
:::

:::test Después de la práctica
? ¿Para qué sirve la histéresis en el detector de cruces?
- [ ] Para medir frecuencias más altas
- [x] Para que el ruido cerca del umbral no cuente cruces falsos
- [ ] Para corregir el nivel medio
> Con un solo umbral, el ruido puede hacer cruzar la señal varias veces seguidas.
? Con una ventana de 50 ms, ¿qué resolución tiene el frecuencímetro por cruces?
= 20 ±0.1 Hz
> Resolución = 1 / T = 1 / 0,05 s = 20 Hz.
? ¿Qué razones justifican llevar un cálculo de la PS a la PL? (marca todas las correctas)
- [x] Procesar cada muestra a la velocidad de muestreo sin cargar al procesador
- [x] Tener una latencia fija y predecible
- [ ] Que el código sea más fácil de cambiar
> A cambio, el hardware es más costoso de modificar y depurar que el software.
:::

## Entrega

Un ZIP con:

- El proyecto de cada hito (`practica.sidilab.json`) y los VHDL y C de los bloques propios.
- Una memoria en PDF de 20 páginas como máximo: capturas de simulación y del osciloscopio, descripción del flujo hardware-software, comparación PS frente a PL, partes avanzadas y enlaces a vídeos o repositorio, si los hay.
- La declaración del uso de herramientas de IA: qué partes, cómo se validaron y qué se cambió.

La memoria se revisa por pares en el Aula Virtual, y cada grupo presenta su trabajo en 10 minutos más 5 de preguntas.

## Lista de comprobación del diseñador

1. **Arquitectura:** ¿están claros los bloques y sus conexiones en el diagrama?
2. **Reloj:** ¿cumplen los divisores los límites de SCLK del DAC (30 MHz) y del ADC (20 MHz)?
3. **Nyquist:** ¿es fs mayor que el doble de la mayor frecuencia que generas?
4. **Simulación:** ¿se ha probado cada bloque por separado antes de integrarlo?
5. **AXI-Lite:** ¿se pueden fijar parámetros y leer resultados desde C?
6. **Medidas:** ¿coinciden MAV, RMS y frecuencia con la teoría para varias señales?
7. **Integración:** ¿funciona el menú del terminal con el sistema completo?
8. **Avanzado:** ¿está documentado qué se hizo y cómo se validó?

## Referencias

- [Pmod DA2 (Digilent)](https://digilent.com/reference/pmod/pmodda2/reference-manual) y [Pmod AD1 (Digilent)](https://digilent.com/reference/pmod/pmodad1/reference-manual)
- [Tutorial de FFT, MIT 6.111](https://web.mit.edu/6.111/www/f2017/handouts/FFTtutorial121102.pdf)
- [AXI DMA, guía del producto PG021 (AMD)](https://www.amd.com/content/dam/xilinx/support/documents/ip_documentation/axi_dma/v7_1/pg021_axi_dma.pdf)
