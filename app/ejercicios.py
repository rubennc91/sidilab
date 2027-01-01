"""«Encuentra el error»: ejercicios de VHDL como los del examen y averías de banco (app/ejercicios/).

<id>.toml, clase "examen": el VHDL correcto y sus fallos, cada uno como sustituciones [bien, mal]; el código que ve el alumno se
genera al vuelo. Se corrige en tres partes: marcar la sentencia y el tipo de fallo, corregir el VHDL (se simula con GHDL junto a
la solución, con las mismas entradas, y se sintetiza) y completar el cronograma. Clase "banco": un proyecto averiado (<id>.json,
generado aparte) que se comprueba simulándolo como en el banco. Son para entrenar: las respuestas van dentro
de la aplicación. El VHDL del alumno se ejecuta en el simulador de GHDL, así que no puede abrir ficheros ni usar textio.
"""
import functools, json, random, re, shutil, tempfile, tomllib
from pathlib import Path
import latches, motor

DIR = Path(__file__).resolve().parent / "ejercicios"
TIPOS = {
    "sens": "Lista de sensibilidad incompleta", "latch": "Falta un valor: se crea un latch", "reset": "Registro que no se inicializa",
    "ancho": "Número de bits insuficiente", "tipo": "Tipos de datos incompatibles", "multiple": "Señal con varios orígenes",
    "reloj": "Reloj mal descrito", "senal": "Señal leída antes de que cambie"}
DONDE = {"vhdl": "En el VHDL", "xdc": "En el XDC", "c": "En el programa en C", "montaje": "En el montaje del banco"}
CICLOS = 600
VETADO = re.compile(r"\b(file|textio|std_logic_textio|env|foreign|vhpidirect)\b", re.I)


@functools.lru_cache(None)
def carga(eid):
    f = DIR / f"{eid}.toml"
    if not re.fullmatch(r"[a-z0-9-]+", str(eid)) or not f.is_file():
        raise motor.ErrorProyecto("Ese ejercicio no existe")
    e = tomllib.loads(f.read_text(encoding="utf-8")); e["id"] = eid
    if e["clase"] == "examen":
        e["bien"] = e["vhdl"].strip("\n") + "\n"; e["mal"] = con_fallos(e, e["fallo"])
        e["puertos"] = _puertos(e["bien"])
        for x in e["fallo"]:
            x["lineas"] = sorted({e["mal"][:m.start()].count("\n") + 1 for t in x["marca"] for m in re.finditer(re.escape(t), e["mal"])})
    return e


def con_fallos(e, fallos):
    t = e["bien"]
    for x in fallos:
        for a, b in x["cambios"]:
            if t.count(a) != 1:
                raise ValueError(f"{e['id']}: «{a}» aparece {t.count(a)} veces")
            t = t.replace(a, b)
    return t


def _puertos(v):
    """[(nombre, entrada o salida, bits)] de la entidad; bits = 0: std_logic."""
    r = []
    for ns, d, t in re.findall(r"([\w ,]+?)\s*:\s*(in|out)\s+(std_logic(?:_vector\(\d+ downto 0\))?)", v[v.index("port"):v.index("end ")]):
        w = re.search(r"\((\d+)", t)
        r += [(n.strip(), d, int(w[1]) + 1 if w else 0) for n in ns.split(",")]
    return r


def lista():
    """Los ejercicios tal como los ve el alumno, sin las respuestas."""
    r = []
    for f in sorted(DIR.glob("*.toml"), key=lambda f: (f.name[0] != "e", f.name)):
        e = carga(f.stem); x = dict(id=e["id"], titulo=e["titulo"], clase=e["clase"], enunciado=e["enunciado"].strip())
        if e["clase"] == "examen":
            c = _cronograma(e["id"])
            x.update(fichero=e["top"] + ".vhd", vhdl=e["mal"], fallos=len(e["fallo"]), entradas=c["entradas"],
                     filas=[{k: q[k] for k in ("nombre", "clase", "opciones")} for q in c["filas"]], ciclos=c["ciclos"])
        r.append(x)
    return dict(ejercicios=r, tipos=TIPOS, donde=DONDE)


# ---- simulación con GHDL ----
def _sin_comentarios(t):
    return re.sub(r"--[^\n]*", "", t)


