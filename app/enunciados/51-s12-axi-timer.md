---
titulo: AXI Timer (interrupción periódica, PWM y captura)
tipo: guia
itinerario: sw
codigo: S12
nivel: Intermedio
duracion: 2 sesiones
partida: sí
resumen: El temporizador del catálogo de Vivado con su driver xtmrctr: interrumpir cada milisegundo, generar un PWM y medir su periodo.
---
# S12. AXI Timer

## Qué es y para qué sirve

El **AXI Timer** es un IP del catálogo de Vivado que se pone en la PL y se maneja desde C. Hace tres cosas que por software cuestan mucho o salen con poca precisión: avisar cada cierto tiempo, generar un **PWM** exacto y **medir** cuándo llega un flanco.

A diferencia del temporizador privado (S3 y S6), puedes poner tantos como necesites, y sus señales salen a los pines o a otros módulos.

## Cómo funciona

Cada AXI Timer lleva **dos temporizadores** (0 y 1) que cuentan ciclos del reloj del bus (FCLK_CLK0, 50 MHz). Cada uno tiene tres registros:

| Registro | Temporizador 0 | Temporizador 1 | Para qué |
|---|---|---|---|
| TCSR | 0x00 | 0x10 | Control y estado: modo, recarga, marcha, interrupción |
| TLR | 0x04 | 0x14 | Valor de carga o valor capturado |
| TCR | 0x08 | 0x18 | Cuenta actual (solo lectura) |

- **Generación:** carga TLR y cuenta. Al vencer, avisa y, con recarga automática, vuelve a empezar. Contando hacia atrás, el periodo es **(TLR + 2) ciclos**.
- **PWM:** usa los dos temporizadores a la vez. El 0 marca el periodo y el 1, el tiempo a nivel alto. La señal sale por `pwm0`.
- **Captura:** con cada flanco de subida de `capturetrig`, copia la cuenta en TLR. La resta de dos capturas es el tiempo entre los flancos.

El proyecto de partida ya trae el diagrama hecho:

```
axi_timer_0.interrupt ──► IRQ_F2P             aviso cada 1 ms
axi_timer_1.pwm0 ──┬──► pin 7 de JD           PWM
                   └──► axi_timer_0.capturetrig1    para medirlo
```

Funciones del driver `xtmrctr.h` (`n` es 0 o 1):

```c
XTmrCtr_Initialize(&t, XPAR_AXI_TIMER_0_DEVICE_ID);
XTmrCtr_SetOptions(&t, n, opciones);
XTmrCtr_SetResetValue(&t, n, carga);
XTmrCtr_Start(&t, n);
XTmrCtr_IsExpired(&t, n);
XTmrCtr_GetCaptureValue(&t, n);
```

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**. Los interruptores valen 3 (SW1 y SW0 a 1).

### Paso 1. Una interrupción cada milisegundo

Con el temporizador 0 de `axi_timer_0`:

1. Actívale las opciones `XTC_INT_MODE_OPTION | XTC_AUTO_RELOAD_OPTION | XTC_DOWN_COUNT_OPTION`.
2. Calcula la carga para 1 ms a partir de `XPAR_AXI_TIMER_0_CLOCK_FREQ_HZ`.
3. Registra tu función con `XTmrCtr_SetHandler(&t, mi_funcion, &t)`. Recibe `(void *ref, u8 n)`.
4. En el GIC (como en S6) conecta `XTmrCtr_InterruptHandler`, con `&t` como argumento, al número `XPAR_FABRIC_AXI_TIMER_0_INTERRUPT_INTR`.
5. Invierte LD7 del 8LD en tu función. No hace falta borrar la interrupción: lo hace el driver.

**Qué tiene que verse:** LD7 cambia cada 1 ms en el analizador (`gpio_o7`).

### Paso 2. Un PWM de 10 kHz

Con `axi_timer_1`:

```c
XTmrCtr_PwmConfigure(&pwm, periodo_ns, alto_ns);
XTmrCtr_PwmEnable(&pwm);
```

