---
titulo: Modulación por anchura de pulso (PWM)
tipo: reto
itinerario: mixto
codigo: M4
nivel: Básico
duracion: 1 sesión
resumen: Diseña un periférico PWM con AXI y regula el brillo de un LED y la tensión media de una salida.
---
# Reto: modulación por anchura de pulso (PWM)

## Contexto

Una salida digital solo da 0 V o 3,3 V, pero si conmuta muy deprisa con un ciclo de trabajo D, su valor medio es D · 3,3 V. Así se regula el brillo de un LED, la velocidad de un motor o la potencia de un calefactor, sin DAC.

## Objetivo

Crear un componente propio con AXI que genere una señal PWM de ciclo de trabajo programable desde C.

## Punto de partida

Cualquier proyecto que funcione y el botón «Añadir componente» del Diagrama (componente con AXI).

## Especificación

- Registro 0x0: periodo, en ciclos de reloj.
- Registro 0x4: ciclos a nivel alto (comparador).
- Salida `pwm_out` a un LED y a un pin de un Pmod libre.
- Desde C, una rampa de ciclo de trabajo de 0 % a 100 %.

## Pistas

1. Un contador cuenta de 0 a periodo − 1; la salida vale 1 mientras el contador sea menor que el comparador.
2. Actualiza el comparador solo al empezar un periodo para no generar pulsos raros.

## Cómo se comprueba

Mide con el multímetro la tensión media del pin y con el osciloscopio la forma de onda; observa el brillo del LED en el banco.

:::test Cuestionario
? Con periodo = 1000 y comparador = 250, ¿qué tensión media da una salida de 3,3 V?
= 0.825 ±0.005 V
> D = 250 / 1000 = 25 %; 0,25 · 3,3 V = 0,825 V.
? Con un reloj de 50 MHz y periodo = 1000 ciclos, ¿qué frecuencia tiene la PWM?
= 50 ±0.1 kHz
> 50 MHz / 1000 = 50 kHz.
? ¿Qué limita la resolución del ciclo de trabajo?
- [x] El número de ciclos del periodo
- [ ] La tensión de alimentación
- [ ] La frecuencia de muestreo del ADC
> Con P ciclos por periodo hay P + 1 ciclos de trabajo posibles.
:::

## Para ir más allá

Filtra la PWM con un RC y compara con el DAC: ¿qué frecuencia de corte hace falta para un rizado menor de 1 LSB?
