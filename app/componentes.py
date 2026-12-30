"""Componentes propios del alumno: lee su VHDL, encuentra la entidad superior y su interfaz AXI4-Lite,
y genera lo que Vivado daría hecho (driver del IP y sustitutos de la ILA)."""
import ast, re

# Señales de un esclavo AXI4-Lite de la plantilla de Vivado 2019.2 (sin el prefijo s00_axi_)
AXI_SENALES = ("awaddr", "awprot", "awvalid", "awready", "wdata", "wstrb", "wvalid", "wready", "bresp", "bvalid", "bready",
               "araddr", "arprot", "arvalid", "arready", "rdata", "rresp", "rvalid", "rready")
AXI_IMPRESCINDIBLES = set(AXI_SENALES) - {"awprot", "arprot"}
VECTORES = ("std_logic_vector", "std_ulogic_vector", "unsigned", "signed")
# IP de Xilinx y de Digilent que SiDiLab pone si el alumno las declara como componentes (como el IP Catalog de Vivado):
# la ILA y la VIO se cambian por una entidad vacía; rgb2dvi (HDMI de Digilent) es una caja negra que lee el monitor; el
# Clocking Wizard (clk_wiz) es un modelo: clk_out1 a 25 MHz (reloj de píxel de 640 x 480) y el resto de salidas al reloj de entrada
SUSTITUIBLES = re.compile(r"(system_)?ila(_\w*)?$|vio(_\w*)?$|rgb2dvi(_\w*)?$|clk_wiz(_\w*)?$", re.I)
RGB2DVI = re.compile(r"rgb2dvi(_\w*)?$", re.I)
CLK_WIZ = re.compile(r"clk_wiz(_\w*)?$", re.I)


class ErrorVHDL(ValueError):
    def __init__(self, texto, fichero=None, linea=None):
        super().__init__(texto)
        self.texto, self.fichero, self.linea = texto, fichero, linea

    def mensaje(self):
        m = dict(nivel="error", origen="VHDL", texto=self.texto)
        if self.fichero:
            m.update(fichero=self.fichero, linea=self.linea or 1, col=1)
        return m


def _limpia(t):
    """Quita comentarios sin mover las líneas."""
    return re.sub(r"--[^\n]*", "", t)


def _parentesis(t, i):
    """t[i] es '('; devuelve el texto de dentro y la posición tras el ')' que lo cierra."""
    n = 0
    for j in range(i, len(t)):
        n += {"(": 1, ")": -1}.get(t[j], 0)
        if n == 0:
            return t[i + 1:j], j + 1
    raise ValueError("paréntesis sin cerrar")


def _trozos(t):
    """Divide por ';' fuera de paréntesis."""
    r, n, a = [], 0, 0
    for j, c in enumerate(t):
        n += {"(": 1, ")": -1}.get(c, 0)
        if c == ";" and n == 0:
            r.append(t[a:j]); a = j + 1
    r.append(t[a:])
    return [x.strip() for x in r if x.strip()]


def _valor(expr, gen):
    """Evalúa una expresión entera de VHDL (generics, + - * / ** y paréntesis)."""
    e = re.sub(r"\b([A-Za-z]\w*)\b", lambda m: str(gen[m[1].lower()]) if m[1].lower() in gen else m[1], expr.strip())
    e = e.replace("**", "^")
    if not re.fullmatch(r"[\d\s+\-*/()^]+", e):
        raise ValueError(expr)
    def ev(n):
        if isinstance(n, ast.Expression): return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, int): return n.value
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub): return -ev(n.operand)
        if isinstance(n, ast.BinOp):
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, ast.Add): return a + b
            if isinstance(n.op, ast.Sub): return a - b
            if isinstance(n.op, ast.Mult): return a * b
            if isinstance(n.op, ast.Div) and b: return a // b
            if isinstance(n.op, ast.BitXor) and 0 <= b <= 64: return a ** b
        raise ValueError(expr)
    r = ev(ast.parse(e, mode="eval"))
    if abs(r) > 1 << 40:
        raise ValueError(expr)
    return r


def _linea(texto, pos):
    return texto.count("\n", 0, pos) + 1


def entidades(fuentes):
    """{nombre en minúsculas: dict(nombre, fichero, linea, generics, puertos)} de todas las entidades de los ficheros."""
    r = {}
    for f, txt in fuentes.items():
        t = _limpia(txt)
        for m in re.finditer(r"\bentity\s+(\w+)\s+is\b", t, re.I):
            nom, i, lin = m[1], m.end(), _linea(t, m.start())
            fin = re.search(r"\bend\b", t[i:], re.I)
            cab = t[i:i + fin.start()] if fin else t[i:]
            gen, puertos = {}, []
            try:
                g = re.match(r"\s*generic\s*\(", cab, re.I)
                if g:
                    dentro, k = _parentesis(cab, g.end() - 1)
                    for d in _trozos(dentro):
                        nombres, _, resto = d.partition(":")
                        val = resto.split(":=", 1)[1].strip() if ":=" in resto else None
                        for n in nombres.split(","):
                            gen[n.strip().lower()] = val
                    cab = cab[k:].lstrip().lstrip(";")
                for n in list(gen):
                    v = gen[n]
                    if v is not None:
                        try: gen[n] = _valor(v, {k: x for k, x in gen.items() if isinstance(x, int)})
                        except ValueError: gen[n] = v.strip().strip('"')
                p = re.match(r"\s*port\s*\(", cab, re.I)
                if p:
                    dentro, _ = _parentesis(cab, p.end() - 1)
                    for d in _trozos(dentro):
                        nombres, _, resto = d.partition(":")
                        mm = re.match(r"\s*(in|out|inout|buffer)\b\s*(.*?)\s*(:=.*)?$", resto, re.I | re.S)
                        if not mm:
                            raise ErrorVHDL(f"{nom}: no entiendo la declaración de puerto «{d.strip()[:60]}»", f, lin)
                        modo, tipo = mm[1].lower(), re.sub(r"\s+", " ", mm[2])
                        ancho, base = _ancho(tipo, {k: x for k, x in gen.items() if isinstance(x, int)}, nom, f, lin)
                        for n in nombres.split(","):
                            puertos.append(dict(nombre=n.strip(), dir={"buffer": "out"}.get(modo, modo), ancho=ancho, tipo=base))
            except ValueError as e:
                # El error solo importa si esta entidad es la superior de un componente: se guarda para entonces
                err = e if isinstance(e, ErrorVHDL) else ErrorVHDL(f"{nom}: no entiendo la entidad ({e})", f, lin)
                r[nom.lower()] = dict(nombre=nom, fichero=f, linea=lin, generics=gen, puertos=puertos or [None], error=err)
                continue
            r[nom.lower()] = dict(nombre=nom, fichero=f, linea=lin, generics=gen, puertos=puertos, error=None)
    return r


