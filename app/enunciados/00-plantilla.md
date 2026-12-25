---
titulo: Plantilla de enunciado
tipo: plantilla
nivel: Guía
resumen: Estructura común de las prácticas y retos, y cómo escribir cuestionarios autocorregidos.
---
# Plantilla de enunciado

Esta guía describe la estructura común de los enunciados de ZyboLab. Cada enunciado es un fichero Markdown en `app/enunciados/`. Copia este fichero, cambia el nombre (por ejemplo `05-p-pwm.md`) y rellena cada apartado. Los ficheros se ordenan por su nombre.

:::nota Cabecera
La primera parte del fichero, entre dos líneas `---`, da los datos que aparecen en la lista: `titulo`, `tipo` (`guia`, `practica`, `reto` o `plantilla`), `nivel`, `duracion` y `resumen`. Además:

- `itinerario`: `hw` (solo hardware), `sw` (solo software) o `mixto`. La lista se agrupa por itinerario; sin él, el enunciado va al mixto.
- `codigo`: H1, S3, M7… Ordena la lista dentro del itinerario y se muestra delante del título. Los enunciados sin código van al final.
- `partida: sí`: el visor muestra «Abrir el proyecto de partida», que carga `app/enunciados/<id>.json`, con el mismo nombre que el `.md`. Lo genera `app/soluciones/guias/partidas.py`.
:::

## Estructura de una guía

Una guía explica un componente (un Pmod, el GPIO, las interrupciones…) y lo usa en pasos cortos, cada uno con lo que tiene que verse en la simulación. Lleva: **Qué es y para qué sirve**, **Cómo funciona** (pines, protocolo, registros, fórmulas), **Pasos guiados** (con «Qué tiene que verse»), **Cuestionario**, **Para ir más allá** y **Referencias**. La solución del profesor va en `app/soluciones/guias/<id>/` y `prueba_motor.py` comprueba lo que promete el enunciado.

Los itinerarios:

- **Solo hardware** (H1-H15): proyecto solo de PL, sin procesador; el alumno escribe el VHDL y completa `zybo.xdc`.
- **Solo software** (S1-S11): el procesador y un AXI GPIO cerrado (8 salidas y 8 entradas) ya unidos, con `zybo.xdc` completo; el alumno solo escribe C.
- **Mixto** (M1-M10): un periférico propio con la plantilla AXI de Vivado y su programa en C.

## Estructura de una práctica

Una práctica es un proyecto guiado y largo, de varias sesiones, que se resuelve por hitos de dificultad creciente. Lleva estos apartados:

1. **Introducción.** Qué se va a construir y por qué es útil, en uno o dos párrafos. Conviene relacionarlo con una aplicación real (instrumentación, control, audio, señales biomédicas).
2. **Objetivos de aprendizaje.** De tres a seis verbos medibles: *diseñar*, *simular*, *integrar*, *medir*, *justificar*.
3. **Material.** Lo que se usa en ZyboLab (placa, Pmods, instrumentos) y su equivalente en el laboratorio físico.
4. **Funcionamiento.** La explicación detallada: diagrama de bloques en texto o tabla, protocolo, temporización, mapa de registros y fórmulas. Es la parte que el alumno consulta mientras trabaja.
5. **Desarrollo por hitos.** Cada hito lleva qué hacer, cómo validarlo (simulación, osciloscopio, terminal) y qué se entrega. Si hay nota, indica los puntos.
6. **Parte avanzada.** Mejoras opcionales que suben nota, sin orden obligatorio.
7. **Cuestionario.** Preguntas autocorregidas para comprobar la comprensión antes y después de la práctica.
8. **Entrega.** Qué ficheros y en qué formato. En ZyboLab, el proyecto se guarda con «Guardar proyecto» (`practica.zybolab.json`).
9. **Lista de comprobación.** Preguntas de autoevaluación del diseño, sin nota.
10. **Referencias.** Manuales y hojas de datos.

## Estructura de un reto

Un reto es corto, de una sesión o menos, y parte de un proyecto que ya funciona. Lleva: **Contexto**, **Objetivo** (una frase), **Punto de partida**, **Especificación**, **Pistas** (opcionales, de menos a más), **Cómo se comprueba**, **Cuestionario** y **Para ir más allá**.

## Cómo escribir un cuestionario

El cuestionario va entre `:::test Título` y `:::`. Cada pregunta empieza por `?`.

- Opción única o múltiple: una línea por opción, `- [ ]` para las incorrectas y `- [x]` para las correctas. Si hay más de una correcta, se muestran casillas en vez de botones.
- Respuesta numérica: una línea `= valor ±tolerancia unidad`. Sin tolerancia se acepta un 1 %. Se admite la coma decimal.
- Explicación: líneas que empiezan por `>`. Se muestra tras corregir, acierte o no el alumno.

```
:::test Cuestionario de ejemplo
? ¿Cuántos bits tiene cada muestra del Pmod AD1?
- [ ] 8
- [x] 12
- [ ] 16
> El AD7476A es un conversor de 12 bits; la trama tiene 16 ciclos porque empieza con 4 ceros.
? ¿Qué tensión da el código 2048 en el Pmod DA2 con Vref = 3,3 V?
= 1.65 ±0.01 V
> V = 3,3 · 2048 / 4096 = 1,65 V.
:::
```

Que se ve así:

:::test Cuestionario de ejemplo
? ¿Cuántos bits tiene cada muestra del Pmod AD1?
- [ ] 8
- [x] 12
- [ ] 16
> El AD7476A es un conversor de 12 bits; la trama tiene 16 ciclos porque empieza con 4 ceros.
? ¿Qué tensión da el código 2048 en el Pmod DA2 con Vref = 3,3 V?
= 1.65 ±0.01 V
> V = 3,3 · 2048 / 4096 = 1,65 V.
:::

:::aviso Las respuestas no son secretas
Las soluciones de los cuestionarios van en el propio fichero, que llega al navegador del alumno. Sirven para autoevaluarse, no para poner nota. Para un examen, usa el Aula Virtual.
:::

## Otros elementos

- Notas y avisos: entre `:::nota Título` (o `:::aviso`) y `:::`.
- Tablas con `|`, código entre tres acentos graves, **negrita**, *cursiva*, `código` y enlaces `[texto](https://…)`.

## Consejos de redacción

- Un hito tiene que poder validarse solo: di qué señal mirar y qué valor esperar.
- En ZyboLab se simulan milisegundos, no segundos: escala los tiempos con un genérico (por ejemplo, un prescaler que en la placa real cuenta 50 000 000 ciclos y en la simulación 50 000).
- Las preguntas del cuestionario deberían poder responderse con el apartado de funcionamiento y una simulación; evita las que solo comprueban memoria.
- Pide en la entrega una declaración del uso de herramientas de IA: qué partes, cómo se validaron y qué se cambió.
