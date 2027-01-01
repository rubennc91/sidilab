"""Comprobación automática de los hitos de las prácticas del DA2 y del AD1 (botón «Comprobar» de la guía).

Simula el proyecto del alumno en condiciones conocidas y mide en los pines del Pmod, en el bus AXI y en el terminal. Cada
comprobación dice qué se esperaba y qué se ha medido, sin la causa ni una nota. Los hitos de VHDL se prueban con un programa
en C de este fichero, para que un fallo del C del alumno no parezca del controlador; los de C, con el programa del alumno.
En los enunciados: una línea «:::comprueba <id>» y otra «:::».
"""
import copy, math, re
from collections import Counter
import motor

CAB = '''#include "xparameters.h"
#include "xil_printf.h"
#include "xil_io.h"
'''
C_AD1 = CAB + '''#define AD1 XPAR_AXI_AD1_0_S_AXI_BASEADDR
static void lee(int n)
{
    while (n--) {
        int k = 200;
        while (!(Xil_In32(AD1 + 0xC) & 1) && --k) ;
        Xil_In32(AD1 + 0x8);
        Xil_Out32(AD1 + 0xC, 1);
    }
}
int main(void)
{
    Xil_Out32(AD1 + 0x4, 500);  Xil_Out32(AD1 + 0x0, 1); lee(60);
    Xil_Out32(AD1 + 0x4, 1250); lee(25);
    Xil_Out32(AD1 + 0x0, 0);
    while (1) ;
}
'''
PARES = [(0x555, 0xAAA), (1241, 3103), (0, 4095), (4095, 0), (2048, 1), (1, 2048), (0x123, 0xEDC), (3000, 500)]
C_DA2 = CAB + '''#define DA2 XPAR_AXI_DA2_0_S_AXI_BASEADDR
static const u32 d[] = {%s};
int main(void)
{
    int i, k;
    for (i = 0; i < %d; i++) {
        k = 200; while ((Xil_In32(DA2 + 0x4) & 1) && --k) ;
        Xil_Out32(DA2 + 0x0, d[i]);
    }
    k = 200; while ((Xil_In32(DA2 + 0x4) & 1) && --k) ;
    while (1) ;
}
''' % (", ".join(f"0x{b << 16 | a:08X}" for a, b in PARES), len(PARES))

es = lambda v, d=2: f"{v:.{d}f}".replace(".", ",")
codigo = lambda v: max(0, min(4095, int(v / 3.3 * 4096 + 1e-6)))


class NoSePuede(Exception):
    """El proyecto no está listo para la comprobación; el texto se enseña al alumno."""


def _proyecto(p, ms, gen=None, solo=None, c=None):
    """Copia del proyecto con las condiciones de la prueba: generador en A0 y A1 y convertidores ideales. solo: deja ese
    periférico, el procesador y los pines (lo demás puede estar a medias); c: sustituye el programa."""
    p = copy.deepcopy(p); ban = p.get("banco") or {}
    if solo:
        deja = {"ps7", "pines", solo}
        p["bloques"] = [b for b in p.get("bloques", []) if b in deja]; p["propios"] = {}
        p["conexiones"] = [x for x in p.get("conexiones", []) if all(str(e).split(".")[0] in deja for e in x)]
        p["fuentes"] = {k: v for k, v in (p.get("fuentes") or {}).items() if k in deja}
    if c:
        p.setdefault("fuentes", {})["ps7"] = {"main.c": c}
    b = {k: ban.get(k) for k in ("ad1", "da2")}
    if gen:
        b.update(g1="ad1.A0", gm1="ad1.G1", g2="ad1.A1", gm2="ad1.G3")
    p["banco"] = b; p["uart_rx"] = {}
    p["instrumentos"] = dict(gen=gen or [{}, {}], ms=ms, sw=0)
    return p