def _ancho(tipo, gen, nom, f, lin):
    t = tipo.strip()
    if re.fullmatch(r"(std_logic|std_ulogic|bit)", t, re.I):
        return 1, "std_logic"
    m = re.fullmatch(r"(\w+)\s*\((.+)\s+(downto|to)\s+(.+)\)", t, re.I | re.S)
    if m and m[1].lower() in VECTORES + ("bit_vector",):
        try:
            a, b = _valor(m[2], gen), _valor(m[4], gen)
        except ValueError:
            raise ErrorVHDL(f"{nom}: no puedo calcular el ancho de «{t}»; usa números o generics con valor por defecto", f, lin)
        return abs(a - b) + 1, m[1].lower() if m[1].lower() != "bit_vector" else "std_logic_vector"
    raise ErrorVHDL(f"{nom}: el tipo «{t}» no se admite en los puertos de la entidad superior; usa std_logic, std_logic_vector, unsigned o signed", f, lin)


def instanciadas(fuentes):
    """Nombres (minúsculas) de entidades y componentes que se instancian en los ficheros."""
    r = set()
    for txt in fuentes.values():
        t = _limpia(txt)
        r |= {m[1].lower() for m in re.finditer(r":\s*entity\s+(?:\w+\.)?(\w+)", t, re.I)}
        r |= {m[2].lower() for m in re.finditer(r"\b(\w+)\s*:\s*(?:component\s+)?(\w+)\s+(?:generic|port)\s+map\b", t, re.I)}
    return r


def componentes_declarados(fuentes):
    """{nombre: (fichero, texto de la declaración)} de los component ... end component."""
    r = {}
    for f, txt in fuentes.items():
        t = _limpia(txt)
        for m in re.finditer(r"\bcomponent\s+(\w+)\s*(?:is\b)?(.*?)\bend\s+component\b", t, re.I | re.S):
            r.setdefault(m[1].lower(), (f, m[1], m[2]))
    return r


def es_banco_pruebas(e):
    return not e["puertos"]


def sin_bancos(fuentes):
    """Quita los ficheros que solo contienen bancos de pruebas (entidades sin puertos)."""
    r = {}
    for f, t in fuentes.items():
        es = entidades({f: t}).values()
        if not es or not all(es_banco_pruebas(e) for e in es):
            r[f] = t
    return r


def superiores(fuentes):
    """Entidades que nadie instancia (las instancias de los bancos de pruebas no cuentan)."""
    ents, usadas = entidades(fuentes), instanciadas(sin_bancos(fuentes))
    return [e for k, e in ents.items() if k not in usadas and not es_banco_pruebas(e)]


def interfaz_axi(puertos):
    """Busca un esclavo AXI4-Lite con nombres de Vivado (s00_axi_awaddr...). Devuelve dict o None."""
    grupos, suf = {}, "|".join(AXI_SENALES + ("aclk", "aresetn"))
    for p in puertos:
        m = re.fullmatch(rf"(\w+?)_({suf})", p["nombre"], re.I)   # el prefijo es el nombre de la interfaz: s00_axi, dac_axi...
        if m:
            grupos.setdefault(m[1].lower(), {})[m[2].lower()] = p
    for pre, g in sorted(grupos.items(), key=lambda x: (not re.fullmatch(r"s\d*_axi", x[0]), x[0])):
        if AXI_IMPRESCINDIBLES <= set(g) and "aclk" in g and "aresetn" in g:
            if g["wdata"]["ancho"] != 32 or g["rdata"]["ancho"] != 32:
                raise ErrorVHDL(f"La interfaz {pre.upper()} tiene datos de {g['wdata']['ancho']} bits; SiDiLab solo admite AXI4-Lite de 32 bits")
            if g["awaddr"]["ancho"] > 16:
                raise ErrorVHDL(f"La interfaz {pre.upper()} usa {g['awaddr']['ancho']} bits de dirección; el máximo es 16 (64 KB)")
            nombres = {g[k]["nombre"].lower() for k in g}
            return dict(prefijo=pre, nombre=pre.upper(), ancho_dir=g["awaddr"]["ancho"], senales={k: g[k]["nombre"] for k in g}, propios=nombres)
    return None


WB_SENALES = ("adr_i", "dat_i", "dat_o", "we_i", "sel_i", "stb_i", "cyc_i", "ack_o", "err_o", "clk_i", "rst_i")
WB_IMPRESCINDIBLES = {"adr_i", "dat_i", "dat_o", "we_i", "stb_i", "cyc_i", "ack_o"}


def interfaz_wb(puertos):
    """Busca un esclavo Wishbone para el bus externo (XBUS) del NEORV32: wb_adr_i, wb_dat_i, wb_dat_o, wb_we_i, wb_stb_i,
    wb_cyc_i y wb_ack_o (wb_sel_i, wb_err_o, wb_clk_i y wb_rst_i, si están). El prefijo es el nombre de la interfaz."""
    grupos = {}
    for p in puertos:
        m = re.fullmatch(rf"(\w+?)_({'|'.join(WB_SENALES)})", p["nombre"], re.I)
        if m:
            grupos.setdefault(m[1].lower(), {})[m[2].lower()] = p
    for pre, g in sorted(grupos.items(), key=lambda x: (x[0] != "wb", x[0])):
        if WB_IMPRESCINDIBLES <= set(g):
            if g["dat_i"]["ancho"] != 32 or g["dat_o"]["ancho"] != 32:
                raise ErrorVHDL(f"La interfaz Wishbone {pre.upper()} tiene datos de {g['dat_i']['ancho']} bits; el bus del NEORV32 es de 32 bits")
            if g["adr_i"]["ancho"] > 16:
                raise ErrorVHDL(f"La interfaz Wishbone {pre.upper()} usa {g['adr_i']['ancho']} bits de dirección; el máximo es 16 (64 KB)")
            if "sel_i" in g and g["sel_i"]["ancho"] != 4:
                raise ErrorVHDL(f"{g['sel_i']['nombre']} tiene que ser de 4 bits (un bit por byte)")
            for k in ("we_i", "stb_i", "cyc_i", "ack_o", "err_o", "clk_i", "rst_i"):
                if k in g and g[k]["ancho"] != 1:
                    raise ErrorVHDL(f"{g[k]['nombre']} tiene que ser de 1 bit")
            return dict(prefijo=pre, nombre=pre.upper(), ancho_dir=g["adr_i"]["ancho"], senales={k: g[k]["nombre"] for k in g},
                        propios={g[k]["nombre"].lower() for k in g})
    return None


def nombre_ip(top):
    """Nombre del IP como en Vivado: AXI_ADC_v1_0 -> AXI_ADC."""
    return re.sub(r"_v\d+_\d+$", "", top, flags=re.I)


