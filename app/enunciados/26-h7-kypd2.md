---
titulo: Teclear un número (Pmod KYPD y SSD)
tipo: guia
itinerario: hw
codigo: H7
nivel: Intermedio
duracion: 1-2 sesiones
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Detectar cada tecla una sola vez y componer un número de dos cifras.
---
# H7. Teclear un número

## Qué es y para qué sirve

En H6 el SSD mostraba la última tecla. Para teclear un número (un código, un tiempo, una consigna) hay que detectar **cada pulsación una sola vez** y desplazar las cifras: al teclear 4 y luego 2, la pantalla pasa de «_4» a «42».

## Cómo funciona

- Un barrido completo dice si hay **alguna** tecla pulsada. Guarda esa información en una señal `pulsada` que se actualiza al final de cada barrido.
- Un flanco de subida de `pulsada` es una tecla nueva (como en H2 con los botones).
- Con una tecla nueva de 0 a 9: `dec <= uni; uni <= tecla;`. Con la C: las dos cifras a 0.
- Las dos cifras se muestran multiplexadas, como en H4.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: KYPD en JC, SSD en JD. Copia el barrido de H6 y el multiplexado de H4.

### Paso 1. Detectar la pulsación

Lleva una señal `hay` a lo largo del barrido (se pone a 1 si alguna fila está a 0 en cualquier columna) y cópiala a `pulsada` cuando `k` vuelve a 0.

### Paso 2. Componer el número

Detecta el flanco de `pulsada` y desplaza las cifras.

**Qué tiene que verse:** el proyecto pulsa 4 (de 1 a 1,8 ms) y 2 (de 3 a 3,8 ms); a los 5 ms el SSD muestra **42**.

### Paso 3. Borrar

Haz que la C ponga 00 y que A, B, D, E y F no hagan nada.

:::test Cuestionario
? Si se usa la tecla guardada en cada barrido en lugar del flanco de «pulsada», ¿qué pasa al mantener el 4 pulsado 1 ms con barridos de 40 µs?
- [ ] Se añade un 4
- [x] Se añaden muchos 4: uno por barrido
- [ ] No se añade nada
? Tras teclear 7, 3 y 9, ¿qué muestra el SSD de dos cifras?
= 39 ±0
:::

## Para ir más allá

- Haz una cerradura: si el número tecleado es 42 y se pulsa la A, se enciende un LED de la placa.
- Usa el ENC (H5) para cambiar el número tecleado.

## Referencias

- [Pmod KYPD](https://digilent.com/reference/pmod/pmodkypd/reference-manual), Digilent.