def _simula(p, dev, nombres):
    """Simula y devuelve (resultado, señal de cada pin del Pmod dev). NoSePuede si falta algo; Errores si no compila."""
    hueco = (p.get("banco") or {}).get(dev)
    if not hueco:
        raise NoSePuede(f"Conecta el Pmod {dev.upper()} a un conector de la placa en el banco.")
    r = motor.simula(p)
    if not r["trazas"] or any(m["nivel"] == "error" for m in r["mensajes"]):
        raise Errores([m for m in r["mensajes"] if m["nivel"] == "error"])
    jx, f = hueco.split("."); s = {}
    for i, n in enumerate(nombres):
        pin = r["pines"].get(motor.PMOD[jx][int(f) + i])
        if pin and pin["senal"] in r["trazas"]["senales"]:
            s[n] = r["trazas"]["senales"].index(pin["senal"])
    falta = [n for n in nombres if n not in s]
    if falta:
        raise NoSePuede(f"A {' y '.join(falta)} del Pmod {dev.upper()} no le llega ninguna señal de tu diseño. Revisa el diagrama, el XDC y el conector del banco.")
    return r, s


class Errores(Exception):
    def __init__(self, mensajes):
        self.mensajes = mensajes


def _tramas(r, cs, ck, *datos):
    """Tramas vistas en los pines: ini y fin (ciclos), bajadas de SCLK, palabras de 16 bits y cuántas veces cambia un dato justo
    en la bajada. En el AD1 el bit es el de antes del flanco; en el DA2, el de ese mismo ciclo, como en los modelos del banco."""
    o, t, ant = [], None, None
    for c, m in r["trazas"]["digital"]:
        v = [m >> i & 1 for i in (cs, ck, *datos)]
        if ant is None:
            ant = [1, 1, *v[2:]]
        if ant[0] and not v[0]:
            t = dict(ini=c, bajadas=[], pal=[0] * len(datos), antes=[0] * len(datos), justo=0)
        elif t and not v[0] and ant[1] and not v[1]:
            t["bajadas"].append(c)
            if len(t["bajadas"]) <= 16:
                t["pal"] = [w << 1 | x for w, x in zip(t["pal"], v[2:])]; t["antes"] = [w << 1 | x for w, x in zip(t["antes"], ant[2:])]
                t["justo"] += v[2:] != ant[2:]
        if t and v[0] and not ant[0]:
            t["fin"] = c; o.append(t); t = None
        ant = v
    return o


def _comunes(R, r, tr, fmax, dev, cs):
    """Lo que comparten las dos tramas: 16 flancos y frecuencia de SCLK."""
    n = Counter(len(t["bajadas"]) for t in tr); mal = [k for k in n if k != 16]
    R.append((not mal, f"Cada trama tiene 16 flancos de bajada de SCLK con {cs} a 0",
              f"{len(tr)} tramas medidas" if not mal else f"Hay tramas de {', '.join(map(str, sorted(mal)[:4]))} flancos ({sum(n[k] for k in mal)} de {len(tr)})"))
    pasos = [b - a for t in tr for a, b in zip(t["bajadas"], t["bajadas"][1:])]
    if pasos:
        f = r["trazas"]["fclk"] / min(pasos)
        R.append((f <= fmax * 1.001, f"SCLK no pasa de {fmax / 1e6:.0f} MHz, el máximo del {dev}", f"SCLK va a {es(f / 1e6, 1)} MHz"))


def _axi(r, base):
    """Accesos AXI al periférico: [(ciclo, 'R' o 'W', desplazamiento, dato)]."""
    return [(c, t, a - base, d) for c, t, a, d in r["trazas"].get("axi", []) if base <= a < base + 0x10000]


def _bloque(p, b):
    if b not in (p.get("bloques") or []) or "ps7" not in p["bloques"]:
        raise NoSePuede(f"Esta comprobación necesita el procesador y el bloque {b} en el diagrama.")


GEN_AD1 = [dict(forma="seno", frec=1000, amp=1.5, offset=1.65), dict(forma="rampa", frec=1700, amp=1.4, offset=1.6, ciclo=80)]