def _banco(e, est, n):
    """Banco de pruebas: las entradas cambian 1 ns después del flanco de subida y se mira 4 ns después de él (periodo de 10 ns)."""
    s, pone = [], []
    for nom, d, w in e["puertos"]:
        t = f"std_logic_vector({w - 1} downto 0)" if w else "std_logic"
        s.append(f"  signal {nom} : {t}" + (";" if d == "out" else " := " + ("(others => '0');" if w else "'0';")))
        if d == "in" and nom != "clk":
            v = "".join(format(x, f"0{w}b") if w else str(x) for x in est[nom])
            s.append(f'  constant e_{nom} : std_logic_vector(0 to {len(v) - 1}) := "{v}";')
            pone.append(f"{nom} <= e_{nom}(i*{w} to i*{w}+{w - 1});" if w else f"{nom} <= e_{nom}(i);")
    sal = [nom for nom, d, _ in e["puertos"] if d == "out"]
    return ("library ieee;\nuse ieee.std_logic_1164.all;\nentity sidilab_tb is end;\narchitecture s of sidilab_tb is\n" + "\n".join(s) + f"\nbegin\n  dut : entity work.{e['top']} port map ("
            + ", ".join(f"{q[0]} => {q[0]}" for q in e["puertos"]) + f");\n  process begin\n    wait for 5 ns;\n    for i in 0 to {n - 1} loop\n      clk <= '1'; wait for 1 ns;\n      " + "\n      ".join(pone)
            + '\n      wait for 3 ns;\n      report "@O" & ' + " & ".join(f'" " & to_string({x})' for x in sal) + ";\n      wait for 1 ns; clk <= '0'; wait for 5 ns;\n    end loop;\n    wait;\n  end process;\nend s;\n")


def _ghdl(*a, **k):
    """Como en motor.compila_pl: si el reloj del equipo da un salto (WSL), GHDL ve unidades «obsoletas» y da un error falso; se repite."""
    for _ in range(4):
        r = _ghdl_una(*a, **k)
        if not any("is obsoleted by" in m["texto"] for m in r["mensajes"] + r["sintesis"]):
            break
    return r


def _ghdl_una(e, vhd, est, n, sintetiza=False):
    """Compila y simula: dict(ok, mensajes, sal=[[valor de cada salida] por ciclo], internas=[[...]], sintesis=[mensajes])."""
    d = Path(tempfile.mkdtemp(prefix="sidilab_ej_"))
    try:
        f = e["top"] + ".vhd"; (d / f).write_text(vhd, encoding="utf-8"); (d / "sidilab_tb.vhd").write_text(_banco(e, est, n), encoding="utf-8")
        r = dict(ok=False, mensajes=[], sal=[], internas=[], sintesis=[])
        t, rc = motor._corre(["ghdl", "-a", "--std=08", f], d, 20)
        if rc:
            r["mensajes"] = [m for m in motor._mensajes(t, "VHDL", d) if m["nivel"] == "error"] or [dict(nivel="error", origen="VHDL", texto="GHDL no ha podido compilar el código")]
            return r
        t, rc = motor._corre(["ghdl", "-a", "--std=08", "sidilab_tb.vhd"], d, 20)
        if rc:
            r["mensajes"] = [dict(nivel="error", origen="VHDL", texto=f"La entidad {e['top']} tiene que conservar su nombre y sus puertos")]; return r
        # head corta la salida de un programa que escriba sin parar
        t, rc = motor._corre(["sh", "-c", f"ghdl --elab-run --std=08 sidilab_tb --ieee-asserts=disable --stop-time={n * 10 + 20}ns 2>&1 | head -c 1000000"], d, 15)
        r["sal"] = [x.split() for x in re.findall(r"@O((?: \S+)+)", t)]; r["internas"] = [x.split() for x in re.findall(r"@I((?: \S+)+)", t)]
        if len(r["sal"]) != n:
            r["mensajes"] = [m for m in motor._mensajes(t, "VHDL", d) if m["nivel"] == "error"] or [dict(nivel="error", origen="VHDL", texto="La simulación no termina: revisa si hay un bucle sin fin")]
            return r
        r["ok"] = True
        if sintetiza:
            t, rc = motor._corre(["ghdl", "synth", "--std=08", "--out=verilog", e["top"]], d, 20)
            r["sintesis"] = [m for m in motor._mensajes(t, "VHDL", d) if m["nivel"] == "error"] if rc else []
            if not rc:          # los que GHDL no avisa
                r["sintesis"] = [dict(nivel="error", texto=f'latch infered for net "{latches.nombre(x)}"', linea=x["linea"]) for x in latches.busca(t)]
            if rc and not r["sintesis"]:
                r["sintesis"] = [dict(nivel="error", texto="GHDL no puede sintetizarlo")]
        return r
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _estimulos(e):
    """Primero el cronograma y luego entradas al azar, siempre las mismas para cada ejercicio."""
    az = random.Random(e["id"]); r = {}
    for nom, d, w in e["puertos"]:
        if d == "in" and nom != "clk":
            v = [int(x, 16) for x in e["cronograma"]["entradas"][nom]]
            while len(v) < CICLOS:
                if nom == "rst":
                    v += [0] * az.randint(15, 60) + [1]
                else:
                    v += [az.randrange(1 << w if w else 2)] * az.choice([1, 1, 1, 2, 2, 3, 5, 8])
            r[nom] = v[:CICLOS]
    return r


