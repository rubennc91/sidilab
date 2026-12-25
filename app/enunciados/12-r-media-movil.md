---
titulo: Filtro de media móvil en la PL
tipo: reto
itinerario: mixto
nivel: Intermedio
duracion: 1-2 sesiones
resumen: Suaviza las muestras del ADC con un filtro de media móvil en VHDL y mide su respuesta.
---
# Reto: filtro de media móvil en la PL

## Contexto

La media móvil es el filtro paso bajo más sencillo: cada salida es la media de las últimas N entradas. Se usa para suavizar señales de sensores y para quitar ruido de medidas lentas, como la temperatura o el nivel de una señal biomédica.

## Objetivo

Añadir un componente propio entre el Pmod AD1 y el procesador que entregue las muestras filtradas con N = 8.

## Punto de partida

La práctica del Pmod AD1 funcionando y el botón «Añadir componente» del Diagrama.

## Especificación

- Entrada: cada muestra de 12 bits del ADC, con su pulso de dato nuevo.
- Salida: la media de las 8 últimas muestras, legible en un registro AXI.
- Sin multiplicadores ni divisores: la división entre 8 es un desplazamiento de 3 bits.

## Pistas

1. No hace falta sumar 8 muestras cada vez: guarda la suma y, en cada muestra nueva, suma la que entra y resta la que sale.
2. Las 8 últimas muestras caben en un registro de desplazamiento.
3. Dimensiona el acumulador para que no desborde.

## Cómo se comprueba

Pon en el generador un seno con ruido o una cuadrada. Compara en el osciloscopio (a través del DA2) o en el terminal la señal antes y después del filtro.

:::test Cuestionario
? ¿Cuántos bits necesita el acumulador para sumar 8 muestras de 12 bits sin desbordar?
= 15 ±0
> 8 · 4095 = 32 760 < 2¹⁵ = 32 768.
? Con fs = 10 kS/s y N = 8, ¿a qué frecuencia anula el filtro por completo un seno?
= 1250 ±1 Hz
> El primer cero de la media móvil está en fs / N = 10 000 / 8 = 1250 Hz.
? ¿Qué retardo de grupo introduce la media móvil de 8 muestras?
- [ ] 8 muestras
- [x] 3,5 muestras
- [ ] 1 muestra
> El retardo de un filtro FIR simétrico de N coeficientes es (N − 1) / 2 muestras.
:::

## Para ir más allá

Generaliza el filtro a un FIR de coeficientes configurables desde C y diseña un paso bajo con una herramienta como `scipy.signal.firwin`.
