"""Simulación continua: Renode queda abierto y avanza por tramos. Con «Depurar», además, GDB con puntos de parada en el C.

Se compila igual que en motor.simula(); después Renode lee órdenes por su entrada estándar (no abre ningún puerto).
Cada tramo devuelve sus propias trazas (ciclos relativos al inicio del tramo, c0 = inicio absoluto), como un osciloscopio
que vuelve a capturar; el texto de la UART se acumula. Interruptores y generador se cambian en vivo con vivo.txt.

Depuración: Renode arranca su servidor GDB sin arranque automático, así que el tiempo solo avanza con «emulation RunFor».
Un punto de parada congela el tiempo virtual (CPU y PL) con el RunFor a medias; al continuar o dar un paso, el RunFor sigue.
El servidor GDB de Renode escucha en todas las interfaces: Renode va en un espacio de red propio (solo loopback) y GDB entra
en él con nsenter. Si unshare no está permitido (Docker lo bloquea por defecto), Renode se carga con nativo/solo_local.c
(LD_PRELOAD), que obliga a escuchar solo en 127.0.0.1. Sin más red que loopback (--network none) no hace falta nada.
"""
import atexit, json, os, re, shutil, signal, subprocess, tempfile, threading, time
from pathlib import Path
import motor as M

INACTIVA = 600          # s sin avanzar: se cierra sola
TOTAL_MAX = 2000.0      # ms simulados por sesión (con Renode)
TOTAL_SOLO = 60000.0    # sin Renode (solo la PL)
PUERTO_GDB = 3333
MAX_PARADAS = 40
VACIO = dict(rx=dict(texto=""))
TROCITO = 5.0          # ms del tramo vacío que se usa para poder interrumpir el programa
_sesion = None
_cerrojo = threading.Lock()


def _huella(p):
    """Lo que obliga a empezar de nuevo si cambia: diseño, fuentes, montaje y salidas del generador."""
    return json.dumps([sorted(p["bloques"]), sorted(map(list, p["con"])), p["fuentes"], p["propios"], p["fclk"],
                       {k: v for k, v in p["cab"].items() if k != "vale"}, p["salida"]], sort_keys=True, default=str)


def _sin_red():
    return set(os.listdir("/sys/class/net")) <= {"lo"} if os.path.isdir("/sys/class/net") else False


_red_propia = None
def red_propia():
    """True si se puede meter Renode en un espacio de red sin privilegios (unshare -rn)."""
    global _red_propia
    if _red_propia is None:
        try:
            _red_propia = subprocess.run(["unshare", "-rn", "sh", "-c", "ip link set lo up"], capture_output=True, timeout=10).returncode == 0
        except Exception:
            _red_propia = False
    return _red_propia


def solo_local():
    """Compila (una vez) la biblioteca que deja en 127.0.0.1 los puertos de Renode. Devuelve su ruta o None."""
    import hashlib
    src = Path(__file__).resolve().parent / "nativo" / "solo_local.c"
    so = M.CACHE / f"solo_local-{hashlib.sha1(src.read_bytes()).hexdigest()[:12]}.so"
    if not so.exists():
        M.CACHE.mkdir(parents=True, exist_ok=True)
        tmp = so.with_suffix(f".{os.getpid()}.tmp")
        r = subprocess.run(["gcc", "-shared", "-fPIC", "-O2", "-o", str(tmp), str(src), "-ldl"], capture_output=True, timeout=60)
        if r.returncode:
            return None
        os.replace(tmp, so)
    return so


def puntos(proyecto, p):
    """Puntos de parada pedidos por la interfaz: {fichero: [líneas]} solo de ficheros C del procesador."""
    q = (proyecto.get("depuracion") or {}) if isinstance(proyecto, dict) else {}
    bp, fs = q.get("puntos") or {}, p["fuentes"].get("ps7", {})
    r = []
    if isinstance(bp, dict):
        for f, ls in bp.items():
            if f in fs and f.endswith((".c", ".h")) and isinstance(ls, list):
                r += [(f, int(n)) for n in ls if isinstance(n, int) and not isinstance(n, bool) and 0 < n < 100000]
    return sorted(set(r))[:MAX_PARADAS]