@functools.lru_cache(None)
def _cronograma(eid):
    e = carga(eid); c = e["cronograma"]; n = len(c["entradas"]["rst"]); est = {k: [int(x, 16) for x in v] for k, v in c["entradas"].items()}
    if {len(v) for v in est.values()} != {n}:
        raise ValueError(f"{eid}: entradas del cronograma de distinta longitud")
    espia = " & ".join(f'" " & {t}\'image({s})' if t.startswith("t_") else f'" " & to_string({s})' for s, t in c["internas"])
    i = e["bien"].rindex("end ")
    r = _ghdl(e, e["bien"][:i] + f'  process begin wait until rising_edge(clk); wait for 4 ns; report "@I" & {espia}; end process;\n' + e["bien"][i:], est, n)
    if not r["ok"] or len(r["internas"]) != n:
        raise ValueError(f"{eid}: la solución no simula: {r['mensajes']}")
    filas = []
    for k, (s, t) in enumerate(c["internas"]):
        v = [x[k] for x in r["internas"]]
        if t.startswith("t_"):
            op = [x.strip() for x in re.search(rf"type {t} is \(([^)]*)\)", e["bien"])[1].split(",")]
            filas.append(dict(nombre=s, clase="estado", opciones=op, valores=[next(o for o in op if o.lower() == x.lower()) for x in v]))
        else:
            filas.append(dict(nombre=s, clase="numero", opciones=[str(x) for x in range(1 << len(v[0]))], valores=[str(int(x, 2)) if set(x) <= {"0", "1"} else "" for x in v]))
    for k, (s, _, w) in enumerate(q for q in e["puertos"] if q[1] == "out"):
        v = [x[k] for x in r["sal"]]
        filas.append(dict(nombre=s, clase="vector" if w else "bit", opciones=sorted({format(x, f"0{w}b") for x in range(1 << w)}) if w else ["0", "1"], valores=v))
    return dict(ciclos=n, entradas=[dict(nombre=k, bits=next(q[2] for q in e["puertos"] if q[0] == k), valores=v) for k, v in est.items()], filas=filas)


@functools.lru_cache(None)
def _referencia(eid):
    e = carga(eid); return _ghdl(e, e["bien"], _estimulos(e), CICLOS)["sal"]


# ---- las tres partes de un ejercicio de examen ----
def marca(e, marcas):
    """marcas: [{linea, tipo}]. Dice cuáles aciertan, sin desvelar las que faltan."""
    r, hallados = [], set()
    for m in (marcas or [])[:12]:
        k = [i for i, x in enumerate(e["fallo"]) if m.get("linea") in x["lineas"]]; b = [i for i in k if e["fallo"][i]["tipo"] == m.get("tipo")]
        hallados |= set(b[:1]); r.append(dict(linea=m.get("linea"), estado="bien" if b else "tipo" if k else "no",
                                              por_que=e["fallo"][b[0]]["por_que"] if b else None))
    return dict(ok=len(hallados) == len(e["fallo"]), marcas=r, hallados=len(hallados), total=len(e["fallo"]))


