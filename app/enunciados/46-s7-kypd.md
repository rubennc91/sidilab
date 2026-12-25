---
titulo: Leer un teclado matricial desde C (Pmod KYPD)
tipo: guia
itinerario: sw
codigo: S7
nivel: Intermedio
duracion: 1 sesión
partida: sí
resumen: Barrido por columnas desde el procesador y detección de cada tecla nueva.
---
# S7. Leer un teclado matricial desde C

## Qué es y para qué sirve

El Pmod KYPD tiene 16 teclas en una matriz de 4 filas y 4 columnas. Para saber qué tecla está pulsada se **barre**: se pone a 0 una columna cada vez y se miran las filas, que tienen *pull-up* (valen 1 si no hay nada). Es el mismo principio que en la guía H6, ahora en C.

## Cómo funciona

```
          COL1 COL2 COL3 COL4
ROW1       1    2    3    A
ROW2       4    5    6    B
ROW3       7    8    9    C
ROW4       0    F    E    D
```

En este proyecto:

| Canal 1 (salidas) | Canal 2 (entradas) |
|---|---|
| bits 3-0: COL4..COL1 (bit 0 = COL1) | bits 3-0: ROW4..ROW1 (bit 0 = ROW1) |
| bits 7-4: LD3-LD0 de la placa | bits 7-4: SW3-SW0 |

Tras cambiar de columna conviene esperar unos µs antes de leer las filas, para que se estabilicen.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: pulsa la tecla 5 de 1 a 3 ms y la C de 5 a 7 ms.

### Paso 1. Una columna

Pon a 0 solo COL2 (escribe `0x0D`), lee las filas y escribe por el terminal qué fila está a 0.

### Paso 2. El barrido

Recorre las cuatro columnas en un bucle y guarda la tecla con una tabla `const char TECLAS[4][4]`.

### Paso 3. Solo teclas nuevas

Escribe «Tecla *x*» por el terminal solo cuando la tecla cambia respecto al barrido anterior, y su valor (de 0 a 15) en los LEDs de la placa.

**Qué tiene que verse:** «Tecla 5» y «Tecla C», una vez cada una; los LEDs de la placa en 1100.

:::test Cuestionario
? Se escribe 0x0B en las columnas y la fila ROW3 está a 0. ¿Qué tecla está pulsada?
- [ ] 8
- [x] 9
- [ ] C
> 0x0B = 1011: COL3 a 0. Fila 3 y columna 3: el 9.
? ¿Cuántas lecturas del canal 2 hace un barrido completo?
= 4 ±0
:::

## Para ir más allá

- Teclea un código de cuatro cifras y comprueba si es correcto.
- Detecta dos teclas pulsadas a la vez.

## Referencias

- [Pmod KYPD](https://digilent.com/reference/pmod/pmodkypd/reference-manual), Digilent.