def interfaz(fuentes, top=None):
    """Interfaz de un componente: entidad superior, AXI y puertos de usuario."""
    sup = superiores(fuentes)
    if top:
        e = entidades(fuentes).get(top.lower())
        if not e:
            raise ErrorVHDL(f"No encuentro la entidad {top} en los ficheros del componente")
    elif not sup:
        raise ErrorVHDL("No encuentro ninguna entidad con puertos que no esté instanciada por otra")
    elif len(sup) == 1:
        e = sup[0]
    else:
        con_axi = [x for x in sup if not x["error"] and interfaz_axi(x["puertos"])]
        if len(con_axi) != 1:
            raise ErrorVHDL("Hay varias entidades superiores (" + ", ".join(x["nombre"] for x in sup) + "); elige cuál es la del componente")
        e = con_axi[0]
    if e["error"]:
        raise e["error"]
    axi = interfaz_axi(e["puertos"])
    wb = None if axi else interfaz_wb(e["puertos"])
    usuario = [p for p in e["puertos"] if not (axi and p["nombre"].lower() in axi["propios"]) and not (wb and p["nombre"].lower() in wb["propios"])]
    for p in usuario:
        if p["dir"] == "inout" and (p["ancho"] != 1 or p["tipo"] != "std_logic"):
            raise ErrorVHDL(f"{e['nombre']}: el puerto {p['nombre']} es inout de {p['ancho']} bits; SiDiLab admite puertos bidireccionales de tipo std_logic (por ejemplo, el SDA del I²C)", e["fichero"], e["linea"])
        if p["ancho"] > 32:
            raise ErrorVHDL(f"{e['nombre']}: el puerto {p['nombre']} tiene {p['ancho']} bits; el máximo es 32", e["fichero"], e["linea"])
    return dict(top=e["nombre"], ip=nombre_ip(e["nombre"]), fichero=e["fichero"], axi=axi, wb=wb, puertos=usuario,
                registros=2 ** (axi["ancho_dir"] - 2) if axi else 0)


def instancia(top, usadas=()):
    """Nombre de la instancia en el block design: AXI_ADC_v1_0 -> AXI_ADC_0."""
    base, n = nombre_ip(top), 0
    while f"{base}_{n}".lower() in {u.lower() for u in usadas}:
        n += 1
    return f"{base}_{n}"


def _clk_wiz(nom, ports, fin_mhz):
    """Modelo del Clocking Wizard con los puertos que declara el alumno: clk_out1 a 25 MHz (divisor entero del reloj de entrada),
    las demás clk_outN iguales al reloj de entrada, y locked a 1 tras 16 ciclos sin reset."""
    ent, sal = [], []
    for d in _trozos(ports):
        nombres, _, resto = d.partition(":")
        for n in nombres.split(","):
            (ent if re.match(r"\s*in\b", resto, re.I) else sal).append(n.strip())
    clk = next((n for n in ent if re.fullmatch(r"clk_in1|clk_in|clk\w*", n, re.I)), ent[0] if ent else None)
    rst = next((n for n in ent if re.fullmatch(r"resetn?|rst_?n?", n, re.I)), None)
    activo = "'0'" if rst and rst.lower().endswith("n") else "'1'"
    div = max(2, round(fin_mhz / 25))
    cuerpo = ""
    for n in sal:
        if re.fullmatch(r"clk_out1", n, re.I):
            cuerpo += f"  {n} <= '1' when div_n < {div // 2} else '0';\n"
        elif re.fullmatch(r"clk_out\d+", n, re.I):
            cuerpo += f"  {n} <= {clk};\n"
        elif re.fullmatch(r"locked", n, re.I):
            cuerpo += f"  {n} <= '1' when cuenta = 15 else '0';\n"
        else:
            cuerpo += f"  {n} <= '0';\n"
    return (f"-- Modelo de {nom} (Clocking Wizard de Xilinx) generado por SiDiLab: clk_out1 = reloj de entrada / {div} (25 MHz con {fin_mhz:g} MHz);\n"
            f"-- el resto de clk_outN, el reloj de entrada; locked a 1 tras 16 ciclos.\nlibrary ieee;\nuse ieee.std_logic_1164.all;\n\n"
            f"entity {nom} is\n  port ({ports});\nend entity;\n\narchitecture modelo of {nom} is\n"
            f"  signal div_n : integer range 0 to {div - 1} := 0;\n  signal cuenta : integer range 0 to 15 := 0;\nbegin\n"
            f"  process ({clk}) begin\n    if rising_edge({clk}) then\n      if div_n = {div - 1} then div_n <= 0; else div_n <= div_n + 1; end if;\n"
            + (f"      if {rst} = {activo} then cuenta <= 0;\n      elsif cuenta /= 15 then cuenta <= cuenta + 1; end if;\n" if rst else "      if cuenta /= 15 then cuenta <= cuenta + 1; end if;\n")
            + f"    end if;\n  end process;\n{cuerpo}end architecture;\n")


def sustitutos(fuentes, fin_mhz=125):
    """Entidades para las IP de SUSTITUIBLES instanciadas como componentes (vacías, o el modelo del Clocking Wizard). Devuelve {fichero: texto}."""
    ents, r = entidades(fuentes), {}
    for k, (f, nom, decl) in componentes_declarados(fuentes).items():
        if k in ents or not SUSTITUIBLES.match(nom):
            continue
        p = re.search(r"\bport\s*\(", decl, re.I)
        ports = _parentesis(decl, p.end() - 1)[0] if p else ""
        g = re.search(r"\bgeneric\s*\(", decl, re.I)
        gens = _parentesis(decl, g.end() - 1)[0] if g else ""
        if CLK_WIZ.match(nom):
            r[f"sidilab_{nom.lower()}.vhd"] = _clk_wiz(nom, ports, fin_mhz); continue
        cuerpo = ""
        for d in _trozos(ports):
            nombres, _, resto = d.partition(":")
            m = re.match(r"\s*out\s+(.*)", resto, re.I | re.S)
            if m:
                cero = "(others => '0')" if "(" in m[1] else "'0'"
                cuerpo += "".join(f"  {n.strip()} <= {cero};\n" for n in nombres.split(","))
        r[f"sidilab_{nom.lower()}.vhd"] = (f"-- Sustituto de {nom} generado por SiDiLab: no hace nada.\n"
                                           f"-- Para ver señales internas, usa el analizador lógico de SiDiLab.\nlibrary ieee;\nuse ieee.std_logic_1164.all;\n\n"
                                           f"entity {nom} is\n" + (f"  generic ({gens});\n" if gens.strip() else "") + (f"  port ({ports});\n" if ports.strip() else "")
                                           + f"end entity;\n\narchitecture vacia of {nom} is\nbegin\n{cuerpo}end architecture;\n")
    return r


ILA = re.compile(r"(system_)?ila(_\w*)?$", re.I)


def _comas(t):
    """Divide por ',' fuera de paréntesis."""
    r, n, a = [], 0, 0
    for j, c in enumerate(t):
        n += {"(": 1, ")": -1}.get(c, 0)
        if c == "," and n == 0:
            r.append(t[a:j]); a = j + 1
    r.append(t[a:])
    return [x.strip() for x in r if x.strip()]


