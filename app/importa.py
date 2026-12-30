"""Importa un proyecto de Vivado en SiDiLab: lo que deja vivado/exportar_sidilab.tcl (un .zip) o los ficheros sueltos.

Con block design, del .hwh del XSA salen los bloques, sus conexiones, las direcciones, las interrupciones, el reloj y
los puertos externos (PLAN, secciones 2 y 3):
  - processing_system7: el procesador de SiDiLab, con la frecuencia de FCLK_CLK0.
  - axi_interconnect, smartconnect, proc_sys_reset, xlconcat y xlconstant: se resuelven y desaparecen.
  - IP propias y module references: componentes propios con su VHDL, su nombre de instancia y su dirección.
  - axi_gpio y axi_timer: un envoltorio generado que instancia el sustituto (sidilab_axi_gpio o sidilab_axi_timer) con la misma configuración.
  - ILA, VIO y System ILA: se quitan. El resto de IP de Xilinx: error con el nombre del bloque.
Sin block design: proyecto solo de PL con la entidad superior del proyecto.

Los ficheros son código no confiable: no se escribe nada en disco y se limitan el tamaño y el número de ficheros.
"""
import base64
import io
import re
import unicodedata
import zipfile
import xml.etree.ElementTree as ET

import componentes as CO
import motor as M

MAX_TOTAL = 30_000_000       # bytes descomprimidos
MAX_XSA = 150_000_000        # un XSA con bitstream y flash; de él solo se usa el .hwh
MAX_FICHEROS = 400
EXT_VALIDAS = (".xsa", ".hdf", ".hwh", ".vhd", ".vhdl", ".v", ".sv", ".xdc", ".c", ".h", ".txt")
PASAN = {"axi_interconnect", "smartconnect", "proc_sys_reset", "xlconcat", "xlconstant", "axi_crossbar", "axi_protocol_converter"}
QUITA = {"ila", "system_ila", "vio"}
NOMBRES_GPIO = {1: "gpio_io", 2: "gpio2_io"}


class Error(Exception):
    pass


def _ruta(n):
    """Ruta relativa limpia (sin unidad, sin .. y sin la carpeta sidilab_exportado)."""
    p = [x for x in re.split(r"[\\/]+", str(n)) if x not in ("", ".", "..") and not re.fullmatch(r"[A-Za-z]:", x)]
    while p and p[0].lower() in ("sidilab_exportado", "__macosx"):
        p = p[1:]
    return "/".join(p)


def _solo_hwh(n, b):
    """El XSA (o HDF) sin nada más que sus .hwh."""
    try:
        z, o = zipfile.ZipFile(io.BytesIO(b)), io.BytesIO()
        with zipfile.ZipFile(o, "w", zipfile.ZIP_DEFLATED) as s:
            for i in z.infolist():
                if i.filename.lower().endswith(".hwh") and i.file_size < 20_000_000:
                    s.writestr(i.filename, z.read(i))
        return o.getvalue()
    except zipfile.BadZipFile:
        raise Error(f"{n}: no es un XSA válido")


def lee(ficheros):
    """{ruta: bytes} de lo subido, con los .zip abiertos (un nivel). Los XSA y HDF se quedan enteros."""
    r, total = {}, 0

    def mete(n, b):
        nonlocal total
        n = _ruta(n)
        if not n or not n.lower().endswith(EXT_VALIDAS):
            return
        if n.lower().endswith((".xsa", ".hdf")):   # puede llevar dentro el bitstream y la memoria flash (decenas de MB): solo interesa el .hwh
            b = _solo_hwh(n, b)
        total += len(b)
        if total > MAX_TOTAL or len(r) >= MAX_FICHEROS:
            raise Error("El proyecto es demasiado grande para importarlo (más de 30 MB o 400 ficheros). Sube solo lo que deja exportar_sidilab.tcl.")
        r[n] = b
    for f in ficheros or []:
        if not isinstance(f, dict) or not isinstance(f.get("nombre"), str) or not isinstance(f.get("datos"), str):
            raise Error("Ficheros no válidos")
        try:
            b = base64.b64decode(f["datos"], validate=True)
        except ValueError:
            raise Error(f"{f['nombre']}: no se ha podido leer")
        if f["nombre"].lower().endswith(".zip"):
            try:
                z = zipfile.ZipFile(io.BytesIO(b))
                for i in z.infolist():
                    if i.is_dir():
                        continue
                    if i.file_size > (MAX_XSA if i.filename.lower().endswith((".xsa", ".hdf")) else MAX_TOTAL):
                        raise Error(f"{i.filename}: demasiado grande")
                    mete(i.filename, z.read(i))
            except zipfile.BadZipFile:
                raise Error(f"{f['nombre']}: no es un .zip válido")
        else:
            mete(f["nombre"], b)
    return r