def arregla(e, vhd):
    vhd = str(vhd or "")
    if len(vhd) > 60_000:
        raise motor.ErrorProyecto("El código es demasiado largo")
    limpio = _sin_comentarios(vhd); v = VETADO.search(limpio)
    if v:
        return dict(ok=False, puntos=[], mensajes=[dict(nivel="error", origen="VHDL", linea=limpio[:v.start()].count("\n") + 1, texto=f"En estos ejercicios no se puede usar «{v[0]}»")])
    est = _estimulos(e); r = _ghdl(e, vhd, est, CICLOS, True)
    if not r["ok"]:
        return dict(ok=False, puntos=[dict(ok=False, texto="Compila", medida="")], mensajes=r["mensajes"])
    p = [dict(ok=True, texto="Compila", medida="")]; sal = [q[0] for q in e["puertos"] if q[1] == "out"]; med = f"{CICLOS} ciclos probados"
    mal = next(((i, k) for i, (a, b) in enumerate(zip(r["sal"], _referencia(e["id"]))) for k in range(len(sal)) if a[k] != b[k]), None)
    if mal:
        i, k = mal; ents = ", ".join(f"{n} = {format(v[i], f'0{w}b') if w else v[i]}" for n, v in est.items() for w in [next(q[2] for q in e["puertos"] if q[0] == n)])
        med = f"En el ciclo {i}, con {ents}, {sal[k]} vale {r['sal'][i][k]} y tenía que valer {_referencia(e['id'])[i][k]}"
        if i < len(e["cronograma"]["entradas"]["rst"]):
            med += ". Es uno de los ciclos del cronograma"
    p.append(dict(ok=not mal, texto="Simulado, hace lo que pide el enunciado", medida=med))
    p.append(dict(ok=not r["sintesis"], texto="Se puede sintetizar, sin latches", medida=_en_claro(r["sintesis"][0]) if r["sintesis"] else ""))
    for exp, t, falla in e.get("exige", []):
        b = bool(re.search(exp, limpio, re.I)); p.append(dict(ok=b, texto=t, medida="" if b else falla))
    for exp, t, falla in e.get("prohibe", []):
        b = not re.search(exp, limpio, re.I); p.append(dict(ok=b, texto=t, medida="" if b else falla))
    return dict(ok=all(x["ok"] for x in p), puntos=p, mensajes=[])


def _en_claro(m):
    t = m["texto"]; q = re.search(r'latch infered for net "([^"]+)"', t); d = re.search(r'multiple assignments for .*?"([^"]+)"', t)
    t = f"Se crea un latch en {q[1]}" if q else f"{d[1]} recibe valor desde varios sitios" if d else t
    return t + (f" (línea {m['linea']})" if m.get("linea") else "")


def cronograma(e, celdas):
    """celdas: {fila: [valor o ""]}. Devuelve qué celdas están bien, sin dar el valor correcto."""
    c = _cronograma(e["id"]); celdas = celdas if isinstance(celdas, dict) else {}; r = {}
    for f in c["filas"]:
        v = [str(x) for x in (celdas.get(f["nombre"]) or [])] + [""] * c["ciclos"]
        r[f["nombre"]] = [("vacia" if v[i] == "" else "bien" if v[i] == b else "mal") for i, b in enumerate(f["valores"])]
    q = [x for v in r.values() for x in v]
    return dict(ok=set(q) == {"bien"}, celdas=r, bien=q.count("bien"), total=len(q))


def solucion(e):
    if e["clase"] == "banco":
        return dict(donde=e["donde"], por_que=e["por_que"])
    return dict(vhdl=e["bien"], fallos=[dict(lineas=x["lineas"], tipo=x["tipo"], por_que=x["por_que"]) for x in e["fallo"]],
                cronograma={f["nombre"]: f["valores"] for f in _cronograma(e["id"])["filas"]})


# ---- averías de banco ----
def _sim(p, ms, **ins):
    r = motor.simula({**p, "uart_rx": {}, "instrumentos": dict(gen=[{}, {}], ms=ms, **{"sw": 0, **ins})})
    if not r["trazas"] or any(m["nivel"] == "error" for m in r["mensajes"]):
        raise _NoCompila([m for m in r["mensajes"] if m["nivel"] == "error"])
    return r


class _NoCompila(Exception):
    def __init__(self, m): self.mensajes = m


def _pin(p, r, dev, i):
    """Bit de las trazas que llega al pin i del Pmod dev, o None."""
    h = (p.get("banco") or {}).get(dev)
    if not h:
        return None
    jx, f = h.split("."); n = [1, 2, 3, 4, 7, 8, 9, 10]; k = n.index(int(f)) + i       # el conector no tiene pines de señal 5 y 6
    x = r["pines"].get(motor.PMOD[jx][n[k]]) if k < 8 else None
    return r["trazas"]["senales"].index(x["senal"]) if x and x["senal"] in r["trazas"]["senales"] else None