def _onda(g, s):
    x = g["frec"] * s; x -= math.floor(x)
    if g["forma"] == "seno":
        return g["offset"] + g["amp"] * math.sin(2 * math.pi * x)
    d = g["ciclo"] / 100
    return g["offset"] + g["amp"] * (-1 + 2 * x / d if x < d else 1 - 2 * (x - d) / (1 - d))


def ad1_1(p):
    _bloque(p, "axi_ad1"); R = []; f = None
    r, s = _simula(_proyecto(p, 2.5, GEN_AD1, "axi_ad1", C_AD1), "ad1", ("CS", "D0", "D1", "SCLK"))
    f = r["trazas"]["fclk"]; tr = _tramas(r, s["CS"], s["SCLK"], s["D0"], s["D1"]); ax = _axi(r, motor.IPS["axi_ad1"]["base"])
    if not tr:
        return [(False, "El controlador hace conversiones", "CS no completa ninguna trama (bajar y volver a subir) con el muestreo en marcha")]
    esc = {(o, d): c for c, t, o, d in ax if t == "W"}
    t500, t1250, para = esc.get((4, 500), 0), esc.get((4, 1250)), esc.get((0, 0))
    fin = r["trazas"]["ciclos"]
    for per, a, b in ((500, t500, t1250 or fin), (1250, t1250, para or fin)):
        ini = [t["ini"] for t in tr if a is not None and a + 2 * per < t["ini"] < b]
        dif = Counter(y - x for x, y in zip(ini, ini[1:]))
        R.append((set(dif) == {per}, f"Con PERIODO = {per}, CS baja cada {per} ciclos",
                  f"Baja cada {' o '.join(str(k) for k, _ in dif.most_common(3))} ciclos" if dif else "No hay bastantes conversiones para medirlo"))
    _comunes(R, r, tr, 20e6, "AD7476A", "CS")
    lec = [(c, d) for c, t, o, d in ax if t == "R" and o == 8]; nuevo = [c for c, t, o, d in ax if t == "R" and o == 0xC and d & 1]
    R.append((bool(nuevo), "Al terminar cada conversión, ESTADO avisa de dato nuevo", "" if nuevo else "El bit 0 de ESTADO no llega a valer 1"))
    for k, g in enumerate(GEN_AD1):
        bien = tot = 0; peor = None
        for c, d in lec:
            an = [t for t in tr if t["fin"] + 2 < c]
            if not an or any(t["ini"] < c and c <= t["fin"] + 2 for t in tr):
                continue        # todavía no hay dato, o la lectura cae con una conversión en marcha
            v = _onda(g, an[-1]["ini"] / f); e, x = codigo(v), d >> (16 * k) & 0xFFF; tot += 1
            if abs(e - x) <= 1:
                bien += 1
            elif peor is None or abs(e - x) > peor[0]:
                peor = (abs(e - x), v, e, x)
        R.append((tot > 0 and bien == tot, f"El dato del canal {k} coincide con la tensión de A{k} (±1)",
                  f"{bien} de {tot} lecturas bien" + (f". Con {es(peor[1])} V esperaba {peor[2]} y leo {peor[3]}" if peor else "") if tot else "No se ha podido leer ningún dato"))
    tarde = [t for t in tr if para and t["ini"] > para + 1]
    R.append((para is not None and not tarde, "Con el muestreo parado (CTRL = 0) no hay conversiones",
              f"CS ha bajado {len(tarde)} veces después de pararlo" if tarde else "" if para is not None else "El programa de prueba no ha llegado a pararlo"))
    return R