def _hwh(fs):
    """Texto del .hwh: suelto o dentro del XSA (o el HDF de Vivado 2019.1 y anteriores)."""
    for n, b in fs.items():
        if n.lower().endswith(".hwh"):
            return b.decode("utf-8", "replace")
    for n, b in fs.items():
        if n.lower().endswith((".xsa", ".hdf")):
            try:
                z = zipfile.ZipFile(io.BytesIO(b))
            except zipfile.BadZipFile:
                raise Error(f"{n}: no es un XSA válido")
            hs = [i for i in z.infolist() if i.filename.lower().endswith(".hwh") and i.file_size < 20_000_000]
            if not hs:
                raise Error(f"{n}: no lleva el .hwh del block design. Vuelve a exportarlo con exportar_sidilab.tcl.")
            # el del block design principal es el más grande (los demás son de IP con su propio block design)
            return z.read(max(hs, key=lambda i: i.file_size)).decode("utf-8", "replace")
    return None


def analiza_hwh(txt):
    """Módulos, puertos externos y direcciones del .hwh."""
    try:
        raiz = ET.fromstring(txt)
    except ET.ParseError:
        raise Error("El .hwh del XSA no se puede leer")
    num = lambda x: int(x) if x not in (None, "") else None
    mods = {}
    for m in raiz.iter("MODULE"):
        ps = {}
        for p in (m.find("PORTS") if m.find("PORTS") is not None else []):
            ps[p.get("NAME")] = dict(dir=p.get("DIR"), izq=num(p.get("LEFT")), der=num(p.get("RIGHT")), sig=p.get("SIGIS"), frec=p.get("CLKFREQUENCY"),
                                     con=[(c.get("INSTANCE"), c.get("PORT")) for c in p.iter("CONNECTION")])
        par = {x.get("NAME"): x.get("VALUE") for x in (m.find("PARAMETERS") if m.find("PARAMETERS") is not None else [])}
        bus = {b.get("NAME"): dict(tipo=b.get("TYPE"), red=b.get("BUSNAME")) for b in (m.find("BUSINTERFACES") if m.find("BUSINTERFACES") is not None else [])}
        mem = {r.get("INSTANCE"): (int(r.get("BASEVALUE"), 0), r.get("SLAVEBUSINTERFACE")) for r in m.iter("MEMRANGE") if r.get("BASEVALUE")}
        mods[m.get("INSTANCE")] = dict(tipo=m.get("MODTYPE"), vlnv=m.get("VLNV") or "", puertos=ps, par=par, bus=bus, mem=mem)
    ext = {}
    for p in (raiz.find("EXTERNALPORTS") if raiz.find("EXTERNALPORTS") is not None else []):
        ext[p.get("NAME")] = dict(dir=p.get("DIR"), izq=num(p.get("LEFT")), der=num(p.get("RIGHT")), con=[(c.get("INSTANCE"), c.get("PORT")) for c in p.iter("CONNECTION")])
    return mods, ext


def _ancho(p):
    return 1 if p["izq"] is None else abs(p["izq"] - p["der"]) + 1


def _par_int(par, n, defecto=0):
    v = par.get(n)
    try:
        return int(v, 0) if isinstance(v, str) else defecto
    except ValueError:
        return defecto


CERRADAS = ("axi_gpio", "axi_timer")      # IP de Xilinx con sustituto en SiDiLab: su VHDL es un envoltorio generado


def _par_bit(par, n):
    """Parámetro std_logic de una IP ('1', 1, "1"...); por defecto, a nivel alto."""
    return "0" not in re.sub(r"^0[xb]", "", str(par.get(n, "1")))


