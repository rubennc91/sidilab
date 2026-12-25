---
titulo: Interrupciones (GPIO y temporizador)
tipo: guia
itinerario: sw
codigo: S6
nivel: Intermedio
duracion: 2 sesiones
partida: sí
resumen: El controlador de interrupciones GIC, rutinas de servicio y la interrupción del AXI GPIO y del temporizador.
---
# S6. Interrupciones

## Qué es y para qué sirve

Hasta ahora el programa preguntaba una y otra vez (**sondeo**): ¿ha cambiado el botón?, ¿ha vencido el temporizador? Con **interrupciones** es el periférico el que avisa: el procesador deja lo que hace, ejecuta una **rutina de servicio** (ISR) y vuelve. Así el programa principal queda libre y no se pierde ningún suceso.

## Cómo funciona

```
AXI GPIO ──IRQ──┐
                ├──► GIC ──► CPU ──► XScuGic_InterruptHandler ──► tu rutina
Temporizador ───┘
```

- El **GIC** (Generic Interrupt Controller) recibe todas las interrupciones y las pasa a la CPU con su número: `XPAR_FABRIC_AXI_GPIO_0_IP2INTC_IRPT_INTR` (61) para el AXI GPIO y `XPAR_SCUTIMER_INTR` (29) para el temporizador privado.
- El AXI GPIO interrumpe cuando **cambia** alguna entrada del canal 2, si están activadas la del canal (`XGpio_InterruptEnable`) y la global (`XGpio_InterruptGlobalEnable`).
- La rutina debe **borrar** la causa (`XGpio_InterruptClear`, `XScuTimer_ClearInterruptStatus`); si no, vuelve a entrar sin parar.
- Las variables compartidas entre la rutina y el programa se declaran `volatile`.

Pasos para configurar:

```c
XScuGic_Config *c = XScuGic_LookupConfig(XPAR_SCUGIC_SINGLE_DEVICE_ID);
XScuGic_CfgInitialize(&gic, c, c->CpuBaseAddress);
Xil_ExceptionRegisterHandler(XIL_EXCEPTION_ID_INT, (Xil_ExceptionHandler)XScuGic_InterruptHandler, &gic);
XScuGic_Connect(&gic, NUMERO, rutina, NULL);
XScuGic_Enable(&gic, NUMERO);
/* ... activar la interrupción en el periférico ... */
Xil_ExceptionEnable();
```

Para el AXI GPIO, además: `XScuGic_SetPriorityTriggerType(&gic, NUMERO, 0xA0, 0x3)` (por flanco).

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: pulsa BTN0 de 1 a 2 ms y BTN1 de 3 a 4 ms.

### Paso 1. Interrupción del temporizador

Configura el temporizador privado con un periodo de 1 ms, recarga automática y su interrupción (`XScuTimer_EnableInterrupt`). La rutina invierte LD7. El bucle principal queda vacío: `while (1) ;`.

**Qué tiene que verse:** LD7 cambia cada 1 ms.

### Paso 2. Interrupción del GPIO

Añade la interrupción del AXI GPIO. La rutina lee los botones, cuenta los que han pasado de 0 a 1 respecto a la lectura anterior y muestra la cuenta en LD3-LD0.

**Qué tiene que verse:** LD3-LD0 = 0010 al final, y LD7 sigue parpadeando.

:::test Cuestionario
? ¿Qué ocurre si la rutina del GPIO no borra la interrupción?
- [x] La rutina se ejecuta una y otra vez y el programa principal no avanza
- [ ] Se pierde la interrupción siguiente
- [ ] Nada
? ¿Por qué las variables que comparten la rutina y el programa se declaran volatile?
- [x] Para que el compilador las lea de memoria cada vez y no use una copia guardada en un registro
- [ ] Para que la rutina pueda escribirlas
- [ ] Para que ocupen menos
? ¿Qué número de interrupción tiene el temporizador privado en el GIC?
= 29 ±0
:::

## Para ir más allá

- Haz el multiplexado del SSD (S5) en la rutina del temporizador.
- Mide con `XTime_GetTime` cuánto tarda en entrar la rutina desde el cambio del botón.

## Referencias

- Zynq-7000 TRM (UG585), capítulo de interrupciones; drivers `xscugic.h` y `xgpio.h`.