def da2_1(p):
    _bloque(p, "axi_da2"); R = []
    r, s = _simula(_proyecto(p, 1, None, "axi_da2", C_DA2), "da2", ("SYNC", "DINA", "DINB", "SCLK"))
    tr = _tramas(r, s["SYNC"], s["SCLK"], s["DINA"], s["DINB"]); ax = _axi(r, motor.IPS["axi_da2"]["base"])
    if not tr:
        return [(False, "El controlador envía tramas", "SYNC no completa ninguna trama (bajar y volver a subir) al escribir en DATOS")]
    env = [(d & 0xFFF, d >> 16 & 0xFFF) for c, t, o, d in ax if t == "W" and o == 0]
    R.append((len(tr) == len(env), "Sale una trama por cada dato escrito", f"{len(env)} datos escritos y {len(tr)} tramas"))
    _comunes(R, r, tr, 30e6, "DAC121S101", "SYNC")
    justo = sum(t["justo"] for t in tr)
    R.append((not justo, "DINA y DINB están quietos cuando el DAC los lee (bajada de SCLK)", f"Cambian a la vez que baja SCLK {justo} veces" if justo else ""))
    pd = sorted({w >> 12 for t in tr for w in t["pal"] if w >> 12})
    R.append((not pd, "Los 4 primeros bits de cada trama son 0000", f"También salen {', '.join(f'{x:04b}' for x in pd[:4])}" if pd else ""))
    for k, n in enumerate("AB"):
        par = [(e[k], t["pal"][k] & 0xFFF) for e, t in zip(env, tr)]; mal = sorted((x for x in par if x[0] != x[1]), key=lambda x: -abs(x[0] - x[1]))
        R.append((bool(par) and not mal, f"DIN{n} lleva el dato del canal {n}, del bit 11 al bit 0",
                  f"{len(par) - len(mal)} de {len(par)} datos bien" + (f". Al escribir {mal[0][0]} ({es(mal[0][0] * 3.3 / 4096)} V) sale {mal[0][1]} ({es(mal[0][1] * 3.3 / 4096)} V)" if mal else "")))
    libre = any(t == "R" and o == 4 and not d & 1 and c > tr[0]["fin"] for c, t, o, d in ax)
    R.append((libre, "ESTADO deja de indicar «ocupado» al terminar la trama", "" if libre else "El bit 0 de ESTADO sigue a 1 cuando SYNC ya ha subido"))
    return R


def da2_2(p):
    r, s = _simula(_proyecto(p, 3), "da2", ("SYNC", "DINA", "DINB", "SCLK")); R = []
    tr = _tramas(r, s["SYNC"], s["SCLK"], s["DINA"], s["DINB"]); d = r["trazas"]["dac"]
    if not tr or not d:
        return [(False, "El programa envía datos al DA2", "En 3 ms no sale ninguna trama completa")]
    mitad = r["trazas"]["ciclos"] / 2
    for k, (n, v) in enumerate((("A", 1.0), ("B", 2.5)), 1):
        seg = [x[k] for x in d if x[0] > mitad] + [([x[k] for x in d if x[0] <= mitad] or [0])[-1]]
        bien = all(abs(x - v) <= 1.5 * 3.3 / 4096 for x in seg); a, b = min(seg), max(seg)
        R.append((bien, f"La salida {n} da {es(v, 1)} V (±1 paso del DAC)", f"Mido {es(a, 3)} V" if b - a < 1e-4 else f"No es fija: va de {es(a, 3)} a {es(b, 3)} V"))
    return R