def _leds(p, r):
    """[(ciclo, valor que se ve en LD7..LD0)] del Pmod 8LD."""
    k = [_pin(p, r, "8ld", i) for i in range(8)]; o = []
    for c, m in r["trazas"]["digital"]:
        v = sum((m >> b & 1) << i for i, b in enumerate(k) if b is not None)
        if not o or o[-1][1] != v:
            o.append((c, v))
    return o


def _b1(p):
    q = []
    for sw, orden, t in ((0, [0, 1, 2, 3, 4, 5, 6, 7, 0], "Con SW0 a 0, la luz va de LD0 a LD7"), (1, [0, 7, 6, 5, 4, 3, 2, 1, 0], "Con SW0 a 1, la luz va de LD7 a LD0")):
        v = [x for _, x in _leds(p, _sim(p, 0.85, sw=sw))]
        n = ["LD" + "+".join(str(i) for i in range(8) if x >> i & 1) if x else "apagados" for x in v][:9]
        q.append(dict(ok=v[:9] == [1 << i for i in orden], texto=t, medida="Veo " + ", ".join(n)))
    return q


def _b2(p):
    q = []
    for sw, hz in enumerate((1000, 2000, 4000, 5000)):
        r = _sim(p, 4, sw=sw); k = _pin(p, r, "8ld", 0); s = []
        for c, m in r["trazas"]["digital"]:
            if k is not None and (not s or s[-1][1] != m >> k & 1):
                s.append((c, m >> k & 1))
        s = s[1:]; f = 125e6 / (s[3][0] - s[1][0]) if len(s) > 4 else 0
        q.append(dict(ok=abs(f - hz) < hz / 200, texto=f"Con SW = {sw}, la señal es de {hz / 1000:.0f} kHz", medida=f"Mido {f / 1000:.3f} kHz".replace(".", ",") if f else "La señal no cambia"))
    return q


def _b3(p):
    q = []
    for sw in (0, 5, 8, 15):
        v = _leds(p, _sim(p, 0.5, sw=sw))[-1][1]; n = min(sw, 8)
        q.append(dict(ok=v == (1 << n) - 1, texto=f"Con SW = {sw}, " + (f"hay {n} LEDs encendidos desde LD0" if n else "no se enciende ningún LED"), medida=f"Los LEDs muestran {v:08b}"))
    return q


def _b4(p):
    q = []
    for t, bt, bien in (("BTN0 suma 1", [[.2, .5], None, None, None], 1), ("BTN1 suma 2", [None, [.2, .5], None, None], 2), ("BTN2 suma 3", [None, None, [.2, .5], None], 3),
                        ("Con BTN0, BTN1 y BTN2, uno tras otro, se ven 6 puntos", [[.2, .4], [.5, .7], [.8, 1.0], None], 6), ("BTN3 pone el marcador a 0", [None, [.2, .5], None, [.8, 1.0]], 0)):
        v = _leds(p, _sim(p, 1.2, pbtn=bt))[-1][1]; q.append(dict(ok=v == bien, texto=t, medida=f"Los LEDs muestran {v}"))
    return q


BANCO = {"b1-luces": _b1, "b2-notas": _b2, "b3-barra": _b3, "b4-marcador": _b4}


@motor.con_placa
def _comprueba_banco(p, e, donde):
    try:
        q = BANCO[e["id"]](p)
    except _NoCompila as x:
        return dict(ok=False, puntos=[], mensajes=x.mensajes)
    r = dict(ok=all(x["ok"] for x in q), puntos=q, mensajes=[])
    if r["ok"]:                         # la causa se comprueba con el proyecto ya arreglado
        r.update(donde=donde in (e["donde"], e.get("vale")), por_que=e["por_que"])
    return r


def ejercicio(q):
    e = carga(q.get("id")); a = q.get("accion")
    if a == "solucion":
        return solucion(e)
    if e["clase"] == "banco":
        if a == "proyecto":
            return json.loads((DIR / f"{e['id']}.json").read_text(encoding="utf-8"))
        if a == "comprueba" and isinstance(q.get("proyecto"), dict):
            return _comprueba_banco(q["proyecto"], e, q.get("donde"))
    elif a in ("marca", "arregla", "cronograma"):
        return {"marca": marca, "arregla": arregla, "cronograma": cronograma}[a](e, q.get({"marca": "marcas", "arregla": "vhdl", "cronograma": "celdas"}[a]))
    raise motor.ErrorProyecto("Acción no válida")