def sondas_ila(fuentes):
    """{(etiqueta, n): texto} con lo que el alumno conecta a cada probeN de sus instancias de la ILA (etiqueta en minúsculas)."""
    r = {}
    for t in fuentes.values():
        t = _limpia(t)
        for m in re.finditer(r"\b(\w+)\s*:\s*(?:entity\s+\w+\.|component\s+)?(\w+)\s+(?:generic\s+map\s*\(|port\s+map\s*\()", t, re.I):
            if not ILA.match(m[2]):
                continue
            p = re.compile(r"port\s+map\s*\(", re.I).search(t, m.start())
            if not p:
                continue
            try:
                dentro = _parentesis(t, p.end() - 1)[0]
            except ValueError:
                continue
            for a in _comas(dentro):
                fo, _, ac = a.partition("=>")
                q = re.match(r"\s*probe(\d+)", fo, re.I)
                if not q or not ac.strip():
                    continue
                e = " ".join(ac.split())
                while True:      # std_logic_vector(x), unsigned(x)... no aportan nada al nombre
                    w = re.fullmatch(r"(?:std_logic_vector|std_ulogic_vector|unsigned|signed|to_stdlogicvector)\s*\((.*)\)", e, re.I)
                    if not w:
                        break
                    e = w[1].strip()
                n = int(q[1]); k = (m[1].lower(), n)
                r[k] = (r[k] + ", " + e) if k in r and e not in r[k] else e
    return r


def faltan(fuentes):
    """Componentes declarados que no tienen entidad ni sustituto: probablemente IP de Xilinx sin fuentes."""
    ents = entidades(fuentes)
    return [(f, nom) for k, (f, nom, _) in componentes_declarados(sin_bancos(fuentes)).items() if k not in ents and not SUSTITUIBLES.match(nom)]


def envoltorio_timer(ent, ancho=32, dos=True, alto=(True,) * 4, dir_=5):
    """VHDL de un AXI Timer: una entidad con los puertos del IP de Vivado sobre sidilab_axi_timer."""
    v = lambda w: f"std_logic_vector({w - 1} downto 0)"
    axi = [("aclk", "in", 1), ("aresetn", "in", 1), ("awaddr", "in", dir_), ("awvalid", "in", 1), ("awready", "out", 1), ("wdata", "in", 32), ("wstrb", "in", 4), ("wvalid", "in", 1),
           ("wready", "out", 1), ("bresp", "out", 2), ("bvalid", "out", 1), ("bready", "in", 1), ("araddr", "in", dir_), ("arvalid", "in", 1), ("arready", "out", 1),
           ("rdata", "out", 32), ("rresp", "out", 2), ("rvalid", "out", 1), ("rready", "in", 1)]
    pu = [f"    {n:<13} : {d:<3} std_logic" for n, d in (("capturetrig0", "in"), ("capturetrig1", "in"), ("freeze", "in"), ("generateout0", "out"), ("generateout1", "out"), ("pwm0", "out"), ("interrupt", "out"))]
    pu += [f"    s_axi_{n:<7} : {d:<3} {'std_logic' if w == 1 else v(w)}" for n, d, w in axi]
    une = [f"{n} => {n}" for n in ("capturetrig0", "capturetrig1", "freeze", "generateout0", "generateout1", "pwm0", "interrupt")]
    une += [f"s_axi_{n} => s_axi_{n}" + ("(4 downto 0)" if n in ("awaddr", "araddr") else "") for n, _, _ in axi]
    gen = ", ".join([f"ANCHO => {ancho}", f"DOS => {str(bool(dos)).lower()}"] + [f"{n}_ALTO => {str(bool(x)).lower()}" for n, x in zip(("CAP0", "CAP1", "GEN0", "GEN1"), alto)])
    nl = ";\n"
    return f"""-- {ent}: AXI Timer, el IP del catálogo de Vivado. Generado por SiDiLab: no lo cambies.
-- {'Dos temporizadores' if dos else 'Un temporizador'} de {ancho} bits. Se usa desde C con xtmrctr.h; en Vivado, añade el IP AXI Timer en lugar de este fichero.
library ieee;
use ieee.std_logic_1164.all;

entity {ent} is
  port (
{nl.join(pu)}
  );
end entity;

architecture sidilab of {ent} is
begin
  temporizador : entity work.sidilab_axi_timer
    generic map ({gen})
    port map ({(","+chr(10)+"              ").join(une)});
end architecture;
"""


def abs_entero(t):
    """GHDL no sintetiza el abs() de integer y Vivado sí: se añade a cada arquitectura que usa abs una función con ese operador.
    Va en la misma línea que «architecture», para no mover las líneas de los errores."""
    if not re.search(r"\babs\b", _limpia(t), re.I) or re.search(r'function\s+"abs"', t, re.I):
        return t
    limpio, r, p = re.sub(r"--[^\n]*", lambda m: " " * len(m[0]), t), [], 0
    for m in re.finditer(r"\barchitecture\s+\w+\s+of\s+\w+\s+is\b", limpio, re.I):
        r += [t[p:m.end()], ' function "abs"(sidilab_x : integer) return integer is begin if sidilab_x < 0 then return -sidilab_x; end if; return sidilab_x; end function;']
        p = m.end()
    return "".join(r) + t[p:]


def _unidades(t):
    """Entidades y paquetes que se declaran en un fichero."""
    return re.findall(r"\b(entity|package)\s+(?!body\b)(\w+)\s+is\b", _limpia(t), re.I)


def renombra(fs, usados):
    """Cambia en los ficheros de un componente los nombres de fichero, entidad y paquete que ya usa otro componente.
    En Vivado cada IP se compila en su biblioteca y pueden repetirse; en SiDiLab todo va a work.
    usados: nombres en minúsculas (de fichero y de unidad), que se amplía. Devuelve (ficheros, {antiguo: nuevo})."""
    cambia, palabras = {}, {x.lower() for t in fs.values() for x in re.findall(r"\w+", t)}    # una etiqueta o señal puede llamarse ya X_2
    def libre(n, resto=""):
        k = 2
        while f"{n}_{k}{resto}".lower() in usados or f"{n}_{k}".lower() in palabras:
            k += 1
        return f"{n}_{k}{resto}"
    unid = {}
    for t in fs.values():
        for q, n in _unidades(t):
            unid.setdefault(n.lower(), (q.lower(), n))
    for k, (q, n) in unid.items():
        if k in usados:
            v = cambia[n] = libre(n); N = re.escape(n)
            pats = [r"\b()" + N + r"\b"] if q == "package" else [
                r"(\bentity\s+)" + N + r"(?=\s+is\b)", r"(\bend\s+entity\s+)" + N + r"\b", r"(\bof\s+)" + N + r"(?=\s+is\b)", r"(\bwork\s*\.\s*)" + N + r"\b",
                r"(\bcomponent\s+)" + N + r"\b", r"(:\s*)" + N + r"(?=\s+(?:generic|port)\s+map\b)"]
            for f, t in fs.items():
                if q == "entity":    # «end X;» solo si cierra la entidad: una arquitectura puede llamarse igual
                    t = re.sub(r"(\bentity\s+" + N + r"\s+is\b(?:(?!\bend\b).)*\bend\s+)" + N + r"\b", lambda m: m[1] + v, t, flags=re.I | re.S)
                for pat in pats:
                    t = re.sub(pat, lambda m: m[1] + v, t, flags=re.I)
                fs = {**fs, f: t}
    r = {}
    for f, t in fs.items():
        if f.lower() in usados:
            b, e = f.rsplit(".", 1); cambia[f] = f = libre(b, "." + e)
        r[f] = t
    usados |= {f.lower() for f in r} | {n.lower() for t in r.values() for _, n in _unidades(t)}
    return r, cambia


