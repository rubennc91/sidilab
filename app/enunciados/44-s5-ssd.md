---
titulo: Dos cifras en el visualizador (Pmod SSD)
tipo: guia
itinerario: sw
codigo: S5
nivel: Básico+
duracion: 1 sesión
partida: sí
resumen: Tabla de siete segmentos y multiplexado de dos dígitos desde el procesador.
---
# S5. Dos cifras en el visualizador

## Qué es y para qué sirve

El Pmod SSD tiene dos dígitos de siete segmentos que comparten los segmentos: solo se enciende uno a la vez y la señal C elige cuál. Para ver dos cifras hay que **alternarlos** deprisa (multiplexado). Aquí lo hace el procesador.

## Cómo funciona

En este proyecto el SSD está en JC y conectado al canal 1 del AXI GPIO:

| Bit | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Señal | a | b | c | d | e | f | g | C |

Un 1 enciende el segmento; C = 1 enciende el dígito izquierdo.

| Cifra | Segmentos (hex) | Cifra | Segmentos (hex) |
|---|---|---|---|
| 0 | 3F | 5 | 6D |
| 1 | 06 | 6 | 7D |
| 2 | 5B | 7 | 07 |
| 3 | 4F | 8 | 7F |
| 4 | 66 | 9 | 6F |

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»** (SW = 1100).

### Paso 1. Una cifra

Guarda la tabla en un array `const u8 SEG[10]` y muestra en el dígito derecho la cifra de SW (si es menor que 10).

### Paso 2. Dos cifras

En un bucle: escribe las decenas con C = 1 (`0x80 | SEG[...]`), espera 0,5 ms, escribe las unidades con C = 0 y espera otros 0,5 ms.

**Qué tiene que verse:** «12» con SW = 1100.

:::test Cuestionario
? ¿Qué valor hay que escribir en el canal 1 para ver un 7 en el dígito izquierdo, en hexadecimal 0x87? Escribe el valor en decimal.
= 135 ±0
? Con 0,5 ms por dígito, ¿cada cuánto se refresca cada dígito, en ms?
= 1 ±0 ms
? ¿Qué pasa si el bucle hace además algo lento, como un printf largo?
- [x] Un dígito se queda encendido más tiempo y se nota el parpadeo
- [ ] Nada: el SSD guarda las cifras
:::

## Para ir más allá

- Haz el refresco con la interrupción del temporizador (guía S6), para que el bucle principal quede libre.
- Un contador de 00 a 99 que avanza cada 0,1 s.

## Referencias

- [Pmod SSD](https://digilent.com/reference/pmod/pmodssd/reference-manual), Digilent.
