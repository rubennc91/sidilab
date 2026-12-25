---
titulo: Un periférico con interrupción (Pmod ENC)
tipo: guia
itinerario: mixto
codigo: M3
nivel: Intermedio
duracion: 2 sesiones
partida: sí
resumen: Registros que se leen de la lógica, una interrupción propia hacia el GIC y su rutina en C.
---
# M3. Un periférico con interrupción

## Qué es y para qué sirve

En la guía S8 el procesador leía el codificador una y otra vez y podía perder pasos. Aquí el periférico **cuenta en hardware** (no se pierde ninguno) y **avisa** con una interrupción cuando hay algo nuevo. Es como funcionan los periféricos de verdad: el UART avisa de que ha llegado un carácter, el ADC de que tiene una muestra.

## Cómo funciona

`axi_enc_0` tiene las entradas `a`, `b`, `btn` y `sw` (Pmod ENC en JD) y la salida `irq`, unida a `IRQ_F2P` del procesador.

| Registro | Acceso | Uso |
|---|---|---|
| REG0 | Lectura | Cuenta de detenciones, con signo (16 bits) |
| REG1 | Lectura | Bit 0 BTN, bit 1 SWT, bit 2 interrupción pendiente |
| REG2 | Escritura | Bit 0 a 1: interrupción activada |
| REG3 | Escritura | Cualquier escritura borra la interrupción pendiente |

Para que un registro se **lea** de la lógica y no de `slv_regN`, cambia el multiplexor de lectura de la plantilla:

```vhdl
when b"00" =>
  reg_data_out <= std_logic_vector(resize(cuenta, 32));
```

Y para saber que el procesador ha escrito en REG3: `slv_reg_wren = '1' and axi_awaddr(3 downto 2) = "11"`.

En C, la interrupción se llama `XPAR_FABRIC_AXI_ENC_0_IRQ_INTR` y se configura como en S6.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: 5 detenciones horarias entre 1 y 9 ms.

### Paso 1. Contar en hardware

Sincroniza A y B, detecta el flanco de bajada de A y cuenta en un `signed(15 downto 0)`. Haz que REG0 lo devuelva. En C, lee REG0 en un bucle y escríbelo cuando cambie.

### Paso 2. La interrupción

Pon a 1 un biestable `pend` en cada detención y bórralo al escribir REG3. `irq <= pend and slv_reg2(0);`. En C, una rutina que lee la cuenta, la escribe y borra la interrupción; el bucle principal queda vacío.

**Qué tiene que verse:** «cuenta = 1» … «cuenta = 5». Con –2 detenciones, «cuenta = -2».

:::test Cuestionario
? ¿Por qué el periférico no pierde pasos aunque el procesador esté ocupado?
- [x] Porque cuenta en hardware en cada ciclo de reloj, sin depender del programa
- [ ] Porque la interrupción para el reloj
? ¿Qué pasa si la rutina no escribe en REG3?
- [x] pend sigue a 1, la interrupción sigue activa y la rutina se repite sin parar
- [ ] Se pierde la cuenta
? REG0 vale 0xFFFD. ¿Qué cuenta con signo es?
= -3 ±0
:::

## Para ir más allá

- Interrumpe también al pulsar BTN.
- Añade un registro de velocidad (detenciones por segundo).

## Referencias

- Guías H5 y S8; Zynq-7000 TRM (UG585), interrupciones de la PL.