def envoltorio_gpio(inst, m):
    """VHDL de un AXI GPIO del block design: una entidad con sus puertos y genéricos sobre sidilab_axi_gpio."""
    par, P = m["par"], m["puertos"]
    doble = _par_int(par, "C_IS_DUAL") == 1
    irq = _par_int(par, "C_INTERRUPT_PRESENT") == 1
    can = {}
    for c in (1, 2) if doble else (1,):
        sfx = "" if c == 1 else "_2"
        ancho = _par_int(par, "C_GPIO_WIDTH" if c == 1 else "C_GPIO2_WIDTH", 32)
        modo = 1 if _par_int(par, "C_ALL_INPUTS" + sfx) else 2 if _par_int(par, "C_ALL_OUTPUTS" + sfx) else 0
        can[c] = dict(ancho=ancho, modo=modo, dout=_par_int(par, "C_DOUT_DEFAULT" + sfx) & 0xFFFFFFFF, tri=_par_int(par, "C_TRI_DEFAULT" + sfx, 0xFFFFFFFF) & 0xFFFFFFFF)
    aw = _ancho(P["s_axi_awaddr"]) if "s_axi_awaddr" in P else 9
    pu, cuerpo = [], []
    for c, x in can.items():
        n, w, v = NOMBRES_GPIO[c], x["ancho"], f"std_logic_vector({x['ancho'] - 1} downto 0)"
        if x["modo"] == 1:
            pu.append(f"    {n}_i : in  {v};")
            cuerpo.append(f"  e{c}({w - 1} downto 0) <= {n}_i;")
        elif x["modo"] == 2:
            pu.append(f"    {n}_o : out {v};")
            cuerpo += [f"  {n}_o <= s{c}({w - 1} downto 0);", f"  e{c}({w - 1} downto 0) <= (others => '0');"]
        else:          # entradas y salidas según GPIO_TRI: el puerto inout del envoltorio de Vivado (IOBUF)
            pu.append(f"    {n} : inout {v};")
            cuerpo += [f"  e{c}({w - 1} downto 0) <= {n};",
                       f"  t{c}: for k in 0 to {w - 1} generate",
                       f"    {n}(k) <= s{c}(k) when z{c}(k) = '0' else 'Z';",
                       f"  end generate;"]
    if irq:
        pu.append("    ip2intc_irpt : out std_logic;")
    axi = [("s_axi_aclk", "in", 1), ("s_axi_aresetn", "in", 1), ("s_axi_awaddr", "in", aw), ("s_axi_awvalid", "in", 1), ("s_axi_awready", "out", 1),
           ("s_axi_wdata", "in", 32), ("s_axi_wstrb", "in", 4), ("s_axi_wvalid", "in", 1), ("s_axi_wready", "out", 1), ("s_axi_bresp", "out", 2),
           ("s_axi_bvalid", "out", 1), ("s_axi_bready", "in", 1), ("s_axi_araddr", "in", aw), ("s_axi_arvalid", "in", 1), ("s_axi_arready", "out", 1),
           ("s_axi_rdata", "out", 32), ("s_axi_rresp", "out", 2), ("s_axi_rvalid", "out", 1), ("s_axi_rready", "in", 1)]
    for k, (n, d, w) in enumerate(axi):
        pu.append(f"    {n} : {d:<3} {'std_logic' if w == 1 else f'std_logic_vector({w - 1} downto 0)'}{';' if k < len(axi) - 1 else ''}")
    hx = lambda v: f'x"{v:08X}"'
    gen = [f"ANCHO1 => {can[1]['ancho']}", f"MODO1 => {can[1]['modo']}", f"DOUT1 => {hx(can[1]['dout'])}", f"TRI1 => {hx(can[1]['tri'])}", f"DOBLE => {str(doble).lower()}"]
    if doble:
        gen += [f"ANCHO2 => {can[2]['ancho']}", f"MODO2 => {can[2]['modo']}", f"DOUT2 => {hx(can[2]['dout'])}", f"TRI2 => {hx(can[2]['tri'])}"]
    gen.append(f"CON_IRQ => {str(irq).lower()}")
    ad = lambda n: f"{n}(8 downto 0)" if aw >= 9 else f"std_logic_vector(resize(unsigned({n}), 9))"
    txt = f"""-- {inst}: AXI GPIO del block design de Vivado, importado en SiDiLab. Generado: no lo cambies.
-- Configuración de Vivado: {', '.join(f'canal {c}: {x["ancho"]} bits, ' + ('solo entradas' if x['modo'] == 1 else 'solo salidas' if x['modo'] == 2 else 'entradas y salidas') for c, x in can.items())}{', con interrupción' if irq else ''}.
-- La lógica es la del AXI GPIO de SiDiLab (mismos registros que el de Xilinx).
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

entity {inst} is
  port (
{chr(10).join(pu)}
  );
end entity;

architecture importado of {inst} is
  signal e1, s1, z1, e2, s2, z2 : std_logic_vector(31 downto 0);
  signal irq_i : std_logic;
begin
  e1(31 downto {can[1]['ancho']}) <= (others => '0');
{"  e2(31 downto " + str(can[2]['ancho']) + ") <= (others => '0');" if doble else "  e2 <= (others => '0');"}
{chr(10).join(cuerpo)}
{"  ip2intc_irpt <= irq_i;" if irq else ""}
  gpio : entity work.sidilab_axi_gpio
    generic map ({', '.join(gen)})
    port map (gpio_i1 => e1, gpio_o1 => s1, gpio_t1 => z1, gpio_i2 => e2, gpio_o2 => s2, gpio_t2 => z2, irq => irq_i,
              s_axi_aclk => s_axi_aclk, s_axi_aresetn => s_axi_aresetn, s_axi_awaddr => {ad('s_axi_awaddr')}, s_axi_awvalid => s_axi_awvalid,
              s_axi_awready => s_axi_awready, s_axi_wdata => s_axi_wdata, s_axi_wstrb => s_axi_wstrb, s_axi_wvalid => s_axi_wvalid,
              s_axi_wready => s_axi_wready, s_axi_bresp => s_axi_bresp, s_axi_bvalid => s_axi_bvalid, s_axi_bready => s_axi_bready,
              s_axi_araddr => {ad('s_axi_araddr')}, s_axi_arvalid => s_axi_arvalid, s_axi_arready => s_axi_arready, s_axi_rdata => s_axi_rdata,
              s_axi_rresp => s_axi_rresp, s_axi_rvalid => s_axi_rvalid, s_axi_rready => s_axi_rready);
end architecture;
"""
    # puertos de Vivado (gpio_io_i, gpio_io_o, gpio_io_t) -> puerto del envoltorio
    mapa = {}
    for c, x in can.items():
        n = NOMBRES_GPIO[c]
        for s in ("i", "o", "t"):
            mapa[f"{n}_{s}"] = f"{n}_{s}" if x["modo"] else n
    return re.sub(r"\n{3,}", "\n\n", txt), dict(doble=doble, irq=irq), mapa


