"""Pasa prueba_motor.py entero repartido en varios procesos:  python3 app/prueba_paralela.py [procesos]

Cada proceso ejecuta unas cuantas comprobaciones y, antes, las líneas anteriores de las que dependen (las que dan valor a los
nombres que usan). Se comprueba que entre todos ejecutan todas las líneas. Cada uno tiene su propia caché.
Termina en TODO OK solo si todos terminan bien. prueba_motor.py se puede seguir lanzando solo.
"""
import ast, builtins, copy, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
GUION = AQUI / "prueba_motor.py"


MODULOS = {"motor", "comprueba", "ejercicios", "latches", "json", "re", "importa", "CO", "base64", "placas", "io", "os", "zipfile", "time", "math", "Path", "sys", "copy", "tempfile", "threading", "zlib"} | set(dir(builtins))
SOLO_LEEN = {"startswith", "endswith", "replace", "split", "splitlines", "index", "find", "count", "strip", "rstrip", "lstrip", "join", "items", "keys", "values", "get",
             "format", "encode", "decode", "read_text", "read_bytes", "is_dir", "is_file", "exists", "lower", "upper", "copy", "deepcopy", "search", "findall", "sub", "loads", "dumps"}


def sentencias():
    """(árbol, posición del if __name__, sentencias). Un for sobre una tupla de placas se separa en un for por placa."""
    arbol = ast.parse(GUION.read_text(encoding="utf-8"))
    k = next(i for i, x in enumerate(arbol.body) if isinstance(x, ast.If) and "__name__" in ast.dump(x.test))
    r = []
    for s in arbol.body[k].body:
        if isinstance(s, ast.For) and isinstance(s.iter, ast.Tuple) and not s.orelse and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in s.iter.elts) \
                and s.end_lineno - s.lineno > 3:
            for e in s.iter.elts:
                c = copy.deepcopy(s); c.iter.elts = [e]; r.append(c)
        else:
            r.append(s)
    return arbol, k, r