EXPR = re.compile(r"^[\w \[\]\.\->*&+\-/%()<>=!~^|,:'\"$]{1,100}$")
def expresiones(proyecto):
    """Expresiones vigiladas. Sin llamadas a funciones: harían correr el programa con el tiempo congelado."""
    q = (proyecto.get("depuracion") or {}) if isinstance(proyecto, dict) else {}
    r = []
    for e in (q.get("expresiones") or [])[:12]:
        e = str(e).strip()
        if not EXPR.match(e) or any(m.group(1) != "sizeof" for m in re.finditer(r"([A-Za-z_]\w*)\s*\(", e)):
            r.append((e[:100], None))
        else:
            r.append((e, e))
    return r


def _mi(s):
    """Analiza un registro de GDB/MI (lo que va tras «^done,» o «*stopped,»)."""
    i = 0
    def valor():
        nonlocal i
        c = s[i]
        if c == '"':
            i += 1; o = []
            while s[i] != '"':
                if s[i] == "\\":
                    i += 1; o.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(s[i], s[i]))
                else:
                    o.append(s[i])
                i += 1
            i += 1; return "".join(o)
        if c in "{[":
            fin = "}" if c == "{" else "]"; i += 1; d, l = {}, []
            while s[i] != fin:
                m = re.match(r"([\w\-]+)=", s[i:])
                if m:
                    i += m.end(); v = valor(); d[m.group(1)] = v; l.append(v)
                else:
                    l.append(valor())
                if s[i] == ",":
                    i += 1
            i += 1
            return d if c == "{" and d else (l if c == "[" else d)
        raise ValueError(s[i:i + 20])
    r = {}
    while i < len(s):
        m = re.match(r"([\w\-]+)=", s[i:])
        if not m:
            break
        i += m.end(); r[m.group(1)] = valor()
        if i < len(s) and s[i] == ",":
            i += 1
    return r


