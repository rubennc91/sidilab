---
titulo: Contadores con los botones, interruptores y LEDs
tipo: practica
itinerario: mixto
codigo: M1
nivel: Básico
duracion: 2 sesiones
resumen: Detector de flanco, contadores y divisores de reloj en la PL; después, el mismo contador controlado desde C.
---
# Contadores con los botones, interruptores y LEDs

## Introducción

Contar es la operación más frecuente de un circuito digital: los relojes, los temporizadores, los divisores de frecuencia y los controladores de protocolo son contadores con más o menos lógica alrededor. En esta práctica diseñas un contador que avanza al pulsar un botón y lo muestra en binario en los cuatro LEDs de la placa. Después lo conviertes en un reloj y lo conectas al procesador.

## Objetivos de aprendizaje

- Diseñar un detector de flanco y entender por qué hace falta.
- Encadenar contadores con señales de habilitación, sin crear relojes nuevos.
- Escalar tiempos con genéricos para que la simulación sea viable.
- Leer y escribir la lógica de la PL desde un programa en C.

## Material

| En SiDiLab | En el laboratorio |
|---|---|
| Placa Zybo Z7-10: BTN0…BTN3, SW0…SW3, LD0…LD3 y el LED RGB LD6 | La misma placa |
| Analizador lógico (trazas de la simulación) | Simulador de Vivado |

## Funcionamiento

### El módulo `leds_ctrl`

Es la lógica que completas (pestaña Código). El periférico `axi_leds` lo instancia y lo conecta al bus:

| Puerto | Dirección | Descripción |
|---|---|---|
| `clk`, `rst_n` | entrada | Reloj de la PL (50 MHz por defecto) y reset síncrono a nivel bajo |
| `sw`, `btn` | entrada | Interruptores y botones (4 bits cada uno) |
| `led` | salida | Los cuatro LEDs |
| `salida` | entrada | Lo que el programa escribe en el registro 0x0 |
| `entrada` | salida | Lo que el programa lee en el registro 0x4 |

### Detector de flanco

Un botón pulsado permanece a 1 durante millones de ciclos de reloj. Si el contador se habilitara con el nivel del botón, contaría millones de veces por pulsación. El detector de flanco produce un pulso de **un solo ciclo** al pasar de 0 a 1. Se hace con dos biestables en cadena:

- `r1` copia el botón en cada flanco de reloj y `r2` copia `r1`.
- `pulso = r1 and not r2`: vale 1 solo en el ciclo en que `r1` ya es 1 y `r2` aún es 0.

El primer biestable además sincroniza la entrada externa con el reloj y reduce el riesgo de metaestabilidad.

### Contadores encadenados

Todos los contadores usan el **mismo reloj**. El de unidades se habilita con el pulso del detector. El de decenas se habilita cuando el de unidades pasa de 9 a 0 (`fin de cuenta`). No generes relojes con la salida de un contador: crea problemas de temporización difíciles de depurar.

### Divisor de tiempo con genérico

Para contar segundos a 50 MHz hacen falta 50 000 000 ciclos, pero en SiDiLab se simulan milisegundos. Declara el límite como genérico (por ejemplo `CICLOS_SEG`) y usa un valor pequeño en simulación, como 50 000 (1 ms). En la placa real bastaría con cambiar el genérico.

## Desarrollo por hitos

### Hito 1: entradas y salidas (1 punto)

Haz que cada LED copie su interruptor. Simula moviendo SW0 a SW3 en el banco y comprueba el estado de los LEDs en las trazas y en el texto de estado de los LEDs.

### Hito 2: contador por pulsación (2 puntos)

Añade el detector de flanco de BTN0 y un contador de 4 bits que avance en cada pulsación y se muestre en los LEDs. Programa varias pulsaciones de BTN0 y comprueba que cada una suma exactamente 1.

### Hito 3: reloj de segundos (2 puntos)

Sustituye la pulsación por un divisor de tiempo: los LEDs cuentan "segundos" (escalados con el genérico) de 0 a 9 y vuelven a 0. SW0 detiene y reanuda la cuenta.

### Hito 4: control desde C (2 puntos)

Lleva el valor del contador a `entrada` para leerlo en 0x4, y usa `salida` (0x0) para que el programa pueda ponerlo a cero o fijar un valor. Escribe un programa que muestre el contador por el terminal cada vez que cambie.

## Parte avanzada

- El LED RGB parpadea mientras cuenta y queda fijo cuando está parado (0,5 puntos).
- BTN0 detiene y reanuda la cuenta en lugar de SW0 (1,25 puntos).
- SW1 elige cuenta ascendente o descendente (1,5 puntos).
- Cuenta de 0 a 59 con dos contadores (unidades y decenas) y el valor en el terminal.

## Cuestionario

:::test Antes de empezar
? ¿Cuál es la expresión del detector de flanco de subida con dos biestables r1 (el más cercano a la entrada) y r2?
- [ ] pulso = r1 and r2
- [x] pulso = r1 and not r2
- [ ] pulso = not r1 and r2
> Es 1 solo en el ciclo en que la entrada nueva (r1) ya es 1 y la anterior (r2) todavía es 0. La tercera opción detecta el flanco de bajada.
? ¿Cuántos ciclos de un reloj de 50 MHz hay en 1 ms?
= 50000 ±0
> 50 000 000 ciclos/s × 0,001 s = 50 000.
? ¿Qué valor máximo alcanza un contador binario de 4 bits?
= 15 ±0
> 2⁴ − 1 = 15.
:::

:::test Después de la práctica
? ¿Por qué no se usa la salida de un contador como reloj del siguiente? (marca todas las correctas)
- [x] Porque introduce retardos y desfases entre dominios de reloj
- [x] Porque las herramientas no pueden analizar bien la temporización
- [ ] Porque VHDL no lo permite
> Se puede escribir, pero es mala práctica: se usa un único reloj y señales de habilitación.
? El contador de unidades va de 0 a 9. ¿Cuántas pulsaciones de BTN0 hacen falta para que el de decenas avance 3 veces, partiendo de 00?
= 30 ±0
> Las decenas avanzan cada 10 pulsaciones.
:::

## Entrega

Un ZIP con el proyecto de cada hito (`practica.sidilab.json`), capturas de las trazas que muestren al menos diez casos distintos y un texto con los cambios que hayas hecho en entradas o salidas. Incluye la declaración del uso de herramientas de IA.

## Lista de comprobación

1. ¿Cuenta cada pulsación una sola vez?
2. ¿Usan todos los contadores el mismo reloj, con habilitaciones?
3. ¿Se puede pasar de los tiempos de simulación a los reales cambiando solo genéricos?

## Referencias

- [Zybo Z7, manual de referencia (Digilent)](https://digilent.com/reference/programmable-logic/zybo-z7/reference-manual)
- Machado, F. y Borromeo, S. *Diseño de circuitos digitales con VHDL*, capítulo 4. [Repositorio de la URJC](http://hdl.handle.net/10115/4045)
