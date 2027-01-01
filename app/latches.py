"""Latches que GHDL no avisa: los de un case en el que falta el valor de una señal en alguna rama.

GHDL da error si el latch sale de un if, pero con un case lo deja en el Verilog como un lazo (default: n21_o = n21_o;), a veces
a través de otros cables. Aquí se sigue cada bit solo por donde pasa su valor (asignaciones, trozos, uniones y ramas de ?: y de
case, nunca las condiciones ni las operaciones): si vuelve a sí mismo sin pasar por un registro, guarda su valor y es un latch.
"""
import re

ID = r"[A-Za-z_\\][\w$.\\]*"
_TROZO = re.compile(rf"^({ID})\s*(?:\[(\d+)(?::(\d+))?\])?$")
_INTERNO = re.compile(r"^n\d+_\w+$")


def _parte(t, sep):
    """Divide t por sep fuera de llaves, corchetes y paréntesis."""
    r, n, u = [], 0, 0
    for i, c in enumerate(t):
        if c in "{[(":
            n += 1
        elif c in "}])":
            n -= 1
        elif c == sep and n == 0:
            r.append(t[u:i]); u = i + 1
    return [x.strip() for x in (*r, t[u:])]


def _bits(t, anchos):
    """Bits de una expresión que solo mueve valores, del menos al más significativo; None si es una constante u otra operación."""
    t = t.strip()
    if t.startswith("{") and t.endswith("}"):
        r = []
        for x in reversed(_parte(t[1:-1], ",")):
            b = _bits(x, anchos)
            if b is None:
                k = re.match(r"^(\d+)'", x)
                if not k:
                    return None
                b = [None] * int(k[1])
            r += b
        return r
    m = _TROZO.match(t)
    if not m or m[1] not in anchos:
        return None
    a, b = anchos[m[1]]
    if m[2] is None:
        return [(m[1], i) for i in range(b, a + 1)]
    s, i = int(m[2]), int(m[3] if m[3] is not None else m[2])
    return [(m[1], k) for k in range(i, s + 1)]


def _modulo(txt):
    """[(señal, [bits], fichero, línea)] de los latches de un módulo."""
    anchos, de, sitio = {}, {}, {}
    for m in re.finditer(rf"\b(?:wire|reg|input|output|inout)\s+(?:wire\s+|reg\s+)?(?:\[(\d+):(\d+)\]\s*)?({ID})\s*(?=[;,)=\n])", txt):
        anchos[m[3]] = (int(m[1] or 0), int(m[2] or 0))
    def une(izq, der, lugar, rama):
        bi, bd = _bits(izq, anchos), _bits(der, anchos)
        if bi and bd:
            for x, y in zip(bi, bd):
                if y:
                    de.setdefault(x, []).append(y)
                    if rama and lugar:
                        sitio.setdefault(x, lugar)
    for m in re.finditer(r"(?:/\* ([^\n*]+?):(\d+):\d+\s+\*/\s*)?(?:assign\s+([^=;]+?)\s*=\s*([^;]+);|always @\*\s*(?:begin\s*)?case\s*\([^)]*\)(.*?)endcase)", txt, re.S):
        lugar = (m[1], int(m[2])) if m[1] else None
        if m[5] is not None:
            for a in re.finditer(r":\s*([^:;=]+?)\s*=\s*([^;]+);", m[5]):
                une(a[1], a[2], lugar, True)
        else:
            q = _parte(m[4], "?")
            for x in ([m[4]] if len(q) == 1 else _parte("?".join(q[1:]), ":") if len(q) == 2 else ()):
                une(m[3], x, lugar, len(q) > 1)
    # componentes fuertemente conexas (Tarjan, sin recursión): un ciclo de valores es un latch
    num, bajo, pila, en, ciclos = {}, {}, [], set(), []
    for ini in de:
        if ini in num:
            continue
        num[ini] = bajo[ini] = len(num); pila.append(ini); en.add(ini); tr = [(ini, iter(de[ini]))]
        while tr:
            v, it = tr[-1]
            for w in it:
                if w not in num:
                    num[w] = bajo[w] = len(num); pila.append(w); en.add(w); tr.append((w, iter(de.get(w, ())))); break
                if w in en:
                    bajo[v] = min(bajo[v], num[w])
            else:
                tr.pop()
                if tr:
                    bajo[tr[-1][0]] = min(bajo[tr[-1][0]], bajo[v])
                if bajo[v] == num[v]:
                    c = []
                    while True:
                        w = pila.pop(); en.discard(w); c.append(w)
                        if w == v:
                            break
                    if len(c) > 1 or v in de.get(v, ()):
                        ciclos.append(set(c))
    if not ciclos:
        return []
    # nombre en el VHDL: una señal del propio lazo o la que toma su valor de él
    toma = {}
    for x, ys in de.items():
        if not _INTERNO.match(x[0]) and len(ys) == 1:
            toma.setdefault(ys[0], x)
    r = {}
    for c in ciclos:
        nom = next((x for x in sorted(c) if not _INTERNO.match(x[0])), None) or next((toma[x] for x in sorted(c) if x in toma), None)
        lug = min((sitio[x] for x in c if x in sitio), default=None)
        if nom:
            r.setdefault((nom[0], lug), set()).add(nom[1])
    return [(n, sorted(b), anchos[n][0] - anchos[n][1] + 1, *(lug or (None, None))) for (n, lug), b in r.items()]


def busca(verilog):
    """Latches de un Verilog de «ghdl synth»: [dict(senal, bits, entero, fichero, linea)]."""
    r = []
    for m in re.finditer(r"^module (\S+)(.*?)^endmodule", verilog, re.S | re.M):
        if m[1].startswith("neorv32"):
            continue
        for n, b, w, f, l in _modulo(m[2]):
            x = dict(senal=n, bits=b, entero=len(b) == w, fichero=f, linea=l)
            if x not in r:          # dos copias del mismo módulo
                r.append(x)
    return r


def nombre(x):
    b = x["bits"]
    if x["entero"]:
        return x["senal"]
    return f"{x['senal']}({b[0]})" if len(b) == 1 else f"{x['senal']}({b[-1]} downto {b[0]})" if b == list(range(b[0], b[-1] + 1)) else f"{x['senal']} (bits {', '.join(map(str, b))})"


def mensajes(verilog, ficheros):
    """Avisos para el alumno, solo de sus ficheros."""
    r = []
    for x in busca(verilog):
        if x["fichero"] in ficheros:
            r.append(dict(nivel="aviso", origen="VHDL", fichero=x["fichero"], linea=x["linea"], col=1,
                          texto=f"{nombre(x)} no recibe valor en todas las ramas de este case: se crea un latch, que guarda el valor anterior. "
                                "Dale un valor por defecto al principio del proceso o en las ramas que faltan."))
    return r
