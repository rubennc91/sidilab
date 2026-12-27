---
titulo: Leer entradas (Pmod SWT y Pmod BTN)
tipo: guia
itinerario: hw
codigo: H2
nivel: Básico
duracion: 1 sesión
partida: sí
placas: zybo, nexys4, nexys4ddr
resumen: Interruptores y pulsadores como entradas: sincronizar, detectar flancos y eliminar los rebotes.
---
# H2. Leer entradas: interruptores y pulsadores

## Qué es y para qué sirve

Un interruptor se queda en la posición en que lo dejas; un pulsador solo da 1 mientras lo aprietas. Con ellos se configura un aparato (el modo, un umbral) o se le dan órdenes (arrancar, reiniciar, sumar uno). Parece trivial leerlos, pero hay tres problemas reales que esta guía resuelve: la entrada llega en cualquier instante respecto al reloj, una pulsación dura millones de ciclos y los contactos mecánicos **rebotan**.

## Cómo funciona

### Los Pmods

| Pmod | Pines 1-4 | Qué da |
|---|---|---|
| SWT | SWT1-SWT4 | 1 con el interruptor en «on», 0 en «off». No lleva ningún chip: es un cable al interruptor |
| BTN | BTN0-BTN3 | 1 mientras el botón está pulsado. Lleva un filtro RC y un Schmitt inversor por botón: **ya no rebota** |

El proyecto de partida tiene el 8LD en JC, el SWT en la fila de arriba de JD (pines 1-4) y el BTN en la de abajo (pines 7-10). También usarás el botón {{BTN0|BTNC (el central)}} de la placa, que **sí rebota**.

### Sincronizar

Una entrada externa cambia cuando quiere, no en los flancos del reloj. Si cambia justo cuando el biestable la captura, este puede quedarse un rato en un valor intermedio (**metaestabilidad**). La solución estándar es pasarla por dos biestables seguidos antes de usarla:

```
process (clk) begin
  if rising_edge(clk) then
    b1 <= btn(0);
    b2 <= b1;      -- b2 ya es segura
  end if;
end process;
```

### Detectar un flanco

A {{125|100}} MHz, una pulsación de 0,1 s son {{12,5|10}} millones de ciclos. Si sumas 1 «mientras el botón vale 1», sumarás millones. Hay que actuar una sola vez, en el **flanco de subida**: guarda el valor del ciclo anterior y compara.

```
ant <= b2;
if b2 = '1' and ant = '0' then      -- solo en el ciclo en que pasa de 0 a 1
  cuenta <= cuenta + 1;
end if;
```

### Rebotes

Al cerrarse, los contactos de un pulsador chocan y se separan varias veces durante unos milisegundos. La FPGA ve varias pulsaciones. En SiDiLab, marca **«Rebotes de los botones de la placa»** bajo la mesa: durante 0,4 ms al pulsar y al soltar, el contacto cambia al azar cada 20 µs.

El remedio (**antirrebote**) es aceptar un valor nuevo solo cuando lleva un tiempo estable: un contador que se reinicia cada vez que la entrada coincide con el valor aceptado y que, si llega a un límite, acepta el valor nuevo.

## Pasos guiados

Pulsa **«Abrir el proyecto de partida»**. El módulo se llama `entradas` y saca `ld(7 downto 0)` hacia el 8LD.

### Paso 1. Copiar los interruptores

1. Añade el puerto `swt : in std_logic_vector(3 downto 0)` y haz `ld <= "0000" & swt;`.
2. En `{{zybo.xdc|nexys4.xdc|nexys4ddr.xdc}}`, descomenta JC (cámbialos a `ld[0]`…`ld[7]`) y los cuatro primeros de JD ({{`jd[0]`…`jd[3]`|`JD[0]`…`JD[3]`|`JD[1]`…`JD[4]`}}: cámbialos a `swt[0]`…`swt[3]`).
3. Cambia los interruptores del Pmod SWT en la mesa y simula.

**Qué tiene que verse:** el proyecto empieza con SWT = 0101 y LD3-LD0 muestran 0101.

### Paso 2. Contar pulsaciones del Pmod BTN

