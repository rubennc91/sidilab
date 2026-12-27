---
titulo: Enviar por el puerto serie (UART)
tipo: guia
itinerario: nexys
codigo: N2
nivel: Intermedio
duracion: 1 sesión
partida: sí
placas: nexys4, nexys4ddr
resumen: Un transmisor UART a 115 200 baudios: trama 8N1, divisor de bit y una cola de caracteres desde una tabla.
---
# N2. Enviar por el puerto serie

## Qué es y para qué sirve

El **UART** es el puerto serie más sencillo: un solo hilo para enviar y otro para recibir, sin reloj compartido. Lo tienen casi todos los microcontroladores, módulos GPS, Bluetooth y radios, y es la forma más rápida de sacar mensajes de un diseño. En la Nexys, el mismo cable USB que la programa lleva un UART hasta el ordenador. En SiDiLab lo que envías aparece en la **terminal serie**, debajo de los mensajes.

## Cómo funciona

### La trama 8N1

La línea está a 1 en reposo. Cada carácter es una **trama** de 10 bits que duran lo mismo:

```
reposo  inicio  b0 b1 b2 b3 b4 b5 b6 b7  parada  reposo
 ─1─1─┐       ┌──┬──┬──┬──┬──┬──┬──┬──┐┌───────1─1─1
      └───0───┴──┴──┴──┴──┴──┴──┴──┴──┘
```

- Un **bit de inicio** a 0, que avisa al receptor.
- Ocho bits de datos, **del menos significativo al más**.
- Un **bit de parada** a 1. Sin paridad: por eso se llama 8N1.

A **115 200 baudios** cada bit dura 1 / 115 200 = 8,68 µs, que a 100 MHz son **868 ciclos** (`BITC`).

### El transmisor

Un registro de 10 bits guarda la trama entera, `'1' & dato & '0'`, y se desplaza a la derecha cada `BITC` ciclos; la salida es su bit 0. Un contador de bits dice cuándo ha terminado y el transmisor queda **libre** para el siguiente carácter.

### Los pines

| Tu puerto | En la plantilla |
|---|---|
| `clk` | {{|`clk`|`CLK100MHZ`}} |
| `btnc` | {{|`btnC`|`BTNC`}} |
| `sw[0]`…`sw[7]` | {{|`sw[0]`…`sw[7]`|`SW[0]`…`SW[7]`}} |
| `uart_tx` | {{|`RsTx` (D4)|`UART_RXD_OUT` (D4)}} |

::: nexys4ddr
Ojo con el nombre: en la Nexys 4 DDR los pines del UART se llaman desde el punto de vista del ordenador. `UART_RXD_OUT` es lo que **recibe el ordenador**, es decir, lo que envía la FPGA.
:::

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**: el módulo `emisor`, con SW = 10100101 y una pulsación de BTNC entre 2 y 2,5 ms; simula 4 ms.

### Paso 1. Un carácter

1. Descomenta el reloj, `uart_tx`, BTNC y SW0-SW7.
2. Haz el transmisor: una entrada `enviar` (un ciclo a 1) y un `dato` de 8 bits; mientras transmite, ignora `enviar`.
3. Al arrancar, envía una «A» (x"41") una sola vez.

**Qué tiene que verse:** una **A** en la terminal serie. En el analizador lógico, la trama de `uart_tx`: el inicio a 0 y luego 1, 0, 0, 0, 0, 0, 1, 0 (x"41" empezando por el bit 0).

### Paso 2. Un saludo

Guarda «Hola, SiDiLab» seguido de x"0D" y x"0A" (retorno de carro y salto de línea) en una tabla de 15 bytes. Cuando el transmisor quede libre, envía el siguiente carácter, hasta acabar.

**Qué tiene que verse:** **Hola, SiDiLab** en la terminal, sin errores de trama en los mensajes.

### Paso 3. Los interruptores en hexadecimal

Con cada flanco de subida de BTNC (sincronízalo antes), envía SW7-SW0 como dos cifras hexadecimales y un salto de línea. Una cifra *c* de 0 a 9 es x"30" + *c*; de A a F, x"37" + *c*.

**Qué tiene que verse:** **A5** en una línea nueva, después del saludo.

:::test Cuestionario
? ¿Cuántos µs dura un bit a 115 200 baudios?
= 8.68 ±0.01 µs
? ¿Cuántos caracteres por segundo caben como mucho a 115 200 baudios con tramas 8N1?
= 11520 ±0
> Cada carácter son 10 bits: 115 200 / 10.
? ¿Cuál es el primer bit de datos que sale al enviar «A» (x"41" = 01000001)?
- [x] 1
- [ ] 0
> Sale primero el bit menos significativo.
? ¿Qué carácter ASCII es x"30" + 11?
- [ ] B
- [x] ;
- [ ] b
> x"3B" es «;»: por eso de A a F hay que sumar x"37" y no x"30".
:::

## Para ir más allá

- Envía la cuenta de N1 cada vez que cambie.
- Cambia la velocidad a 9600 baudios con un genérico y pon la terminal a la misma velocidad.
- Añade un bit de paridad (8E1) y comprueba qué dice la terminal.

## Referencias

- {{|[Manual de la Nexys 4](https://digilent.com/reference/programmable-logic/nexys-4/reference-manual)|[Manual de la Nexys 4 DDR](https://digilent.com/reference/programmable-logic/nexys-4-ddr/reference-manual)}}, Digilent: puente USB-UART.
