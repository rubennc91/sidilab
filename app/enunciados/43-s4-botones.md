---
titulo: Botones sin rebotes (antirrebote por software)
tipo: guia
itinerario: sw
codigo: S4
nivel: Básico
duracion: 1 sesión
partida: sí
resumen: Contar pulsaciones desde C: flancos, muestreo periódico y filtro de rebotes.
---
# S4. Botones sin rebotes

## Qué es y para qué sirve

Contar las veces que se pulsa un botón parece trivial, pero los contactos mecánicos **rebotan**: durante una fracción de milisegundo el botón se abre y se cierra varias veces. Sin filtrarlo, una pulsación cuenta como varias. Es el mismo problema que en la guía H2, ahora resuelto en software.

## Cómo funciona

- BTN0 de la placa está en el bit 4 del canal 2 del AXI GPIO.
- Con la casilla **«Rebotes de los botones de la placa»** marcada (bajo la mesa), al pulsar y al soltar el contacto cambia al azar durante 0,4 ms.
- **Flanco**: guardar el valor anterior y actuar solo cuando pasa de 0 a 1.
- **Antirrebote**: leer el botón cada cierto tiempo (50 µs) y aceptar un valor nuevo solo cuando se repite en varias lecturas seguidas (10 lecturas = 0,5 ms, más que los rebotes).

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**. El proyecto pulsa BTN0 de 1 a 4 ms, con rebotes.

### Paso 1. Contar flancos

Lee el canal 2 en un bucle, detecta el flanco de subida de BTN0 y muestra la cuenta en el 8LD.

**Qué tiene que verse:** más de una pulsación (cuántas depende de lo rápido que leas). Quita los rebotes: 1.

### Paso 2. Antirrebote

Lee el botón cada `usleep(50)` y usa un contador de lecturas iguales: cuando una lectura distinta del valor aceptado se repite 10 veces, cámbialo; si coincide, pon el contador a 0. Cuenta los flancos del valor aceptado.

**Qué tiene que verse:** con rebotes, 00000001.

:::test Cuestionario
? Con lecturas cada 50 us, ¿cuántas lecturas iguales hacen falta como mínimo para cubrir rebotes de 0,4 ms?
= 8 ±0
? ¿Qué pasa si se lee el botón cada 1 ms sin filtro?
- [x] A veces cuenta bien, porque lee pocas veces durante los rebotes, pero no siempre
- [ ] Siempre cuenta bien
- [ ] Nunca cuenta ninguna pulsación
:::

## Para ir más allá

- Cuenta con BTN0 y descuenta con BTN1.
- Distingue una pulsación corta de una larga (más de 2 ms).

## Referencias

- J. Ganssle, «A Guide to Debouncing» (2008).