def _placa(info, hay_ps):
    """Placa del proyecto según la pieza y la placa de Vivado (sidilab.txt)."""
    part, bp = info.get("part", "").lower(), info.get("board_part", "").lower()
    if hay_ps or part.startswith("xc7z"):
        return "zybo"
    if "nexys4ddr" in bp.replace("_", "") or "nexys-a7" in bp or "nexysa7" in bp.replace("-", ""):
        return "nexys4ddr"
    if "nexys4" in bp.replace("_", ""):
        return "nexys4"
    if part.startswith("xc7a100t"):
        return None      # Nexys 4 o Nexys 4 DDR: misma pieza; se queda la que esté elegida
    return None


def _xdc(xdcs, cambia):
    """Une los XDC y cambia los nombres de los puertos externos de Vivado por los de SiDiLab."""
    txt = "\n".join(f"## {n}\n{t}" for n, t in xdcs)
    if not cambia:
        return txt
    pat = re.compile(r"(get_ports\s*(?:\{\s*)?)([A-Za-z_][\w]*)", re.I)
    return pat.sub(lambda m: m[1] + cambia.get(m[2], m[2]), txt)


def importa(q):
    """Proyecto de SiDiLab a partir de los ficheros subidos: dict(ok, proyecto, mensajes)."""
    with M._placa_cerrojo:
        try:
            return _importa(q)
        finally:
            M.usa_placa()


def _importa(q):
    msg = []
    di = lambda nivel, t: msg.append(dict(nivel=nivel, origen="Importar", texto=t))
    try:
        fs = lee((q or {}).get("ficheros"))
        if not fs:
            raise Error("No has subido nada que se pueda importar (.zip de exportar_sidilab.tcl, XSA, VHDL, XDC o C).")
        texto = lambda b: b.decode("utf-8", "replace").replace("\r\n", "\n")
        info = {}
        for n, b in fs.items():
            if n.lower().rsplit("/", 1)[-1] == "sidilab.txt":
                info = dict(l.split(" ", 1) for l in texto(b).splitlines() if " " in l)
        vhd = {n: texto(b) for n, b in fs.items() if n.lower().endswith((".vhd", ".vhdl"))}
        ver = [n for n in fs if n.lower().endswith((".v", ".sv")) and not re.search(r"_wrapper\.s?v$", n, re.I)]
        xdcs = [(n.rsplit("/", 1)[-1], texto(b)) for n, b in fs.items() if n.lower().endswith(".xdc")]
        cs, renombrados = {}, {}
        for n, b in fs.items():
            if n.lower().endswith((".c", ".h")) and not n.lower().startswith(("ip/", "hdl/")):
                b_ = n.rsplit("/", 1)[-1]
                if b_.lower() in ("xparameters.h", "xparameters_ps.h", "xgpio_g.c", "xgpio_sinit.c", "xtmrctr_g.c", "xtmrctr_sinit.c") or re.match(r"ps7_init", b_, re.I):
                    continue
                if not re.fullmatch(r"[A-Za-z]\w{0,60}\.(c|h)", b_, re.A):
                    base_, e_ = b_.rsplit(".", 1)
                    base_ = re.sub(r"\W+", "_", unicodedata.normalize("NFKD", base_).encode("ascii", "ignore").decode()).strip("_")[:50]
                    nuevo = f"{base_ if base_[:1].isalpha() else 'f_' + base_}.{e_.lower()}"
                    di("aviso", f"{b_}: SiDiLab solo admite nombres de fichero con letras, números y _; lo llamo {nuevo}.")
                    renombrados[b_] = nuevo; b_ = nuevo
                if b_ in cs:
                    di("aviso", f"Hay dos ficheros {b_}; uso el de {n}.");
                cs[b_] = texto(b)
        for a, nuevo in renombrados.items():
            cs = {n: re.sub(r'(#\s*include\s*")(?:[^"]*/)?' + re.escape(a) + '"', lambda m: f'{m[1]}{nuevo}"', t) for n, t in cs.items()}
        if ver:
            di("aviso", f"SiDiLab simula VHDL: {', '.join(x.rsplit('/', 1)[-1] for x in ver[:4])}{'…' if len(ver) > 4 else ''} (Verilog) no se importa.")
        hwh = _hwh(fs)
        if hwh:
            pro = _con_block_design(hwh, vhd, xdcs, cs, info, di)
        else:
            pro = _solo_pl(vhd, xdcs, info, q, di)
        return dict(ok=True, proyecto=pro, mensajes=msg)
    except (Error, CO.ErrorVHDL) as e:
        if isinstance(e, CO.ErrorVHDL):
            msg.append(e.mensaje())
        else:
            di("error", str(e))
        return dict(ok=False, mensajes=msg)


