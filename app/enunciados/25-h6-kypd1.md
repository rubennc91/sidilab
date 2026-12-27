---
titulo: Teclado matricial (Pmod KYPD)
tipo: guia
itinerario: hw
codigo: H6
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Barrido por columnas de un teclado de 16 teclas con 8 hilos.
---
# H6. Teclado matricial

## Qué es y para qué sirve

Los teclados de un cajero, un portero automático o una alarma: 16 teclas con solo 8 hilos. Las teclas están en los cruces de 4 filas y 4 columnas, y se averigua cuál está pulsada **barriendo**: se activa una columna cada vez y se miran las filas.

## Cómo funciona

```
          COL1 COL2 COL3 COL4
ROW1       1    2    3    A
ROW2       4    5    6    B
ROW3       7    8    9    C
ROW4       0    F    E    D
```

| Pines 1-4 | Pines 7-10 |
|---|---|
| COL4, COL3, COL2, COL1 (las maneja la FPGA) | ROW4, ROW3, ROW2, ROW1 (las lee la FPGA) |

Las filas tienen resistencias de *pull-up*: valen 1 si no hay nada. Si la FPGA pone a 0 una columna y una tecla de esa columna está pulsada, une su fila con la columna y la fila pasa a 0. Las otras columnas se dejan a 1.

El proyecto de partida tiene el KYPD en JC y el SSD en JD (para ver la tecla). El puerto `col(3 downto 0)` va con `col(0)` = COL1 y `row(0)` = ROW1.

## Pasos guiados

### Paso 1. Una sola columna

Pon `col <= "1110";` (solo COL1 a 0) y saca al SSD la cifra de la fila que esté a 0: 1, 4, 7 o 0. Programa la tecla 4 en la mesa.

**Qué tiene que verse:** un 4 en el SSD mientras dura la pulsación.

### Paso 2. El barrido

1. Haz un contador `k` de 0 a 3 que avance cada `RANURA` ciclos (10 µs: {{1 250|1 000}} ciclos) y pon a 0 la columna `k`.
2. Sincroniza las filas con dos biestables.
3. Al final de cada ranura, si alguna fila está a 0, guarda la tecla de esa fila y la columna `k`. Úsala con una tabla de 16 valores: `MAPA(4 * f + k)`.

**Qué tiene que verse:** el proyecto pulsa la tecla 5 entre 1 y 2,5 ms; el SSD muestra 5 y se queda con él. Prueba la E.

:::nota Por qué al final de la ranura
Al cambiar de columna, las filas tardan un poco en cambiar (y además las has sincronizado con dos ciclos de retraso). Leerlas al final de la ranura evita leer la fila de la columna anterior.
:::

:::test Cuestionario
? ¿Qué vale una fila del KYPD si no hay ninguna tecla pulsada en la columna activa?
- [x] 1, por la resistencia de pull-up
- [ ] 0
- [ ] Queda al aire
? Con COL3 a 0 y las demás a 1, ROW2 vale 0. ¿Qué tecla está pulsada?
- [ ] 5
- [x] 6
- [ ] B
? ¿Cuántos hilos necesitaría un teclado de 16 teclas sin matriz (uno por tecla y la masa)?
= 17 ±0
? Con ranuras de 10 µs, ¿cuántos µs tarda un barrido completo?
= 40 ±0 µs
:::

## Para ir más allá

- Pulsa dos teclas de la misma fila a la vez y explica qué ves.
- Muestra un guion si no hay ninguna tecla pulsada.

## Referencias

- [Pmod KYPD](https://digilent.com/reference/pmod/pmodkypd/reference-manual), Digilent.
