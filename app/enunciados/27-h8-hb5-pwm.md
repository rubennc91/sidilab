---
titulo: Mover un motor con PWM (Pmod HB5)
tipo: guia
itinerario: hw
codigo: H8
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Modulación por anchura de pulsos para regular la tensión media de un motor, y cambio de sentido seguro.
---
# H8. Mover un motor con PWM

## Qué es y para qué sirve

Una FPGA solo da 0 o 3,3 V y muy poca corriente: no puede mover un motor. El Pmod HB5 es un **puente en H**: cuatro interruptores de potencia que conectan el motor a 12 V en un sentido o en el otro. Para regular la velocidad no se cambia la tensión, sino el **tiempo** que el motor está conectado: es la **PWM** (modulación por anchura de pulsos), que usan los drones, los ventiladores de un ordenador y los reguladores de luz.

## Cómo funciona

| Pin | Señal | Para qué |
|---|---|---|
| 1 | DIR | Sentido: 0 horario, 1 antihorario |
| 2 | EN | 1 conecta el motor; con PWM, regula la velocidad |
| 3 | SA | Sensor Hall A del motor (H9) |
| 4 | SB | Sensor Hall B del motor (H9) |

Con una PWM de periodo *T* y EN a 1 durante *t*, el motor ve de media 12 V · *t*/*T* (el **ciclo de trabajo**). Si el periodo es mucho más corto que la inercia del motor (en SiDiLab, 40 ms), este no lo nota y gira a una velocidad casi constante.

:::aviso No cambies DIR con EN a 1
En el puente real, cambiar DIR mientras conduce puede cortocircuitar 12 V a masa durante un instante. Hay que poner EN a 0, cambiar DIR y volver a activar EN. SiDiLab cuenta las veces que ocurre y avisa.
:::

El proyecto de partida tiene el HB5 en {{JE|JB}} y simula 300 ms: el motor tarda unos 100 ms en coger velocidad. La ficha del HB5 tiene el modelo del motor y el banco muestra las rpm.

## Pasos guiados

### Paso 1. Todo o nada

Añade `clk`, `sw` y `btn(0 downto 0)`, y haz `en <= sw(0); dir <= '0';`.

**Qué tiene que verse:** con SW0 a 1, unas 470 rpm (velocidad máxima).

### Paso 2. PWM

1. Haz un contador `t` de periodo `PERIODO` = {{62 500|50 000}} ciclos (2 kHz).
2. `en <= '1' when t < to_integer(unsigned(sw)) * (PERIODO / 16) else '0';`

**Qué tiene que verse:** con SW = 1001 (9/16 = 56 %), unas 266 rpm a los 300 ms. Prueba otros valores: la velocidad es casi proporcional al ciclo de trabajo.

### Paso 3. Cambio de sentido seguro

Haz que {{BTN0|BTNC}} elija el sentido, pero que DIR solo cambie al empezar un periodo de la PWM y que durante ese periodo EN se quede a 0.

**Qué tiene que verse:** con una pulsación de 150 a 300 ms, el motor frena y acaba en unas –260 rpm. En la consola no aparece el aviso «DIR ha cambiado…». Haz la prueba sin la protección y mira el aviso.

:::test Cuestionario
? Con una PWM al 25 % y el motor a 12 V, ¿cuál es la tensión media, en V?
= 3 ±0 V
? Con el reloj de {{125|100}} MHz, ¿cuántos ciclos tiene un periodo de PWM de 20 kHz?
= {{6250|5000}} ±0
? ¿Por qué el motor no sigue la PWM (arrancar y parar 2000 veces por segundo)?
- [ ] Porque la FPGA filtra la salida
- [x] Porque su inercia (constante de tiempo de 40 ms) es mucho mayor que el periodo (0,5 ms)
- [ ] Porque el HB5 solo deja pasar la media
? ¿Qué hay que hacer antes de cambiar DIR?
- [x] Poner EN a 0
- [ ] Poner SA a 0
- [ ] Esperar a que el motor esté parado del todo
:::

## Para ir más allá

- Arranque suave: que el ciclo de trabajo suba poco a poco hasta el valor de SW.
- Usa el ENC (H5) para elegir la velocidad.

## Referencias

- [Pmod HB5](https://digilent.com/reference/pmod/pmodhb5/reference-manual), Digilent.