def _vhdl_de(fuentes):
    """Reparte el VHDL por carpetas: {«ip/<tipo>»: {fichero: texto}} y el resto en «»."""
    r = {}
    for n, t in fuentes.items():
        p = n.split("/")
        g = f"ip/{p[1]}" if len(p) > 2 and p[0].lower() == "ip" else ""
        r.setdefault(g, {})[p[-1]] = t
    return r


def _sueltos_de(vhd, tipo):
    """VHDL de una IP cuando no se ha exportado con exportar_sidilab.tcl: todos los ficheros sueltos y, si un nombre se repite en
    varias carpetas, el que está más cerca de la entidad de la IP (<tipo> o <tipo>_v1_0)."""
    sueltos = {n: t for n, t in vhd.items() if not re.match(r"ip/[^/]+/", n, re.I)}
    ancla = next((n for n, t in sueltos.items() if re.search(r"\bentity\s+" + re.escape(tipo) + r"(_v\d+_\d+)?\s+is\b", t, re.I)), "").split("/")[:-1]
    def cerca(n):
        k = 0
        for a, b in zip(ancla, n.split("/")[:-1]):
            if a != b:
                break
            k += 1
        return k
    r, vistas = {}, set()
    for n in sorted(sueltos, key=lambda n: -cerca(n)):       # del más cercano al más lejano: ni ficheros ni entidades repetidos
        b, u = n.rsplit("/", 1)[-1], {x.lower() for _, x in CO._unidades(sueltos[n])}
        if b.lower() in {x.lower() for x in r} or u & vistas:
            continue
        r[b] = sueltos[n]; vistas |= u
    return r


def _componente(fs, nombres, tipo, ip=None):
    """Entidad superior de unos VHDL cuyos puertos son los del bloque (nombres), y su interfaz para el diagrama.
    Con ip (tipo de la IP en Vivado) tiene que tener todos los puertos del bloque: otra entidad del proyecto no vale."""
    suya = lambda t: bool(ip and re.fullmatch(re.escape(ip) + r"(_v\d+_\d+)?", t, re.I))
    sup = [e["nombre"] for e in CO.superiores(fs)]
    sup += [e["nombre"] for e in CO.entidades(fs).values() if suya(e["nombre"]) and e["nombre"] not in sup]
    if not sup:
        raise Error(f"{tipo}: no encuentro ninguna entidad en su VHDL")
    nl = {x.lower() for x in nombres}
    mejor = None
    for t in sup:
        i = M.interfaz(fs, t)
        c = i["componentes"][0] if i.get("ok") and i["componentes"] else None
        if not c or c.get("error"):
            continue
        if not nl:
            return c
        cubre = len(nl & {x[0].lower() for x in c["puertos"]} | (nl & {n.lower() for n in nombres if c["axi"] and n.lower().startswith(c["axi"].lower() + "_")}))
        nota = (cubre, suya(t), -len(c["puertos"]))
        if mejor is None or nota > mejor[0]:
            mejor = (nota, c)
    if ip and nl and (not mejor or mejor[0][0] < len(nl)) and not any(suya(t) for t in sup):
        raise Error(f"{tipo}: falta el VHDL de la IP {ip}. Entre los ficheros no hay ninguna entidad {ip} o {ip}_v1_0 con sus puertos. "
                    "Exporta el proyecto con exportar_sidilab.tcl, que lo incluye, o sube la carpeta hdl de la IP.")
    if not mejor:
        i = M.interfaz(fs, sup[0])
        e = i["componentes"][0].get("error") if i.get("ok") and i["componentes"] else i.get("error")
        raise Error(f"{tipo}: {e['texto']}" if isinstance(e, dict) and "texto" in e else f"{tipo}: su VHDL tiene errores")
    return mejor[1]