def driver(ip, interfaz_nombre, registros):
    """Driver como el que genera Vivado 2019.2 para un IP AXI4-Lite propio: {fichero: texto}.
    Vivado escribe el nombre del IP en mayúsculas en las macros y en SelfTest (comprobado en 19 proyectos reales)."""
    I, S = ip.upper(), interfaz_nombre.upper()
    h = [f"#ifndef {I}_H", f"#define {I}_H", "", "/****************** Include Files ********************/",
         '#include "xil_types.h"', '#include "xstatus.h"', '#include "xil_io.h"', ""]
    h += [f"#define {I}_{S}_SLV_REG{n}_OFFSET {4 * n}" for n in range(registros)]
    h += ["", "/**************************** Type Definitions *****************************/",
          "/**", f" * Write a value to a {ip} register. A 32 bit write is performed.",
          " * If the component is implemented in a smaller width, only the least",
          " * significant data is written.", " *",
          f" * @param   BaseAddress is the base address of the {ip}device.",
          " * @param   RegOffset is the register offset from the base to write to.",
          " * @param   Data is the data written to the register.", " *", " * @return  None.", " */",
          f"#define {I}_mWriteReg(BaseAddress, RegOffset, Data) \\", "  \tXil_Out32((BaseAddress) + (RegOffset), (u32)(Data))", "",
          "/**", f" * Read a value from a {ip} register. A 32 bit read is performed.", " *",
          f" * @param   BaseAddress is the base address of the {ip} device.",
          " * @param   RegOffset is the register offset from the base to write to.", " *",
          " * @return  Data is the data from the register.", " */",
          f"#define {I}_mReadReg(BaseAddress, RegOffset) \\", "    Xil_In32((BaseAddress) + (RegOffset))", "",
          *(["/* Los mismos nombres sin pasar a mayúsculas, como los escribía SiDiLab hasta la V1.364. En Vitis no existen. */",
             *(f"#define {ip}_{S}_SLV_REG{n}_OFFSET {I}_{S}_SLV_REG{n}_OFFSET" for n in range(registros)),
             *(f"#define {ip}_{x} {I}_{x}" for x in ("mWriteReg", "mReadReg", "Reg_SelfTest")), ""] if ip != I else []),
          "/************************** Function Prototypes ****************************/",
          f"XStatus {I}_Reg_SelfTest(void * baseaddr_p);", "", f"#endif // {I}_H", ""]
    c = [f'#include "{ip}.h"', '#include "xil_printf.h"', "",
         "/* Prueba de registros como la del driver de Vivado: escribe y vuelve a leer cada registro. */",
         f"XStatus {I}_Reg_SelfTest(void * baseaddr_p)", "{", "\tu32 baseaddr = (u32) baseaddr_p;", "\tint i;", "",
         '\txil_printf("******************************\\n\\r");', f'\txil_printf("* User Peripheral Self Test\\n\\r");',
         '\txil_printf("******************************\\n\\n\\r");', '\txil_printf("User logic slave module test...\\n\\r");', "",
         f"\tfor (i = 0; i < {registros * 4}; i += 4) {{", f"\t\t{I}_mWriteReg(baseaddr, i, i + 1);", "\t}",
         f"\tfor (i = 0; i < {registros * 4}; i += 4) {{", f"\t\tif ({I}_mReadReg(baseaddr, i) != (u32)(i + 1)) {{",
         '\t\t\txil_printf("   - slave register %d write/read failed\\n\\r", i / 4);', "\t\t\treturn XST_FAILURE;", "\t\t}", "\t}",
         '\txil_printf("   - slave register write/read passed\\n\\n\\r");', "", "\treturn XST_SUCCESS;", "}", ""]
    return {f"{ip}.h": "\n".join(h), f"{ip}.c": f'\n\n/***************************** Include Files *******************************/\n#include "{ip}.h"\n\n'
            "/************************** Function Definitions ***************************/\n", f"{ip}_selftest.c": "\n".join(c)}


# ---------------------------------------------------------------- Asistente «Nuevo componente»
PALABRAS_VHDL = set("""abs access after alias all and architecture array assert attribute begin block body buffer bus case component configuration
constant disconnect downto else elsif end entity exit file for function generate generic group guarded if impure in inertial inout is label
library linkage literal loop map mod nand new next nor not null of on open or others out package port postponed procedure process pure range
record register reject rem report return rol ror select severity signal shared sla sll sra srl subtype then to transport type unaffected units
until use variable wait when while with xnor xor std_logic std_logic_vector integer natural positive boolean bit""".split())
NOMBRE_VHDL = re.compile(r"[A-Za-z](?:_?[A-Za-z0-9])*")
REGISTROS = (4, 8, 16, 32, 64, 128, 256, 512)    # como el asistente de Vivado (Create and Package New IP)


def _valida(nombre, que):
    if not NOMBRE_VHDL.fullmatch(nombre or "") or len(nombre) > 40:
        raise ErrorVHDL(f"{que} «{nombre}» no vale: empieza por letra y usa letras, números y _ (sin dos _ seguidos ni _ al final)")
    if nombre.lower() in PALABRAS_VHDL:
        raise ErrorVHDL(f"{que} «{nombre}» es una palabra reservada de VHDL; usa otro")


def _puertos_usuario(puertos, prohibidos=()):
    r, vistos = [], {p.lower() for p in prohibidos}
    if len(puertos) > 32:
        raise ErrorVHDL("Como mucho 32 puertos")
    for p in puertos:
        n, d, w = str(p[0]).strip(), str(p[1]), int(p[2])
        _valida(n, "El puerto")
        if d not in ("in", "out", "inout"):
            raise ErrorVHDL(f"{n}: la dirección es in, out o inout")
        if d == "inout" and int(p[2]) != 1:
            raise ErrorVHDL(f"{n}: los puertos inout son de 1 bit (std_logic)")
        if not 1 <= w <= 32:
            raise ErrorVHDL(f"{n}: el ancho va de 1 a 32 bits")
        if n.lower() in vistos or re.match(r"s\d*_axi_", n, re.I):
            raise ErrorVHDL(f"Hay dos puertos llamados {n} (o choca con los de la interfaz AXI)")
        vistos.add(n.lower()); r.append((n, d, w))
    return r


def _tipo(w):
    return "std_logic" if w == 1 else f"std_logic_vector({w - 1} downto 0)"


