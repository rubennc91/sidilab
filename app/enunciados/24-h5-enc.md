---
titulo: Codificador rotatorio (Pmod ENC)
tipo: guia
itinerario: hw
codigo: H5
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Señales en cuadratura: sentido de giro, contador de detenciones, pulsador e interruptor.
---
# H5. Codificador rotatorio

## Qué es y para qué sirve

El mando de volumen de un coche, la rueda de un ratón o el selector de un horno: un eje que gira sin tope y da pasos («detenciones») que se notan al tacto. A diferencia de un potenciómetro, no dice dónde está, sino **cuánto y hacia dónde** se ha movido. El Pmod ENC añade un pulsador en el propio eje y un interruptor.

## Cómo funciona

| Pin | Señal | Reposo |
|---|---|---|
| 1 | A | 1 |
| 2 | B | 1 |
| 3 | BTN (pulsador del eje) | 0; 1 pulsado |
| 4 | SWT (interruptor) | 0 abajo, 1 arriba |

A y B son dos interruptores desfasados un cuarto de ciclo (**cuadratura**). En cada detención los dos bajan a 0 y vuelven a 1, pero en un orden que depende del sentido:

```
horario:       A  1 1 0 0 1 1        antihorario:  A  1 1 1 0 0 1
               B  1 1 1 0 0 1                      B  1 1 0 0 1 1
                      ↑ A baja con B a 1                  ↑ A baja con B a 0
```

Basta con mirar B en el flanco de bajada de A: si B vale 1, el giro es horario; si vale 0, antihorario. En el proyecto de partida el ENC está en la fila de arriba de JD. El generador de giros de la mesa permite programar *n* detenciones (negativo: antihorario) entre dos instantes.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el módulo `codificador` saca `ld(7 downto 0)` al 8LD de JC.

### Paso 1. Ver las señales

Añade `clk`, `a`, `b`, `eb` y `esw` (y sus líneas en `{{zybo.xdc|nexys4.xdc|nexys4ddr.xdc}}`) y saca `ld <= "0000" & esw & eb & b & a;`. Simula y abre el analizador lógico.

**Qué tiene que verse:** el proyecto programa 5 detenciones horarias entre 1 y 9 ms; en el analizador, A baja siempre antes que B.

### Paso 2. Contar

1. Sincroniza A y B con dos biestables (son entradas externas, como en H2).
2. Guarda el valor anterior de A y, en su flanco de bajada, suma 1 si B vale 1 y resta 1 si vale 0, en un `unsigned(7 downto 0)` que sale por el 8LD.

**Qué tiene que verse:** LD = 00000101 al final. Programa –3 detenciones: 11111101, que es –3 en complemento a 2.

### Paso 3. Pulsador e interruptor

- Con BTN pulsado, la cuenta vale 0.
- Con SWT a 1, cada detención suma o resta 4.

**Qué tiene que verse:** con SWT a 1 y –3 detenciones, 11110100 (–12).

:::test Cuestionario
? Con A y B en reposo, ¿qué valen?
- [x] A = 1 y B = 1
- [ ] A = 0 y B = 0
- [ ] Depende de la última detención
? En el flanco de bajada de A, B vale 0. ¿Hacia dónde ha girado?
- [ ] Sentido horario
- [x] Sentido antihorario
? ¿Cuántos cambios hay entre A y B en una detención?
= 4 ±0
> A baja, B baja, A sube y B sube.
? Un contador de 8 bits vale 00000010 y se gira 3 detenciones en sentido antihorario. ¿Qué valor decimal sin signo muestra?
= 255 ±0
> 2 – 3 = –1, que en 8 bits es 11111111.
:::

## Para ir más allá

- Cuenta también en el flanco de subida de A (y en los de B): cuatro veces más resolución.
- Limita la cuenta entre 0 y 100 para usarla como «volumen», y muéstrala en el SSD (H4).

## Referencias

- [Pmod ENC](https://digilent.com/reference/pmod/pmodenc/reference-manual), Digilent.