El periodo es de 100 µs. El tiempo a nivel alto son tantas decenas por ciento como indiquen SW3-SW0 (de 1 a 9).

**Qué tiene que verse:** en el analizador, `pwm0_0` está a 1 durante 30 µs de cada 100 µs.

### Paso 3. Medir el PWM

El temporizador 1 de `axi_timer_0` recibe el PWM por `capturetrig1`:

1. Actívale la opción `XTC_CAPTURE_MODE_OPTION` y arráncalo.
2. Espera con `XTmrCtr_IsExpired` y lee la captura con `XTmrCtr_GetCaptureValue`.
3. Borra el aviso escribiendo un 1 en el bit `XTC_CSR_INT_OCCURED_MASK` de TCSR.
4. Repite, resta las dos capturas y escribe el resultado por el terminal.

**Qué tiene que verse:** `Periodo: 5000 ciclos, 100.00 us`.

### Paso 4. Ver las dos señales en el osciloscopio

Conecta las sondas en el banco:

| Sonda | Punta | Masa | Señal |
|---|---|---|---|
| 1 (amarilla) | LD7 del 8LD (pin 10 de JC) | pin 11 de JC | La interrupción del paso 1 |
| 2 (rosa) | pin 7 de JD | pin 11 de JD | El PWM del paso 2 (`pwm0_0`) |

Un Pmod numera una fila del 1 al 6 y la otra **del 7 al 12**; el 5 y el 11 son GND. Por eso LD7 del 8LD no está en el pin 7 de JC, sino en el **10**.

1. **Mira la interrupción.** Pon *Horizontal → Scale* en 200 µs/div y el disparo (*Trigger → Setup*) en *Source* CH1, *Slope* Rising ↑ y *Level 50 %*. Pulsa **Simular**.
2. **Mira el PWM.** Cambia *Source* a CH2 y *Horizontal → Scale* a 20 µs/div.
3. **Cambia el ciclo de trabajo.** Pon los interruptores en 7 (SW2, SW1 y SW0 a 1) y vuelve a simular.

**Qué tiene que verse:** LD7 es una onda cuadrada de 500 Hz: cambia cada 1 ms, así que su periodo son 2 ms. El PWM es de 10 kHz, con 30 µs a nivel alto; con los interruptores en 7, con 70 µs. El periodo no cambia, y el terminal sigue midiendo 100 µs.

:::test Cuestionario
? ¿Qué valor de carga da un periodo de 1 ms contando hacia atrás a 50 MHz?
= 49998 ±0
> El periodo es (TLR + 2) ciclos, y 1 ms son 50 000 ciclos.
? ¿Por qué el PWM necesita un segundo AXI Timer en este proyecto?
- [x] Porque el PWM ocupa los dos temporizadores de un AXI Timer
- [ ] Porque cada AXI Timer solo tiene un temporizador
- [ ] Porque el PWM no puede usarse con interrupciones en la PS
? ¿Con qué resolución se mide un tiempo por captura si el reloj es de 50 MHz?
= 20 ±0 ns
? La interrupción llega cada 1 ms. ¿Qué frecuencia mide el osciloscopio en LD7?
= 500 ±5 Hz
> Cada interrupción invierte LD7: hacen falta dos para completar un periodo de 2 ms.
:::

## Para ir más allá

- Mide también el ciclo de trabajo del PWM. Pista: `XTC_CSR_EXT_CAPTURE_MASK` solo ve flancos de subida; ¿qué señal tendrías que llevar a la otra entrada?
- Saca el PWM por LD0 de la placa: en `zybo.xdc`, pon `pwm0_0` en el pin M14 en lugar de U14. ¿Cómo cambia el brillo con los interruptores?
- Mueve el Pmod HB5 con `pwm0` en lugar del PWM por software de S11.
- Une los dos temporizadores en uno de 64 bits con `XTC_CASCADE_MODE_OPTION`. ¿Cuánto tarda en dar la vuelta?

## Referencias

- AXI Timer v2.0 (PG079), AMD Xilinx; driver `xtmrctr.h`.
- Zynq-7000 TRM (UG585), capítulo de interrupciones.