class Gdb:
    """GDB en modo MI, contra el servidor GDB de Renode."""
    def __init__(self, entra, elf, d):
        self.pr = subprocess.Popen([*entra, "gdb-multiarch", "--interpreter=mi3", "-q", "-nx", "-iex", "set auto-load off", "-iex", "set confirm off",
                                    "-iex", "set print elements 32", "-iex", "set print repeats 8", "-iex", "set width 0", str(elf)],
                                   cwd=d, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", start_new_session=True)
        self.l, self.cv, self.tok = [], threading.Condition(), 100
        threading.Thread(target=self._lee, daemon=True).start()
        self.puestos = {}         # (fichero, línea) -> número de GDB
        self.parado = False

    def _lee(self):
        for x in iter(self.pr.stdout.readline, ""):
            with self.cv:
                self.l.append(x.rstrip("\n")); self.cv.notify_all()
        with self.cv:
            self.l.append("^exit"); self.cv.notify_all()

    def orden(self, c, espera=10):
        """Envía una orden y devuelve (clase, datos) de su respuesta: done, running, connected, error o None."""
        self.tok += 1; t = str(self.tok)
        with self.cv:
            n = len(self.l)
        self.pr.stdin.write(t + c + "\n"); self.pr.stdin.flush()
        fin = time.time() + espera
        with self.cv:
            while True:
                for x in self.l[n:]:
                    if x.startswith(t + "^"):
                        k, _, resto = x[len(t) + 1:].partition(",")
                        return k, _mi(resto) if resto else {}
                    if x == "^exit":
                        return None, {}
                n = len(self.l)
                r = fin - time.time()
                if r <= 0:
                    return None, {}
                self.cv.wait(r)

    def marca(self):
        with self.cv:
            return len(self.l)

    def parada(self, desde):
        """El último *stopped desde la posición «desde», o None."""
        with self.cv:
            for x in reversed(self.l[desde:]):
                if x.startswith("*stopped"):
                    return _mi(x[9:])
        return None

    def espera_parada(self, desde, segundos):
        fin = time.time() + segundos
        with self.cv:
            while time.time() < fin:
                for x in reversed(self.l[desde:]):
                    if x.startswith("*stopped"):
                        return _mi(x[9:])
                self.cv.wait(max(0.01, fin - time.time()))
        return None

    def sincroniza(self, bps):
        """Deja puestos exactamente los puntos pedidos (solo con el programa parado)."""
        avisos = []
        for k in [k for k in self.puestos if k not in bps]:
            self.orden(f"-break-delete {self.puestos.pop(k)}")
        for f, n in bps:
            if (f, n) in self.puestos:
                continue
            k, d = self.orden(f'-break-insert "{f}:{n}"')
            if k == "done":
                b = d.get("bkpt", {})
                self.puestos[(f, n)] = b.get("number")
                if str(b.get("line", n)) != str(n):
                    avisos.append(f"{f}:{n} no tiene código; el punto de parada queda en la línea {b.get('line')}.")
            else:
                avisos.append(f"No se puede poner un punto de parada en {f}:{n}: {d.get('msg', 'sin respuesta')}")
        return avisos

    def estado(self, exprs):
        """Pila, variables del marco actual y expresiones vigiladas."""
        _, d = self.orden("-stack-list-frames 0 11")
        pila = [dict(funcion=f.get("func", "?"), fichero=f.get("file"), linea=int(f["line"]) if f.get("line") else None, dir=f.get("addr"))
                for f in d.get("stack", []) if isinstance(f, dict)]
        _, d = self.orden("-stack-list-variables --all-values")
        var = [dict(nombre=v.get("name"), valor=str(v.get("value", ""))[:300], arg=v.get("arg") == "1") for v in d.get("variables", [])[:40]]
        exp = []
        for e, ok in exprs:
            if not ok:
                exp.append(dict(expr=e, error="Expresión no admitida: sin llamadas a funciones ni saltos de línea.")); continue
            k, d = self.orden('-data-evaluate-expression "' + e.replace("\\", "\\\\").replace('"', '\\"') + '"', 5)
            exp.append(dict(expr=e, valor=str(d.get("value", ""))[:300]) if k == "done" else dict(expr=e, error=d.get("msg", "sin respuesta")))
        return pila, var, exp

    def cierra(self):
        try:
            os.killpg(self.pr.pid, 9)
        except Exception:
            pass


class Sesion:
    def __init__(self, p, ips, ruta, so, elf, d, res, depura=False):
        self.p, self.ips, self.ruta, self.d = p, ips, ruta, d
        self.sondas, self.prev_i = M.lee_ila(so), {}
        self.huella, self.t, self.pos, self.ant, self.pend = _huella(p), 0.0, {}, {}, {}
        self.prev_d, self.prev_a, self.log, self.n, self.c = 0, [0.0, 0.0], [], 0, 0
        self.senales = [s[0] for s in M.digitales(ips, p)[:M.MAX_DIG]] + ["_ad1_d0", "_ad1_d1"]
        self.usada, self.gdb, self.pendiente, self.ultima = time.time(), None, None, None
        renode = [str(M.RENODE / "renode"), "--disable-xwt", "--console", "--plain", str(d / "run.resc")]
        self.solo = M.solo_pl(p, ips, so, depura)      # sin Renode: la PL sola, mucho más deprisa
        if self.solo:
            env = M.prepara(p, ips, so, elf, d, ruta, "")
            self.pr = subprocess.Popen([str(self.solo)], cwd=d, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
            threading.Thread(target=self._drena, daemon=True).start()
            return
        aislado = depura and not _sin_red() and red_propia()
        if aislado:
            renode = ["unshare", "-rn", "sh", "-c", 'ip link set lo up && exec "$@"', "sh", *renode]
        env = M.prepara(p, ips, so, elf, d, ruta, f"machine StartGdbServer {PUERTO_GDB} false" if depura else "")
        if depura and not _sin_red() and not aislado:
            env = dict(env, LD_PRELOAD=str(solo_local()))
        self.pr = subprocess.Popen(renode, cwd=d, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        threading.Thread(target=self._drena, daemon=True).start()
        if self._marca(90) is None:
            raise RuntimeError("Renode no ha arrancado: " + "".join(self.log)[-400:])
        if depura:
            entra = ["nsenter", "-U", "-n", "-t", str(self.pr.pid), "--preserve-credentials"] if aislado else []
            self.gdb = Gdb(entra, elf, d)
            self.gdb.orden("-gdb-set mi-async on")
            k, dd = self.gdb.orden(f"-target-select remote 127.0.0.1:{PUERTO_GDB}", 30)
            if k != "connected":
                raise RuntimeError("No se ha podido conectar el depurador: " + str(dd.get("msg", ""))[:300])
            self.gdb.parado = True

    def _drena(self):
        for l in iter(self.pr.stdout.readline, b""):
            self.log.append(l.decode("utf-8", "replace"))
            if len(self.log) > 4000:
                del self.log[:2000]

    def _manda(self, *ordenes):
        self.pr.stdin.write(("\n".join(ordenes) + "\n").encode()); self.pr.stdin.flush()

    def _pide_marca(self):
        """Pide a Renode que escriba su tiempo virtual en un fichero cuando termine lo anterior (las órdenes van en orden)."""
        self.n += 1
        f, tmp = self.d / f"marca{self.n}", self.d / f"marca{self.n}.tmp"
        self._manda(f'python "import os; _m=open(\'{tmp}\',\'w\'); _m.write(str(self.Machine.ElapsedVirtualTime.TimeElapsed.TotalSeconds)); _m.close(); os.rename(\'{tmp}\',\'{f}\')"')
        return f

    def _lee_marca(self, f):
        if f.exists():
            v = float(f.read_text() or 0); f.unlink(); return v
        return None

    def _marca(self, espera):
        f = self._pide_marca(); fin = time.time() + espera
        while time.time() < fin:
            v = self._lee_marca(f)
            if v is not None:
                return v
            if self.pr.poll() is not None:
                return None
            time.sleep(0.02)
        return None

    def _nuevas(self, nombre):
        """Líneas completas añadidas a un fichero desde la última lectura."""
        f = self.d / nombre
        if not f.exists():
            return []
        with open(f, "rb") as h:
            h.seek(self.pos.get(nombre, 0)); b = h.read()
        k = b.rfind(b"\n") + 1
        self.pos[nombre] = self.pos.get(nombre, 0) + k
        return b[:k].decode("utf-8", "replace").splitlines()

    def vivo(self, p):
        """Interruptores y generador sin reiniciar (el puente lee vivo.txt cada 2500 ciclos)."""
        g = p["gen"]
        self._p = p
        tmp = self.d / f"vivo.{threading.get_ident()}.tmp"
        tmp.write_text(" ".join(map(str, [p["sw"], 0, 0, 0, 0, *g[0], *g[1], p["psw"], p["enc"]["sw"], getattr(self, "mascara", 0), *p["sens"], (p["mic"] - 1) if p["mic"] and p["salida"][p["mic"] - 1] else -1, getattr(self, "giro", 0), p.get("real", 0)])))
        os.replace(tmp, self.d / "vivo.txt")

    def _tramo(self, p, ms):
        """Encola el texto del terminal y un RunFor; devuelve el fichero de la marca de fin."""
        if self.solo:      # sin PS: avanzan los ciclos de la PL; el texto del terminal entra por el UART de la placa (Nexys)
            self.n += 1; f = self.d / f"marca{self.n}"
            if p["rx"]["texto"]:
                self._manda(f"rx 0 {p['rx']['texto'].encode('latin-1').hex()}")
            for ms_, h in p.get("teclado", []):       # teclas del teclado PS/2, con su instante dentro del tramo
                self._manda(f"ps2 {round(ms_ * self.p['fclk'] / 1000)} {h}")
            self._manda(f"run {max(1, round(ms * self.p['fclk'] / 1000))} {f}"); return f
        fin, o, t = ms / 1000, [], 0.0
        for x in p["rx"]["texto"]:          # el texto del terminal entra al principio del tramo, a 115200 baudios
            if t + 8.7e-5 >= fin:
                break
            o += [f"sysbus.uart1 WriteChar {ord(x)}", 'emulation RunFor "0.000087"']; t += 8.7e-5
        o.append(f'emulation RunFor "{max(1e-6, fin - t):.6f}"')
        self._manda(*o)
        return self._pide_marca()

    def avanza(self, p, ms, accion="seguir", bps=(), exprs=()):
        res = dict(ok=False, mensajes=[], uart="", trazas=None, protocolo={}, pines=self._pines, t0=self.t * 1e3, rx=False, parada=None)
        sm = lambda niv, t: res["mensajes"].append(dict(nivel=niv, texto=t, origen="Simulación"))
        if _huella(p) != self.huella:
            sm("aviso", "Has cambiado el diseño, el código o los cables: esta simulación sigue con lo de antes. Pulsa Simular para empezar de nuevo.")
        self.vivo(p)
        g = self.gdb
        if accion == "ver":            # solo vuelve a leer variables y expresiones, sin ejecutar nada
            if not (g and g.parado and self.ultima):
                sm("error", "El programa no está parado en un punto de parada."); return res
            pila, var, exp = g.estado(exprs)
            res.update(ok=True, parada=dict(self.ultima, pila=pila, variables=var, expresiones=exp), t1=self.t * 1e3)
            return res
        if accion != "seguir" and not (g and g.parado):
            sm("error", "El programa no está parado en un punto de parada."); return res
        if not self.solo and ms > M.MS_RENODE:
            sm("error", M.AVISO_LARGO); return res
        if p.get("cpu") and ms > M.MS_CPU:
            sm("error", f"Con el procesador NEORV32 cada tramo dura como mucho {M.MS_CPU:g} ms."); return res
        TOT = TOTAL_SOLO if self.solo else TOTAL_MAX
        ms = min(ms, TOT - self.t * 1e3)
        if ms <= 0 and not self.pendiente:
            sm("error", f"La sesión ha llegado a {TOT:.0f} ms simulados. Pulsa Simular para empezar de nuevo."); return res
        nlog, t0 = len(self.log), self.t
        desde, trocito = (g.marca() if g else 0), False
        if g and not g.parado and set(bps) != set(g.puestos) and not self.pendiente:
            self.pendiente, trocito = self._tramo(VACIO, TROCITO), True     # primero se para y se ponen los puntos; luego el texto
        if g:
            if not g.parado and set(bps) != set(g.puestos):
                # Con el programa en marcha GDB no deja tocar los puntos: hay que pararlo. Renode solo atiende la interrupción
                # mientras corre (en pausa se pierde), así que se repite durante el tramo y, si este acaba antes, en trocitos de 5 ms (con menos, Renode pasa casi todo el tiempo en pausa y no la ve).
                hasta = time.time() + 20
                while time.time() < hasta and not g.parado:
                    n = g.marca(); g.orden("-exec-interrupt", 2)
                    if g.espera_parada(n, 0.05):
                        g.parado = True
                    elif self._lee_marca(self.pendiente) is not None:
                        self.pendiente = self._tramo(VACIO, TROCITO)
        if not self.pendiente or trocito:
            self.pendiente = self._tramo(p, ms); res["rx"] = bool(p["rx"]["texto"])
        if g and g.parado:
            for a in g.sincroniza(bps):
                sm("aviso", a)
            desde = g.marca()
            k, d = g.orden({"seguir": "-exec-continue", "paso": "-exec-next", "entra": "-exec-step", "sale": "-exec-finish"}[accion])
            if k == "error":
                sm("error", "Depurador: " + d.get("msg", "")); return res
            g.parado = False
        # Espera al final del tramo o a una parada. Un paso que no acaba en el tramo sigue en tramos de 1 ms (hasta 50).
        limite, extra = time.time() + 60 + ms * 20, 0
        v = parada = None
        while time.time() < limite:
            if g:
                parada = g.parada(desde)
                if parada:
                    break
            v = self._lee_marca(self.pendiente)
            if v is not None:
                self.pendiente = None
                if accion == "seguir" or extra >= 50:
                    break
                extra += 1; self.pendiente = self._tramo(VACIO, 1); v = None
            if self.pr.poll() is not None:
                break
            time.sleep(0.02)
        log = "".join(self.log[nlog:])
        if v is None and parada is None:
            sm("error", "El simulador se ha detenido. ¿Hay un lazo combinacional en el VHDL? " + log.strip()[-300:])
            cierra(); return res
        if accion != "seguir" and extra >= 50 and not parada:
            sm("aviso", "El paso no ha terminado en 50 ms simulados (¿un bucle de espera?). El programa sigue en marcha: pon un punto de parada más adelante.")
        self.usada = time.time()
        M.avisos_log(log, sm)
        self._recoge(res, sm, t0, v)
        if parada:
            g.parado = True
            pila, var, exp = g.estado(exprs)
            f = parada.get("frame", {}) if isinstance(parada.get("frame"), dict) else {}
            mot = parada.get("reason", "")
            res["parada"] = dict(motivo={"breakpoint-hit": "punto", "end-stepping-range": "paso", "function-finished": "sale", "signal-received": "pausa",
                                         "exited-normally": "fin", "exited": "fin"}.get(mot, mot or "pausa"),
                                 fichero=f.get("file"), linea=int(f["line"]) if f.get("line") else None, funcion=f.get("func"),
                                 valor=parada.get("return-value"), pila=pila, variables=var, expresiones=exp)
            if mot.startswith("exited"):
                g.parado = False
        self.ultima = res["parada"]
        res["ok"] = not any(m["nivel"] == "error" for m in res["mensajes"])
        return res

    def _recoge(self, res, sm, t0, v):
        fc = self.p["fclk"]
        # Los tramos se cortan por los ciclos de la PL, no por el tiempo de Renode: cada acceso AXI añade ciclos de PL
        # sin que avance la CPU, así que con mucho sondeo la PL va por delante. El puente informa del ciclo cada 2500.
        pt = self.d / "protocolo.txt"
        ptxt = pt.read_text(errors="replace") if pt.exists() else ""
        lin_d, lin_a = self.pend.pop("d", []) + self._nuevas("digital.csv"), self.pend.pop("a", []) + self._nuevas("analogico.csv")
        ult = max([int(l.split(",")[0]) + 1 for l in lin_d[-1:] + lin_a[-1:] if l.split(",")[0].isdigit()] or [0])
        c0 = self.c
        c1 = max(c0 + 1, ult, *[int(x) for x in re.findall(r"CICLOS,(\d+)", ptxt)])
        self.c = c1
        self.t = v if v is not None else max(self.t, c1 / fc)      # en una parada, Renode está ocupado: la hora sale de la PL
        dig, ana = [[0, self.prev_d]], [[0, *self.prev_a]]
        for l in lin_d:
            x = l.split(",")
            if len(x) != 2 or not x[1]:
                continue
            c, val = int(x[0]), int(x[1])
            if c < c0: self.prev_d = val; dig[0][1] = val
            elif c < c1: dig.append([c - c0, val]); self.prev_d = val
            else: self.pend.setdefault("d", []).append(l)
        for l in lin_a:
            x = l.split(",")
            if len(x) != 3 or not x[2]:
                continue
            c, a, b = int(x[0]), float(x[1]), float(x[2])
            if c < c0: self.prev_a = [a, b]; ana[0][1:] = [a, b]
            elif c < c1: ana.append([c - c0, a, b]); self.prev_a = [a, b]
            else: self.pend.setdefault("a", []).append(l)
        if len(dig) > M.LIM_TRAZAS:
            dig = dig[:M.LIM_TRAZAS]; sm("aviso", "Hay demasiados cambios digitales en este tramo: el analizador muestra solo el principio. Acorta la duración.")
        chars = [[int(a), round(float(b) * fc)] for a, b in (l.split(",") for l in self._nuevas("uart_t.txt") if l.count(",") == 1)]
        res["uart"] = re.sub(r"\r*\n\r?|\r+", "\n", "".join(chr(c) for c, _ in chars))
        tc = round(t0 * fc)        # los caracteres llevan el tiempo de Renode: se colocan respecto al inicio del tramo en ese tiempo
        res["uart_t"] = [[c, t - tc] for c, t in chars if tc <= t][:4000]
        res["trazas"] = dict(fclk=fc, senales=self.senales, digital=dig, dac=ana[:M.LIM_TRAZAS], ciclos=c1 - c0, c0=c0)
        # ILA y AXI: lo que pase de c1 se guarda para el tramo siguiente, como con las trazas digitales
        li, lx = self.pend.pop("i", []) + self._nuevas("ila.csv"), self.pend.pop("x", []) + self._nuevas("axi.csv")
        self.pend["i"] = [l for l in li if l.split(",")[0].isdigit() and int(l.split(",")[0]) >= c1]
        self.pend["x"] = [l for l in lx if l.split(",")[0].isdigit() and int(l.split(",")[0]) >= c1]
        extra, ini = M.depura_trazas(li, lx, self.sondas, sm, c0, c1, self.prev_i)
        res["trazas"].update(extra)
        lc = self.pend.pop("c", []) + self._nuevas("cls.csv")
        self.pend["c"] = [l for l in lc if l.split(",")[0].isdigit() and int(l.split(",")[0]) >= c1]
        res["trazas"]["cls"], self.prev_c = M.cls_trazas(lc, c0, c1, getattr(self, "prev_c", None))
        lo = self.pend.pop("o", []) + self._nuevas("oled.csv")
        self.pend["o"] = [l for l in lo if l.split(",")[0].isdigit() and int(l.split(",")[0]) >= c1]
        res["trazas"]["oled"], self.prev_o = M.oled_trazas(lo, c0, c1, getattr(self, "prev_o", None))
        lm = self.pend.pop("m", []) + self._nuevas("motor.csv")
        self.pend["m"] = [l for l in lm if l.split(",")[0].isdigit() and int(l.split(",")[0]) >= c1]
        res["trazas"]["motor"], self.prev_m = M.motor_trazas(lm, c0, c1, getattr(self, "prev_m", None))
        for f, k, n in (("leds.csv", "leds", 1), ("seg7.csv", "seg7", 8), ("pmods.csv", "pmods", 1)):     # LEDs y display de la placa (Nexys); salidas de los Pmod SWT, BTN y ENC
            ll = self.pend.pop(k, []) + self._nuevas(f)
            self.pend[k] = [l for l in ll if l.split(",")[0].isdigit() and int(l.split(",")[0]) >= c1]
            self.prev_pl = getattr(self, "prev_pl", {})
            res["trazas"][k], self.prev_pl[k] = M.serie_trazas(ll, c0, c1, self.prev_pl.get(k), n)
        lv = self.pend.pop("v", []) + self._nuevas("vga.csv")      # fotogramas del monitor VGA (Nexys)
        self.pend["v"] = [l for l in lv if l.count(",") == 1 and l.split(",")[1].isdigit() and int(l.split(",")[1]) >= c1]
        res["trazas"]["vga"] = M.vga_trazas(self.d, lv, c0, c1)
        la = self.pend.pop("au", []) + self._nuevas("audio.csv")     # salida de audio (Nexys)
        self.pend["au"] = [l for l in la if l.split(",")[0].isdigit() and int(l.split(",")[0]) >= c1]
        res["trazas"]["audio"] = M.audio_trazas(la, c0, c1)
        for _, k, v in extra["ila"]["cambios"]:
            ini[k] = v
        self.prev_i = ini
        M.protocolo(ptxt, self.ips, self.ruta[1], res, sm, self.ant)
        if self.ant:   # el aviso de «ninguna trama» solo en el primer tramo
            res["mensajes"] = [m for m in res["mensajes"] if "ninguna trama" not in m["texto"]]
        self.ant = {k: dict(v) for k, v in res["protocolo"].items()}
        res["t1"] = self.t * 1e3

    def cierra(self):
        if self.gdb:
            self.gdb.cierra()
        try:
            self._manda("quit"); self.pr.wait(5)
        except Exception:
            pass
        if self.pr.poll() is None:
            try: os.killpg(self.pr.pid, 9)
            except Exception: self.pr.kill()
        shutil.rmtree(self.d, ignore_errors=True)


def cierra():
    global _sesion
    s, _sesion = _sesion, None
    if s:
        s.cierra()


def _vigila():
    while True:
        time.sleep(30)
        with _cerrojo:
            if _sesion and time.time() - _sesion.usada > INACTIVA:
                cierra()


threading.Thread(target=_vigila, daemon=True).start()
atexit.register(cierra)       # Renode va en su propio grupo de procesos: sin esto sobreviviría al servidor


def _termina(*_):
    cierra(); os._exit(0)


try:
    signal.signal(signal.SIGTERM, _termina)      # pkill del lanzador: atexit no se ejecuta con SIGTERM
except ValueError:
    pass                                         # importado fuera del hilo principal


@M.con_placa
def inicia(proyecto):
    """Compila, arranca Renode y simula el primer tramo (la duración del proyecto). Con depuracion.activa, bajo GDB."""
    global _sesion
    p = M.revisa(proyecto)
    depura = bool(((proyecto.get("depuracion") or {}) if isinstance(proyecto, dict) else {}).get("activa"))
    res = dict(ok=False, mensajes=M.comprueba_diagrama(p), uart="", trazas=None, protocolo={}, pines={}, sesion=False, depura=depura)
    if depura and p.get("cpu"):
        res["mensajes"].append(dict(nivel="error", origen="Depuración", texto="El depurador aún no funciona con el NEORV32. Usa Simular, printf por el terminal y el analizador lógico."))
    elif depura and p["rtl"]:
        res["mensajes"].append(dict(nivel="error", origen="Depuración", texto="El depurador es para el programa del procesador, y este proyecto es solo de PL. Usa Simular y mira las señales en el analizador lógico."))
    if depura and not shutil.which("gdb-multiarch"):
        res["mensajes"].append(dict(nivel="error", origen="Depuración", texto="Falta gdb-multiarch. Instálalo con: sudo apt install gdb-multiarch"))
    if depura and not _sin_red() and not red_propia() and not solo_local():
        res["mensajes"].append(dict(nivel="error", origen="Depuración", texto="No se puede dejar el puerto del depurador solo en local (ni unshare -rn ni gcc funcionan en este sistema)."))
    if any(m["nivel"] == "error" for m in res["mensajes"]):
        return res
    ips = M.activas(p)
    with _cerrojo:
        cierra()
        M.CACHE.mkdir(parents=True, exist_ok=True)
        d = Path(tempfile.mkdtemp(prefix="sidilab_s_"))
        s = None
        try:
            M.diseno(p, res)
            ruta = M.rutas(p, ips, res)
            if any(m["nivel"] == "error" for m in res["mensajes"]):
                raise M.Fallo
            so = M.compila_pl(p, ips, res)
            M.compila_rv(p, d, res)          # el programa del NEORV32 (neorv32_raw_exe.hex), si lo hay
            elf = M.compila_ps(p, ips, d, res, depura)
            s = Sesion(p, ips, ruta, so, elf, d, res, depura)
        except M.Fallo:
            shutil.rmtree(d, ignore_errors=True); return res
        except RuntimeError as e:
            if s:
                s.cierra()
            shutil.rmtree(d, ignore_errors=True); res["mensajes"].append(dict(nivel="error", origen="Simulación", texto=str(e))); return res
        s._pines = res["pines"]
        _sesion = s
        r = s.avanza(p, p["ms"], "seguir", puntos(proyecto, p), expresiones(proyecto))
    r["mensajes"] = res["mensajes"] + r["mensajes"]
    r["ok"], r["sesion"], r["depura"] = not any(m["nivel"] == "error" for m in r["mensajes"]), _sesion is not None, depura
    return r


@M.con_placa
def avanza(proyecto):
    """Otro tramo de la sesión abierta (o, depurando, la acción pedida: seguir, paso, entra o sale)."""
    p = M.revisa(proyecto)
    accion = ((proyecto.get("depuracion") or {}) if isinstance(proyecto, dict) else {}).get("accion", "seguir")
    if accion not in ("seguir", "paso", "entra", "sale", "ver"):
        raise M.ErrorProyecto("Acción de depuración desconocida")
    with _cerrojo:
        if not _sesion:
            return dict(ok=False, sesion=False, mensajes=[dict(nivel="error", origen="Simulación", texto="No hay ninguna simulación abierta. Pulsa Simular.")])
        r = _sesion.avanza(p, p["ms"], accion, puntos(proyecto, p), expresiones(proyecto))
        r["sesion"], r["depura"] = _sesion is not None, bool(_sesion and _sesion.gdb)
        return r


def pulsa(q):
    """Botones sujetos y giros del ENC en vivo durante «Continuo»: no espera al tramo en curso (el puente lee vivo.txt cada
    2500 ciclos). «giro»: detenciones que se suman a las ya giradas (negativo: antihorario); el puente da una cada 0,2 ms."""
    m = q.get("mascara") if isinstance(q, dict) else None
    if not isinstance(m, int) or isinstance(m, bool) or not 0 <= m < 1 << 29:
        raise M.ErrorProyecto("Máscara de botones no válida")
    g = q.get("giro", 0)
    if not isinstance(g, int) or isinstance(g, bool) or not -1000 <= g <= 1000:
        raise M.ErrorProyecto("Giro del ENC no válido")
    s = _sesion
    if s and getattr(s, "_p", None):
        s.mascara = m
        s.giro = max(-99999, min(99999, getattr(s, "giro", 0) + g))
        s.vivo(s._p)
    return dict(ok=bool(s))


def para(_=None):
    with _cerrojo:
        cierra()
    return dict(ok=True, sesion=False)
