---
titulo: Medir y regular la velocidad (Pmod HB5)
tipo: guia
itinerario: hw
codigo: H9
nivel: Avanzado
duracion: 2 sesiones
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Medir la velocidad con los sensores Hall y cerrar el lazo con un regulador integral.
---
# H9. Medir y regular la velocidad

## Qué es y para qué sirve

En H8 la velocidad dependía del ciclo de trabajo, pero también de la carga y de la batería. Para que el motor gire a una velocidad concreta pase lo que pase, hay que **medirla** y **corregir**: es un **lazo cerrado**, como el control de crucero de un coche o el de temperatura de un horno.

## Cómo funciona

### Medir

SA y SB son dos sensores Hall en el eje del motor, en cuadratura (como el ENC de H5). En el modelo de SiDiLab dan **3 ciclos por vuelta del motor**, y la reductora es 1:19. Contando flancos de subida de SA durante una **ventana** fija (0,1 s) se obtiene la velocidad:

pulsos = rpm del eje · 19 / 60 · 3 · 0,1

Con 266 rpm salen unos 25 pulsos.

### Regular

Al final de cada ventana:

- error = consigna – pulsos medidos;
- ciclo de trabajo ← ciclo de trabajo + KP · error.

Es un regulador **integral**: va acumulando correcciones hasta que el error es 0. Si KP es pequeño, tarda; si es muy grande, la velocidad oscila.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: HB5 en {{JE|JB}}, 8LD en JC; simula 600 ms. Copia la PWM de H8 con `dir <= '0'`.

### Paso 1. Medir

1. Añade `sa` y `sb` como entradas, sincroniza SA y detecta sus flancos de subida.
2. Cuenta los flancos durante `VENTANA` = {{12 500 000|10 000 000}} ciclos y, al acabar, copia la cuenta a `ld` y empieza otra vez.

**Qué tiene que verse:** con el ciclo de trabajo de H8 al 56 %, el 8LD muestra unos 25.

### Paso 2. Cerrar el lazo

1. Cambia el ciclo de trabajo por una señal `ciclo` (entre 0 y `PERIODO`) que empieza en 0.
2. La consigna es 3 · SW pulsos por ventana. Al final de cada ventana suma `KP · error` a `ciclo` (con `KP` = 1 000) y limítalo entre 0 y `PERIODO`.

**Qué tiene que verse:** con SW = 1000 (consigna 24), el 8LD acaba en 24 ± 2 y el motor en unas 250 rpm. Prueba KP = 5 000 y KP = 200 y compara.

:::test Cuestionario
? Con 3 ciclos por vuelta del motor y reductora 1:19, ¿cuántos flancos de subida de SA da una vuelta del eje de salida?
= 57 ±0
? El eje de salida gira a 300 rpm. ¿Cuántos pulsos de SA cuenta una ventana de 0,1 s?
= 28.5 ±0.5
> 300 · 19 / 60 · 3 · 0,1 = 28,5.
? ¿Qué ocurre si KP es demasiado grande?
- [ ] El motor no llega nunca a la consigna
- [x] La velocidad oscila alrededor de la consigna, o no se estabiliza
- [ ] El motor cambia de sentido
:::

## Para ir más allá

- Usa SB para saber el sentido y muestra la velocidad con signo.
- Añade un término proporcional (un regulador PI).
- Ventanas más cortas responden antes, pero miden con menos resolución: pruébalo.

## Referencias

- [Pmod HB5](https://digilent.com/reference/pmod/pmodhb5/reference-manual), Digilent.