1. Añade `clk` (y sus {{dos|tres|dos}} líneas en `{{zybo.xdc|nexys4.xdc|nexys4ddr.xdc}}`) y `pbtn : in std_logic_vector(3 downto 0)` en los pines 7-10 de JD ({{`jd[4]`…`jd[7]`|`JD[4]`…`JD[7]`|`JD[7]`…`JD[10]`}}).
2. Sincroniza `pbtn(0)` con dos biestables, detecta su flanco de subida y cuenta en un `unsigned(3 downto 0)` que sale por LD7-LD4.

**Qué tiene que verse:** el proyecto programa una pulsación de BTN0 del Pmod entre 0,3 y 0,8 ms; LD7-LD4 pasan a 0001 y no cambian más.

### Paso 3. Contar pulsaciones del botón de la placa

1. Añade `btn : in std_logic_vector(0 downto 0)` en {{K18 (`btn[0]`)|E16 (la línea de `btnC`; ponle `btn[0]`)|N17 (la línea de `BTNC`; ponle `btn[0]`)}} y repite el paso 2 con él, sacando la cuenta por LD3-LD0 (quita los interruptores).
2. Con **«Rebotes»** marcado, simula 2 ms. La pulsación programada va de 0,5 a 1,5 ms.

**Qué tiene que verse:** LD3-LD0 cuentan **más de una** pulsación. Mira BTN0 en el analizador lógico, cerca de 0,5 y de 1,5 ms: son los rebotes.

### Paso 4. Antirrebote

Añade el filtro entre el sincronizador y el detector de flanco, con un genérico `ESTABLE : natural := {{62_500|50_000}}` (0,5 ms a {{125|100}} MHz, algo más que los rebotes):

```
if b2 = limpio then
  t <= 0;
elsif t = ESTABLE then
  limpio <= b2; t <= 0;
else
  t <= t + 1;
end if;
```

**Qué tiene que verse:** con «Rebotes» marcado, LD3-LD0 = 0001. El 8LD completo muestra 0001 0001.

:::test Cuestionario
? ¿Qué da un pin del Pmod SWT con el interruptor en «on»?
- [x] 1
- [ ] 0
- [ ] Depende de la placa
? ¿Por qué el Pmod BTN no necesita antirrebote?
- [ ] Porque sus botones no tienen contactos mecánicos
- [x] Porque lleva un filtro RC y un Schmitt trigger que eliminan los rebotes
- [ ] Porque la FPGA ya filtra las entradas
> El filtro suaviza los rebotes y el Schmitt trigger, con histéresis, da un solo cambio limpio.
? ¿Para qué sirven los dos biestables seguidos a la entrada?
- [ ] Para eliminar los rebotes
- [x] Para que la metaestabilidad, si ocurre, no llegue a la lógica que usa la señal
- [ ] Para retrasar la señal dos ciclos y que se vea mejor
? Un pulsador se mantiene apretado 0,2 s. ¿Cuántas veces suma 1 un contador que suma «mientras vale 1» con el reloj de {{125|100}} MHz?
= {{25000000|20000000}} ±0
> 0,2 s · {{125|100}} · 10⁶ ciclos/s. Por eso se detecta el flanco.
? Si los rebotes duran como mucho 0,4 ms, ¿cuántos ciclos de {{125|100}} MHz tiene que durar, como mínimo, el filtro antirrebote?
= {{50000|40000}} ±0
> 0,4 · 10⁻³ s · {{125|100}} · 10⁶ ciclos/s = {{50 000|40 000}}. Con {{62 500|50 000}} (0,5 ms) hay margen.
:::

## Para ir más allá

- Haz un detector de flanco de **bajada** y cuenta las veces que se suelta el botón.
- Convierte BTN1 del Pmod en un interruptor: cada pulsación invierte un LED.
- Mide cuánto dura una pulsación, en décimas de milisegundo, y muéstralo en el 8LD.

## Referencias

- [Pmod SWT](https://digilent.com/reference/pmod/pmodswt/reference-manual) y [Pmod BTN](https://digilent.com/reference/pmod/pmodbtn/reference-manual), Digilent.