def da2_3(p):
    r, s = _simula(_proyecto(p, 8), "da2", ("SYNC", "DINA", "DINB", "SCLK")); R = []; f = r["trazas"]["fclk"]
    tr = _tramas(r, s["SYNC"], s["SCLK"], s["DINA"], s["DINB"]); a, b = ([t["pal"][k] & 0xFFF for t in tr] for k in (0, 1))
    if len(tr) < 140:
        return [(False, "Salen al menos dos periodos de 64 muestras en 8 ms", f"Solo salen {len(tr)} muestras: emítelas más deprisa")]
    # se descartan las 8 primeras, por si el programa pone un valor inicial
    a, b, ini = a[8:], b[8:], [t["ini"] for t in tr[8:]]
    per = next((q for q in range(2, len(a) // 2 + 1) if all(x == y for x, y in zip(a, a[q:]))), None)
    R.append((per == 64, "El canal A repite una tabla de 64 muestras", f"Se repite cada {per} muestras" if per else "No se repite en 8 ms"))
    lo, hi = min(a) * 3.3 / 4096, max(a) * 3.3 / 4096
    R.append((abs(lo - 0.3) <= 0.01 and abs(hi - 3.0) <= 0.01, "El canal A va de 0,3 a 3,0 V (±10 mV)", f"Va de {es(lo, 3)} a {es(hi, 3)} V"))
    n = per or 64; w = a[:n]; m = sum(w) / n; c, q = (2 / n * sum((x - m) * g(2 * math.pi * i / n) for i, x in enumerate(w)) for g in (math.cos, math.sin))
    amp = math.hypot(c, q); err = max(abs(x - m - c * math.cos(2 * math.pi * i / n) - q * math.sin(2 * math.pi * i / n)) for i, x in enumerate(w))
    R.append((amp > 10 and err <= max(4, 0.01 * amp), "La forma del canal A es un seno", f"Se aparta como mucho {es(err * 3.3 / 4.096, 0)} mV del seno que mejor encaja" if amp > 10 else "La salida apenas cambia"))
    paso = [y - x for x, y in zip(b, b[1:])]; sube = sum(x > 0 for x in paso) >= sum(x < 0 for x in paso); sg = 1 if sube else -1
    saltos = [i for i, x in enumerate(paso) if x * sg < 0]; suave = [x * sg for x in paso if x * sg >= 0]
    rampa = len(saltos) >= 1 and bool(suave) and max(suave) > 0 and max(suave) - min(suave) <= 1 and len({y - x for x, y in zip(saltos, saltos[1:])}) <= 1
    R.append((rampa, "El canal B es una rampa en diente de sierra", f"{'Sube' if sube else 'Baja'} de {es(min(b) * 3.3 / 4096)} a {es(max(b) * 3.3 / 4096)} V" if rampa else "Los pasos entre muestras no son iguales o no vuelve al principio"))
    if per and amp > 10:
        R.append((None, f"Frecuencia medida del canal A: {es(f * (len(ini) - 1) / (ini[-1] - ini[0]) / per, 0)} Hz", "Compárala con la que has calculado"))
    return R


def _numeros(t):
    """Números del terminal. Los que llevan decimales se dan también en milésimas (1,234 V son 1234 mV)."""
    r = []
    for x in re.findall(r"(?<![\w.,])-?\d+(?:[.,]\d+)?(?!\w*x)", re.sub(r"(?i)\b0x[0-9a-f]+", " ", re.sub(r"(\d)([mV])", r"\1 \2", t))):
        v = float(x.replace(",", ".")); r.append(v)
        if "." in x or "," in x:
            r.append(v * 1000)
    return r


def ad1_2(p):
    R, casos = [], ((1.0, 2.2), (0.6, 2.9))
    for i, (v0, v1) in enumerate(casos):
        r, s = _simula(_proyecto(p, 5, [dict(forma="continua", offset=v0), dict(forma="continua", offset=v1)]), "ad1", ("CS", "D0", "D1", "SCLK"))
        if i == 0:
            f = r["trazas"]["fclk"]; ini = [t["ini"] for t in _tramas(r, s["CS"], s["SCLK"], s["D0"], s["D1"])]; dif = Counter(b - a for a, b in zip(ini, ini[1:]))
            if not dif:
                return [(False, "El programa muestrea a 10 kS/s", "En 5 ms no hay dos conversiones")]
            fs = f / dif.most_common(1)[0][0]; R.append((abs(fs - 1e4) < 1, "El programa muestrea a 10 kS/s", f"Mido {es(fs / 1e3)} kS/s"))
            if "axi_ad1" in p["bloques"]:
                ax = _axi(r, motor.IPS["axi_ad1"]["base"])
                R.append((any(t == "R" and o == 0xC for _, t, o, _d in ax), "Lee ESTADO para saber si hay dato nuevo", ""))
                R.append((any(t == "W" and o == 0xC for _, t, o, _d in ax), "Borra ESTADO después de leer el dato", ""))
        n = _numeros(r["uart"])
        for k, v in enumerate((v0, v1)):
            cerca = min(n, key=lambda x: abs(x - v * 1000), default=None)
            R.append((cerca is not None and abs(cerca - v * 1000) <= 3, f"Con {es(v, 1)} V en A{k}, el terminal muestra {v * 1000:.0f} mV (±3)",
                      "El terminal no muestra ningún número" if cerca is None else f"El número más parecido es {cerca:g}".replace(".", ",")))
    return R


def ad1_3(p):
    g = [dict(forma="seno", frec=1000, amp=1.0, offset=1.65), dict(forma="continua", offset=0)]
    r, s = _simula(_proyecto(p, 10, g), "ad1", ("CS", "D0", "D1", "SCLK")); R = []; f = r["trazas"]["fclk"]
    tr = _tramas(r, s["CS"], s["SCLK"], s["D0"], s["D1"]); d = [codigo(_onda(g[0], t["ini"] / f)) for t in tr]
    tot = max(len(d), r["protocolo"].get("AD1", {}).get("tramas", 0))      # las trazas pueden cortarse si hay muchos cambios
    R.append((len(d) >= 256, "En 10 ms se toman al menos 256 muestras", f"{tot} muestras" + ("" if len(d) >= 256 else ". Sube la frecuencia de muestreo: hacen falta más de 25,6 kS/s")))
    if "axi_ad1" in p["bloques"]:
        ax = _axi(r, motor.IPS["axi_ad1"]["base"]); borra = sum(t == "W" and o == 0xC for _, t, o, _d in ax)
        R.append((any(t == "W" and o == 0 and x & 2 for _, t, o, x in ax), "El programa habilita la interrupción (bit 1 de CTRL)", ""))
        R.append((borra >= 0.9 * tot > 0, "La rutina atiende todas las muestras y borra ESTADO", f"{tot} muestras y {borra} borrados"))
    if len(d) >= 256:
        n = _numeros(r["uart"]); hay = lambda v, t: any(abs(x - v) <= t for x in n); ok = False; mv = 3300 / 4096
        for i in range(len(d) - 255):
            w = d[i:i + 256]; q = (min(w), max(w), sum(w) / 256)
            if all(hay(v, 1.01) for v in q) or all(hay(v * mv, 2) for v in q):
                ok = True; break
        w = d[:256]; q = (min(w), max(w), sum(w) / 256)
        R.append((ok, "El terminal muestra el mínimo, el máximo y la media de 256 muestras seguidas, en código o en mV",
                  "" if ok else f"Para las 256 primeras serían {q[0]}, {q[1]} y {q[2]:.0f} en código, o {q[0] * mv:.0f}, {q[1] * mv:.0f} y {q[2] * mv:.0f} mV" + ("" if n else ". El terminal no muestra ningún número")))
    return R


HITOS = {"da2-1": da2_1, "da2-2": da2_2, "da2-3": da2_3, "ad1-1": ad1_1, "ad1-2": ad1_2, "ad1-3": ad1_3}


@motor.con_placa
def comprueba(p, hito):
    """{ok, puntos: [{ok, texto, medida}], mensajes}: ok es None en los datos informativos."""
    if hito not in HITOS:
        raise motor.ErrorProyecto("Comprobación desconocida")
    try:
        if not isinstance(p.get("bloques"), list) or not isinstance(p.get("banco"), dict) or motor.PLACA["id"] != "zybo":
            raise NoSePuede("Esta comprobación necesita un proyecto de la Zybo Z7-10.")
        R = HITOS[hito](p)
    except NoSePuede as e:
        return dict(ok=False, puntos=[], mensajes=[dict(nivel="error", origen="Comprobar", texto=str(e))])
    except Errores as e:
        return dict(ok=False, puntos=[], mensajes=e.mensajes)
    pt = [dict(ok=None if a is None else bool(a), texto=t, medida=m) for a, t, m in R]
    return dict(ok=all(x["ok"] is not False for x in pt), puntos=pt, mensajes=[])
