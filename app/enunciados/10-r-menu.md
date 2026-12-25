---
titulo: Menú por el terminal serie
tipo: reto
itinerario: mixto
nivel: Básico
duracion: 1 sesión
resumen: Controla la placa con órdenes de teclado por la UART sin bloquear el resto del programa.
---
# Reto: menú por el terminal serie

## Contexto

Casi todos los sistemas empotrados tienen una consola serie para configurarlos y depurarlos. La UART de la PS está conectada al terminal del banco a 115 200 baudios.

## Objetivo

Escribir un menú que permita, con una tecla, encender LEDs, fijar la tensión del DAC y leer el ADC, sin que el programa se quede parado esperando una tecla.

## Punto de partida

El ejemplo «Menú por el terminal» del Diagrama. Usa `XUartPs_IsReceiveData` para saber si hay una tecla y `XUartPs_RecvByte` para leerla.

## Especificación

- `h`: muestra la ayuda.
- `0` a `9`: pone el canal A del DAC a ese valor por 330 mV (de 0 V a 2,97 V).
- `l`: alterna los cuatro LEDs.
- `m`: muestra la tensión de los dos canales del ADC en milivoltios.
- Cualquier otra tecla: «Orden desconocida».

El bucle principal debe seguir haciendo su trabajo (por ejemplo, actualizar el DAC) aunque no se pulse nada.

## Pistas

1. Comprueba primero si hay una tecla y solo entonces léela; si no, sigue con el bucle.
2. Un `switch` sobre la tecla deja el código claro.
3. `xil_printf` no imprime números con decimales: trabaja en milivoltios enteros.

## Cómo se comprueba

Escribe varias órdenes en el terminal, simula y comprueba las respuestas, la tensión con el multímetro y los LEDs.

:::test Cuestionario
? A 115 200 baudios con formato 8N1 (1 bit de inicio, 8 de datos, 1 de parada), ¿cuántos caracteres por segundo caben como máximo?
= 11520 ±1
> Cada carácter ocupa 10 bits: 115 200 / 10 = 11 520 caracteres por segundo.
? ¿Por qué no conviene leer la tecla con una función que espera hasta que llega un carácter?
- [ ] Porque pierde caracteres
- [x] Porque el programa se detiene y deja de atender lo demás
- [ ] Porque la UART no lo permite
> La lectura bloqueante es útil en un menú simple, pero no si el bucle tiene otras tareas.
? ¿Qué código envía el DAC para la orden `5` (1650 mV)? Redondea al entero.
= 2048 ±1
> D = 1,65 · 4096 / 3,3 = 2048.
:::

## Para ir más allá

Admite órdenes de varias letras con un parámetro, como `dac 1250`, guardando los caracteres en un búfer hasta recibir Intro.