def lee_expr(n, locales=frozenset()):
    """Nombres que lee una expresión, sin las variables propias de comprensiones y lambdas."""
    if n is None:
        return set()
    if isinstance(n, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
        loc = locales | {x.id for g in n.generators for x in ast.walk(g.target) if isinstance(x, ast.Name)}
        return set().union(*(lee_expr(c, loc) for c in ast.iter_child_nodes(n)))
    if isinstance(n, ast.Lambda):
        loc = locales | {a.arg for a in ast.walk(n.args) if isinstance(a, ast.arg)}
        return lee_expr(n.body, loc) | set().union(set(), *(lee_expr(d, locales) for d in [*n.args.defaults, *n.args.kw_defaults]))
    if isinstance(n, ast.Name):
        return set() if n.id in locales else {n.id}
    return set().union(set(), *(lee_expr(c, locales) for c in ast.iter_child_nodes(n)))


def flujo(cuerpo, hechos=frozenset()):
    """(lee antes de definir, define seguro, modifica) de unas sentencias, en su orden de ejecución."""
    usa, pone, toca = set(), set(hechos), set()
    lee = lambda *e: usa.update(set().union(set(), *map(lee_expr, e)) - pone)
    def destino(t):
        for x in ast.walk(t):
            if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store):
                pone.add(x.id)
            elif isinstance(x, (ast.Subscript, ast.Attribute)) and isinstance(x.ctx, (ast.Store, ast.Del)):
                lee(x); b = x
                while isinstance(b, (ast.Subscript, ast.Attribute)):
                    b = b.value
                if isinstance(b, ast.Name) and b.id not in pone:
                    toca.add(b.id)
    def metodos(e):          # x.append(...), s.tramo(...): pueden cambiar x
        for x in ast.walk(e):
            if isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr not in SOLO_LEEN:
                b = x.func.value
                while isinstance(b, (ast.Subscript, ast.Attribute)):
                    b = b.value
                if isinstance(b, ast.Name) and b.id not in pone:
                    toca.add(b.id)
    def mete(c, seguro):
        u, d, t = flujo(c, pone); usa.update(u); toca.update(t - pone)
        if seguro:
            pone.update(d)
        else:                # puede que no llegue a definirse: cuenta como modificado
            toca.update(d - pone)
    for s in cuerpo:
        if isinstance(s, ast.FunctionDef):
            a = {x.arg for x in ast.walk(s.args) if isinstance(x, ast.arg)}; u, _, _ = flujo(s.body, a)
            lee(*s.args.defaults, *s.args.kw_defaults); usa.update(u - pone - {s.name}); pone.add(s.name)
        elif isinstance(s, (ast.Import, ast.ImportFrom)):
            pone.update((x.asname or x.name).split(".")[0] for x in s.names)
        elif isinstance(s, ast.Assign):
            lee(s.value); metodos(s.value); [destino(t) for t in s.targets]
        elif isinstance(s, (ast.AugAssign, ast.AnnAssign)):
            lee(s.value, s.target); metodos(s.value)
            toca.update({x.id for x in ast.walk(s.target) if isinstance(x, ast.Name)} - pone)
        elif isinstance(s, ast.For):
            lee(s.iter); metodos(s.iter); destino(s.target)
            fijo = isinstance(s.iter, (ast.Tuple, ast.List)) and s.iter.elts or (isinstance(s.iter, ast.Call) and getattr(s.iter.func, "id", "") in ("range", "enumerate", "zip"))
            mete(s.body, bool(fijo)); mete(s.orelse, False)
        elif isinstance(s, (ast.If, ast.While)):
            lee(s.test); metodos(s.test); mete(s.body, False); mete(s.orelse, False)
        elif isinstance(s, ast.With):
            for x in s.items:
                lee(x.context_expr); metodos(x.context_expr)
                if x.optional_vars:
                    destino(x.optional_vars)
            mete(s.body, True)
        elif isinstance(s, ast.Try):
            mete(s.body, False); [mete([ast.parse(f"{h.name} = 0").body[0], *h.body] if h.name else h.body, False) for h in s.handlers]; mete(s.orelse, False); mete(s.finalbody, True)
        elif isinstance(s, (ast.Assert, ast.Expr, ast.Return, ast.Raise, ast.Delete)):
            es = [e for e in ast.iter_child_nodes(s) if isinstance(e, ast.expr)]; lee(*es)
            if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Call) and getattr(s.value.func, "id", "") == "print"):
                [metodos(e) for e in es]
                if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call):      # f(x) suelto: está para cambiar x
                    toca.update({a.id for a in s.value.args if isinstance(a, ast.Name)} - pone)
    return usa, pone - set(hechos), toca


def nombres(s):
    usa, pone, toca = flujo([s])
    return usa, pone, toca


def necesita(ss, info, elegidas):
    """Las elegidas y las anteriores de las que dependen."""
    r, cola = set(), list(elegidas)
    while cola:
        i = cola.pop()
        if i in r:
            continue
        r.add(i)
        for n in info[i][0]:
            for j in range(i - 1, -1, -1):
                if n in info[j][1]:
                    cola.append(j); break
                if n in info[j][2] and n not in MODULOS:
                    cola.append(j)
    return r