def _con_block_design(hwh, vhd, xdcs, cs, info, di):
    mods, ext = analiza_hwh(hwh)
    ps = [i for i, m in mods.items() if m["tipo"] == "processing_system7"]
    if not ps:
        if any(m["tipo"] == "microblaze" for m in mods.values()):
            raise Error("El block design lleva un MicroBlaze: SiDiLab simula el ZYNQ7 de la Zybo, o un proyecto sin procesador.")
        raise Error("El block design no tiene el ZYNQ7 Processing System.")
    ps = ps[0]
    M.usa_placa("zybo")
    P = mods[ps]
    fclk = round(float(P["puertos"].get("FCLK_CLK0", {}).get("frec") or 50e6) / 1e6, 3)
    for k in (1, 2, 3):
        if P["puertos"].get(f"FCLK_CLK{k}", {}).get("con"):
            di("aviso", f"El block design usa FCLK_CLK{k}: SiDiLab solo tiene FCLK_CLK0 ({fclk:g} MHz) y lo que va a FCLK_CLK{k} queda sin reloj.")
    dirs = {i: b for i, (b, _) in P["mem"].items()}
    grupos = _vhdl_de(vhd)
    propios, fuentes, bloques, gpio_map, nombres = {}, {}, ["ps7"], {}, set()
    for inst, m in mods.items():
        t, vl = m["tipo"], m["vlnv"].split(":")
        if inst == ps or t in PASAN:
            continue
        if t in QUITA:
            di("aviso", f"{inst} ({t}): se quita; en SiDiLab usa el analizador lógico y la ILA del banco."); continue
        if not M.NOMBRE_PROPIO.fullmatch(inst) or inst.lower() in M.RESERVADOS:
            raise Error(f"{inst}: SiDiLab no admite ese nombre de bloque. Cámbialo en Vivado (por ejemplo, {inst}_0) y vuelve a exportar.")
        if t == "axi_gpio":
            txt, xg, mapa = envoltorio_gpio(inst, m)
            fs = {f"{inst}.vhd": txt}
            gpio_map[inst] = mapa
        elif t == "axi_timer":
            par = m["par"]
            aw = _ancho(m["puertos"]["s_axi_awaddr"]) if "s_axi_awaddr" in m["puertos"] else 5
            fs = {f"{inst}.vhd": CO.envoltorio_timer(inst, _par_int(par, "C_COUNT_WIDTH", 32), not _par_int(par, "C_ONE_TIMER_ONLY"),
                                                     [_par_bit(par, n) for n in ("C_TRIG0_ASSERT", "C_TRIG1_ASSERT", "C_GEN0_ASSERT", "C_GEN1_ASSERT")], aw)}
            xg = None
        elif vl[:2] == ["xilinx.com", "ip"]:      # las IP que empaqueta el alumno pueden ser xilinx.com:user:...
            raise Error(f"{inst}: la IP de Xilinx {t} no se puede simular en SiDiLab. Quítala del block design o cámbiala por VHDL tuyo.")
        else:
            fs = grupos.get(f"ip/{t}") or _sueltos_de(vhd, t)
            if not fs:
                raise Error(f"{inst}: no encuentro el VHDL de la IP {t}. Exporta con exportar_sidilab.tcl o sube sus ficheros .vhd.")
            xg = None
        c = _componente(fs, list(m["puertos"]), inst, None if t in CERRADAS else t)
        usados = set(fs) if t in CERRADAS else set(c["ficheros"])
        fs, otro = CO.renombra({n: fs[n] for n in sorted(usados)}, nombres)
        if otro:
            c = {**c, "top": next((v for a, v in otro.items() if a.lower() == c["top"].lower()), c["top"])}
            di("info", f"{inst}: otra IP ya tiene ficheros o entidades con el mismo nombre; en SiDiLab se llaman " + ", ".join(f"{a} → {v}" for a, v in list(otro.items())[:6]) + ("…" if len(otro) > 6 else "") + ".")
        propios[inst] = dict(top=c["top"], ip=c["ip"], axi=c["axi"], wb=c["wb"], registros=c["registros"], puertos=c["puertos"],
                             **({"base": dirs[inst]} if inst in dirs else {}), **({"xgpio": xg} if xg else {}), **({"xtmrctr": True} if t == "axi_timer" else {}))
        fuentes[inst] = fs
        bloques.append(inst)
        if inst in dirs and not M.BASE_AXI <= dirs[inst] < M.BASE_AXI + 0x400000:
            propios[inst].pop("base")
            di("aviso", f"{inst}: en Vivado está en 0x{dirs[inst]:08X}; en SiDiLab los periféricos van desde 0x{M.BASE_AXI:08X} y le doy otra dirección."
                        " Con XPAR_… en el C no cambia nada; si escribiste la dirección a mano, cámbiala por su XPAR.")
            for n, txt in cs.items():
                if re.search(rf"0x0*{dirs[inst]:X}\b", txt, re.I):
                    di("aviso", f"{n}: usa la dirección 0x{dirs[inst]:08X} de {inst} escrita a mano; en SiDiLab cambia: usa XPAR_{inst.upper()}_BASEADDR.")
    # Conexiones: AXI, interrupciones (en el orden de IRQ_F2P), reloj, reset, puertos externos y entre módulos
    con, cambia, usados = [], {}, {n.lower() for i in M.IPS for n, _, _ in M.IPS[i]["puertos"]}
    puerto = lambda b, n: next((x for x in propios[b]["puertos"] if x[0].lower() == n.lower()), None)
    real = lambda b, n: gpio_map.get(b, {}).get(n, n)

    for b in bloques[1:]:
        m = mods[b]
        if propios[b]["axi"]:
            sb = [n for n, x in m["bus"].items() if x["tipo"] == "SLAVE" and x["red"]]
            if sb:
                con.append(("ps7.M_AXI", f"{b}.{propios[b]['axi']}"))
            else:
                di("aviso", f"{b}: su interfaz AXI no está unida al procesador en Vivado.")
    irq = []
    for i, p_ in P["puertos"].get("IRQ_F2P", {}).get("con", []):
        if mods.get(i, {}).get("tipo") == "xlconcat":
            for n, x in mods[i]["puertos"].items():
                k = re.fullmatch(r"In(\d+)", n)
                if k:
                    irq += [(int(k[1]), a, b_) for a, b_ in x["con"]]
        else:
            irq.append((0, i, p_))
    for _, i, p_ in sorted(irq):
        if i in propios and puerto(i, real(i, p_)):
            con.append((f"{i}.{real(i, p_)}", M.IRQ_F2P))
        elif i in mods:
            di("aviso", f"La interrupción de {i} ({p_}) no se ha podido importar.")
    for b in bloques[1:]:
        for n, x in mods[b]["puertos"].items():
            pr = puerto(b, real(b, n))
            if not pr or x["sig"] == "INTERRUPT" and any(c[1] == f"{b}.{pr[0]}" or c[0] == f"{b}.{pr[0]}" for c in con):
                continue
            nombre, d = pr[0], pr[1]
            for i, p_ in x["con"]:
                if i == ps and p_ == "FCLK_CLK0" and d == "in":
                    con.append(("ps7.FCLK_CLK0", f"{b}.{nombre}"))
                elif (i == ps and p_ == "FCLK_RESET0_N" or mods.get(i, {}).get("tipo") == "proc_sys_reset" and p_ in ("peripheral_aresetn", "interconnect_aresetn")) and d == "in":
                    con.append(("ps7.FCLK_RESET0_N", f"{b}.{nombre}"))
                elif mods.get(i, {}).get("tipo") == "proc_sys_reset" and d == "in":
                    di("aviso", f"{b}.{nombre}: viene de {p_} de {i}; en SiDiLab solo hay el reset activo a nivel bajo (FCLK_RESET0_N).")
                elif i in ("External_Ports", "design_1_imp") or i not in mods:
                    e = p_
                    if e not in ext:
                        continue
                    k = 0
                    while f"{nombre}_{k}".lower() in usados:
                        k += 1
                    usados.add(f"{nombre}_{k}".lower())
                    nuevo = f"{nombre}_{k}"
                    base = re.sub(r"_[iot]$", "", e) if b in gpio_map and d == "inout" else e
                    if d == "inout":
                        cambia[base + "_io"] = nuevo; cambia[e] = nuevo
                    else:
                        cambia[e] = nuevo
                    if (f"{b}.{nombre}", M.EXT) not in con and (M.EXT, f"{b}.{nombre}") not in con:
                        con.append((f"{b}.{nombre}", M.EXT) if d in ("out", "inout") else (M.EXT, f"{b}.{nombre}"))
                elif i in propios and d == "out":
                    q_ = puerto(i, real(i, p_))
                    if q_ and q_[1] == "in":
                        con.append((f"{b}.{nombre}", f"{i}.{q_[0]}"))
                elif mods.get(i, {}).get("tipo") == "xlconstant" and d == "in":
                    v = _par_int(mods[i]["par"], "CONST_VAL")
                    if v:
                        di("aviso", f"{b}.{nombre}: en Vivado le llega la constante {v} de {i}; en SiDiLab una entrada sin unir vale 0. Pon el valor en tu VHDL.")
                elif i in mods and mods[i]["tipo"] not in PASAN and i not in propios and mods[i]["tipo"] not in QUITA and i != ps:
                    di("aviso", f"{b}.{nombre}: la conexión con {i} ({p_}) no se ha podido importar.")
    for n, x in ext.items():
        if n not in cambia and not n.startswith(("DDR", "FIXED_IO")) and x["con"] and x["con"][0][0] not in propios:
            di("aviso", f"El puerto externo {n} no va a ningún módulo que SiDiLab simule; se ignora.")
    if any(c[1] == M.EXT or c[0] == M.EXT for c in con):
        bloques.append("pines")
        if xdcs:
            fuentes["pines"] = {M.XDC: _xdc(xdcs, cambia)}
        else:
            di("aviso", "No hay ningún XDC: asigna los pines en Código, en el XDC.")
    if cs:
        fuentes["ps7"] = cs
    else:
        di("aviso", "No has subido el C del procesador: añade tus .c y .h (la carpeta src de Vitis) en Código, Software.")
    ren = sorted((a, b_) for a, b_ in cambia.items() if a != b_ and a in ext)
    if ren:
        di("info", "En el XDC, los puertos externos se llaman como en SiDiLab: " + ", ".join(f"{a} → {b_}" for a, b_ in ren[:8]) + ("…" if len(ren) > 8 else "") + ".")
    di("bien", f"Importado el block design: {', '.join(b for b in bloques[1:] if b != 'pines') or 'solo el procesador'}; FCLK_CLK0 a {fclk:g} MHz"
               + (", " + ", ".join(f"{b} en 0x{propios[b]['base']:08X}" for b in propios if 'base' in propios[b]) if any('base' in v for v in propios.values()) else "") + ".")
    di("info", "Coloca en el banco los Pmod que lleve tu proyecto (en el conector de su XDC) y pulsa Simular.")
    return dict(placa="zybo", bloques=bloques, conexiones=[list(c) for c in dict.fromkeys(con)], propios=propios, fuentes=fuentes, fclk=fclk, mesa=[], banco={})


