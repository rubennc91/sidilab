---
titulo: Leer un codificador rotatorio desde C (Pmod ENC)
tipo: guia
itinerario: sw
codigo: S8
nivel: Intermedio
duracion: 1 sesión
partida: sí
resumen: Decodificar la cuadratura por sondeo y pensar en la velocidad de lectura.
---
# S8. Leer un codificador rotatorio desde C

## Qué es y para qué sirve

El Pmod ENC es un mando que gira sin tope y da pasos («detenciones»). Sus salidas A y B están en **cuadratura**: en cada detención las dos bajan a 0 y vuelven a 1, y por el orden se sabe el sentido. Lo explica la guía H5. Aquí se decodifica desde C.

## Cómo funciona

| Canal 2 (entradas) | Canal 1 (salidas) |
|---|---|
| bit 0 A, bit 1 B, bit 2 BTN, bit 3 SWT, bits 7-4 BTN3-BTN0 | 8LD en JC |

- En el flanco de bajada de A: si B vale 1, sentido horario; si vale 0, antihorario.
- El programa debe leer **más rápido** que los cambios de A y B. Si alguien gira deprisa (cientos de cambios por segundo) y el bucle tarda demasiado, se pierden pasos.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: 5 detenciones en sentido horario entre 1 y 9 ms.

### Paso 1. Contar

En un bucle, lee el canal 2, detecta el flanco de bajada de A y suma o resta según B. Muestra la cuenta (un `u8`) en el 8LD.

**Qué tiene que verse:** 00000101. Programa –3 detenciones: 11111101.

### Paso 2. Pulsador e interruptor

BTN del ENC pone la cuenta a 0; con SWT a 1, cada paso vale 4.

### Paso 3. ¿Cuánto tarda el bucle?

Añade un `printf` dentro del bucle y repite el giro. ¿Se pierden pasos? Explica por qué.

:::test Cuestionario
? Un mando gira 2 vueltas por segundo con 24 detenciones por vuelta. ¿Cuántos flancos de bajada de A hay por segundo?
= 48 ±0
? ¿Por qué un printf de 40 caracteres dentro del bucle puede hacer perder pasos?
- [x] Porque tarda unos 3,5 ms en salir por la UART y mientras tanto no se lee el GPIO
- [ ] Porque cambia el valor de A
- [ ] Porque el printf borra el registro de entradas
:::

## Para ir más allá

- Usa la interrupción del GPIO (S6) en lugar del sondeo.
- Convierte el ENC en un mando de volumen de 0 a 100 que se muestra en el SSD.

## Referencias

- [Pmod ENC](https://digilent.com/reference/pmod/pmodenc/reference-manual), Digilent.
