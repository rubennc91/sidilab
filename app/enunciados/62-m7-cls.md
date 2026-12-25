---
titulo: Un periférico SPI con FIFO (Pmod CLS)
tipo: guia
itinerario: mixto
codigo: M7
nivel: Avanzado
duracion: 2-3 sesiones
partida: sí
resumen: Un transmisor SPI en la PL con una cola de 16 bytes, para que el procesador no espere a cada byte.
---
# M7. Un periférico SPI con FIFO

## Qué es y para qué sirve

Enviar un byte al Pmod CLS lleva 36 µs (16 µs de SPI y 20 µs de pausa). Con bit-banging (S10) el procesador pasa todo ese tiempo moviendo pines. Un periférico SPI con una **FIFO** (cola) recibe varios bytes de golpe y los envía solo: el procesador escribe 16 bytes en unos pocos µs y sigue con lo suyo. Todos los periféricos serie de un SoC (UART, SPI, I2C) tienen FIFO.

## Cómo funciona

`axi_cls_0` tiene las salidas `ss`, `mosi` y `sck` (CLS en JE).

| Registro | Acceso | Uso |
|---|---|---|
| REG0 | Escritura | Mete el byte (bits 7-0) en la FIFO |
| REG1 | Lectura | Bit 0: FIFO llena; bit 1: todo enviado (FIFO vacía y transmisor parado) |

La FIFO es una tabla de 16 bytes con un puntero de escritura, uno de lectura y un contador:

```
escribe REG0 ──► fifo(wp), wp + 1, n + 1
transmisor libre y n > 0 ──► fifo(rp), rp + 1, n - 1
```

Los dos pueden ocurrir en el mismo ciclo: el contador no cambia. El transmisor es el de la guía H13 (SPI modo 0 a 500 kHz y 20 µs de pausa entre bytes, a 50 MHz).

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**.

### Paso 1. Sin FIFO

Haz que escribir REG0 lance el envío de ese byte y que REG1 bit 1 indique «libre». En C, espera a que esté libre antes de cada byte.

### Paso 2. Con FIFO

Añade la FIFO. En C, espera solo si está llena (REG1 bit 0).

**Qué tiene que verse:** «Hola, ZyboLab» y «FIFO de 16 bytes» en el CLS, y «Enviado» en el terminal. Mide en el analizador lógico cuánto tarda el procesador en escribir los primeros 16 bytes.

:::test Cuestionario
? Con la FIFO de 16 bytes y 36 us por byte, ¿cuánto tarda en vaciarse una FIFO llena, en us?
= 576 ±0 us
? ¿Qué pasa si se escribe en REG0 con la FIFO llena?
- [x] El byte se pierde (por eso el programa mira el bit 0 de REG1)
- [ ] Se sobrescribe el más antiguo
- [ ] El bus AXI se bloquea
:::

## Para ir más allá

- Añade una interrupción cuando la FIFO baje de la mitad, y llénala desde la rutina.
- Haz la FIFO genérica, con la profundidad como genérico.

## Referencias

- Guías H13 y S10; [Pmod CLS](https://digilent.com/reference/pmod/pmodcls/reference-manual), Digilent.
