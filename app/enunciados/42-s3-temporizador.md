---
titulo: Medir y esperar el tiempo (temporizadores de la CPU)
tipo: guia
itinerario: sw
codigo: S3
nivel: Básico
duracion: 1 sesión
partida: sí
resumen: Esperas precisas con el temporizador privado y medidas con el temporizador global.
---
# S3. Medir y esperar el tiempo

## Qué es y para qué sirve

Casi todo programa empotrado hace cosas cada cierto tiempo: parpadear un LED, leer un sensor cada 10 ms o enviar una muestra al DAC. Un bucle vacío no sirve para eso, porque su duración depende del compilador y de la CPU. Hay que usar un **temporizador**: un contador que avanza con un reloj conocido.

## Cómo funciona

Cada núcleo ARM de la Zynq tiene dos temporizadores que cuentan a la mitad del reloj de la CPU (333 MHz):

| Temporizador | Uso | API |
|---|---|---|
| Global (64 bits, solo sube) | Medir tiempos | `XTime_GetTime(&t)`; `COUNTS_PER_SECOND` cuentas por segundo |
| Privado (32 bits, baja hasta 0) | Esperas y periodos | `xscutimer.h` |

`usleep(n)` también usa el global: espera *n* µs, pero no sabe nada del tiempo que ha pasado antes de llamarla.

Con el temporizador privado:

```c
XScuTimer t;
XScuTimer_CfgInitialize(&t, XScuTimer_LookupConfig(XPAR_XSCUTIMER_0_DEVICE_ID), XPAR_XSCUTIMER_0_BASEADDR);
XScuTimer_EnableAutoReload(&t);                 /* al llegar a 0 vuelve a cargar */
XScuTimer_LoadTimer(&t, 500 * 333 - 1);         /* 500 us */
XScuTimer_Start(&t);
while (!XScuTimer_IsExpired(&t)) ;              /* espera al final del periodo */
XScuTimer_ClearInterruptStatus(&t);
```

Con recarga automática, el periodo es exacto aunque el programa tarde un poco en hacer su trabajo: el temporizador ya está contando el periodo siguiente.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»** (8LD en el canal 1, como en S2).

### Paso 1. Con usleep

Haz que un LED encendido recorra el 8LD, cambiando cada `usleep(500)`.

**Qué tiene que verse:** el LED avanza cada 0,5 ms aproximadamente; mídelo con los cursores del analizador.

### Paso 2. Con el temporizador privado

Cambia `usleep` por el temporizador privado con recarga automática.

### Paso 3. Medir

Cada vuelta completa (8 pasos), mide con `XTime_GetTime` el tiempo transcurrido y escríbelo en µs por el terminal.

**Qué tiene que verse:** «vuelta: 3999 us» (o 4000). Con `usleep` del paso 1 sale algo más: el tiempo del resto del bucle se suma.

:::test Cuestionario
? ¿Cuántas cuentas da el temporizador privado en 1 ms, a 333 MHz?
= 333333 ±1000
? ¿Qué valor hay que cargar para un periodo de 10 us con recarga automática (las cuentas van de N a 0)?
= 3332 ±2
? ¿Por qué el temporizador con recarga automática da periodos más exactos que usleep en un bucle?
- [x] Porque sigue contando mientras el programa hace su trabajo
- [ ] Porque cuenta más rápido
- [ ] Porque usleep usa un bucle vacío
:::

## Para ir más allá

- Mide cuánto tarda un `printf` de una línea.
- Haz un reloj que escriba «mm:ss» cada segundo (simula con el modo continuo).

## Referencias

- Zynq-7000 TRM (UG585), «CPU Private Timers»; drivers `xscutimer.h` y `xtime_l.h`.