def plantilla(nombre, axi=True, registros=4, puertos=()):
    """Ficheros VHDL de un componente nuevo: {fichero: texto} y la entidad superior.
    Con AXI, la misma estructura que crea Vivado 2019.2 con «Create and Package New IP» (AXI4-Lite esclavo)."""
    _valida(nombre, "El nombre")
    us = _puertos_usuario(puertos)
    if not axi:
        if not us:
            raise ErrorVHDL("Un componente sin AXI necesita al menos un puerto")
        cab = ["library ieee;", "use ieee.std_logic_1164.all;", "use ieee.numeric_std.all;", "", f"entity {nombre} is", "  port ("]
        cab.append(";\n".join(f"    {n:<12}: {d:<6}{_tipo(w)}" for n, d, w in us))
        cuerpo = ["  );", f"end {nombre};", "", f"architecture rtl of {nombre} is", "", "begin", "",
                  "  -- Escribe aquí tu diseño. Mientras tanto las salidas valen 0.",
                  *(f"  {n} <= {chr(39) + '0' + chr(39) if w == 1 else '(others => ' + chr(39) + '0' + chr(39) + ')'};" for n, d, w in us if d == "out"),
                  *(f"  {n} <= 'Z';   -- suelta la línea (pull-up); para tirar a 0: {n} <= '0' when ... else 'Z';" for n, d, w in us if d == "inout"),
                  "", "end rtl;", ""]
        return {f"{nombre}.vhd": "\n".join(cab + cuerpo)}, nombre
    if registros not in REGISTROS:
        raise ErrorVHDL(f"El número de registros es uno de {', '.join(map(str, REGISTROS))}")
    us = _puertos_usuario(puertos, ("s00_axi_aclk",))
    aw = (registros - 1).bit_length() + 2
    top, sub, Q = f"{nombre}_v1_0", f"{nombre}_v1_0_S00_AXI", chr(39)
    up = "".join(f"\t\t{n}\t: {d} {_tipo(w)};\n" for n, d, w in us)
    # --- esclavo AXI4-Lite (S00_AXI)
    regs = [f"slv_reg{i}" for i in range(registros)]
    ob = aw - 3
    bits = lambda i: format(i, f"0{ob + 1}b")
    esc = "".join(f"""\t          when b"{bits(i)}" =>
\t            for byte_index in 0 to (C_S_AXI_DATA_WIDTH/8-1) loop
\t              if ( S_AXI_WSTRB(byte_index) = '1' ) then
\t                -- Respective byte enables are asserted as per write strobes
\t                -- slave registor {i}
\t                {r}(byte_index*8+7 downto byte_index*8) <= S_AXI_WDATA(byte_index*8+7 downto byte_index*8);
\t              end if;
\t            end loop;
""" for i, r in enumerate(regs))
    resto = "".join(f"\t            {r} <= {r};\n" for r in regs)
    lee = "".join(f'\t      when b"{bits(i)}" =>\n\t        reg_data_out <= {r};\n' for i, r in enumerate(regs))
    cero = "".join(f"\t      {r} <= (others => '0');\n" for r in regs)
    salidas = "".join(f"\t{n} <= {Q}0{Q};\n" if w == 1 else f"\t{n} <= (others => {Q}0{Q});\n" for n, d, w in us if d == "out")
    s00 = f"""library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity {sub} is
\tgeneric (
\t\t-- Users to add parameters here

\t\t-- User parameters ends
\t\t-- Do not modify the parameters beyond this line

\t\t-- Width of S_AXI data bus
\t\tC_S_AXI_DATA_WIDTH\t: integer\t:= 32;
\t\t-- Width of S_AXI address bus
\t\tC_S_AXI_ADDR_WIDTH\t: integer\t:= {aw}
\t);
\tport (
\t\t-- Users to add ports here
{up}
\t\t-- User ports ends
\t\t-- Do not modify the ports beyond this line

\t\t-- Global Clock Signal
\t\tS_AXI_ACLK\t: in std_logic;
\t\t-- Global Reset Signal. This Signal is Active LOW
\t\tS_AXI_ARESETN\t: in std_logic;
\t\t-- Write address (issued by master, acceped by Slave)
\t\tS_AXI_AWADDR\t: in std_logic_vector(C_S_AXI_ADDR_WIDTH-1 downto 0);
\t\t-- Write channel Protection type.
\t\tS_AXI_AWPROT\t: in std_logic_vector(2 downto 0);
\t\t-- Write address valid.
\t\tS_AXI_AWVALID\t: in std_logic;
\t\t-- Write address ready.
\t\tS_AXI_AWREADY\t: out std_logic;
\t\t-- Write data (issued by master, acceped by Slave)
\t\tS_AXI_WDATA\t: in std_logic_vector(C_S_AXI_DATA_WIDTH-1 downto 0);
\t\t-- Write strobes.
\t\tS_AXI_WSTRB\t: in std_logic_vector((C_S_AXI_DATA_WIDTH/8)-1 downto 0);
\t\t-- Write valid.
\t\tS_AXI_WVALID\t: in std_logic;
\t\t-- Write ready.
\t\tS_AXI_WREADY\t: out std_logic;
\t\t-- Write response.
\t\tS_AXI_BRESP\t: out std_logic_vector(1 downto 0);
\t\t-- Write response valid.
\t\tS_AXI_BVALID\t: out std_logic;
\t\t-- Response ready.
\t\tS_AXI_BREADY\t: in std_logic;
\t\t-- Read address (issued by master, acceped by Slave)
\t\tS_AXI_ARADDR\t: in std_logic_vector(C_S_AXI_ADDR_WIDTH-1 downto 0);
\t\t-- Protection type.
\t\tS_AXI_ARPROT\t: in std_logic_vector(2 downto 0);
\t\t-- Read address valid.
\t\tS_AXI_ARVALID\t: in std_logic;
\t\t-- Read address ready.
\t\tS_AXI_ARREADY\t: out std_logic;
\t\t-- Read data (issued by slave)
\t\tS_AXI_RDATA\t: out std_logic_vector(C_S_AXI_DATA_WIDTH-1 downto 0);
\t\t-- Read response.
\t\tS_AXI_RRESP\t: out std_logic_vector(1 downto 0);
\t\t-- Read valid.
\t\tS_AXI_RVALID\t: out std_logic;
\t\t-- Read ready.
\t\tS_AXI_RREADY\t: in std_logic
\t);
end {sub};

architecture arch_imp of {sub} is

\t-- AXI4LITE signals
\tsignal axi_awaddr\t: std_logic_vector(C_S_AXI_ADDR_WIDTH-1 downto 0);
\tsignal axi_awready\t: std_logic;
\tsignal axi_wready\t: std_logic;
\tsignal axi_bresp\t: std_logic_vector(1 downto 0);
\tsignal axi_bvalid\t: std_logic;
\tsignal axi_araddr\t: std_logic_vector(C_S_AXI_ADDR_WIDTH-1 downto 0);
\tsignal axi_arready\t: std_logic;
\tsignal axi_rdata\t: std_logic_vector(C_S_AXI_DATA_WIDTH-1 downto 0);
\tsignal axi_rresp\t: std_logic_vector(1 downto 0);
\tsignal axi_rvalid\t: std_logic;

\t-- ADDR_LSB is used for addressing 32/64 bit registers/memories
\t-- ADDR_LSB = 2 for 32 bits (n downto 2)
\tconstant ADDR_LSB  : integer := (C_S_AXI_DATA_WIDTH/32)+ 1;
\tconstant OPT_MEM_ADDR_BITS : integer := {ob};
\t------------------------------------------------
\t---- Signals for user logic register space example
\t--------------------------------------------------
\t---- Number of Slave Registers {registros}
""" + "".join(f"\tsignal {r}\t:std_logic_vector(C_S_AXI_DATA_WIDTH-1 downto 0);\n" for r in regs) + f"""\tsignal slv_reg_rden\t: std_logic;
\tsignal slv_reg_wren\t: std_logic;
\tsignal reg_data_out\t:std_logic_vector(C_S_AXI_DATA_WIDTH-1 downto 0);
\tsignal aw_en\t: std_logic;

begin
\t-- I/O Connections assignments

\tS_AXI_AWREADY\t<= axi_awready;
\tS_AXI_WREADY\t<= axi_wready;
\tS_AXI_BRESP\t<= axi_bresp;
\tS_AXI_BVALID\t<= axi_bvalid;
\tS_AXI_ARREADY\t<= axi_arready;
\tS_AXI_RDATA\t<= axi_rdata;
\tS_AXI_RRESP\t<= axi_rresp;
\tS_AXI_RVALID\t<= axi_rvalid;
\t-- axi_awready is asserted for one S_AXI_ACLK clock cycle when both
\t-- S_AXI_AWVALID and S_AXI_WVALID are asserted.

\tprocess (S_AXI_ACLK)
\tbegin
\t  if rising_edge(S_AXI_ACLK) then
\t    if S_AXI_ARESETN = '0' then
\t      axi_awready <= '0';
\t      aw_en <= '1';
\t    else
\t      if (axi_awready = '0' and S_AXI_AWVALID = '1' and S_AXI_WVALID = '1' and aw_en = '1') then
\t        -- slave is ready to accept write address when
\t        -- there is a valid write address and write data
\t        -- on the write address and data bus.
\t        axi_awready <= '1';
\t        aw_en <= '0';
\t        elsif (S_AXI_BREADY = '1' and axi_bvalid = '1') then
\t            aw_en <= '1';
\t            axi_awready <= '0';
\t      else
\t        axi_awready <= '0';
\t      end if;
\t    end if;
\t  end if;
\tend process;

\t-- Implement axi_awaddr latching
\t-- This process is used to latch the address when both
\t-- S_AXI_AWVALID and S_AXI_WVALID are valid.

\tprocess (S_AXI_ACLK)
\tbegin
\t  if rising_edge(S_AXI_ACLK) then
\t    if S_AXI_ARESETN = '0' then
\t      axi_awaddr <= (others => '0');
\t    else
\t      if (axi_awready = '0' and S_AXI_AWVALID = '1' and S_AXI_WVALID = '1' and aw_en = '1') then
\t        -- Write Address latching
\t        axi_awaddr <= S_AXI_AWADDR;
\t      end if;
\t    end if;
\t  end if;
\tend process;

\t-- Implement axi_wready generation
\t-- axi_wready is asserted for one S_AXI_ACLK clock cycle when both
\t-- S_AXI_AWVALID and S_AXI_WVALID are asserted. axi_wready is
\t-- de-asserted when reset is low.

\tprocess (S_AXI_ACLK)
\tbegin
\t  if rising_edge(S_AXI_ACLK) then
\t    if S_AXI_ARESETN = '0' then
\t      axi_wready <= '0';
\t    else
\t      if (axi_wready = '0' and S_AXI_WVALID = '1' and S_AXI_AWVALID = '1' and aw_en = '1') then
\t          -- slave is ready to accept write data when
\t          -- there is a valid write address and write data
\t          -- on the write address and data bus.
\t          axi_wready <= '1';
\t      else
\t        axi_wready <= '0';
\t      end if;
\t    end if;
\t  end if;
\tend process;

\t-- Implement memory mapped register select and write logic generation
\t-- The write data is accepted and written to memory mapped registers when
\t-- axi_awready, S_AXI_WVALID, axi_wready and S_AXI_WVALID are asserted. Write strobes are used to
\t-- select byte enables of slave registers while writing.
\t-- These registers are cleared when reset (active low) is applied.
\t-- Slave register write enable is asserted when valid address and data are available
\t-- and the slave is ready to accept the write address and write data.
\tslv_reg_wren <= axi_wready and S_AXI_WVALID and axi_awready and S_AXI_AWVALID ;

\tprocess (S_AXI_ACLK)
\tvariable loc_addr :std_logic_vector(OPT_MEM_ADDR_BITS downto 0);
\tbegin
\t  if rising_edge(S_AXI_ACLK) then
\t    if S_AXI_ARESETN = '0' then
{cero}\t    else
\t      loc_addr := axi_awaddr(ADDR_LSB + OPT_MEM_ADDR_BITS downto ADDR_LSB);
\t      if (slv_reg_wren = '1') then
\t        case loc_addr is
{esc}\t          when others =>
{resto}\t        end case;
\t      end if;
\t    end if;
\t  end if;
\tend process;

\t-- Implement write response logic generation
\t-- The write response and response valid signals are asserted by the slave
\t-- when axi_wready, S_AXI_WVALID, axi_wready and S_AXI_WVALID are asserted.
\t-- This marks the acceptance of address and indicates the status of
\t-- write transaction.

\tprocess (S_AXI_ACLK)
\tbegin
\t  if rising_edge(S_AXI_ACLK) then
\t    if S_AXI_ARESETN = '0' then
\t      axi_bvalid  <= '0';
\t      axi_bresp   <= "00"; --need to work more on the responses
\t    else
\t      if (axi_awready = '1' and S_AXI_AWVALID = '1' and axi_wready = '1' and S_AXI_WVALID = '1' and axi_bvalid = '0'  ) then
\t        axi_bvalid <= '1';
\t        axi_bresp  <= "00";
\t      elsif (S_AXI_BREADY = '1' and axi_bvalid = '1') then   --check if bready is asserted while bvalid is high)
\t        axi_bvalid <= '0';                                 -- (there is a possibility that bready is always asserted high)
\t      end if;
\t    end if;
\t  end if;
\tend process;

\t-- Implement axi_arready generation
\t-- axi_arready is asserted for one S_AXI_ACLK clock cycle when
\t-- S_AXI_ARVALID is asserted. axi_awready is
\t-- de-asserted when reset (active low) is asserted.
\t-- The read address is also latched when S_AXI_ARVALID is
\t-- asserted. axi_araddr is reset to zero on reset assertion.

\tprocess (S_AXI_ACLK)
\tbegin
\t  if rising_edge(S_AXI_ACLK) then
\t    if S_AXI_ARESETN = '0' then
\t      axi_arready <= '0';
\t      axi_araddr  <= (others => '1');
\t    else
\t      if (axi_arready = '0' and S_AXI_ARVALID = '1') then
\t        -- indicates that the slave has acceped the valid read address
\t        axi_arready <= '1';
\t        -- Read Address latching
\t        axi_araddr  <= S_AXI_ARADDR;
\t      else
\t        axi_arready <= '0';
\t      end if;
\t    end if;
\t  end if;
\tend process;

\t-- Implement axi_arvalid generation
\t-- axi_rvalid is asserted for one S_AXI_ACLK clock cycle when both
\t-- S_AXI_ARVALID and axi_arready are asserted. The slave registers
\t-- data are available on the axi_rdata bus at this instance. The
\t-- assertion of axi_rvalid marks the validity of read data on the
\t-- bus and axi_rresp indicates the status of read transaction.axi_rvalid
\t-- is deasserted on reset (active low). axi_rresp and axi_rdata are
\t-- cleared to zero on reset (active low).
\tprocess (S_AXI_ACLK)
\tbegin
\t  if rising_edge(S_AXI_ACLK) then
\t    if S_AXI_ARESETN = '0' then
\t      axi_rvalid <= '0';
\t      axi_rresp  <= "00";
\t    else
\t      if (axi_arready = '1' and S_AXI_ARVALID = '1' and axi_rvalid = '0') then
\t        -- Valid read data is available at the read data bus
\t        axi_rvalid <= '1';
\t        axi_rresp  <= "00"; -- 'OKAY' response
\t      elsif (axi_rvalid = '1' and S_AXI_RREADY = '1') then
\t        -- Read data is accepted by the master
\t        axi_rvalid <= '0';
\t      end if;
\t    end if;
\t  end if;
\tend process;

\t-- Implement memory mapped register select and read logic generation
\t-- Slave register read enable is asserted when valid address is available
\t-- and the slave is ready to accept the read address.
\tslv_reg_rden <= axi_arready and S_AXI_ARVALID and (not axi_rvalid) ;

\tprocess ({", ".join(regs)}, axi_araddr, S_AXI_ARESETN, slv_reg_rden)
\tvariable loc_addr :std_logic_vector(OPT_MEM_ADDR_BITS downto 0);
\tbegin
\t    -- Address decoding for reading registers
\t    loc_addr := axi_araddr(ADDR_LSB + OPT_MEM_ADDR_BITS downto ADDR_LSB);
\t    case loc_addr is
{lee}\t      when others =>
\t        reg_data_out  <= (others => '0');
\t    end case;
\tend process;

\t-- Output register or memory read data
\tprocess( S_AXI_ACLK ) is
\tbegin
\t  if (rising_edge (S_AXI_ACLK)) then
\t    if ( S_AXI_ARESETN = '0' ) then
\t      axi_rdata  <= (others => '0');
\t    else
\t      if (slv_reg_rden = '1') then
\t        -- When there is a valid read address (S_AXI_ARVALID) with
\t        -- acceptance of read address by the slave (axi_arready),
\t        -- output the read dada
\t        -- Read address mux
\t          axi_rdata <= reg_data_out;     -- register read data
\t      end if;
\t    end if;
\t  end if;
\tend process;


\t-- Add user logic here
\t-- (SiDiLab) Mientras no escribas la lógica, las salidas valen 0.
{salidas}
\t-- User logic ends

end arch_imp;
"""
    # --- nivel superior (<ip>_v1_0)
    upm = "".join(f"\t\t{n}\t=> {n},\n" for n, d, w in us)
    sv = lambda n, d, w=None: f"\t\ts00_axi_{n}\t: {d} {w or 'std_logic'}"
    pv = [("aclk", "in"), ("aresetn", "in"), ("awaddr", "in", "std_logic_vector(C_S00_AXI_ADDR_WIDTH-1 downto 0)"), ("awprot", "in", "std_logic_vector(2 downto 0)"),
          ("awvalid", "in"), ("awready", "out"), ("wdata", "in", "std_logic_vector(C_S00_AXI_DATA_WIDTH-1 downto 0)"),
          ("wstrb", "in", "std_logic_vector((C_S00_AXI_DATA_WIDTH/8)-1 downto 0)"), ("wvalid", "in"), ("wready", "out"),
          ("bresp", "out", "std_logic_vector(1 downto 0)"), ("bvalid", "out"), ("bready", "in"), ("araddr", "in", "std_logic_vector(C_S00_AXI_ADDR_WIDTH-1 downto 0)"),
          ("arprot", "in", "std_logic_vector(2 downto 0)"), ("arvalid", "in"), ("arready", "out"), ("rdata", "out", "std_logic_vector(C_S00_AXI_DATA_WIDTH-1 downto 0)"),
          ("rresp", "out", "std_logic_vector(1 downto 0)"), ("rvalid", "out"), ("rready", "in")]
    cv = lambda w: (w or "std_logic").replace("C_S00_AXI", "C_S_AXI")
    t = f"""library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity {top} is
\tgeneric (
\t\t-- Users to add parameters here

\t\t-- User parameters ends
\t\t-- Do not modify the parameters beyond this line


\t\t-- Parameters of Axi Slave Bus Interface S00_AXI
\t\tC_S00_AXI_DATA_WIDTH\t: integer\t:= 32;
\t\tC_S00_AXI_ADDR_WIDTH\t: integer\t:= {aw}
\t);
\tport (
\t\t-- Users to add ports here
{up}
\t\t-- User ports ends
\t\t-- Do not modify the ports beyond this line


\t\t-- Ports of Axi Slave Bus Interface S00_AXI
""" + ";\n".join(sv(*x) for x in pv) + f"""
\t);
end {top};

architecture arch_imp of {top} is

\t-- component declaration
\tcomponent {sub} is
\t\tgeneric (
\t\tC_S_AXI_DATA_WIDTH\t: integer\t:= 32;
\t\tC_S_AXI_ADDR_WIDTH\t: integer\t:= {aw}
\t\t);
\t\tport (
{up}""" + ";\n".join(f"\t\tS_AXI_{x[0].upper()}\t: {x[1]} {cv(x[2] if len(x) > 2 else None)}" for x in pv) + f"""
\t\t);
\tend component {sub};

begin

-- Instantiation of Axi Bus Interface S00_AXI
{nombre}_v1_0_S00_AXI_inst : {sub}
\tgeneric map (
\t\tC_S_AXI_DATA_WIDTH\t=> C_S00_AXI_DATA_WIDTH,
\t\tC_S_AXI_ADDR_WIDTH\t=> C_S00_AXI_ADDR_WIDTH
\t)
\tport map (
{upm}""" + ",\n".join(f"\t\tS_AXI_{x[0].upper()}\t=> s00_axi_{x[0]}" for x in pv) + """
\t);

\t-- Add user logic here

\t-- User logic ends

end arch_imp;
"""
    return {f"{top}.vhd": t, f"{sub}.vhd": s00}, top


def reparte(fuentes, tops):
    """Para cada entidad superior, los ficheros que necesita (por las entidades y componentes que instancia)."""
    define = {}
    for f, txt in fuentes.items():
        for m in re.finditer(r"\bentity\s+(\w+)\s+is\b", _limpia(txt), re.I):
            define.setdefault(m[1].lower(), f)
    usa = {f: instanciadas({f: t}) for f, t in fuentes.items()}
    r = {}
    for top in tops:
        pend, vistos = [define.get(top.lower())], set()
        while pend:
            f = pend.pop()
            if not f or f in vistos:
                continue
            vistos.add(f)
            pend += [define.get(u) for u in usa[f]]
            # paquetes que use el fichero (use work.paquete.all)
            for pk in re.findall(r"\buse\s+work\.(\w+)\.", _limpia(fuentes[f]), re.I):
                pend += [g for g, t in fuentes.items() if re.search(rf"\bpackage\s+{pk}\s+is\b", t, re.I)]
        r[top] = sorted(vistos)
    return r
