---
titulo: Un menú por el terminal
tipo: guia
itinerario: sw
codigo: S9
nivel: Intermedio
duracion: 1 sesión
partida: sí
resumen: Órdenes de teclado con un switch, sin bloquear el resto del programa.
---
# S9. Un menú por el terminal

## Qué es y para qué sirve

Casi todos los equipos empotrados tienen una **consola serie** para configurarlos y depurarlos: routers, impresoras 3D, controladores industriales. Recibe órdenes de una tecla o de una línea y responde, sin dejar de hacer su trabajo.

## Cómo funciona

- Bucle principal: si hay una tecla, se lee y se atiende; si no, se sigue (S1).
- Un `switch` sobre la tecla deja el código claro.
- El trabajo continuo (aquí, hacer parpadear LD7 cada 1 ms) se hace con el temporizador global, comparando el tiempo actual con el del último cambio, **sin esperas**:

```c
XTime_GetTime(&ahora);
if (ahora - t >= COUNTS_PER_SECOND / 1000) { t += COUNTS_PER_SECOND / 1000; luz ^= 1; }
```

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: 8LD en el canal 1; SW = 0101.

### Paso 1. Órdenes

| Tecla | Efecto |
|---|---|
| 0 a 6 | Invierte ese LED del 8LD y escribe el valor de los LEDs en hexadecimal |
| c | Los apaga |
| s | Escribe «SW = *n*» con el valor de los interruptores |
| h | Ayuda |
| otra | «Orden desconocida: *x*» |

### Paso 2. Sin bloquear

Añade el parpadeo de LD7 cada 1 ms.

**Qué tiene que verse:** escribe «13sx» en el terminal y simula: LEDs = 02, LEDs = 0A, SW = 5 y «Orden desconocida: x»; LD7 parpadea todo el tiempo.

:::test Cuestionario
? ¿Qué escribe la orden «5» si los LEDs valen 0x01?
- [x] LEDs = 21
- [ ] LEDs = 05
- [ ] LEDs = 06
? Si se usa usleep(1000) para el parpadeo, ¿qué le pasa al menú?
- [x] Responde, pero con hasta 1 ms de retraso por tecla
- [ ] Deja de responder
- [ ] Nada
:::

## Para ir más allá

- Órdenes de una línea, como «led 3 on», con un búfer y `strcmp`.
- Una orden para cambiar el periodo del parpadeo.

## Referencias

- Guías S1 y S3.