def _solo_pl(vhd, xdcs, info, q, di):
    if not vhd:
        raise Error("No hay block design (XSA) ni VHDL que importar.")
    pl = _placa(info, False) or (q.get("placa") if str(q.get("placa", "")).startswith("nexys") else None) or ("nexys4ddr" if info.get("part", "").lower().startswith("xc7a") else "zybo")
    M.usa_placa(pl)
    fs = {}
    for n, t in vhd.items():
        b = n.rsplit("/", 1)[-1]
        if b in fs:
            di("aviso", f"Hay dos ficheros {b}; uso el de {n}.")
        fs[b] = t
    top = info.get("top")
    sup = [e["nombre"] for e in CO.superiores(fs)]
    if not top or top.lower() not in {s.lower() for s in sup}:
        if len(sup) != 1:
            raise Error("No sé cuál es la entidad superior: " + ", ".join(sup) + ". Exporta con exportar_sidilab.tcl (lo dice el proyecto) o sube solo sus ficheros.")
        top = sup[0]
    top = next(s for s in sup if s.lower() == top.lower())
    i = M.interfaz(fs, top)
    c = i["componentes"][0] if i.get("ok") and i["componentes"] else None
    if not c or c.get("error"):
        e = (c or {}).get("error") or i.get("error")
        raise Error(f"{top}: {e['texto']}" if isinstance(e, dict) and "texto" in e else f"{top}: su VHDL tiene errores")
    if c["axi"]:
        raise Error(f"{top} tiene una interfaz AXI y el proyecto no tiene block design: exporta el XSA con exportar_sidilab.tcl.")
    b = top if M.NOMBRE_PROPIO.fullmatch(top) and top.lower() not in M.RESERVADOS else f"{top}_0"
    pro = dict(placa=pl, bloques=["pines", b], conexiones=[], propios={b: dict(top=c["top"], ip=c["ip"], axi=None, wb=c["wb"], registros=0, puertos=c["puertos"])},
               fuentes={b: {n: fs[n] for n in c["ficheros"]}}, mesa=[], banco={})
    if xdcs:
        pro["fuentes"]["pines"] = {M.XDC: _xdc(xdcs, {})}
    else:
        di("aviso", "No hay ningún XDC: asigna los pines en Código, en el XDC.")
    di("bien", f"Importado el proyecto RTL: entidad superior {top}, {len(c['ficheros'])} ficheros VHDL, para la {({'zybo': 'Zybo Z7-10', 'nexys4': 'Nexys 4', 'nexys4ddr': 'Nexys 4 DDR'})[pl]}.")
    if not _placa(info, False) and pl.startswith("nexys"):
        di("info", "La Nexys 4 y la Nexys 4 DDR tienen la misma FPGA: si tu placa es la otra, cámbiala en el banco.")
    return pro