def reparte(ss, info, n):
    """Trozos seguidos, con un número parecido de simulaciones; los for de guías pesan más."""
    def peso(s):
        t = ast.unparse(s); v = sum(t.count(x) for x in ("corre(", "simula(", "guia(", "Sesion(", ".tramo(", ".corre("))
        return 1 + v * 20 * (6 if isinstance(s, ast.For) and s.end_lineno - s.lineno > 20 else 1)
    ps = [peso(s) for s in ss]; bloques, acum = [], 0
    for i, w in enumerate(ps):       # trozos de unas pocas comprobaciones, para repartirlos mejor
        if not bloques or acum + w > sum(ps) / (n * 6):
            bloques.append([]); acum = 0
        bloques[-1].append(i); acum += w
    return bloques


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--trozo":
        arbol, k, ss = sentencias(); info = [nombres(s) for s in ss]
        mias = [int(x) for x in sys.argv[2].split(",")]
        arbol.body[k].body = [ss[i] for i in sorted(necesita(ss, info, mias))]
        sys.argv = [str(GUION)]; sys.path.insert(0, str(AQUI))
        exec(compile(arbol, str(GUION), "exec"), {"__name__": "__main__", "__file__": str(GUION)})
        print("TROZO OK"); return
    if "--mira" in sys.argv:       # cuánto repite cada trozo, sin simular
        _, _, ss = sentencias(); info = [nombres(s) for s in ss]; w = lambda i: sum(ast.unparse(ss[i]).count(x) for x in ("corre(", "simula(", "guia(", "Sesion("))
        for b in reparte(ss, info, 4):
            extra = necesita(ss, info, b) - set(b)
            print(f"líneas {ss[b[0]].lineno}-{ss[b[-1]].end_lineno}: {sum(map(w, b))} simulaciones y repite {[(ss[i].lineno, w(i)) for i in sorted(extra) if w(i)]}")
        return
    n = int(sys.argv[1]) if len(sys.argv) > 1 else max(2, min(6, (os.cpu_count() or 4) // 3))
    _, _, ss = sentencias(); info = [nombres(s) for s in ss]
    bloques = reparte(ss, info, 4)     # siempre los mismos trozos, con cualquier número de procesos
    if len(sys.argv) > 2:        # python3 prueba_paralela.py 3 5,6,7: solo esos trozos
        solo = [int(x) - 1 for x in sys.argv[2].split(",")]
    else:
        solo = range(len(bloques))
    assert sorted(i for b in bloques for i in b) == list(range(len(ss)))
    base = Path(tempfile.mkdtemp(prefix="sidilab_prueba_")); t0 = time.time()
    semilla = os.environ.get("SIDILAB_CACHE")
    corren, cola, mal, libres = {}, [(j, bloques[j]) for j in solo], [], list(range(n))
    for k in libres:
        (base / f"c{k}").mkdir()
        for d in ("bsp", "neorv32", "rv", "dotnet"):
            if semilla and (Path(semilla) / d).is_dir():
                shutil.copytree(Path(semilla) / d, base / f"c{k}" / d)
    try:
        while cola or corren:
            while cola and libres:
                j, b = cola.pop(0); c = libres.pop()
                f = open(base / f"{j}.log", "w")
                corren[subprocess.Popen([sys.executable, "-u", __file__, "--trozo", ",".join(map(str, b))], stdout=f, stderr=subprocess.STDOUT,
                                        env={**os.environ, "SIDILAB_CACHE": str(base / f"c{c}")})] = (j, b, c, time.time())
            time.sleep(0.5)
            for p in [p for p in corren if p.poll() is not None]:
                j, b, c, t = corren.pop(p); libres.append(c); txt = (base / f"{j}.log").read_text(errors="replace")
                bien = p.returncode == 0 and "TROZO OK" in txt; mal += [] if bien else [j]
                print(f"[{time.time() - t0:5.0f} s] trozo {j + 1}/{len(bloques)}, líneas {ss[b[0]].lineno}-{ss[b[-1]].end_lineno}: {'bien' if bien else 'FALLA'} ({time.time() - t:.0f} s)", flush=True)
                if not bien:
                    print(txt[-3500:], flush=True)
    finally:
        for p in corren:
            p.kill()
        shutil.rmtree(base, ignore_errors=True)
    print(f"{len(ss)} comprobaciones en {time.time() - t0:.0f} s con {n} procesos")
    if mal:
        sys.exit(f"FALLAN {len(mal)} trozos")
    print("TODO OK" if len(solo) == len(bloques) else "OK, solo esos trozos")


if __name__ == "__main__":
    main()
