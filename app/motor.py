"""Motor de SiDiLab: convierte el diagrama y las fuentes del alumno en una simulacion PS + PL."""
import functools, hashlib, json, os, re, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
import componentes as CO
import exporta as EX
import latches
import placas

AQUI = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("SIDILAB_CACHE", AQUI / ".cache"))
RENODE = Path(os.environ.get("RENODE", "/opt/renode"))
ESW = Path(os.environ.get("EMBEDDEDSW", "/opt/embeddedsw"))
NEORV32 = Path(os.environ.get("NEORV32", "/opt/neorv32"))      # NEORV32 v1.14.0 (BSD-3-Clause): fuentes VHDL y biblioteca C
FCLK = 50_000_000
MS_MAX = 1000.0       # duración máxima de un tramo; con Renode (la PS habla con la PL o usa el terminal), MS_RENODE
MS_RENODE = 10.0
AVISO_LARGO = ("Con Renode (la PS usa AXI, interrupciones o el terminal) cada tramo dura como mucho 10 ms. "
               "Solo los diseños en los que la PS no se comunica con la PL admiten hasta 1000 ms.")

# Cada IP: direccion fija, puertos externos (nombre, direccion, ancho), interrupcion y ficheros.
IPS = {
    "axi_ad1": dict(base=0x43C00000, irq=True, ficheros=["ad1_ctrl.vhd", "muestreo.vhd", "axi_ad1.vhd"], conector="PMOD",
                    puertos=[("ad1_cs", "out", 1), ("ad1_sclk", "out", 1), ("ad1_d0", "in", 1), ("ad1_d1", "in", 1)]),
    "axi_da2": dict(base=0x43C10000, irq=False, ficheros=["da2_ctrl.vhd", "axi_da2.vhd"], conector="PMOD",
                    puertos=[("da2_sync", "out", 1), ("da2_sclk", "out", 1), ("da2_dina", "out", 1), ("da2_dinb", "out", 1)]),
    "axi_leds": dict(base=0x43C20000, irq=False, ficheros=["leds_ctrl.vhd", "axi_leds.vhd"], conector="PLACA",
                     puertos=[("led", "out", 4), ("sw", "in", 4), ("btn", "in", 4)]),
    # GPIO cerrado (itinerario de software): como el AXI GPIO de Xilinx con dos canales, 8 salidas y 8 entradas, e
    # interrupción. Su VHDL está en modulos/cerrados y nunca llega al navegador: el servidor lo añade al compilar.
    "axi_gpio": dict(base=0x43C30000, irq=True, ficheros=["axi_gpio.vhd"], conector="GPIO", cerrado=True, dir=9,
                     puertos=[("gpio_o", "out", 8), ("gpio_i", "in", 8)]),
}
# Procesador RISC-V NEORV32 (fase N6), para las placas sin procesador (y la Zybo sin el ZYNQ7): se dibuja y se conecta
# como un componente propio con estos puertos, más XBUS (Wishbone) hacia los periféricos del alumno. Su VHDL es cerrado
# (modulos/cerrados/sidilab_neorv32.vhd sobre las fuentes de NEORV32) y su programa, el C del bloque, se carga al simular.
CPU = "neorv32"
CPU_IFZ = dict(top="sidilab_neorv32", ip="NEORV32", axi=None, wb=None, xbus=True, puertos=[dict(nombre="clk", dir="in", ancho=1, tipo="std_logic"),
    dict(nombre="gpio_o", dir="out", ancho=16, tipo="std_logic_vector"), dict(nombre="gpio_i", dir="in", ancho=16, tipo="std_logic_vector"),
    dict(nombre="uart0_txd", dir="out", ancho=1, tipo="std_logic"), dict(nombre="uart0_rxd", dir="in", ancho=1, tipo="std_logic")])
XBUS_BASE = 0x90000000    # los periféricos del XBUS, en bloques de 64 KB desde aquí (fuera de la IMEM, la DMEM y la E/S del NEORV32)
MS_CPU = 500.0            # con el NEORV32 la simulación va a 1-1,5 millones de ciclos por segundo
BLOQUES = {"ps7", "pines", CPU, *IPS}
# Conexiones admitidas en el diagrama: salida -> entrada. Unir un puerto a "pines" equivale a Make External.
VALIDAS = {("ps7.M_AXI", f"{i}.S_AXI") for i in IPS} | {
    ("axi_ad1.IRQ", "ps7.IRQ_F2P"), ("axi_ad1.PMOD", "pines.AD1"), ("axi_da2.PMOD", "pines.DA2"), ("axi_leds.PLACA", "pines.GPIO"),
    ("axi_gpio.IRQ", "ps7.IRQ_F2P"), ("axi_gpio.GPIO", "pines.AXI_GPIO")}
# Placa (placas/<id>/placa.json): pin de la FPGA de cada elemento, como en el XDC maestro de Digilent. En los Pmod, pines 1-4 y 7-10.
# La placa es de cada proyecto ("placa": zybo, nexys4 o nexys4ddr); usa_placa() cambia estas variables y con_placa()
# lo hace, con un cerrojo, en cada petición. Por defecto, la de SIDILAB_PLACA.
PLACA_DEFECTO = os.environ.get("SIDILAB_PLACA", "zybo")
# Otros elementos de la placa: nombre para los mensajes; los de NO_SIM aún no se simulan (fase N2)
OTROS = {**{f"seg{c}": f"segmento {c} del display" for c in "ABCDEFG"}, "dp": "punto decimal del display", **{f"an{i}": f"ánodo AN{i} del display" for i in range(8)},
         "uart_rx": "UART RX (lo que envía el terminal por USB)", "uart_tx": "UART TX (lo que llega al terminal por USB)", "ps2_clk": "PS/2 CLK", "ps2_data": "PS/2 DATA",
         "vga_hs": "VGA HS", "vga_vs": "VGA VS", "vga_r": "VGA rojo", "vga_g": "VGA verde", "vga_b": "VGA azul", "jxadc": "conector JXADC",
         "hdmi_tx_clk_p": "HDMI TX reloj +", "hdmi_tx_clk_n": "HDMI TX reloj −", "hdmi_tx_p": "HDMI TX dato +", "hdmi_tx_n": "HDMI TX dato −",
         "hdmi_tx_hpd": "HDMI TX HPD", "hdmi_tx_scl": "HDMI TX SCL", "hdmi_tx_sda": "HDMI TX SDA", "hdmi_tx_cec": "HDMI TX CEC",
         "acl_miso": "acelerómetro MISO", "acl_mosi": "acelerómetro MOSI", "acl_sclk": "acelerómetro SCLK", "acl_csn": "acelerómetro CS",
         "acl_int1": "acelerómetro INT1", "acl_int2": "acelerómetro INT2", "tmp_scl": "sensor de temperatura SCL", "tmp_sda": "sensor de temperatura SDA",
         "tmp_int": "sensor de temperatura INT", "tmp_ct": "sensor de temperatura CT", "mic_clk": "micrófono CLK", "mic_data": "micrófono DATA",
         "mic_lrsel": "micrófono LRSEL", "aud_pwm": "audio PWM", "aud_sd": "audio SD (apagado del amplificador)"}
NO_SIM = {"jxadc": "el JXADC", **{k: "las salidas INT y CT del sensor de temperatura" for k in ("tmp_int", "tmp_ct")},
          }
VGA = [*(f"vga_{c}" for c in "rgb"), "vga_hs", "vga_vs"]
SEG7 = [*(f"seg{c}" for c in "ABCDEFG"), "dp", *(f"an{i}" for i in range(8))]


def usa_placa(ident=None):
    global PLACA, XDC, RELOJ_PIN, RELOJ_MHZ, RELOJ_TXT, PMOD, SW, BTN, LED, PINES, HUECOS, MASAS, SIN_SIM
    PLACA = placas.carga(ident or PLACA_DEFECTO)
    XDC, RELOJ_PIN, RELOJ_MHZ = PLACA["xdc"], PLACA["reloj"]["pin"], float(PLACA["reloj"]["mhz"])
    RELOJ_TXT = f"{RELOJ_MHZ:g} MHz"
    PMOD = {k: dict(zip((1, 2, 3, 4, 7, 8, 9, 10), v.split())) for k, v in PLACA["pmod"].items()}
    SW, BTN, LED = ([x[0] for x in PLACA[k]] for k in ("sw", "btn", "led"))
    PINES = {p: f"{k} pin {n}" for k, v in PMOD.items() for n, p in v.items()}
    PINES |= {x[0]: x[1] for k in ("sw", "btn", "led") for x in PLACA[k]}
    SIN_SIM = {}
    for k, v in PLACA["otros"].items():
        for i, pk in enumerate(v if isinstance(v, list) else [v]):
            PINES[pk] = OTROS.get(k, k) + (f" {i}" if isinstance(v, list) else "")
            if k in NO_SIM:
                SIN_SIM[pk] = NO_SIM[k]
    PINES[RELOJ_PIN] = f"reloj de {RELOJ_TXT}"
    HUECOS = [f"{k}.{f}" for k in PLACA["conectores"] for f in (1, 7)]
    MASAS = ["ad1.G1", "ad1.G3", "ad1.G4", "ad1.GJ", "da2.G4", "da2.GJ", *(f"{k}.{n}" for k in PMOD for n in (5, 11))]


usa_placa()
_placa_cerrojo = threading.RLock()


def con_placa(f):
    """Ejecuta f con la placa del proyecto (proyecto["placa"]) como placa activa."""
    @functools.wraps(f)
    def g(proyecto, *a, **k):
        ident = (proyecto.get("placa") if isinstance(proyecto, dict) else None) or PLACA_DEFECTO
        if not isinstance(ident, str) or ident not in placas.disponibles():
            raise ErrorProyecto("Placa desconocida")
        with _placa_cerrojo:
            usa_placa(ident)
            return f(proyecto, *a, **k)
    return g
DISPOSITIVOS = {"ad1": [("CS", "in"), ("D0", "out"), ("D1", "out"), ("SCLK", "in")], "da2": [("SYNC", "in"), ("DINA", "in"), ("DINB", "in"), ("SCLK", "in")]}
# Pmods sin modelo de protocolo. "in": la FPGA lo maneja (la interfaz lo dibuja a partir de las trazas); "out": el Pmod
# maneja una entrada de la FPGA (código de entrada para el puente). filas=2: conector de 12 pines, ocupa las dos filas.
PMODS = {
    "ssd": dict(n="Pmod SSD", filas=2, pines=[(x, "in") for x in ("AA", "AB", "AC", "AD", "AE", "AF", "AG", "C")]),
    "8ld": dict(n="Pmod 8LD", filas=2, pines=[(f"LD{i}", "in") for i in range(8)]),
    "btn": dict(n="Pmod BTN", filas=1, pines=[(f"BTN{i}", "out") for i in range(4)], ent=24),
    "swt": dict(n="Pmod SWT", filas=1, pines=[(f"SW{i}", "out") for i in range(1, 5)], ent=20),
    # KYPD: la FPGA maneja las columnas y lee las filas (con pull-up); el puente calcula cada fila a partir de las columnas
    "kypd": dict(n="Pmod KYPD", filas=2, pines=[(f"COL{i}", "in") for i in (4, 3, 2, 1)] + [(f"ROW{i}", "out") for i in (4, 3, 2, 1)], ent=26),
    "enc": dict(n="Pmod ENC", filas=1, pines=[("A", "out"), ("B", "out"), ("BTN", "out"), ("SWT", "out")], ent=34),
    # CLS: pantalla de 2 x 16 caracteres por SPI (conector J1); el puente decodifica los bytes y las órdenes de escape
    "cls": dict(n="Pmod CLS", filas=1, pines=[("SS", "in"), ("MOSI", "in"), ("MISO", "out"), ("SCK", "in")], ent=38),
    # OLED: 128 x 32 con SSD1306 por SPI; VBATC y VDDC encienden con 0 el panel y la lógica
    # HB5: puente en H (DIR, EN) con un motor; SA y SB son los sensores Hall del motor, en cuadratura
    "hb5": dict(n="Pmod HB5", filas=1, pines=[("DIR", "in"), ("EN", "in"), ("SA", "out"), ("SB", "out")], ent=42),
    # ACL2: acelerómetro ADXL362 por SPI (el mismo modelo que el de la Nexys 4); INT1 e INT2 avisan de que hay datos
    "acl2": dict(n="Pmod ACL2", filas=2, pines=[("CS", "in"), ("MOSI", "in"), ("MISO", "out"), ("SCLK", "in"), ("INT2", "out"), ("INT1", "out"), ("NC", "nc"), ("NC", "nc")], ent=46),
    "oled": dict(n="Pmod OLED", filas=2, pines=[("CS", "in"), ("SDIN", "in"), ("NC", "nc"), ("SCLK", "in"), ("DC", "in"), ("RES", "in"), ("VBATC", "in"), ("VDDC", "in")]),
}
# Teclas del KYPD por filas (ROW1 a ROW4) y columnas (COL1 a COL4), como en el teclado de Digilent
TECLAS = ["123A", "456B", "789C", "0FED"]
ANALOGICOS = ["ad1.A0", "ad1.A1", "da2.OA", "da2.OB"]
FUENTES_ANA = ["gen.CH1", "gen.CH2", "da2.OA", "da2.OB"]
AXI = [("awaddr", "in", 4), ("awvalid", "in", 1), ("awready", "out", 1), ("wdata", "in", 32), ("wstrb", "in", 4), ("wvalid", "in", 1),
       ("wready", "out", 1), ("bresp", "out", 2), ("bvalid", "out", 1), ("bready", "in", 1), ("araddr", "in", 4), ("arvalid", "in", 1),
       ("arready", "out", 1), ("rdata", "out", 32), ("rresp", "out", 2), ("rvalid", "out", 1), ("rready", "in", 1)]
FORMAS = {"continua": 0, "seno": 1, "cuadrada": 2, "rampa": 3, "ruido": 4}
# Componentes propios del alumno (IP AXI o módulos sin AXI): instancia -> {"top": entidad opcional}
NOMBRE_PROPIO = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,40}")
RESERVADOS = {"sistema", "clk", "rst_n", "zl_clk", "zl_rst_n", "gen", "work", "ieee", *BLOQUES}
EXT, IRQ_F2P, FCLK_PS = "pines.EXT", "ps7.IRQ_F2P", ("ps7.FCLK_CLK0", "ps7.FCLK_RESET0_N")
MAX_DIG = 30          # señales que registra el analizador (la interfaz trabaja con 32 bits)
BASE_AXI = 0x43C00000
_cerrojo = threading.Lock()


class ErrorProyecto(ValueError):
    """El proyecto recibido no tiene un formato valido."""


class Fallo(Exception):
    """Un paso ha fallado; los mensajes ya estan en el resultado."""


def _num(x, a, b, nombre):
    try:
        v = float(x)
    except (TypeError, ValueError):
        raise ErrorProyecto(f"{nombre}: no es un número")
    if not a <= v <= b:
        raise ErrorProyecto(f"{nombre}: debe estar entre {a:g} y {b:g}")
    return v


def revisa(p):
    """Valida todo lo que llega de la interfaz: nada pasa al codigo generado sin comprobarse."""
    if not isinstance(p, dict):
        raise ErrorProyecto("Proyecto no válido")
    propios = p.get("propios") or {}
    if not isinstance(propios, dict) or len(propios) > 12:
        raise ErrorProyecto("Componentes propios no válidos (máximo 12)")
    for k, v in propios.items():
        if not NOMBRE_PROPIO.fullmatch(str(k)) or k.lower() in RESERVADOS:
            raise ErrorProyecto(f"Nombre de componente no admitido: {k}")
        if not isinstance(v, dict) or (v.get("top") and not NOMBRE_PROPIO.fullmatch(str(v["top"]))):
            raise ErrorProyecto(f"Componente {k}: datos no válidos")
    if len({k.lower() for k in propios}) != len(propios):
        raise ErrorProyecto("Hay dos componentes con el mismo nombre")
    orden = [b for b in p.get("bloques", []) if isinstance(b, str)]
    bloques = set(orden)
    if bloques - BLOQUES - set(propios):
        raise ErrorProyecto("Hay bloques desconocidos en el diagrama")
    propios = {k: dict(top=v.get("top") or None, base=_base_fija(k, v.get("base")), xgpio=_xgpio(k, v.get("xgpio")), xtmrctr=bool(v.get("xtmrctr"))) for k, v in propios.items() if k in bloques}
    if "ps7" in bloques and CPU in bloques:
        raise ErrorProyecto("Usa un solo procesador: el ZYNQ7 o el NEORV32")
    con = [tuple(c) for c in p.get("conexiones", []) if isinstance(c, (list, tuple)) and len(c) == 2]
    conp = {**propios, CPU: {}} if CPU in bloques else propios     # el NEORV32 se une como un componente propio
    for c in con:
        if not (c in VALIDAS or _conexion_propia(c, conp)) or c[0].split(".")[0] not in bloques or c[1].split(".")[0] not in bloques:
            raise ErrorProyecto(f"Conexión no admitida: {' → '.join(map(str, c))}")
    destinos = [e for _, e in con if e not in (IRQ_F2P, EXT)]
    if len(destinos) != len(set(destinos)):
        raise ErrorProyecto("Una entrada tiene más de una conexión")
    rtl = "ps7" not in bloques      # sin el procesador: proyecto solo de PL, como un proyecto RTL de Vivado, con el reloj de la placa
    fclk = RELOJ_MHZ if rtl else _num((p.get("ps7") or {}).get("fclk", 50), 10, 200, "Frecuencia de FCLK_CLK0 (MHz)")
    fuentes, total = {}, 0
    for blo, fs in p.get("fuentes", {}).items():
        if blo not in BLOQUES and blo not in propios:
            raise ErrorProyecto(f"Fuentes de un bloque desconocido: {blo}")
        if blo not in bloques:
            continue
        for n, txt in fs.items():
            if not re.fullmatch({"ps7": r"[A-Za-z]\w{0,60}\.(c|h)", CPU: r"[A-Za-z]\w{0,60}\.(c|h)", "pines": re.escape(XDC)}.get(blo, r"[A-Za-z]\w{0,60}\.vhdl?"), n):
                raise ErrorProyecto(f"Nombre de fichero no admitido: {n}")
            if n.lower() in ("sistema.vhd", "xparameters.h", "xparameters_base.h", "xbus.h", "sidilab_neorv32.vhd", "sidilab_axi_gpio.vhd", "sidilab_axi_timer.vhd", "xgpio_g.c", "xgpio_sinit.c", "xtmrctr_g.c", "xtmrctr_sinit.c"):
                raise ErrorProyecto(f"{n} lo genera SiDiLab; usa otro nombre")
            if any(n.lower() == m.lower() for g in fuentes.values() for m in g):
                raise ErrorProyecto(f"Hay dos ficheros llamados {n}")
            total += len(txt)
            fuentes.setdefault(blo, {})[n] = str(txt)
    if total > 2_000_000:
        raise ErrorProyecto("Las fuentes superan 2 MB")
    ins = p.get("instrumentos", {})
    gen, salida = [], []
    for i, g in enumerate((ins.get("gen") or [{}, {}])[:2], 1):
        if g.get("forma", "seno") not in FORMAS:
            raise ErrorProyecto("Forma de onda desconocida")
        gen.append((FORMAS[g.get("forma", "seno")], _num(g.get("frec", 1000), 0, 25e6, f"Frecuencia de CH{i}"),
                    _num(g.get("amp", 1.2), 0, 20, f"Amplitud de CH{i}"), _num(g.get("offset", 1.65), -20, 20, f"Offset de CH{i}"),
                    _num(g.get("ciclo", 50), 1, 99, f"Ciclo de trabajo de CH{i}") / 100, _num(g.get("fase", 0), -360, 360, f"Fase de CH{i}")))
        salida.append(bool(g.get("out", True)))
    while len(gen) < 2:
        gen.append((0, 0.0, 0.0, 0.0, 0.5, 0.0)); salida.append(False)
    rx = p.get("uart_rx") or {}
    texto = str(rx.get("texto", ""))[:64]
    if any(not 0 < ord(x) < 256 for x in texto):
        raise ErrorProyecto("El terminal solo puede enviar caracteres de un byte")
    rx = dict(texto=texto, ms=_num(rx.get("ms", 1), 0, MS_MAX, "Instante de envío (ms)"))
    teclado = []
    for x in (p.get("teclado") or [])[:256]:
        if not (isinstance(x, (list, tuple)) and len(x) == 2 and isinstance(x[1], str) and re.fullmatch(r"(?:[0-9a-fA-F]{2}){1,8}", x[1])):
            raise ErrorProyecto("Teclado: cada pulsación es [instante en ms, códigos PS/2 en hexadecimal]")
        teclado.append((_num(x[0], 0, MS_MAX, "Instante de la tecla (ms)"), x[1].lower()))
    ban = p.get("banco", {})
    cab = {}
    filas12 = [h for h in HUECOS if h.endswith(".1")]
    for k, admite in dict(ad1=HUECOS, da2=HUECOS, g1=ANALOGICOS, g2=ANALOGICOS, j1a=ANALOGICOS, j1b=ANALOGICOS, gm1=MASAS, gm2=MASAS,
                          **{d: (filas12 if x["filas"] == 2 else HUECOS) for d, x in PMODS.items()}).items():
        v = ban.get(k)
        if v is not None and v not in admite:
            raise ErrorProyecto(f"El cable {k} está en un punto no válido")
        cab[k] = v
    ocupa = {}
    for d in ("ad1", "da2", *PMODS):
        if cab[d]:
            jx, fila = cab[d].split(".")
            for f_ in ((1, 7) if d in PMODS and PMODS[d]["filas"] == 2 else (int(fila),)):
                if (jx, f_) in ocupa:
                    raise ErrorProyecto(f"Dos Pmod no pueden ocupar la misma fila del mismo conector ({jx}, pines {f_} a {f_+5})")
                ocupa[(jx, f_)] = d
    btn = []
    for (_, nb, *_r), b in zip(PLACA["btn"], (list(ins.get("btn") or []) + [None] * len(BTN))[:len(BTN)]):
        btn.append((0.0, 0.0) if not b else (_num(b[0], 0, MS_MAX, f"Inicio de {nb} (ms)"), _num(b[1], 0, MS_MAX, f"Fin de {nb} (ms)")))
    pbtn = []
    for i, b in enumerate((list(ins.get("pbtn") or []) + [None] * 4)[:4]):
        pbtn.append((0.0, 0.0) if not b else (_num(b[0], 0, MS_MAX, f"Inicio de BTN{i} del Pmod BTN (ms)"), _num(b[1], 0, MS_MAX, f"Fin de BTN{i} del Pmod BTN (ms)")))
    ven = lambda b, n: (0.0, 0.0) if not b else (_num(b[0], 0, MS_MAX, f"Inicio de {n} (ms)"), _num(b[1], 0, MS_MAX, f"Fin de {n} (ms)"))
    kp = ins.get("kypd") or {}
    if not isinstance(kp, dict) or any(k not in "".join(TECLAS) or len(k) != 1 for k in kp):
        raise ErrorProyecto("Teclas del Pmod KYPD no válidas")
    kypd = [ven(kp.get(c), f"la tecla {c} del Pmod KYPD") for fila in TECLAS for c in fila]
    en = ins.get("enc") or {}
    gi = en.get("giro")
    enc = dict(giro=(0.0, 0.0, 0) if not gi else (*ven(gi[:2], "giro del Pmod ENC"), int(_num(gi[2], -1000, 1000, "Pasos del giro del Pmod ENC"))),
               btn=ven(en.get("btn"), "BTN del Pmod ENC"), sw=int(_num(en.get("sw", 0), 0, 1, "Interruptor del Pmod ENC")))
    # sensores del banco: inclinación de la placa (y del Pmod ACL2) en grados y temperatura en °C
    se = ins.get("sens") or {}
    mic = int(_num(ins.get("mic", 1), 0, 2, "Lo que oye el micrófono (0 nada, 1 CH1, 2 CH2)"))
    sens = [_num(se.get("x", 0), -90, 90, "Inclinación X (grados)"), _num(se.get("y", 0), -90, 90, "Inclinación Y (grados)"), _num(se.get("temp", 25), -40, 125, "Temperatura (°C)")]
    return dict(rx=rx, teclado=sorted(teclado), sens=sens, mic=mic, salida=salida, cab=cab, btn=btn, rebotes=int(bool(ins.get("rebotes"))), real=int(bool(ins.get("real"))), pbtn=pbtn, kypd=kypd, enc=enc, psw=int(_num(ins.get("psw", 0), 0, 15, "Interruptores del Pmod SWT")), bloques=bloques, con=con, fuentes=fuentes, gen=gen, sw=int(_num(ins.get("sw", 0), 0, (1 << len(SW)) - 1, "Interruptores")),
                baudios=int(_num(ins.get("baudios", 115200), 300, 3_000_000, "Velocidad del terminal (baudios)")), placa=PLACA["id"],
                ms=_num(ins.get("ms", 3), 0.1, MS_MAX, "Duración (ms)"), propios=propios, orden=[b for b in orden if b in propios],
                fclk=int(round(fclk * 1e6)), rtl=rtl, cpu=CPU in bloques, D=None)


def _base_fija(k, v):
    """Dirección AXI de un componente importado de Vivado (la de su Address Editor), o None si la elige SiDiLab."""
    if v is None:
        return None
    if not isinstance(v, int) or v % 0x10000 or not BASE_AXI <= v < BASE_AXI + 0x400000:
        raise ErrorProyecto(f"Componente {k}: dirección AXI no válida (bloques de 64 KB desde 0x{BASE_AXI:08X})")
    return v


def _xgpio(k, v):
    """AXI GPIO importado de Vivado (envoltorio de sidilab_axi_gpio): datos para la tabla del controlador xgpio."""
    if v is None:
        return None
    if not isinstance(v, dict):
        raise ErrorProyecto(f"Componente {k}: datos del AXI GPIO no válidos")
    return dict(doble=bool(v.get("doble")), irq=bool(v.get("irq")))


def _conexion_propia(c, propios):
    """Forma de una conexión con un componente propio (que los puertos existan se comprueba en diseno())."""
    a, b = c
    if not all(isinstance(x, str) and re.fullmatch(r"\w{1,40}\.\w{1,60}", x) for x in (a, b)):
        return False
    pa, pb = a.split(".")[0] in propios, b.split(".")[0] in propios
    return (a == "ps7.M_AXI" and pb) or (pa and b == IRQ_F2P) or (a in FCLK_PS and pb) or (pa and b == EXT) or (a == EXT and pb) or (pa and pb and a.split(".")[0] != b.split(".")[0])


def activas(p):
    """IP conectadas al bus AXI, en orden fijo."""
    return [i for i in IPS if ("ps7.M_AXI", f"{i}.S_AXI") in p["con"]]


def diseno(p, res):
    """Componentes propios: lee su interfaz y resuelve sus conexiones como el block design de Vivado.
    Deja el resultado en p["D"]; los errores van a res["mensajes"] y lanzan Fallo."""
    D = dict(ifz={}, ext={}, irq=[], fuente={}, salidas={}, base={}, sin={}, wb=[], wbbase={})
    p["D"] = D
    if not p["orden"] and not p.get("cpu"):
        return D
    m = res["mensajes"]
    err = lambda t: m.append(dict(nivel="error", origen="Diagrama", texto=t))
    for b in p["orden"]:
        fs, top = p["fuentes"].get(b, {}), p["propios"][b]["top"]
        if not fs and top:       # otra instancia de la misma IP: los ficheros están en la primera
            fs = next((x for q in p["orden"] for x in [p["fuentes"].get(q, {})] if any(re.search(rf"\bentity\s+{top}\s+is\b", t, re.I) for t in x.values())), {})
        if not fs:
            err(f"{b}: no tiene ficheros VHDL. Ábrelo y sube o crea su código."); continue
        try:
            D["ifz"][b] = CO.interfaz(fs, p["propios"][b]["top"])
        except CO.ErrorVHDL as e:
            m.append(e.mensaje())
    if any(x["nivel"] == "error" for x in m):
        raise Fallo
    if p.get("cpu"):
        D["ifz"] = {CPU: dict(CPU_IFZ, puertos=[dict(x) for x in CPU_IFZ["puertos"]]), **D["ifz"]}
    def puerto(k):
        b, n = k.split(".", 1)
        return next((x for x in D["ifz"][b]["puertos"] if x["nombre"].lower() == n.lower()), None) if b in D["ifz"] else None
    def nom(k):
        return k.replace(".", " ")
    for a, b in p["con"]:
        if (a, b) in VALIDAS:
            continue
        ba, bb = a.split(".")[0], b.split(".")[0]
        if a == f"{CPU}.XBUS":
            wb = D["ifz"][bb].get("wb")
            if not wb or b.split(".")[1].upper() != wb["nombre"]:
                err(f"{bb} no tiene ninguna interfaz Wishbone llamada {b.split('.')[1]}.")
            else:
                D["wb"].append(bb)
            continue
        if a == "ps7.M_AXI":
            ax = D["ifz"][bb]["axi"]
            if not ax or b.split(".")[1].upper() != ax["nombre"]:
                err(f"{bb} no tiene ninguna interfaz AXI llamada {b.split('.')[1]}.")
            continue
        pa = puerto(a) if ba in D["ifz"] else None
        pb = puerto(b) if bb in D["ifz"] else None
        if ba in D["ifz"] and not pa:
            err(f"{ba} no tiene ningún puerto {a.split('.')[1]} (¿has cambiado la entidad?). Borra esa conexión."); continue
        if bb in D["ifz"] and not pb:
            err(f"{bb} no tiene ningún puerto {b.split('.')[1]} (¿has cambiado la entidad?). Borra esa conexión."); continue
        if pa and pa["dir"] != "out":
            err(f"{nom(a)} es una entrada: no puede dar señal a {nom(b)}."); continue
        if pb and pb["dir"] != "in":
            err(f"{nom(b)} es una salida: no puede recibir de {nom(a)}."); continue
        if b == IRQ_F2P:
            if pa["ancho"] != 1:
                err(f"{nom(a)} tiene {pa['ancho']} bits; a IRQ_F2P solo llegan señales de 1 bit."); continue
            D["irq"].append((ba, pa["nombre"]))
        elif a in FCLK_PS:
            if pb["ancho"] != 1:
                err(f"{nom(b)} tiene {pb['ancho']} bits; {a.split('.')[1]} es de 1 bit."); continue
            D["fuente"][(bb, pb["nombre"].lower())] = "clk" if a.endswith("CLK0") else "rst_n"
        elif b == EXT or a == EXT:
            q, x = (ba, pa) if b == EXT else (bb, pb)
            usados = {e.lower() for e in D["ext"].values()} | {n.lower() for i in IPS for n, _, _ in IPS[i]["puertos"]}
            k = 0
            while f"{x['nombre']}_{k}".lower() in usados:
                k += 1
            D["ext"][(q, x["nombre"].lower())] = f"{x['nombre']}_{k}"      # como «Make External» en Vivado
        else:
            if "inout" in (pa["dir"], pb["dir"]):
                err(f"{nom(a)} y {nom(b)}: un puerto inout solo puede ir a los pines de la FPGA (como el SDA de un bus I²C)."); continue
            if pa["ancho"] != pb["ancho"]:
                err(f"{nom(a)} ({pa['ancho']} bits) y {nom(b)} ({pb['ancho']} bits) tienen anchos distintos."); continue
            D["fuente"][(bb, pb["nombre"].lower())] = ("red", ba, pa["nombre"].lower())
    if p.get("rtl"):
        # Sin procesador, como el nivel superior de un proyecto RTL de Vivado: lo que no se une a otro módulo va a los pines,
        # con el nombre del puerto (el XDC usa ese nombre)
        usados = {e.lower() for e in D["ext"].values()}
        salen = {f[1:] for f in D["fuente"].values() if isinstance(f, tuple)}
        for b, i in D["ifz"].items():
            if i["axi"]:
                err(f"{b}: tiene una interfaz AXI y no hay procesador que la maneje."); continue
            if i.get("wb") and b not in D["wb"]:
                err(f"{b}: su interfaz Wishbone {i['wb']['nombre']} está sin conectar. " + ("Únela a XBUS del procesador NEORV32." if p.get("cpu") else
                    "Añade el procesador RISC-V (NEORV32) y únela a su XBUS.")); continue
            for x in i["puertos"]:
                k = (b, x["nombre"].lower())
                if k in D["ext"] or (x["dir"] == "in" and k in D["fuente"]) or (x["dir"] == "out" and k in salen):
                    continue
                n = x["nombre"] if x["nombre"].lower() not in usados else f"{b}_{x['nombre']}"
                usados.add(n.lower()); D["ext"][k] = n
    for b, i in D["ifz"].items():
        if i["axi"] and ("ps7.M_AXI", f"{b}.{i['axi']['nombre']}") not in p["con"]:
            err(f"{b}: {i['axi']['nombre']} está sin conectar. Únelo a M_AXI del procesador.")
        for x in i["puertos"]:
            k = (b, x["nombre"].lower())
            if x["dir"] == "in" and k not in D["fuente"] and k not in D["ext"] and not p["propios"].get(b, {}).get("xtmrctr"):   # las entradas del AXI Timer son opcionales
                D["sin"][k] = x["nombre"]
    if any(x["nivel"] == "error" for x in m):
        raise Fallo
    # Direcciones: como el Address Editor de Vivado, bloques de 64 KB desde 0x43C00000 que no usen los módulos de SiDiLab
    usadas = {IPS[i]["base"] for i in activas(p)}
    for b in p["orden"]:
        f = p["propios"][b].get("base")
        if f is not None and D["ifz"][b]["axi"]:
            if f in usadas:
                err(f"{b}: la dirección 0x{f:08X} ya la usa otro módulo."); continue
            usadas.add(f); D["base"][b] = f
    if any(x["nivel"] == "error" for x in m):
        raise Fallo
    dirs = iter(a for a in range(BASE_AXI, BASE_AXI + 0x400000, 0x10000) if a not in usadas)
    for b in p["orden"]:
        if D["ifz"][b]["axi"] and b not in D["base"]:
            D["base"][b] = next(dirs)
    D["base"] = dict(sorted(D["base"].items(), key=lambda x: p["orden"].index(x[0])))
    for k, b in enumerate(x for x in p["orden"] if x in D["wb"]):
        D["wbbase"][b] = XBUS_BASE + k * 0x10000
    for (b, n), nombre in sorted(D["sin"].items()):
        reloj = re.search(r"cl(oc)?k|aclk", n, re.I)
        m.append(dict(nivel="aviso", origen="Diagrama", texto=f"{b}: la entrada {nombre} está sin conectar y vale 0." +
                      (" Si es un reloj, únela a FCLK_CLK0 del procesador." if reloj else "")))
    return D


def _sig(b, n):
    """Señal interna de sistema.vhd que lleva la salida n del componente propio b."""
    return f"s_{b}_{n}".lower()


def digitales(ips, p=None):
    """(nombre, senal C++, bit, puerto VHDL, direccion) de todo lo que registra el analizador."""
    s = []
    for i in ips:
        for n, d, w in IPS[i]["puertos"]:
            s += [(f"{n}{b}" if w > 1 else n, f"{i}_{n}", b, f"{n}[{b}]" if w > 1 else n, d) for b in range(w)]
        if IPS[i]["irq"]:
            s.append((f"irq_{i[4:]}", f"{i}_irq", 0, None, "out"))
    D = (p or {}).get("D") or {}
    if D.get("ext"):
        # Puertos externos de los componentes propios: primero los de 1 bit (los que van a los Pmod), luego los buses
        ext = []
        for (b, n), nombre in D["ext"].items():
            if nombre == D.get("reloj"):
                continue
            x = next(y for y in D["ifz"][b]["puertos"] if y["nombre"].lower() == n)
            w, vec = x["ancho"], x["tipo"] != "std_logic"     # un std_logic_vector(0 downto 0) es btn[0] en el XDC, como en Vivado
            ext += [(vec, f"{nombre}{k}" if vec else nombre, nombre + ("_v" if x["dir"] == "inout" else ""), k, f"{nombre}[{k}]" if vec else nombre, x["dir"]) for k in range(w)]
        s += [e[1:] for e in sorted(ext, key=lambda e: e[0])]
    for b, n in (D.get("irq") or []):
        s.append((f"irq_{b}_{n}", f"irq_{b}_{n}".lower(), 0, None, "out"))
    return s


def irqs(p, ips):
    """{nombre para xparameters: número de interrupción}. Primero las de SiDiLab y luego las de los componentes propios."""
    r = {i: 61 + n for n, i in enumerate(x for x in ips if IPS[x]["irq"] and (f"{x}.IRQ", "ps7.IRQ_F2P") in p["con"])}
    for b, n in ((p.get("D") or {}).get("irq") or []):
        r[(b, n)] = 61 + len(r)
    return r


AXI_DIR = 16      # bits de dirección de cada bus AXI en la frontera con el simulador (64 KB por IP)


def genera_vhdl(ips, p=None):
    tipo = lambda w: "std_logic" if w == 1 else f"std_logic_vector({w-1} downto 0)"
    # Reloj y reset de la PL con nombres que no choquen con los puertos del alumno (clk, rst_n...)
    puertos = ["zl_clk   : in std_logic", "zl_rst_n : in std_logic"]
    inst, senales, asig = [], [], []
    def bus(pre):
        for n, d, w in AXI:
            puertos.append(f"{pre}_{n} : {d} {tipo(AXI_DIR if n in ('awaddr', 'araddr') else w)}")
    for i in ips:
        mapa = ["s_axi_aclk => zl_clk", "s_axi_aresetn => zl_rst_n"]
        bus(i)
        for n, d, w in AXI:
            mapa.append(f"s_axi_{n} => {i}_{n}" + (f"({IPS[i].get('dir', 4) - 1} downto 0)" if n in ("awaddr", "araddr") else ""))
        for n, d, w in IPS[i]["puertos"] + ([("irq", "out", 1)] if IPS[i]["irq"] else []):
            puertos.append(f"{i}_{n} : {d} {tipo(w)}"); mapa.append(f"{n} => {i}_{n}")
        inst.append(f"  {i}_0 : entity work.{i}\n    port map (\n      " + ",\n      ".join(mapa) + ");\n")
    D = (p or {}).get("D") or {}
    irq = {x: f"irq_{x[0]}_{x[1]}".lower() for x in D.get("irq", [])}
    usadas = {f[1:] for f in D.get("fuente", {}).values() if isinstance(f, tuple)} | {(b, n.lower()) for b, n in irq} | set(D.get("ext", {}))
    xb = [b for b in D.get("wb", []) if b in D.get("ifz", {})]
    if CPU in D.get("ifz", {}):
        # XBUS del NEORV32 a los periféricos Wishbone, como el interconector AXI del block design: cada uno responde en su bloque
        # de 64 KB y una dirección sin periférico termina en error de bus (excepción en el procesador)
        senales += ["  signal xb_adr, xb_dat_w, xb_dat_r : std_logic_vector(31 downto 0);", "  signal xb_sel : std_logic_vector(3 downto 0);",
                    "  signal xb_we, xb_stb, xb_cyc, xb_ack, xb_err, xb_rst : std_logic;"]
        asig.append("  xb_rst <= not zl_rst_n;")
        for b in xb:
            senales += [f"  signal xb_{b}_cs, xb_{b}_stb, xb_{b}_cyc, xb_{b}_ack, xb_{b}_err : std_logic;".lower(), f"  signal xb_{b}_dat : std_logic_vector(31 downto 0);".lower()]
            asig += [f"  xb_{b}_cs  <= '1' when xb_adr(31 downto 16) = x\"{D['wbbase'][b] >> 16:04X}\" else '0';".lower(),
                     f"  xb_{b}_stb <= xb_stb and xb_{b}_cs;".lower(), f"  xb_{b}_cyc <= xb_cyc and xb_{b}_cs;".lower()]
            if "err_o" not in D["ifz"][b]["wb"]["senales"]:
                asig.append(f"  xb_{b}_err <= '0';".lower())
        asig.append("  xb_ack <= " + " or ".join([f"(xb_{b}_ack and xb_{b}_cs)".lower() for b in xb] or ["'0'"]) + ";")
        asig.append("  xb_err <= (xb_cyc and not (" + " or ".join([f"xb_{b}_cs".lower() for b in xb] or ["'0'"]) + "))" + "".join(f" or (xb_{b}_err and xb_{b}_cs)".lower() for b in xb) + ";")
        asig.append("  xb_dat_r <= " + "".join(f"xb_{b}_dat when xb_{b}_cs = '1' else ".lower() for b in xb) + "(others => '0');")
    for b, I in D.get("ifz", {}).items():
        mapa = []
        ax = I["axi"]
        if I.get("xbus"):
            mapa += ["rstn => zl_rst_n", "xbus_adr => xb_adr", "xbus_dat_o => xb_dat_w", "xbus_dat_i => xb_dat_r", "xbus_we => xb_we",
                     "xbus_sel => xb_sel", "xbus_stb => xb_stb", "xbus_cyc => xb_cyc", "xbus_ack => xb_ack", "xbus_err => xb_err"]
        wb = I.get("wb") if b in xb else None
        if wb:
            q = f"xb_{b}".lower()
            act = dict(adr_i=f"xb_adr({wb['ancho_dir'] - 1} downto 0)", dat_i="xb_dat_w", dat_o=f"{q}_dat", we_i="xb_we", sel_i="xb_sel", stb_i=f"{q}_stb",
                       cyc_i=f"{q}_cyc", ack_o=f"{q}_ack", err_o=f"{q}_err", clk_i="zl_clk", rst_i="xb_rst")
            mapa += [f"{real} => {act[n]}" for n, real in wb["senales"].items()]
        if ax:
            pre = f"{b}_axi".lower()
            bus(pre)
            for n, real in ax["senales"].items():
                if n == "aclk": mapa.append(f"{real} => zl_clk")
                elif n == "aresetn": mapa.append(f"{real} => zl_rst_n")
                elif n in ("awprot", "arprot"): mapa.append(f'{real} => "000"')
                elif n in ("awaddr", "araddr"): mapa.append(f"{real} => {pre}_{n}({ax['ancho_dir'] - 1} downto 0)")
                else: mapa.append(f"{real} => {pre}_{n}")
        for x in I["puertos"]:
            n, w, k = x["nombre"], x["ancho"], (b, x["nombre"].lower())
            vec = x["tipo"] != "std_logic"
            t = f"std_logic_vector({w - 1} downto 0)" if vec else "std_logic"
            conv = x["tipo"] if x["tipo"] in ("unsigned", "signed") else None
            if x["dir"] == "inout":
                if k in D["ext"]:
                    puertos.append(f"{D['ext'][k]} : inout std_logic"); mapa.append(f"{n} => {D['ext'][k]}")
                else:
                    mapa.append(f"{n} => open")
                continue
            if x["dir"] == "in":
                f = D["fuente"].get(k)
                if f in ("clk", "rst_n"):
                    act = "zl_" + f
                elif k in D["ext"] and D["ext"][k] == D.get("reloj"):
                    act = "zl_clk"      # el reloj de la placa (RELOJ_PIN), en un diseño solo de PL
                elif isinstance(f, tuple):
                    act = _sig(f[1], f[2])
                elif k in D["ext"]:
                    act = D["ext"][k]
                    puertos.append(f"{act} : in {t}")
                else:
                    act = '"' + "0" * w + '"' if vec else "'0'"
                    conv = None
                mapa.append(f"{n} => {conv}({act})" if conv else f"{n} => {act}")
            else:
                if k not in usadas:
                    mapa.append(f"{n} => open"); continue
                s = _sig(b, n)
                senales.append(f"  signal {s} : {t};")
                mapa.append(f"std_logic_vector({n}) => {s}" if conv else f"{n} => {s}")
                if k in D["ext"]:
                    puertos.append(f"{D['ext'][k]} : out {t}"); asig.append(f"  {D['ext'][k]} <= {s};")
                for q, nombre in irq.items():
                    if (q[0], q[1].lower()) == k:
                        puertos.append(f"{nombre} : out std_logic"); asig.append(f"  {nombre} <= {s};" if not vec else f"  {nombre} <= {s}(0);")
        gen = f"\n    generic map (FRECUENCIA => {p['fclk']})" if I.get("xbus") else ""
        inst.append(f"  {b} : entity work.{I['top']}{gen}\n    port map (\n      " + ",\n      ".join(mapa) + ");\n")
    return ("-- Generado por SiDiLab a partir del diagrama (como el wrapper del block design). No se edita.\nlibrary ieee;\nuse ieee.std_logic_1164.all;\nuse ieee.numeric_std.all;\n\n"
            "entity sistema is\n  port (\n    " + ";\n    ".join(puertos) + "\n  );\nend entity;\n\narchitecture estructural of sistema is\n" + "\n".join(senales)
            + "\nbegin\n\n" + "\n".join(inst) + ("\n" + "\n".join(asig) + "\n" if asig else "") + "\nend architecture;\n")


def genera_xparameters(p, ips):
    s = ["/* Generado por SiDiLab a partir del diagrama. No se edita. */", "#ifndef XPARAMETERS_H", "#define XPARAMETERS_H", '#include "xparameters_base.h"', ""]
    for i in ips:
        if i == "axi_gpio":    # nombres del xparameters.h de Vivado para un AXI GPIO de dos canales con interrupción
            s += ["/* Definitions for peripheral AXI_GPIO_0 (cerrado) */", "#define XPAR_AXI_GPIO_0_DEVICE_ID 0", f"#define XPAR_AXI_GPIO_0_BASEADDR 0x{IPS[i]['base']:08X}",
                  f"#define XPAR_AXI_GPIO_0_HIGHADDR 0x{IPS[i]['base']+0xFFFF:08X}", "#define XPAR_AXI_GPIO_0_INTERRUPT_PRESENT 1", "#define XPAR_AXI_GPIO_0_IS_DUAL 1"]
            continue
        s += [f"#define XPAR_{i.upper()}_0_S_AXI_BASEADDR 0x{IPS[i]['base']:08X}", f"#define XPAR_{i.upper()}_0_S_AXI_HIGHADDR 0x{IPS[i]['base']+0xFFFF:08X}"]
    D = p.get("D") or {}
    gp, tm = gpios(p, ips), timers(p)
    for n, (b, base) in enumerate(D.get("base", {}).items()):
        B, I = b.upper(), D["ifz"][b]["axi"]["nombre"]
        if b in gp:      # nombres del xparameters.h de Vivado para un AXI GPIO
            g = gp[b]
            s += ["", f"/* Definitions for peripheral {B} (AXI GPIO importado de Vivado) */", f"#define XPAR_{B}_DEVICE_ID {g['id']}", f"#define XPAR_{B}_BASEADDR 0x{base:08X}",
                  f"#define XPAR_{B}_HIGHADDR 0x{base + 0xFFFF:08X}", f"#define XPAR_{B}_INTERRUPT_PRESENT {int(g['irq'])}", f"#define XPAR_{B}_IS_DUAL {int(g['doble'])}"]
            continue
        if b in tm:      # y para un AXI Timer
            t = tm[b]
            s += ["", f"/* Definitions for peripheral {B} (AXI Timer) */", f"#define XPAR_{B}_DEVICE_ID {t['id']}", f"#define XPAR_{B}_BASEADDR 0x{base:08X}",
                  f"#define XPAR_{B}_HIGHADDR 0x{base + 0xFFFF:08X}", f"#define XPAR_{B}_CLOCK_FREQ_HZ {round(p['fclk'])}"]
            continue
        s += ["", f"/* Definitions for peripheral {B} */", f"#define XPAR_{B}_DEVICE_ID {n}",
              f"#define XPAR_{B}_{I}_BASEADDR 0x{base:08X}", f"#define XPAR_{B}_{I}_HIGHADDR 0x{base + 0xFFFF:08X}"]
    if gp:       # tabla de configuración del controlador xgpio (xgpio_g.c), como la que genera Vitis
        s += ["", "/* Controlador xgpio */", f"#define XPAR_XGPIO_NUM_INSTANCES {len(gp)}"]
        for g in sorted(gp.values(), key=lambda g: g["id"]):
            s += [f"#define XPAR_GPIO_{g['id']}_DEVICE_ID {g['id']}", f"#define XPAR_GPIO_{g['id']}_BASEADDR 0x{g['base']:08X}", f"#define XPAR_GPIO_{g['id']}_HIGHADDR 0x{g['base'] + 0xFFFF:08X}",
                  f"#define XPAR_GPIO_{g['id']}_INTERRUPT_PRESENT {int(g['irq'])}", f"#define XPAR_GPIO_{g['id']}_IS_DUAL {int(g['doble'])}"]
    if tm:       # lo mismo para el controlador xtmrctr
        s += ["", "/* Controlador xtmrctr */", f"#define XPAR_XTMRCTR_NUM_INSTANCES {len(tm)}"]
        for t in tm.values():
            s += [f"#define XPAR_TMRCTR_{t['id']}_DEVICE_ID {t['id']}", f"#define XPAR_TMRCTR_{t['id']}_BASEADDR 0x{t['base']:08X}", f"#define XPAR_TMRCTR_{t['id']}_HIGHADDR 0x{t['base'] + 0xFFFF:08X}",
                  f"#define XPAR_TMRCTR_{t['id']}_CLOCK_FREQ_HZ {round(p['fclk'])}"]
    s.append("")
    for i, n in irqs(p, ips).items():
        if i == "axi_gpio":
            s.append(f"#define XPAR_FABRIC_AXI_GPIO_0_IP2INTC_IRPT_INTR {n}U")
        s.append(f"#define XPAR_FABRIC_{i.upper()}_0_IRQ_INTR {n}U" if isinstance(i, str) else f"#define XPAR_FABRIC_{i[0].upper()}_{i[1].upper()}_INTR {n}U")
    return "\n".join(s + ["", "#endif", ""])


def gpios(p, ips):
    """{bloque: datos} de los AXI GPIO del proyecto para el controlador xgpio: el cerrado de SiDiLab y los importados de Vivado."""
    r = {}
    if "axi_gpio" in ips:
        r["axi_gpio"] = dict(id=0, base=IPS["axi_gpio"]["base"], irq=True, doble=True)
    for b, base in ((p.get("D") or {}).get("base") or {}).items():
        x = p["propios"][b].get("xgpio")
        if x:
            r[b] = dict(id=len(r), base=base, **x)
    return r


def _tramas(n):
    return "1 trama" if n == 1 else f"{n} tramas"


def timers(p):
    """{bloque: datos} de los AXI Timer del proyecto para el controlador xtmrctr."""
    b_ = [(b, base) for b, base in ((p.get("D") or {}).get("base") or {}).items() if p["propios"][b].get("xtmrctr")]
    return {b: dict(id=k, base=base) for k, (b, base) in enumerate(b_)}


def xtmrctr_g(p):
    """xtmrctr_g.c del proyecto (como el de Vitis), o None si no hay ningún AXI Timer."""
    tm = timers(p)
    if not tm:
        return None
    filas = ",\n".join(f"\t{{ XPAR_TMRCTR_{t['id']}_DEVICE_ID, XPAR_TMRCTR_{t['id']}_BASEADDR, XPAR_TMRCTR_{t['id']}_CLOCK_FREQ_HZ }}" for t in tm.values())
    return f'/* Generado por SiDiLab. */\n#include "xparameters.h"\n#include "xtmrctr.h"\n\nXTmrCtr_Config XTmrCtr_ConfigTable[XPAR_XTMRCTR_NUM_INSTANCES] = {{\n{filas}\n}};\n'


def xgpio_g(p, ips):
    """xgpio_g.c del proyecto (como el de Vitis), o None si no hay ningún AXI GPIO."""
    gp = gpios(p, ips)
    if not gp:
        return None
    filas = ",\n".join(f"\t{{ XPAR_GPIO_{g['id']}_DEVICE_ID, XPAR_GPIO_{g['id']}_BASEADDR, XPAR_GPIO_{g['id']}_INTERRUPT_PRESENT, XPAR_GPIO_{g['id']}_IS_DUAL }}"
                       for g in sorted(gp.values(), key=lambda g: g["id"]))
    return f'/* Generado por SiDiLab. */\n#include "xparameters.h"\n#include "xgpio.h"\n\nXGpio_Config XGpio_ConfigTable[XPAR_XGPIO_NUM_INSTANCES] = {{\n{filas}\n}};\n'


def mapa_axi(p, ips):
    """[(base, prefijo de las señales en sistema)] de todos los buses AXI."""
    D = p.get("D") or {}
    return [(IPS[i]["base"], i) for i in ips] + [(base, f"{b}_axi".lower()) for b, base in D.get("base", {}).items()]


def genera_cabecera(p, ips):
    r = [f"#define HAY_{i[4:].upper()} {int(i in ips)}" for i in IPS]
    r.append(f"#define FCLK_HZ {p['fclk']}.0")
    r.append("#define MAPA() do{ nbus=0; " + " ".join(f"mapa[nbus++]=Bus BUS(0x{b - BASE_AXI:X}ull,{pre});" for b, pre in mapa_axi(p, ips)) + " }while(0)")
    dig = digitales(ips, p)
    r.append("#define DIGITALES() (0u" + "".join(f"|((unsigned)((t->{s}>>{b})&1)<<{k})" for k, (_, s, b, *_r) in enumerate(dig[:MAX_DIG])) + ")")
    r.append("static void ENTRADA(int k,int v){ switch(k){ " + " ".join(f"case {k}: t->{s}=(t->{s}&~(1ull<<{b}))|((uint64_t)v<<{b}); break;" for k, (_, s, b, po, d) in enumerate(dig) if d == "in") + " default: break; } }")
    r.append(f"static const int NDIG={min(len(dig), MAX_DIG)};")
    r.append("static int LEE(int k){ switch(k){ " + " ".join(f"case {k}: return (int)((t->{s}>>{b})&1);" for k, (_, s, b, po, d) in enumerate(dig) if d in ("out", "inout")) + " default: return 0; } }")
    # pines bidireccionales: <pin>_ext a 0 hace que el dispositivo externo tire de la línea; empiezan sueltos (pull-up)
    bid = [(k, s[:-2] + "_ext") for k, (_, s, b, po, d) in enumerate(dig) if d == "inout"]
    r.append("static void TIRA(int k,int v){ switch(k){ " + " ".join(f"case {k}: t->{e}=v; break;" for k, e in bid) + " default: break; } }")
    r.append("#define BIDIR_INI() do{ " + " ".join(f"t->{e}=1;" for _, e in bid) + " }while(0)")
    sen = lambda i: f"{i}_irq" if isinstance(i, str) else f"irq_{i[0]}_{i[1]}".lower()
    r.append("#define IRQS(a) do{ " + " ".join(f"(a)->registerInterrupt(&t->{sen(i)},{n-61});" for i, n in irqs(p, ips).items()) + " }while(0)")
    return "\n".join(r) + "\n"


def _limites():
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))   # RLIMIT_FSIZE no: .NET reserva ficheros dispersos muy grandes y Renode no arranca
    os.setsid()


def _corre(cmd, cwd, t, env=None):
    pr = subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, preexec_fn=_limites)
    try:
        return pr.communicate(timeout=t)[0].decode("utf-8", "replace"), pr.returncode
    except subprocess.TimeoutExpired:
        os.killpg(pr.pid, 9)
        return pr.communicate()[0].decode("utf-8", "replace"), None


def _cc():
    s = ESW / "lib/bsp/standalone/src"; d = ESW / "XilinxProcessorIPLib/drivers"
    return ["arm-none-eabi-gcc", "-mcpu=cortex-a9", "-mfpu=vfpv3", "-mfloat-abi=hard", "-O2", f"-I{AQUI/'bsp'}",
            *(f"-isystem{x}" for x in (s/"common", s/"arm/common", s/"arm/common/gcc", s/"arm/cortexa9", s/"arm/cortexa9/gcc", d/"scugic/src", d/"uartps/src", d/"gpio/src", d/"scutimer/src", AQUI/"bsp/tmrctr"))]


def bsp():
    """Compila una sola vez las librerias de Xilinx 2019.2 (y otra vez si cambian las fuentes propias del BSP)."""
    s = ESW / "lib/bsp/standalone/src"; d = ESW / "XilinxProcessorIPLib/drivers"
    fs = [*s.glob("common/*.c"), *s.glob("arm/common/*.c"), *s.glob("arm/common/gcc/*.c"), *s.glob("arm/cortexa9/*.c"), *s.glob("arm/cortexa9/gcc/*.S"),
          *d.glob("scugic/src/*.c"), d / "uartps/src/xuartps_hw.c", *(f for f in d.glob("gpio/src/*.c") if f.name not in ("xgpio_g.c", "xgpio_sinit.c")), *d.glob("scutimer/src/*.c"), AQUI / "bsp/io.c", AQUI / "bsp/compat_gic.c", AQUI / "bsp/platform.c",
          *(f for f in sorted((AQUI / "bsp/tmrctr").glob("*.c")) if f.name != "xtmrctr_sinit.c")]
    if len(fs) < 20:
        raise RuntimeError(f"No encuentro las librerías de Xilinx en {ESW} (variable EMBEDDEDSW)")
    h = hashlib.sha256(" ".join(map(str, fs)).encode())
    for x in sorted((AQUI / "bsp").rglob("*")):
        if x.is_file():
            h.update(x.read_bytes())
    lib = CACHE / "bsp" / h.hexdigest()[:16] / "libbsp.a"
    if lib.exists():
        return lib
    tmp = lib.parent / "obj"
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    objs = []
    for n, f in enumerate(fs):
        o = tmp / f"{n:03d}_{f.stem}.o"
        sal, rc = _corre([*_cc(), "-w", "-c", f, "-o", o], tmp, 60)
        if rc:
            raise RuntimeError(f"Error al compilar {f.name} del BSP:\n{sal}")
        objs.append(o)
    prov = lib.with_suffix(".tmp")
    prov.unlink(missing_ok=True)
    _, rc = _corre(["arm-none-eabi-ar", "rcs", prov, *objs], tmp, 60)
    if rc:
        raise RuntimeError("No se pudo crear la librería del BSP")
    prov.rename(lib)
    return lib


def externos(p, ips):
    """IP cuyos puertos llegan a los pines de la FPGA (Make External)."""
    return [i for i in ips if any(s == f"{i}.{IPS[i]['conector']}" for s, _ in p["con"])]


def lee_xdc(txt, puertos):
    """Devuelve {pin: puerto} y los mensajes. Admite el formato del XDC de Digilent."""
    asig, m, iost = {}, [], set()
    di = lambda niv, t, l: m.append(dict(nivel=niv, texto=t, origen="XDC", fichero=XDC, linea=l, col=1))
    for n, l in enumerate(txt.splitlines(), 1):
        l = l.split("#", 1)[0].strip().rstrip(";").strip()
        if not l or not l.startswith("set_property"):
            if l and not re.match(r"create_clock|set_(false|max|min|input|output|clock)", l):
                di("aviso", "Orden no reconocida; se ignora.", n)
            continue
        g = re.search(r"\[\s*get_ports\s+(?:\{\s*([^{}\s]+)\s*\}|([^\s\]{}]+(?:\[\d+\])?))\s*\]\s*$", l)
        pin = re.search(r"PACKAGE_PIN\s+(\w+)", l)
        if not g:
            di("error", "No entiendo el puerto: escribe [get_ports { nombre }].", n); continue
        po = g[1] or g[2]
        if po not in puertos:
            # con el procesador, lo que se une a EXT se llama como con «Make External» de Vivado: led -> led_0
            nom, idx = re.fullmatch(r"(.*?)(\[\d+\])?", po).groups()
            pista = sorted({x.split("[")[0] for x in puertos if re.fullmatch(re.escape(nom) + r"_\d+", x.split("[")[0], re.I)})
            if pista:
                di("aviso", f"El puerto {po} no existe en tu diseño: al unir {nom} a EXT en el diagrama se llama {' o '.join(pista)}, como con «Make External» en Vivado (el diagrama lo muestra junto al puerto)."
                            f" Escribe {pista[0]}{idx or ''} en esta línea.", n); continue
            di("aviso", f"El puerto {po} no existe en tu diseño (o no lo has unido a los pines en el diagrama).", n); continue
        if "IOSTANDARD" in l:
            iost.add(po)
        if not pin:
            continue
        pk = pin[1].upper()
        if pk not in PINES:
            di("error", f"El pin {pk} no está unido a ningún elemento disponible de la placa.", n)
        elif pk in asig:
            di("error", f"El pin {pk} ({PINES[pk]}) ya está asignado a {asig[pk]}.", n)
        elif po in asig.values():
            di("error", f"El puerto {po} ya tiene otro pin asignado.", n)
        else:
            asig[pk] = po
    faltan = [po for po in puertos if po not in asig.values()]
    for po in puertos:
        if po in asig.values() and po not in iost:
            m.append(dict(nivel="aviso", origen="XDC", texto=f"El puerto {po} no tiene IOSTANDARD; en Vivado sería un error (usa LVCMOS33)."))
    if faltan and not any(x["nivel"] == "error" for x in m):
        # ¿Están escritas pero comentadas con #? Es lo habitual con el XDC de Digilent.
        coment = {}
        for n, l in enumerate(txt.splitlines(), 1):
            g = re.match(r"\s*#+\s*set_property.*\[\s*get_ports\s+(?:\{\s*([^{}\s]+)\s*\}|([^\s\]{}]+(?:\[\d+\])?))\s*\]", l)
            po = g and (g[1] or g[2])
            if po in faltan and po not in coment:
                coment[po] = n
        lista = lambda xs: ", ".join(xs[:8]) + (f" y {len(xs) - 8} más" if len(xs) > 8 else "")
        com = [po for po in faltan if po in coment]
        if com:
            ls = sorted(coment[po] for po in com)
            donde = f"la línea {ls[0]}" if len(ls) == 1 else f"las líneas {ls[0]} a {ls[-1]}"
            m.append(dict(nivel="error", origen="XDC", fichero=XDC, linea=ls[0], col=1,
                          texto=f"Sin pin asignado: {lista(com)}. Sus líneas están comentadas en {XDC} ({donde}): quita el # del principio. Sin pines, Vivado no generaría el bitstream."))
        sin = [po for po in faltan if po not in coment]
        if sin:
            m.append(dict(nivel="error", origen="XDC", fichero=XDC, linea=1, col=1,
                          texto=f"Sin pin asignado: {lista(sin)}. Añade a {XDC} una línea set_property -dict {{ PACKAGE_PIN ... IOSTANDARD LVCMOS33 }} [get_ports {{ ... }}] para cada uno; Vivado no generaría el bitstream."))
    return asig, m


def fuente_analogica(cab, punto):
    """Que senal llega a un punto analogico, siguiendo el puente. Devuelve (indice en FUENTES_ANA o -1, hay conflicto)."""
    red = {punto} | ({cab["j1a"], cab["j1b"]} if cab["j1a"] and cab["j1b"] and punto in (cab["j1a"], cab["j1b"]) else set())
    f = [k for k, g in enumerate(("g1", "g2")) if cab[g] in red and cab.get("vale", (1, 1))[k]] + [FUENTES_ANA.index(x) for x in sorted(red) if x in FUENTES_ANA]
    return (f[0] if f else -1), len(f) > 1


def reloj(p, D, xdc, res):
    """Diseño solo de PL: el puerto que el XDC pone en el pin del reloj (K17 en la Zybo) es el reloj de la placa."""
    err = lambda t: res["mensajes"].append(dict(nivel="error", origen="XDC", fichero=XDC, linea=1, col=1, texto=t))
    for l in xdc.splitlines():
        l = l.split("#", 1)[0]
        g = re.search(r"PACKAGE_PIN\s+" + re.escape(RELOJ_PIN) + r"\b.*\[\s*get_ports\s+(?:\{\s*([^{}\s]+)\s*\}|([^\s\]{}]+))\s*\]", l, re.I)
        if g:
            po = g[1] or g[2]
            k = next((k for k, v in D.get("ext", {}).items() if v == po), None)
            x = k and next(y for y in D["ifz"][k[0]]["puertos"] if y["nombre"].lower() == k[1])
            if not x:
                err(f"{RELOJ_PIN} (el reloj de {RELOJ_TXT}) está asignado a {po}, que no es un puerto de tu diseño."); return
            if x["dir"] != "in" or x["ancho"] != 1:
                err(f"{po} está en {RELOJ_PIN}, el reloj de {RELOJ_TXT} de la placa: tiene que ser una entrada de 1 bit."); return
            D["reloj"] = po; return
    # sin reloj vale un diseño combinacional; el error solo si hay una entrada de 1 bit que parece un reloj
    if not any(re.fullmatch(r"(clk|clock|reloj)\w*|\w*_(clk|clock|reloj)", po, re.I) and next((y for y in D["ifz"][k[0]]["puertos"] if y["nombre"].lower() == k[1]), {}).get("dir") == "in"
               for k, po in D.get("ext", {}).items()):
        return
    err(f"Sin el procesador, el reloj de la PL es el de {RELOJ_TXT} de la placa ({RELOJ_PIN}), y {XDC} no se lo asigna a ningún puerto. "
        f"Quita el # de la línea de {RELOJ_PIN} en {XDC} y pon el nombre de tu puerto de reloj, o añade set_property -dict {{ PACKAGE_PIN {RELOJ_PIN} IOSTANDARD LVCMOS33 }} [get_ports {{ clk }}].")


def rutas(p, ips, res):
    """Resuelve placa + cables + XDC: de donde sale cada entrada de los Pmod y de la FPGA."""
    D = p.get("D") or {}
    xdc = p["fuentes"].get("pines", {}).get(XDC, "")
    if p.get("rtl"):
        reloj(p, D, xdc, res)
    dig, ext = digitales(ips, p), externos(p, ips)
    propios_ext = set((D.get("ext") or {}).values())   # GHDL conserva las mayúsculas: CS_0
    puertos = {d[3]: k for k, d in enumerate(dig) if d[3] and (d[1] in propios_ext or (d[4] == "inout" and d[1][:-2] in propios_ext) or any(d[1].startswith(i + "_") for i in ext))}
    if len(dig) > MAX_DIG:
        res["mensajes"].append(dict(nivel="aviso" if PLACA["id"] == "zybo" else "info", origen="Simulación", texto=f"Hay {len(dig)} señales externas; el analizador lógico muestra las {MAX_DIG} primeras (las demás se simulan igual" + ("" if PLACA["id"] == "zybo" else ", y los LEDs, el display y el UART se ven en el banco") + ")."))
    if D.get("reloj"):
        puertos[D["reloj"]] = None
    asig, m = lee_xdc(xdc, puertos)
    asig = {pk: po for pk, po in asig.items() if puertos[po] is not None}
    res["mensajes"] += m
    av = lambda t: res["mensajes"].append(dict(nivel="aviso", texto=t, origen="Banco"))
    idx = {pk: puertos[po] for pk, po in asig.items()}
    res["pines"] = {pk: dict(senal=dig[k][0], dir=dig[k][4]) for pk, k in idx.items()}
    ent = {k: 0 for k, d in enumerate(dig) if d[4] == "in"}
    # Entradas de la placa (los códigos los entiende entradas() en nativo/puente.cpp): 100+i SW, 120+i botón, 140+i botón
    # activo a nivel bajo (CPU_RESET de la Nexys), 160 la línea RX del UART por USB, 161 y 162 el reloj y el dato del teclado PS/2,
    # 163-165 MISO, INT1 e INT2 del acelerómetro, 166 el dato PDM del micrófono
    O = PLACA["otros"]
    for pk, cod in [*((pk, 100 + i) for i, pk in enumerate(SW)), *((b[0], (140 if "baja" in b[2:] else 120) + i) for i, b in enumerate(PLACA["btn"])),
                    *([(O["uart_rx"], 160)] if "uart_rx" in O else []), *([(O["ps2_clk"], 161), (O["ps2_data"], 162)] if "ps2_clk" in O else []),
                    *([(O["acl_miso"], 163), (O["acl_int1"], 164), (O["acl_int2"], 165)] if "acl_miso" in O else []), *([(O["mic_data"], 166)] if "mic_data" in O else [])]:
        if pk in idx:
            if dig[idx[pk]][4] == "in":
                ent[idx[pk]] = cod
            else:
                av(f"{dig[idx[pk]][3]} es una salida y está asignada a {PINES[pk]}: cortocircuito en la placa real.")
    # Salidas de la placa que se leen en el puente (sin el límite del analizador): LEDs, display y UART TX
    def sale(pk):
        if pk not in idx:
            return -1
        if dig[idx[pk]][4] not in ("out", "inout"):
            av(f"{dig[idx[pk]][3]} es una entrada y está asignada a {PINES[pk]}, que es una salida de la FPGA: no recibirá nada.")
            return -1
        return idx[pk]
    placa_dev = dict(led=[sale(pk) for pk in LED] if PLACA["id"] != "zybo" else [], seg=[sale(O[k]) if k in O else -1 for k in SEG7],
                     utx=sale(O["uart_tx"]) if "uart_tx" in O else -1,
                     vga=[sale(pk) for k in VGA for pk in (O[k] if isinstance(O[k], list) else [O[k]])] if all(k in O for k in VGA) else [-1] * 14)
    # HDMI (Zybo): el monitor lee el rgb2dvi si su reloj TMDS (hdmi_tx_clk_p) sale por el conector
    placa_dev["hdmi"] = int("hdmi_tx_clk_p" in O and sale(O["hdmi_tx_clk_p"]) >= 0)
    placa_dev["acl"] = [sale(O[k]) for k in ("acl_csn", "acl_sclk", "acl_mosi")] if "acl_csn" in O else [-1] * 3
    # sensor de temperatura (I²C): SCL lo da la FPGA (out o inout); SDA tiene que ser inout para que el sensor conteste
    placa_dev["tmp"] = [-1, -1, -1]
    if "tmp_sda" in O and O["tmp_sda"] in idx:
        ks = idx[O["tmp_sda"]]
        if dig[ks][4] == "inout":
            placa_dev["tmp"] = [sale(O["tmp_scl"]) if O["tmp_scl"] in idx else -1, ks, ks]
            if placa_dev["tmp"][0] < 0:
                av("Sensor de temperatura: SDA está en el XDC pero SCL no; sin reloj el ADT7420 no contesta.")
        else:
            av(f"Sensor de temperatura: {dig[ks][3]} (SDA) es {'una salida' if dig[ks][4] == 'out' else 'una entrada'}; en I²C SDA es bidireccional y en colector abierto. "
               f"Decláralo inout y manéjalo con '0' o 'Z': {dig[ks][3]} <= '0' when ... else 'Z';")
    placa_dev["aud"] = [sale(O[k]) for k in ("aud_pwm", "aud_sd")] if "aud_pwm" in O else [-1, -1]
    if placa_dev["aud"][0] < 0 <= placa_dev["aud"][1]:
        av("Audio: la FPGA maneja AUD_SD pero no AUD_PWM; el altavoz no recibirá nada.")
    placa_dev["mic"] = [sale(O[k]) for k in ("mic_clk", "mic_lrsel")] if "mic_clk" in O else [-1, -1]
    if placa_dev["mic"][0] < 0 and "mic_data" in O and O["mic_data"] in idx:
        av("Micrófono: la FPGA lee MIC_DATA pero no da el reloj (MIC_CLK); sin reloj el micrófono no envía nada.")
    if max(placa_dev["acl"]) >= 0 and min(placa_dev["acl"]) < 0:
        av("Acelerómetro: para hablar con el ADXL362 la FPGA tiene que manejar CS, SCLK y MOSI (asígnalos en " + XDC + ").")
    if "hdmi_tx_clk_p" in O and not placa_dev["hdmi"] and any(re.search(r"\bcomponent\s+rgb2dvi", x, re.I) for fs in p["fuentes"].values() for x in fs.values()):
        av(f"HDMI: hay un rgb2dvi, pero ninguna salida va a hdmi_tx_clk_p ({O['hdmi_tx_clk_p']}). Une TMDS_Clk_p, TMDS_Clk_n, TMDS_Data_p y TMDS_Data_n a los pines HDMI TX en {XDC}: sin ellos el monitor no recibe nada.")
    if any(k >= 0 for k in placa_dev["vga"][:12]) and min(placa_dev["vga"][12:]) < 0:
        av("VGA: hay colores asignados pero falta HSYNC o VSYNC. Sin los dos sincronismos el monitor no muestra nada.")
    if any(k >= 0 for k in placa_dev["seg"][:8]) and all(k < 0 for k in placa_dev["seg"][8:]):
        av("Display: hay segmentos asignados pero ningún ánodo (AN0 a AN7). Sin un ánodo a 0 no se enciende ningún dígito.")
    for que in sorted({SIN_SIM[pk] for pk in idx if pk in SIN_SIM}):
        av(f"SiDiLab todavía no simula {que}: sus señales se ven en el analizador lógico, pero no en el banco.")
    dev = {"_placa": placa_dev}
    for d, pat in DISPOSITIVOS.items():
        h, n = p["cab"][d], "Pmod " + d.upper()
        if not h:
            dev[d] = None
            if "axi_" + d in ips:
                av(f"{n}: el cable no está enchufado a ningún conector.")
            continue
        jx, fila = h.split("."); dev[d] = {}
        if jx in PLACA["conectores_ps"]:
            av(f"{n}: {jx} está unido a la PS (MIO); desde la PL no se puede usar."); continue
        if not any(PMOD[jx][int(fila) + q] in idx for q in range(4)):
            av(f"{n}: está en {jx}, pines {fila} a {int(fila)+3}, pero {XDC} no asigna ningún puerto a esos pines. Cambia el cable de conector o corrige el XDC."); continue
        for q, (nom, dr) in enumerate(pat):
            pk = PMOD[jx][int(fila) + q]; k = idx.get(pk)
            if k is None:
                av(f"{n}: a {nom} no le llega ninguna señal ({jx} pin {int(fila)+q}, {pk}). Revisa {XDC} o cambia el cable de conector.")
            elif dr == "in" and dig[k][4] == "in":
                av(f"{n}: {nom} espera una señal, pero {dig[k][3]} es una entrada de la FPGA ({pk}).")
            elif dr == "out" and dig[k][4] == "out":
                av(f"{n}: {nom} y {dig[k][3]} son dos salidas unidas en {pk}: cortocircuito en la placa real.")
            elif dr == "in" and k >= MAX_DIG:
                av(f"{n}: {dig[k][3]} queda fuera de las {MAX_DIG} señales que registra SiDiLab; quita algún puerto externo que no uses.")
            elif dr == "in":
                dev[d][nom] = k
            else:
                ent[k] = 10 + int(nom[-1])
    for d, x in PMODS.items():
        h, n = p["cab"][d], x["n"]
        if not h:
            continue
        jx, fila = h.split(".")
        if jx in PLACA["conectores_ps"]:
            av(f"{n}: {jx} está unido a la PS (MIO); desde la PL no se puede usar."); continue
        nums = (1, 2, 3, 4, 7, 8, 9, 10) if x["filas"] == 2 else tuple(int(fila) + q for q in range(4))
        if not any(PMOD[jx][q] in idx for q in nums):
            av(f"{n}: está en {jx}, pero {XDC} no asigna ningún puerto a sus pines. Cambia el cable de conector o corrige el XDC."); continue
        for q, (nom, dr) in zip(nums, x["pines"]):
            pk = PMOD[jx][q]; k = idx.get(pk)
            if k is None:
                if dr == "out" and nom not in ("MISO", "INT1", "INT2"):   # el CLS no contesta e INT1/INT2 del ACL2 son opcionales
                    av(f"{n}: {nom} no llega a ninguna entrada de la FPGA ({jx} pin {q}, {pk}).")
            elif dr == "in" and dig[k][4] == "in":
                av(f"{n}: {nom} espera una señal, pero {dig[k][3]} es una entrada de la FPGA ({pk}).")
            elif dr == "out" and dig[k][4] == "out":
                av(f"{n}: {nom} y {dig[k][3]} son dos salidas unidas en {pk}: cortocircuito en la placa real.")
            elif dr == "in" and k >= MAX_DIG:
                av(f"{n}: {dig[k][3]} queda fuera de las {MAX_DIG} señales que registra SiDiLab y no se verá; quita algún puerto externo que no uses.")
            elif dr == "in" and d in ("kypd", "cls", "oled", "hb5", "acl2"):
                dev.setdefault(d, {})[nom] = k
            elif dr == "out":
                ent[k] = x["ent"] + [y for y, _ in x["pines"]].index(nom)
    falta = [n for n in ("CS", "SDIN", "SCLK", "DC", "RES", "VBATC", "VDDC") if n not in (dev.get("oled") or {})]
    if p["cab"].get("oled") and dev.get("oled") and falta:
        av("Pmod OLED: la FPGA no maneja " + ", ".join(falta) + ". El OLED necesita todas: VDDC y VBATC a 0 encienden la lógica y el panel, y RES a 1 lo saca del reset.")
    ana = []
    p["cab"]["vale"] = [p["salida"][k] and bool(p["cab"][f"gm{k+1}"]) for k in (0, 1)]
    for k in (0, 1):
        if p["cab"][f"g{k+1}"]:
            if not p["salida"][k]:
                av(f"Generador CH{k+1}: la salida está apagada. Pulsa Output en el generador.")
            elif not p["cab"][f"gm{k+1}"]:
                av(f"Generador CH{k+1}: falta conectar la pinza de masa; sin masa común el circuito no ve su tensión.")
    for pt in ("ad1.A0", "ad1.A1"):
        f, mal = fuente_analogica(p["cab"], pt); ana.append(f)
        if f in (0, 1):
            fo, _, am, of = p["gen"][f][:4]
            lo, hi = (of, of) if fo == 0 else (of - am, of + am)
            if lo < -0.05 or hi > 3.35:
                av(f"La entrada {pt[4:]} del AD1 recibe de {lo:.2f} a {hi:.2f} V y solo admite de 0 a 3,3 V: el ADC satura y en el laboratorio podrías dañarlo. Revisa amplitud, offset y carga del generador.")
        if mal:
            av(f"Hay dos fuentes unidas en {pt[4:]} del AD1; se usa solo la primera.")
    if p["cab"]["ad1"] and "axi_ad1" in ips and ana == [-1, -1]:
        av("Pmod AD1: ninguna entrada analógica conectada; leerá 0 V.")
    for pt in ("da2.OA", "da2.OB"):
        if fuente_analogica(p["cab"], pt)[1]:
            av(f"La salida {pt[4:]} del DA2 está unida a otra fuente: en el laboratorio podrías dañarla.")
    return ent, dev, ana


def comprueba_diagrama(p):
    """Avisos de diseno, como el Validate Design de Vivado."""
    m, b, c = [], p["bloques"], set(p["con"])
    av = lambda nivel, t: m.append(dict(nivel=nivel, texto=t, origen="Diagrama"))
    ips = [i for i in IPS if i in b]
    if "ps7" in b and not PLACA["procesador"]:
        av("error", f"La {PLACA['nombre']} no tiene procesador ARM: quita el ZYNQ7 Processing System y haz un proyecto solo de PL (reloj de {RELOJ_TXT} en {RELOJ_PIN}).")
    elif "ps7" not in b and ips:
        av("error", f"{', '.join(ips)} se maneja desde el procesador por AXI: añade el ZYNQ7 Processing System o quita el módulo.")
    if not ips and not p["orden"] and not p.get("cpu"):
        av("error", "Añade al menos un módulo al diagrama.")
    for i in ips:
        if ("ps7.M_AXI", f"{i}.S_AXI") not in c:
            av("error", f"{i}: S_AXI está sin conectar. Únelo a M_AXI del procesador.")
        if IPS[i]["irq"] and (f"{i}.IRQ", "ps7.IRQ_F2P") not in c:
            av("aviso", f"{i}: IRQ está sin conectar; el programa no recibirá interrupciones.")
        if i not in externos(p, ips):
            av("aviso", f"{i}: {IPS[i]['conector']} no llega a los pines de la FPGA. Únelo al bloque de pines.")
    return m


def _mensajes(sal, origen, dir_):
    r = []
    for l in sal.splitlines():
        g = re.match(r"^(?:.*/)?([\w.]+):(\d+):(\d+):\s*(?:(fatal error|error|warning|note):?\s*)?(.*)$", l)
        if g:
            niv = "aviso" if g[4] in ("warning", "note") or (origen == "VHDL" and "warning" in g[5][:12]) else "error"
            if g[4] == "note":
                continue
            t = g[5].strip()
            if t.startswith("(assert note)"):       # report/assert de nivel note: información, no un error
                niv = "info"
            elif t.startswith("(assert warning)"):
                niv = "aviso"
            if "IIR_PREDEFINED_INTEGER_ABSOLUTE" in t:
                t = "GHDL no sabe sintetizar abs() sobre un integer. Usa abs() sobre signed (numeric_std) o calcula el valor absoluto con un if. Vivado sí lo acepta."
            elif "latch infered" in t:
                t += ". Hay una señal que no recibe valor en todas las ramas de un proceso combinacional: dale un valor por defecto al principio del proceso."
            r.append(dict(nivel=niv, texto=t, origen=origen, fichero=g[1], linea=int(g[2]), col=int(g[3])))
        elif re.match(r"^(?:\S*ghdl\S*:|.*undefined reference to|.*multiple definition of|.*error:)", l):
            r.append(dict(nivel="error", texto=re.sub(r"^\S*(ghdl\S*|ld):\s*", "", l.replace(str(dir_) + "/", "")), origen=origen))
    return r[:60]


def _linea_de(texto, patron):
    """Números de línea (desde 1) de texto que cumplen el patrón."""
    return [k for k, l in enumerate(texto.split("\n"), 1) if re.search(patron, l)]


def afina_vhdl(ms, vhd):
    """Lleva al fichero del alumno los errores de GHDL que caen en sistema.vhd (lo genera SiDiLab y el alumno no lo ve) y,
    en «multiple assignments», dice en qué líneas se da valor a la señal."""
    gen = vhd.get("sistema.vhd", "").split("\n")
    def entidad(e):
        for f, t in vhd.items():
            if f != "sistema.vhd" and (ls := _linea_de(t, rf"(?i)^\s*entity\s+{re.escape(e)}\s+is\b")):
                return f, ls[0]
        return None, None
    for m in ms:
        if m.get("fichero") == "sistema.vhd" and gen and m.get("linea"):
            e = next((g[1] for l in reversed(gen[:m["linea"]]) if (g := re.search(r"entity work\.(\w+)", l))), None)
            if not e:
                continue
            f, n = entidad(e)
            pu = re.search(r'no declaration for "(\w+)"', m["texto"])
            m["texto"] = (f"El diagrama conecta el puerto {pu[1]} de {e}, pero la entidad {e} ya no lo tiene: ¿lo has renombrado o borrado? "
                          "Vuelve a ponerlo con ese nombre o actualiza el bloque en el diagrama." if pu else
                          f"Error al conectar {e} en el diagrama ({m['texto']}). Revisa los puertos de la entidad {e}: deben coincidir con los del bloque.")
            m.update(fichero=f, linea=n or 1, col=1) if f else [m.pop(k, None) for k in ("fichero", "linea", "col")]
        elif (g := re.match(r'multiple assignments for "(\w+)"', m["texto"])) and m.get("fichero") in vhd:
            ls = _linea_de(vhd[m["fichero"]], rf"(?i)\b{re.escape(g[1])}\b\s*(\([^;]*?\))?\s*<=")
            if len(ls) > 1:
                m["texto"] = (f"{g[1]} recibe valor desde más de un sitio (líneas {', '.join(map(str, ls[:-1]))} y {ls[-1]}). Cada señal (o cada bit) "
                              "solo puede asignarse en un proceso o en una asignación concurrente; junta esas asignaciones en un mismo proceso.")
                m["linea"], m["col"] = ls[-1], 1
    return ms


def afina_c(ms, sal, propios):
    """Errores de enlace y de cabeceras del sistema llevados a los ficheros del alumno (propios: {nombre: texto})."""
    r, vistos, sistema = [], set(), False
    for m in ms:
        t = m["texto"]
        if re.search(r"collect2: error|ld returned \d+ exit status|: in function [`'][\w.]+':$", t):
            continue
        if g := re.search(r"undefined reference to [`'](\w+)'", t):
            if g[1] in vistos:
                continue
            vistos.add(g[1])
            if g[1] == "main":
                r.append(dict(nivel="error", origen="C", texto="No hay función main: el programa empieza en int main(void) y no está en ninguno de tus .c (¿está mal escrita?).")); continue
            donde = next(((f, ls[0]) for f, x in propios.items() if (ls := _linea_de(x, rf"\b{g[1]}\s*\("))), None)
            r.append(dict(nivel="error", origen="C", texto=f"Se usa {g[1]}(), pero no está definida en ningún .c ni en las bibliotecas. Comprueba el nombre "
                          "(mayúsculas incluidas) o añade el .c que la define.", **(dict(fichero=donde[0], linea=donde[1], col=1) if donde else {}))); continue
        if g := re.search(r"multiple definition of [`'](\w+)'", t):
            if g[1] in vistos:
                continue
            vistos.add(g[1]); ls = [(f, n) for f, x in propios.items() for n in _linea_de(x, rf"^\w[\w\s\*]*\b{g[1]}\b\s*(\(|=|;|\[)") if not x.split("\n")[n - 1].lstrip().startswith("extern")]
            r.append(dict(nivel="error", origen="C", texto=f"{g[1]} está definida en más de un sitio" + (f" ({', '.join(f'{f}, línea {n}' for f, n in ls)})" if ls else "") +
                          ". Defínela en un solo .c; en las cabeceras (.h) pon solo la declaración (con extern si es una variable).", **(dict(fichero=ls[-1][0], linea=ls[-1][1], col=1) if ls else {}))); continue
        f = m.get("fichero")
        if f and f not in propios and m["nivel"] == "error" and re.match(r"^_|^std|\w+\.h$", f) and not f.startswith(("xparameters", "generado")):
            # Error dentro de una cabecera del sistema: casi siempre lo provoca lo que hay justo antes del #include que la trae
            if sistema:
                continue
            sistema = True
            pre = sal[:sal.find(f"{f}:{m['linea']}:")] if f"{f}:{m['linea']}:" in sal else sal
            de = [(a, int(b)) for a, b in re.findall(r"(?:In file included from|from)\s+(?:\S*/)?([\w.]+):(\d+)", pre) if a in propios]
            if de:
                a, b = de[-1]
                m.update(fichero=a, linea=b, col=1, texto=f"Error dentro de {f}, una cabecera del sistema que se incluye aquí ({t}). Casi siempre lo provoca lo que va "
                         "justo antes de este #include: por ejemplo, un ; que falta al final de una cabecera tuya o de la última declaración.")
        r.append(m)
    return r


GHDL = ["--std=08", "-fsynopsys", "-Wno-hide"]   # -fsynopsys: std_logic_unsigned/arith, habituales en clase; -Wno-hide: la plantilla AXI de Vivado lo dispara


def drivers(p):
    """Drivers como los de Vivado para cada IP AXI propio: {fichero: texto}."""
    r = {}
    for b, I in ((p.get("D") or {}).get("ifz") or {}).items():
        x = p.get("propios", {}).get(b) or {}
        if I["axi"] and not x.get("xgpio") and not x.get("xtmrctr"):      # el AXI GPIO y el AXI Timer usan los controladores de Xilinx
            r.update(CO.driver(I["ip"], I["axi"]["nombre"], I["registros"]))
    return r


def abre_inout(v, pines):
    """Pines inout del Verilog de GHDL para Verilator: cada uno pasa a ser una red interna con pull-up en la que pueden tirar a 0
    la FPGA (con 'Z' o '0', como en VHDL) y el dispositivo externo (<pin>_ext a 0). <pin>_v da el nivel de la línea.
    GHDL une los puertos inout con cadenas de assign de un solo sentido y cables intermedios («oport»); con más de un nivel de
    alias Verilator pierde la z, así que se quitan y cada instancia se une directamente a la red."""
    def arregla(mod):
        if not mod.startswith("module "):
            return mod
        cab = mod[:mod.index(");")]
        inout = set(re.findall(r"inout\s+(?:\[[^\]]*\]\s*)?(\w+)", cab))
        for x, y in re.findall(r"^\s*assign (\w+) = (\w+); // \(inout - port\)\s*$", mod, re.M):
            mod = re.sub(r"^\s*assign " + x + r" = " + y + r"; // \(inout - port\)\s*\n", "", mod, flags=re.M)
            mod = re.sub(r"^\s*wire (?:\[[^\]]*\]\s*)?" + x + r";\s*\n", "", mod, flags=re.M)
            mod = re.sub(r"\b" + x + r"\b", y, mod)
        for q in inout:
            m = re.search(r"^\s*assign " + q + r" = (\w+);\s*\n", mod, re.M)
            if m and re.search(r"\.\w+\(" + m.group(1) + r"\)", mod):
                w = m.group(1); mod = mod.replace(m.group(0), "")
                mod = re.sub(r"(\.\w+)\(" + w + r"\)", r"\1(" + q + ")", mod)
        return mod
    v = "".join(arregla(m) for m in re.split(r"(?=^module )", v, flags=re.M))
    i = v.index("module sistema"); f = v.index(");", i); cab = v[i:f]; extra = ""
    for q in pines:
        cab = re.sub(r"inout\s+" + q + r"\b", f"input  {q}_ext,\n   output {q}_v", cab)
        extra += f"\n  wire {q};\n  pullup ({q});\n  assign {q} = {q}_ext ? 1'bz : 1'b0;\n  assign {q}_v = {q};"
    return v[:i] + cab + ");" + extra + v[f + 2:]


def fuentes_neorv32():
    """Fuentes VHDL del núcleo de NEORV32, en el orden de su file_list_core.f, sin la IMEM: en la simulación es su módulo
    Verilog (rtl/verilog/modules/neorv32_imem.v), que lee el programa de neorv32_raw_exe.hex al arrancar."""
    fl = (NEORV32 / "rtl/file_list_core.f").read_text().split()
    return [Path(x.replace("$NEORV32_HOME", str(NEORV32))) for x in fl if not x.endswith(("neorv32_imem.vhd", "neorv32_imem_image.vhd"))]


def compila_pl(p, ips, res):
    vhd = {n: t for i in [*ips, *(p.get("D") or {}).get("ifz", {})] if i != CPU for n, t in p["fuentes"].get(i, {}).items() if not IPS.get(i, {}).get("cerrado")}
    if p.get("cpu"):
        vhd["sidilab_neorv32.vhd"] = (AQUI / "modulos" / "cerrados" / "sidilab_neorv32.vhd").read_text(encoding="utf-8")
    for f in ("sidilab_axi_gpio", "sidilab_axi_timer"):     # AXI GPIO importado de Vivado y AXI Timer: el bloque solo lleva su envoltorio
        if any(re.search(rf"\b{f}\b", t, re.I) for t in vhd.values()):
            vhd[f + ".vhd"] = (AQUI / "modulos" / "cerrados" / (f + ".vhd")).read_text(encoding="utf-8")
    for i in ips:
        if IPS[i].get("cerrado"):    # IP cerrado: siempre la versión del servidor, nunca lo que mande el navegador
            vhd.update({f: (AQUI / "modulos" / "cerrados" / f).read_text(encoding="utf-8") for f in IPS[i]["ficheros"]})
    for f, nom in CO.faltan(vhd):
        res["mensajes"].append(dict(nivel="error", origen="VHDL", fichero=f, linea=1, col=1,
                                    texto=f"Se declara el componente {nom}, pero no hay ningún fichero con su entidad. Si es una IP de Xilinx (clk_wiz, FIFO, BRAM...), SiDiLab aún no la simula; súbela en VHDL o quítala."))
    if any(m["nivel"] == "error" for m in res["mensajes"]):
        raise Fallo
    sus = CO.sustitutos(vhd, p["fclk"] / 1e6)
    # La ILA no se sustituye por una entidad vacía: GHDL la deja como caja negra (así conserva las señales que solo van a ella),
    # se sintetiza aparte un módulo sin lógica y Verilator deja leer sus sondas (public_flat_rd) para el analizador.
    # rgb2dvi (HDMI) igual: el monitor lee sus entradas (vid_pData, vid_pHSync, vid_pVSync, vid_pVDE y PixelClk).
    ila = {f: t for f, t in sus.items() if CO.ILA.match(n := re.search(r"entity (\w+) is", t)[1]) or CO.RGB2DVI.match(n)}
    vhd.update({f: t for f, t in sus.items() if f not in ila})
    vhd["sistema.vhd"] = genera_vhdl(ips, p)
    cab = genera_cabecera(p, ips)
    h = hashlib.sha256()
    for x in (json.dumps([vhd, ila], sort_keys=True), cab, (AQUI/"nativo/puente.cpp").read_text(), (AQUI/"nativo/pmods.h").read_text(), str(RENODE),
              Path(__file__).read_text(), (AQUI/"componentes.py").read_text(), (AQUI/"latches.py").read_text(),      # el motor también: cambia cómo se genera la PL
              (NEORV32 / "rtl/core/neorv32_package.vhd").read_text() if p.get("cpu") else ""):
        h.update(x.encode())
    d = CACHE / "pl" / h.hexdigest()[:24]
    avl = d / "latches.json"
    if (d / "libpl.so").exists():
        res["mensajes"] += json.loads(avl.read_text(encoding="utf-8")) if avl.exists() else []     # el aviso sale también si ya estaba compilado
        return d / "libpl.so"
    CACHE.joinpath("pl").mkdir(parents=True, exist_ok=True)
    for viejo in sorted(CACHE.joinpath("pl").iterdir(), key=lambda x: x.stat().st_mtime)[:-20]:
        shutil.rmtree(viejo, ignore_errors=True)
    shutil.rmtree(d, ignore_errors=True); d.mkdir()
    for n, t in vhd.items():
        (d / n).write_text(CO.abs_entero(t), encoding="utf-8")
    ns = list(vhd)
    # WSL corrige su reloj cada 30 s y a veces salta hacia atrás. GHDL compara las horas de lo que ha analizado, así que un salto a
    # mitad deja unidades «obsoletas» y da un error falso («is obsoleted by»): se borra su biblioteca y se repite todo el paso.
    for vez in range(4):
        sal, rc, err = "", 0, ""
        if p.get("cpu"):     # la biblioteca neorv32, en la misma carpeta de trabajo
            sal, rc = _corre(["ghdl", "-a", *GHDL, "--work=neorv32", *fuentes_neorv32()], d, 120)
        if rc == 0:
            s2, rc = _corre(["ghdl", "-i", *GHDL, *ns], d, 30); sal += s2
        if rc == 0:
            s2, rc = _corre(["ghdl", "-m", *GHDL, "sistema"], d, 120); sal += s2
        if rc == 0:
            with open(d / "sistema.v", "wb") as f:
                q = subprocess.run(["ghdl", "synth", *GHDL, "--out=verilog", "sistema"], cwd=d, stdout=f, stderr=subprocess.PIPE, timeout=120)
            err = q.stderr.decode("utf-8", "replace")
        if vez == 3 or "is obsoleted by" not in sal + err:
            break
        for x in (*d.glob("*.cf"), *d.glob("*.o")):
            x.unlink()
    # La ILA queda sin entidad a propósito (caja negra): sus avisos de «not bound» no le dicen nada al alumno
    sin_ila = lambda ms: [m for m in ms if not ((ila or p.get("cpu")) and re.search(r'(ila|rgb2dvi|neorv32_imem)\w*"? is not bound|^\(in default configuration', m["texto"], re.I))
                          and not (p.get("cpu") and m["nivel"] in ("aviso", "info") and str(m.get("fichero", "")).lower().startswith(("neorv32_", "sidilab_neorv32")))]
    msg = afina_vhdl(sin_ila(_mensajes(sal, "VHDL", d)), vhd)
    if rc == 0:
        rc = q.returncode; msg += afina_vhdl(sin_ila(_mensajes(err, "VHDL", d)), vhd)
        bid = [s[:-2] for _, s, _, _, dr in digitales(ips, p) if dr == "inout"]
        if rc == 0 and bid:
            (d / "sistema.v").write_text(abre_inout((d / "sistema.v").read_text(encoding="utf-8"), bid), encoding="utf-8")
        if rc and "GHDL Bug occurred" in err:
            # Fallo interno de GHDL, no del VHDL: se señala la última línea que estaba sintetizando
            m = re.findall(r"([A-Za-z]\w*\.vhdl?):(\d+):(\d+):", err)
            msg.append(dict(nivel="error", origen="VHDL", texto="GHDL ha fallado por dentro al sintetizar tu diseño: tu VHDL puede ser correcto. "
                            "Escribe de otra forma esta zona (por ejemplo, una tabla de dos dimensiones como varias tablas o un case).",
                            **(dict(fichero=m[-1][0], linea=int(m[-1][1]), col=int(m[-1][2])) if m else {})))
    if rc == 0:
        la = latches.mensajes((d / "sistema.v").read_text(encoding="utf-8"), set(vhd) - {"sistema.vhd"})
        avl.write_text(json.dumps(la, ensure_ascii=False), encoding="utf-8"); msg += la
    if rc == 0 and ila:
        rc = _sintetiza_ila(d, ila, msg)
    res["mensajes"] += msg
    if rc:
        if not any(m["nivel"] == "error" for m in msg):
            res["mensajes"].append(dict(nivel="error", origen="VHDL", texto=(sal.strip()[-400:] or "GHDL ha fallado sin dar detalles")))
        shutil.rmtree(d, ignore_errors=True)
        raise Fallo
    (d / "generado.h").write_text(cab)
    (d / "ila.vlt").write_text("`verilator_config\n" + "".join(f'public_flat_rd -module "{n}" -var "{v}"\n' for n in sorted({_nombre_ila(t) for t in ila.values()})
                                                                  for v in (("vid_p*", "PixelClk", "pixelclk") if CO.RGB2DVI.match(n) else ("probe*",))))
    il = RENODE / "plugins/IntegrationLibrary"
    # sistema.v es Verilog de GHDL: como Verilog-2005, para que una señal VHDL llamada ref, logic, bit o int no choque
    # con las palabras reservadas de SystemVerilog
    sal, rc = _corre(["verilator", "--cc", "--default-language", "1364-2005", "sistema.v", "ila.vlt", *([NEORV32 / "rtl/verilog/modules/neorv32_imem.v"] if p.get("cpu") else []), "--top-module", "sistema", "-Wno-fatal", "-O3", "--Mdir", "obj", "--exe", AQUI/"nativo/puente.cpp",
                      *(il/f"src/{x}.cpp" for x in ("renode_bus", "buses/axilite", "buses/bus", "communication/socket_channel")), *sorted((il/"libs/socket-cpp/Socket").glob("*.cpp")),
                      "-CFLAGS", f"-fPIC -I{d} -I{AQUI/'nativo'} -I{il} -I{il/'libs/socket-cpp'}", "-LDFLAGS", "-shared", "-o", "libpl.so"], d, 60)
    if rc == 0:
        _cabecera_ila(d, CO.sondas_ila(vhd), res, bool(ila))
        sal, rc = _corre(["make", "-s", "-j4", "-C", "obj", "-f", "Vsistema.mk"], d, 180)
    if rc != 0:
        res["mensajes"].append(dict(nivel="error", origen="Simulador", texto="No se pudo construir el modelo de la PL. " + ("\n".join([l for l in sal.splitlines() if "error" in l][:4]) or sal.strip()[-500:])))
        shutil.rmtree(d, ignore_errors=True)
        raise Fallo
    (d / "obj/libpl.so").rename(d / "libpl.so")
    # El mismo modelo como programa independiente (-DSOLO), para los diseños en los que la PS no habla con la PL
    vr = subprocess.run(["verilator", "--getenv", "VERILATOR_ROOT"], capture_output=True, text=True).stdout.strip()
    _corre(["g++", "-std=c++17", "-O2", "-DSOLO", f"-I{d}", f"-I{AQUI/'nativo'}", "-Iobj", f"-I{vr}/include", f"-I{vr}/include/vltstd", AQUI/"nativo/puente.cpp",
            "obj/Vsistema__ALL.a", *sorted(str(x.relative_to(d)) for x in (d / "obj").glob("verilated*.o")), "-pthread", "-o", "plsolo"], d, 120)
    shutil.rmtree(d / "obj"); shutil.rmtree(d / "ila", ignore_errors=True)
    return d / "libpl.so"


def solo_pl(p, ips, so, depura=False):
    """La PL se puede simular sin Renode (mucho más deprisa) si la PS no habla con ella: sin AXI ni interrupciones,
    y si el programa no escribe en la UART (entonces lo que haga la PS no se ve). Devuelve el programa o None."""
    exe = Path(so).with_name("plsolo")
    if p.get("rtl"):
        return exe
    if depura or not exe.exists() or mapa_axi(p, ips) or irqs(p, ips):
        return None
    c = "\n".join(t for n, t in p["fuentes"].get("ps7", {}).items() if n.endswith((".c", ".h")))
    if re.search(r"printf|print\s*\(|puts|putchar|outbyte|XUartPs|UART|0xE000[01]", c, re.I):
        return None
    return exe


def _nombre_ila(t):
    return re.search(r"entity (\w+) is", t)[1].lower()


def _sintetiza_ila(d, ila, msg):
    """Módulo Verilog sin lógica para cada componente ILA, que se añade a sistema.v."""
    for f, t in ila.items():
        w = d / "ila" / f[:-4]; w.mkdir(parents=True)
        (w / f).write_text(t)
        sal, rc = _corre(["ghdl", "-a", *GHDL, f], w, 30)
        if rc == 0:
            q = subprocess.run(["ghdl", "synth", *GHDL, "--out=verilog", _nombre_ila(t)], cwd=w, capture_output=True, timeout=60)
            rc, sal = q.returncode, q.stderr.decode("utf-8", "replace")
            if rc == 0:
                with open(d / "sistema.v", "ab") as s:
                    s.write(b"\n" + q.stdout)
        if rc:
            msg.append(dict(nivel="error", origen="VHDL", texto=f"No se pudo preparar la ILA {_nombre_ila(t)}: {sal.strip()[-300:]}"))
            return rc
    return 0


def _cabecera_ila(d, conexiones, res, hay):
    """ila.h para el puente (cómo leer cada sonda) e ila.json para el motor (nombre y ancho), a partir de lo que ha generado Verilator."""
    h = (d / "obj/Vsistema___024root.h").read_text(errors="replace") if (d / "obj/Vsistema___024root.h").exists() else ""
    sondas, lee = [], []
    hallados = re.findall(r"\b(CData|SData|IData|QData|VlWide<\d+>)/\*(\d+):(\d+)\*/\s+(\w+__DOT__probe(\d+));", h)
    for tipo, hi, lo, var, n in sorted(hallados, key=lambda x: (x[3].split("__DOT__")[:-1], int(x[4]))):
        inst = var.split("__DOT__")[-2]
        if not hay or CO.RGB2DVI.match(inst) or (conexiones and not any(i == inst for i, _ in conexiones)):
            continue
        w = int(hi) - int(lo) + 1
        if tipo.startswith("VlWide"):
            res["mensajes"].append(dict(nivel="aviso", origen="ILA", texto=f"{inst}/probe{n} tiene {w} bits; el analizador muestra sondas de hasta 64."))
            continue
        lee.append(f"    case {len(sondas)}: return (uint64_t)t->rootp->{var};")
        sondas.append(dict(n=f"{inst}/probe{n}", c=conexiones.get((inst, int(n)), ""), w=w))
    if len(sondas) > 64:
        sondas, lee = sondas[:64], lee[:64]
        res["mensajes"].append(dict(nivel="aviso", origen="ILA", texto="Hay más de 64 sondas de ILA: el analizador muestra las 64 primeras."))
    # HDMI: entradas del primer rgb2dvi, que lee el monitor
    v = {}
    for x in re.findall(r"\b(?:CData|SData|IData|QData)/\*\d+:\d+\*/\s+(\w+__DOT__(vid_pdata|vid_phsync|vid_pvsync|vid_pvde|pixelclk));", h, re.I):
        if x[1].lower() not in v and (not v or x[0].split("__DOT__")[:-1] == next(iter(v.values())).split("__DOT__")[:-1]):
            v[x[1].lower()] = x[0]
    hd = len(v) == 5
    hdmi = (f"#define HAY_HDMI 1\nstatic inline void HDMI_V(Vsistema* t, uint32_t& dat, bool& hs, bool& vs, bool& de, bool& ck) {{\n"
            f"  dat = t->rootp->{v['vid_pdata']}; hs = t->rootp->{v['vid_phsync']}; vs = t->rootp->{v['vid_pvsync']}; de = t->rootp->{v['vid_pvde']}; ck = t->rootp->{v['pixelclk']};\n}}\n") if hd else "#define HAY_HDMI 0\n"
    (d / "ila.h").write_text("// Lo genera motor.py: sondas de la ILA que el puente vuelca en ila.csv\n#include \"Vsistema___024root.h\"\n"
                             f"#define NILA {len(sondas)}\nstatic inline uint64_t ILA_V(Vsistema* t, int k) {{\n  switch (k) {{\n" + "\n".join(lee) + "\n  }\n  (void)t; return 0;\n}\n" + hdmi)
    (d / "ila.json").write_text(json.dumps(sondas))


def lee_ila(so):
    f = Path(so).parent / "ila.json"
    return json.loads(f.read_text()) if f.exists() else []


def alias_include(sw, fs):
    """En Windows (Vitis) #include "Mi_IP.h" encuentra mi_ip.h; en Linux no. Se crea el nombre que pide el programa."""
    hay = {x.name.lower(): x.name for x in sw.iterdir() if x.suffix.lower() == ".h"}
    for t in fs.values():
        for n in re.findall(r'^\s*#\s*include\s*"([\w.]+)"', t, re.M):
            if n.lower() in hay and not (sw / n).exists():
                (sw / n).write_text(f'#include "{hay[n.lower()]}"\n', encoding="utf-8")


def compila_ps(p, ips, d, res, depura=False):
    if p.get("rtl"):
        return None          # sin procesador no hay programa
    lib = bsp()
    sw = d / "sw"; sw.mkdir()
    fs = p["fuentes"].get("ps7", {})
    if not any(n.endswith(".c") for n in fs):
        res["mensajes"].append(dict(nivel="error", origen="C", texto="El procesador no tiene ningún fichero .c")); raise Fallo
    for n, t in fs.items():
        (sw / n).write_text(t, encoding="utf-8")
    (sw / "xparameters.h").write_text(genera_xparameters(p, ips))
    gen = drivers(p)
    for n, t in gen.items():
        if not any(n.lower() == x.lower() for x in fs):
            (sw / n).write_text(t, encoding="utf-8")
    tabla = xgpio_g(p, ips)
    if tabla:    # el controlador xgpio con la tabla de este proyecto (en Vitis va en el BSP)
        gen["xgpio_g.c"] = tabla
        gen["xgpio_sinit.c"] = (ESW / "XilinxProcessorIPLib/drivers/gpio/src/xgpio_sinit.c").read_text(encoding="utf-8")
        for n in ("xgpio_g.c", "xgpio_sinit.c"):
            (sw / n).write_text(gen[n], encoding="utf-8")
    tabla = xtmrctr_g(p)
    if tabla:
        gen["xtmrctr_g.c"] = tabla
        gen["xtmrctr_sinit.c"] = (AQUI / "bsp/tmrctr/xtmrctr_sinit.c").read_text(encoding="utf-8")
        for n in ("xtmrctr_g.c", "xtmrctr_sinit.c"):
            (sw / n).write_text(gen[n], encoding="utf-8")
    cc = _cc(); cc.insert(1, f"-I{sw}")
    if depura:      # como la configuración Debug de Vitis: sin optimizar y con información de depuración
        cc = [x for x in cc if x != "-O2"] + ["-O0", "-g3"]
    alias_include(sw, {**fs, **gen})
    objs, mal = [], False
    for n in [n for n in fs if n.endswith(".c")] + [n for n in gen if n.endswith(".c") and not any(n.lower() == x.lower() for x in fs)]:
        sal, rc = _corre([*cc, "-Wall", "-Wno-unused-parameter", "-c", n, "-o", n + ".o"], sw, 60)
        ms = afina_c(_mensajes(sal, "C", sw), sal, fs)
        for m in ms:
            if re.search(r"XPAR_\w+", m["texto"]) and "undeclared" in m["texto"]:
                m["texto"] += " — ese nombre sale del diagrama: comprueba que el módulo está y que está conectado"
        res["mensajes"] += ms; mal |= rc != 0; objs.append(n + ".o")
    if mal:
        raise Fallo
    crt = lambda x: _corre([*cc, f"-print-file-name={x}"], sw, 10)[0].strip()
    sal, rc = _corre([*cc, "-nostartfiles", f"-Wl,-T,{AQUI/'bsp/lscript.ld'}", "-Wl,--gc-sections", "-Wl,--wrap=XScuGic_SetPriorityTriggerType", crt("crti.o"), crt("crtbegin.o"),
                      *objs, "-Wl,--start-group", lib, "-lc", "-lgcc", "-lm", "-Wl,--end-group", crt("crtend.o"), crt("crtn.o"), "-o", d/"app.elf"], sw, 60)
    if rc:
        res["mensajes"] += afina_c(_mensajes(sal, "C", sw), sal, fs) or [dict(nivel="error", origen="C", texto=sal.strip()[-500:])]
        raise Fallo
    return d / "app.elf"


def _rv_cc():
    return ["riscv64-unknown-elf-gcc", "-march=rv32imc_zicsr_zifencei", "-mabi=ilp32", "--specs=picolibc.specs", "-Os", "-ffunction-sections", "-fdata-sections",
            f"-I{NEORV32 / 'sw/lib/include'}"]


def lib_neorv32():
    """Biblioteca C de NEORV32 y su crt0, compiladas una vez. Sin neorv32_newlib.c (es para newlib): con picolibc,
    bsp_neorv32/sidilab_stdio.c lleva printf y getchar a la UART0."""
    fs = sorted(x for x in (NEORV32 / "sw/lib/source").glob("*.c") if x.name != "neorv32_newlib.c") + [AQUI / "bsp_neorv32/sidilab_stdio.c"]
    h = hashlib.sha256((" ".join(_rv_cc()) + "".join(x.read_text() for x in fs) + (NEORV32 / "sw/common/crt0.S").read_text()).encode()).hexdigest()[:16]
    d = CACHE / "neorv32" / h
    if (d / "libneorv32.a").exists():
        return d
    tmp = d.with_name(h + ".tmp"); shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    for f in [*fs, NEORV32 / "sw/common/crt0.S"]:
        sal, rc = _corre([*_rv_cc(), "-c", f, "-o", tmp / (f.stem + ".o")], tmp, 120)
        if rc:
            raise RuntimeError(f"No se pudo compilar {f.name} de NEORV32: {sal[-400:]}")
    _corre(["riscv64-unknown-elf-ar", "rcs", "libneorv32.a", *sorted(x.name for x in tmp.glob("*.o") if x.name != "crt0.o")], tmp, 60)
    shutil.rmtree(d, ignore_errors=True); tmp.rename(d)
    return d


def genera_xbus(p):
    """xbus.h: dirección de cada periférico Wishbone del bus externo del NEORV32, como el Address Editor de Vivado."""
    D = p.get("D") or {}
    s = ["/* Generado por SiDiLab a partir del diagrama: dirección de cada periférico del bus externo (XBUS) del NEORV32. No se edita. */",
         "#ifndef XBUS_H", "#define XBUS_H", ""]
    for b, a in D.get("wbbase", {}).items():
        s += [f"/* {b}: interfaz {D['ifz'][b]['wb']['nombre']} de {D['ifz'][b]['top']} */", f"#define XBUS_{b.upper()}_BASE 0x{a:08X}u", f"#define XBUS_{b.upper()}_SIZE 0x00010000u", ""]
    if not D.get("wbbase"):
        s += ["/* Ningún periférico en el XBUS: une la interfaz Wishbone de tu componente a XBUS del procesador. */", ""]
    return "\n".join(s + ["#endif", ""])


def compila_rv(p, d, res):
    """Programa del NEORV32: C -> ELF -> neorv32_raw_exe.hex (una palabra por línea) en la carpeta de la simulación."""
    if not p.get("cpu"):
        return None
    lib = lib_neorv32()
    sw = d / "rv"; sw.mkdir()
    fs = p["fuentes"].get(CPU, {})
    if not any(n.endswith(".c") for n in fs):
        res["mensajes"].append(dict(nivel="error", origen="C", texto="El procesador NEORV32 no tiene ningún fichero .c")); raise Fallo
    for n, t in fs.items():
        (sw / n).write_text(t, encoding="utf-8")
    (sw / "xbus.h").write_text(genera_xbus(p))
    alias_include(sw, fs)
    cc = [*_rv_cc(), f"-I{sw}"]
    objs, mal = [], False
    for n in [n for n in fs if n.endswith(".c")]:
        sal, rc = _corre([*cc, "-Wall", "-Wno-unused-parameter", "-c", n, "-o", n + ".o"], sw, 60)
        ms = afina_c(_mensajes(sal, "C", sw), sal, fs)
        for m in ms:
            if re.search(r"XBUS_\w+", m["texto"]) and "undeclared" in m["texto"]:
                m["texto"] += " — ese nombre sale del diagrama (xbus.h): comprueba que el periférico está unido a XBUS"
        res["mensajes"] += ms; mal |= rc != 0; objs.append(n + ".o")
    if mal:
        raise Fallo
    sal, rc = _corre([*cc, "-nostartfiles", "-T", NEORV32 / "sw/common/neorv32.ld", "-Wl,--defsym,__neorv32_rom_size=32k", "-Wl,--defsym,__neorv32_ram_size=16k",
                      "-Wl,--gc-sections", lib / "crt0.o", *objs, "-Wl,--start-group", lib / "libneorv32.a", "-lc", "-lgcc", "-Wl,--end-group", "-o", d / "rv.elf"], sw, 60)
    if rc:
        if "overflowed" in sal:
            res["mensajes"].append(dict(nivel="error", origen="C", texto="El programa no cabe en la memoria del NEORV32 (32 KB de IMEM y 16 KB de DMEM). Quita printf de números con decimales o tablas grandes."))
        else:
            res["mensajes"] += afina_c(_mensajes(sal, "C", sw), sal, fs) or [dict(nivel="error", origen="C", texto=sal.strip()[-500:])]
        raise Fallo
    _corre(["riscv64-unknown-elf-objcopy", "-O", "binary", d / "rv.elf", d / "rv.bin"], d, 30)
    b = (d / "rv.bin").read_bytes(); b += bytes(-len(b) % 4)
    (d / "neorv32_raw_exe.hex").write_text("".join(f"{int.from_bytes(b[i:i + 4], 'little'):08x}\n" for i in range(0, len(b), 4)))
    return d / "rv.elf"


def _tiempos(p):
    """Avanza la simulacion y, si el terminal envia texto, entrega cada caracter a 115200 baudios."""
    fin, t, o = p["ms"] / 1000, 0.0, []
    if p["rx"]["texto"]:
        t = max(1e-6, p["rx"]["ms"] / 1000)
        if t < fin:
            o.append(f'emulation RunFor "{t:.6f}"')
            for x in p["rx"]["texto"]:
                o.append(f"sysbus.uart1 WriteChar {ord(x)}")
                if t + 8.7e-5 >= fin:
                    break
                o.append('emulation RunFor "0.000087"'); t += 8.7e-5
        else:
            t = 0.0
    return "\n".join([*o, f'emulation RunFor "{max(1e-6, fin - t):.6f}"'])


def prepara(p, ips, so, elf, d, ruta, final):
    """conf.txt y run.resc. final: lo que se ejecuta tras cargar el programa (tiempos y quit, o nada en una sesión)."""
    ent, dev, ana_src = ruta
    g = p["gen"]; pin = lambda d_, n: (dev.get(d_) or {}).get(n, -1)
    (d / "conf.txt").write_text(" ".join(map(str, [*g[0], *g[1], *ana_src, p["sw"], *(x for b in (p["btn"] + [(0.0, 0.0)] * 4)[:4] for x in b),
        *(pin("ad1", n) for n in ("CS", "SCLK")), *(pin("da2", n) for n in ("SYNC", "SCLK", "DINA", "DINB")), len(ent), *(x for kv in ent.items() for x in kv),
        p["psw"], *(x for b in p["pbtn"] for x in b), *(pin("kypd", f"COL{i}") for i in (1, 2, 3, 4)), *(x for b in p["kypd"] for x in b),
        *p["enc"]["giro"], *p["enc"]["btn"], p["enc"]["sw"], *(pin("cls", n) for n in ("SS", "MOSI", "SCK")), *(pin("oled", n) for n in ("CS", "SDIN", "SCLK", "DC", "RES", "VBATC", "VDDC")), *(pin("hb5", n) for n in ("DIR", "EN")), p.get("rebotes", 0),
        p["baudios"], len(p["btn"]), *(x for b in p["btn"] for x in b), len(dev["_placa"]["led"]), *dev["_placa"]["led"], *dev["_placa"]["seg"], dev["_placa"]["utx"], *dev["_placa"]["vga"], dev["_placa"]["hdmi"],
        *dev["_placa"]["acl"], *(pin("acl2", n) for n in ("CS", "SCLK", "MOSI")), *p["sens"], *dev["_placa"]["aud"], *dev["_placa"]["mic"],
        (p["mic"] - 1) if p["mic"] and p["salida"][p["mic"] - 1] else -1, *dev["_placa"]["tmp"], p.get("real", 0)])))
    n = max(1, len(irqs(p, ips)))
    gic = ("0 -> gic@29" if n == 1 else f"[0-{n-1}] -> gic@[29-{28+n}]")
    fin = max([b for b, _ in mapa_axi(p, ips)] + [BASE_AXI + 0x20000]) + 0x10000 - BASE_AXI   # hasta el último IP
    # Los temporizadores de la CPU (privado y global) cuentan en la Zybo a CPU / 2 = 333 MHz, que es lo que suponen
    # COUNTS_PER_SECOND, usleep y XScuTimer; la plataforma de Renode trae 667 y 433 MHz, y solo se fijan al crearla.
    (d / "zynq.repl").write_text(zynq_repl())
    (d / "run.resc").write_text(f'''mach create "zybo"
machine LoadPlatformDescription @{d}/zynq.repl
machine LoadPlatformDescriptionFromString "pl: CoSimulated.CoSimulatedPeripheral @ sysbus <0x43C00000, +0x{fin:X}> {{ frequency: {p['fclk']}; limitBuffer: 50; timeout: 10000; {gic}; cosimToRenodeSignalRange: <0, +{n}> }}"
pl SimulationFilePathLinux @{so}
sysbus.uart1 CreateFileBackend @{d}/uart.txt true
python """
m = self.Machine
_f = open('{d}/uart_t.txt', 'w')
def _ch(c):
    _f.write('%d,%.9f\\n' % (c, m.ElapsedVirtualTime.TimeElapsed.TotalSeconds)); _f.flush()
m['sysbus.uart1'].CharReceived += _ch
"""
sysbus LoadELF @{elf}
sysbus WriteDoubleWord 0xE0001000 0x114
{final}
''')
    return dict(os.environ, SALIDA=str(d), HOME=str(d), DOTNET_BUNDLE_EXTRACT_BASE_DIR=str(CACHE / "dotnet"))


def zynq_repl():
    x = (RENODE / "platforms/cpus/zynq-7000.repl").read_text()
    for nom, f in (("privateTimer", "667000000"), ("globalTimer", "433333333")):
        x, n = re.subn(r"(^" + nom + r":[^\n]*\n(?:[ \t][^\n]*\n)*?[ \t]+frequency: )" + f, r"\g<1>333333343", x, flags=re.M)
        if n != 1:
            raise RuntimeError(f"zynq-7000.repl: no encuentro la frecuencia de {nom}")
    return x


def aviso_sleep(p, sm):
    """Un sleep() más largo que la simulación deja el programa parado sin que se vea por qué."""
    num = lambda x: f"{x:g}".replace(".", ",")
    for n, t in p["fuentes"].get("ps7", {}).items():
        limpio = re.sub(r"/\*.*?\*/|//[^\n]*", lambda m: re.sub(r"[^\n]", " ", m[0]), t, flags=re.S)
        for m in re.finditer(r"\b(u?)sleep\s*\(\s*(\d+)[uUlL]*\s*\)", limpio):
            ms = int(m[2]) / 1000 if m[1] else int(m[2]) * 1000
            if ms >= p["ms"]:
                sm("aviso", f"{m[0]} espera {num(ms)} ms y la simulación dura {num(p['ms'])} ms: si el programa pasa por ahí, no llega a lo que va después. "
                   "Acorta la espera mientras pruebas o usa En directo.", fichero=n, linea=limpio.count("\n", 0, m.start()) + 1, col=1)
                return


def avisos_log(log, sm):
    if "SIN_IP" in log:
        sm("error", "El programa accede a una dirección de la PL donde no hay ningún módulo conectado.")
    if "AXI_ESCRITURA" in log or "AXI_LECTURA" in log:
        sm("error", "Un módulo no responde en el bus AXI4-Lite. Revisa la parte AXI si la has modificado.")
    for a in sorted(set(re.findall(r"non existing peripheral at (0x[0-9A-F]+)", log)) - {"0xF800D010"})[:5]:
        sm("aviso", f"El programa accede a {a}, donde no hay ningún periférico.")


def protocolo(txt, ips, dev, res, sm, antes=None):
    """Tramas de los Pmod. antes: lo acumulado hasta el tramo anterior (sesión), para avisar solo de lo nuevo."""
    for l in txt.splitlines():
        x = l.split(",")
        if x[0] == "ADT" and len(x) == 10:
            st, sp, by, nk, le, mala, ra = map(int, x[1:8]); f = float(x[8]); a = (antes or {}).get("ADT", {})
            res["protocolo"]["ADT"] = dict(starts=st, stops=sp, bytes=by, nack=nk, lecturas=le, fscl=f, rapidas=ra)
            if not a and st == 0:
                sm("aviso", "Sensor de temperatura: no ha recibido ninguna condición de START (SDA baja con SCL a 1). Comprueba SCL y SDA, y que SDA se suelta con 'Z'.")
            if nk > a.get("nack", 0):
                sm("aviso", f"Sensor de temperatura: no ha contestado (NACK) a la dirección 0x{mala:02X}. La suya es 0x4B: el primer byte es 0x96 para escribir y 0x97 para leer.")
            if ra > a.get("rapidas", 0):
                sm("aviso", f"Sensor de temperatura: SCL llega a {f / 1e3:.0f} kHz y el ADT7420 admite hasta 400 kHz.")
            continue
        if x[0] == "AUDIO" and len(x) == 7:
            n_, on, tot, fl = map(int, x[1:5]); vmin, vmax = float(x[5]), float(x[6]); a = (antes or {}).get("AUDIO", {})
            res["protocolo"]["AUDIO"] = dict(muestras=n_, encendido=round(on / tot, 3) if tot else 0, flancos=fl, vmin=vmin, vmax=vmax)
            if not a and tot:
                if fl == 0:
                    sm("aviso", "Audio: AUD_PWM no cambia en toda la simulación; el altavoz no suena. Genera un PWM (cientos de kHz) cuyo ciclo de trabajo siga la forma de onda.")
                elif on == 0:
                    sm("aviso", "Audio: AUD_SD está a 0 y el amplificador está apagado. Ponlo a 1 para oír el altavoz.")
            continue
        if x[0] == "MIC" and len(x) == 5:
            fl, fmin, fmax, src = int(x[1]), float(x[2]), float(x[3]), int(x[4]); a = (antes or {}).get("MIC", {})
            res["protocolo"]["MIC"] = dict(flancos=fl, fmin=fmin, fmax=fmax, oye=src + 1)
            if not a:
                if fl == 0:
                    sm("aviso", "Micrófono: MIC_CLK no cambia; sin reloj el micrófono no da datos. Usa un reloj de 1 a 3,3 MHz.")
                elif fmax > 3.3e6 * 1.02 or (fl > 4 and fmin < 1e6 * 0.98):
                    sm("aviso", f"Micrófono: MIC_CLK va de {f'{fmin / 1e6:.2f}'.replace('.', ',')} a {f'{fmax / 1e6:.2f}'.replace('.', ',')} MHz y el ADMP421 necesita de 1 a 3,3 MHz.")
                if src < 0:
                    sm("info", "Micrófono: no oye nada (el generador elegido está apagado o no hay ninguno elegido en el altavoz del banco).")
            continue
        if x[0] == "ACL" and len(x) == 11:
            n_, (by, co, ra, sm_, ras, mm, lid, mi), f = x[1], map(int, x[2:5] + x[6:11]), float(x[5])
            nom = "Acelerómetro (ADXL362)" if n_ == "ACL" else "Pmod ACL2"
            a = (antes or {}).get(n_, {}); res["protocolo"][n_] = dict(bytes=by, cortos=co, fsclk=f, rapidas=ra, sin_medir=sm_, raras=ras, modo=mm, midiendo=mi)
            if by == 0 and not a:
                sm("aviso", f"{nom}: no ha recibido ningún byte. Comprueba CS (a 0 durante la trama), SCLK y MOSI.")
            if co > a.get("cortos", 0):
                sm("aviso", f"{nom}: {co - a.get('cortos', 0)} bytes cortados: CS subió antes de los 8 flancos de SCLK.")
            if ra > a.get("rapidas", 0):
                sm("aviso", f"{nom}: SCLK llega a {f'{f / 1e6:.1f}'.replace('.', ',')} MHz; el máximo del ADXL362 es 8 MHz (mejor de 1 a 5).")
            if mm > a.get("modo", 0):
                sm("aviso", f"{nom}: SCLK estaba a 1 al bajar CS. El ADXL362 usa el modo 0 de SPI: SCLK en reposo a 0.")
            if ras > a.get("raras", 0):
                sm("aviso", f"{nom}: ha recibido {ras - a.get('raras', 0)} órdenes desconocidas. El primer byte es 0x0A (escribir), 0x0B (leer) o 0x0D (FIFO).")
            if sm_ > a.get("sin_medir", 0):
                sm("aviso", f"{nom}: se han leído los datos sin activar el modo medida, así que valen 0. Escribe 0x02 en POWER_CTL (0x2D): 0x0A 0x2D 0x02.")
            continue
        if x[0] == "HB5X" and len(x) == 2:
            n_ = int(x[1]); a = (antes or {}).get("HB5", {})
            res["protocolo"]["HB5"] = dict(dir_en=n_)
            if n_ > a.get("dir_en", 0):
                sm("aviso", f"Pmod HB5: DIR ha cambiado {n_ - a.get('dir_en', 0)} veces con EN a 1. En la placa real eso puede cortocircuitar el puente en H: pon EN a 0, cambia DIR y vuelve a activar EN.")
            continue
        if x[0] == "UARTX" and len(x) == 4:
            by, er, bd = map(int, x[1:]); a = (antes or {}).get("UART", {})
            res["protocolo"]["UART"] = dict(bytes=by, errores=er)
            if er > a.get("errores", 0):
                sm("aviso", f"UART: {er - a.get('errores', 0)} {'byte' if er - a.get('errores', 0) == 1 else 'bytes'} con error de trama (el bit de parada no estaba a 1). ¿Coinciden la velocidad del terminal ({bd} baudios) y la de tu diseño?")
            continue
        if x[0] == "VGA" and len(x) == 8:
            fr, hper, hpul, vper, vpul, hinv, vinv = map(int, x[1:]); a = (antes or {}).get("VGA", {})
            fc = float((res.get("trazas") or {}).get("fclk") or 100e6)
            res["protocolo"]["VGA"] = dict(fotogramas=fr, linea_us=round(hper / fc * 1e6, 2) if hper else 0, lineas=vper, hsync_us=round(hpul / fc * 1e6, 2) if hpul else 0, vsync_lineas=vpul)
            if not a and not fr:
                sm("aviso", "VGA: el monitor no ha recibido ninguna imagen completa. Cada imagen tarda 16,7 ms y la primera empieza tras el primer VSYNC: simula al menos 35 ms." if hper else "VGA: no llega HSYNC (no cambia). Comprueba el contador horizontal y el pin de vga_hs en el XDC.")
            if not a:
                if hper and not 0.98 < hper / fc / 31.778e-6 < 1.02:
                    sm("aviso", f"VGA: cada línea dura {f'{hper / fc * 1e6:.2f}'.replace('.', ',')} µs y en 640 × 480 a 60 Hz son 31,78 µs (800 píxeles de unos 40 ns). Revisa el divisor del reloj de píxel y los contadores.")
                if vper and not 520 <= vper <= 530:
                    sm("aviso", f"VGA: cada imagen tiene {vper} líneas y en 640 × 480 a 60 Hz son 525 (480 visibles, 10 + 2 + 33 de sincronismo y pórticos).")
                if hpul and hper and not 0.08 < hpul / hper < 0.16:
                    sm("aviso", f"VGA: el pulso de HSYNC dura {f'{hpul / fc * 1e6:.2f}'.replace('.', ',')} µs y deberían ser 3,81 µs (96 píxeles). ¿Está invertida la polaridad?")
                if hinv or vinv:
                    sm("info", "VGA: " + " y ".join(n for n, s in (("HSYNC", hinv), ("VSYNC", vinv)) if s) + " va con el pulso a 1; en 640 × 480 a 60 Hz los dos pulsos son a 0. Muchos monitores lo aceptan igual.")
            continue
        if x[0] == "HDMI" and len(x) == 8:
            fr, per, htot, hact, vtot, vact, vde = map(int, x[1:]); a = (antes or {}).get("HDMI", {})
            fc = float((res.get("trazas") or {}).get("fclk") or 125e6); fpx = fc / per if per else 0
            res["protocolo"]["HDMI"] = dict(fotogramas=fr, pixel_mhz=round(fpx / 1e6, 2), pixeles_linea=htot, visibles=hact, lineas=vtot, lineas_visibles=vact)
            if not a:
                if not per:
                    sm("aviso", "HDMI: PixelClk del rgb2dvi no cambia. Únelo al reloj de píxel (clk_out1 del Clocking Wizard, 25 MHz).")
                elif not vde:
                    sm("aviso", "HDMI: vid_pVDE nunca vale 1, así que el monitor no recibe ningún píxel. Ponlo a 1 en la zona visible (640 × 480).")
                else:
                    if not 0.98 < fpx / 25.175e6 < 1.02 and not 0.98 < fpx / 25e6 < 1.02:
                        sm("aviso", "HDMI: el reloj de píxel va a " + f"{fpx / 1e6:.2f}".replace(".", ",") + f" MHz y en 640 × 480 a 60 Hz son 25,175 MHz (vale 25). " + ("Es el reloj de la placa: usa clk_out1 del Clocking Wizard." if fpx > 100e6 else "Revisa el Clocking Wizard."))
                    if hact and hact != 640:
                        sm("aviso", f"HDMI: cada línea tiene {hact} píxeles visibles (vid_pVDE a 1) y deberían ser 640.")
                    if vact and vact != 480:
                        sm("aviso", f"HDMI: cada imagen tiene {vact} líneas visibles y deberían ser 480.")
                    if htot and not 790 <= htot <= 810:
                        sm("aviso", f"HDMI: cada línea dura {htot} píxeles y en 640 × 480 a 60 Hz son 800 (640 visibles, 16 + 96 + 48 de pórticos y sincronismo).")
                    if vtot and not 520 <= vtot <= 530:
                        sm("aviso", f"HDMI: cada imagen tiene {vtot} líneas y en 640 × 480 a 60 Hz son 525.")
                    if not fr:
                        sm("aviso", "HDMI: el monitor no ha recibido ninguna imagen completa: cada una tarda 16,7 ms, simula al menos 35 ms.")
            continue
        if x[0] == "OLEDX" and len(x) == 4 and "OLED" in res["protocolo"]:
            sv, mo, ns = map(int, x[1:]); a = (antes or {}).get("OLED", {})
            res["protocolo"]["OLED"].update(sin_vdd=sv, mal_on=mo, nosim=ns)
            if sv > a.get("sin_vdd", 0):
                sm("aviso", f"Pmod OLED: {sv - a.get('sin_vdd', 0)} bytes enviados con la lógica apagada (VDDC a 1): el controlador no los recibe. Pon VDDC a 0 y espera 1 ms antes de enviar.")
            if mo > a.get("mal_on", 0):
                sm("aviso", "Pmod OLED: se ha encendido la pantalla (AF) sin la bomba de carga (8D 14) o sin el panel (VBATC a 0). Sigue la secuencia de encendido de la ficha.")
            if ns > a.get("nosim", 0):
                sm("aviso", "Pmod OLED: ha recibido comandos que SiDiLab no simula; la imagen puede no coincidir con la real.")
            continue
        if x[0] == "PROTOX" and len(x) == 9:
            # AD1 y DA2: tramas seguidas (AD1, < 1 µs), largas (> 16 flancos), CS a 0 sin subir, primera y última trama
            # (ciclos) y, en el DA2, tramas con PD distinto de 00 y la última de ellas.
            n, (se, la, ab, pri, ult, ap, pal) = x[1], map(int, x[2:9])
            if n not in ("AD1", "DA2") or not {"CS", "SYNC", "SCK"} & set(dev.get(n.lower()) or {}):
                continue
            q = res["protocolo"].setdefault(n, {}); tr = q.get("tramas", 0)
            q.update(seguidas=se, largas=la, abierta=ab, apagadas=ap, ciclos_por_trama=round((ult - pri) / (tr - 1)) if tr > 1 and ult > pri else 0)
            a = (antes or {}).get(n, {}); cs = "CS" if n == "AD1" else "SYNC"
            if se > a.get("seguidas", 0):
                sm("aviso", f"Pmod AD1: {se - a.get('seguidas', 0)} conversiones empiezan menos de 1 µs después de la anterior. El AD7476A hace como mucho un millón de muestras por segundo: deja al menos 1 µs entre dos bajadas de CS.")
            if la > a.get("largas", 0):
                sm("aviso", f"Pmod AD1: {_tramas(la - a.get('largas', 0))} con más de 16 flancos de bajada de SCLK. Desde el flanco 16 el AD7476A deja D0 y D1 en alta impedancia: lee los 16 bits y sube CS." if n == "AD1" else
                   f"Pmod DA2: {_tramas(la - a.get('largas', 0))} con más de 16 flancos de bajada de SCLK. El DAC121S101 se queda con los 16 primeros bits e ignora el resto: si el dato va desplazado, la tensión no será la que esperas.")
            if ab and not a.get("abierta"):
                sm("aviso", f"Pmod {n}: {cs} sigue a 0 después de 16 flancos y SCLK no para. Sube {cs} al terminar cada trama: " + ("cada conversión empieza al bajar CS." if n == "AD1" else "el DAC solo coge un dato nuevo cada vez que SYNC baja."))
            if ap > a.get("apagadas", 0):
                sm("aviso", f"Pmod DA2: {_tramas(ap - a.get('apagadas', 0))} con los bits de apagado PD1 PD0 (bits 13 y 12) distintos de 00, y el DAC apaga su salida: cae a 0 V o, en alta impedancia (11), se queda un rato en la última tensión. La última palabra fue {pal >> 14:02b} {pal >> 12 & 3:02b} {pal & 0xfff:012b}: deben ir dos bits a 0, PD1 PD0 = 00 y los 12 bits del dato.")
            continue
        if x[0] == "PROTO" and len(x) == 6:
            n, tr, co, ra, f = x[1], *map(int, x[2:5]), float(x[5])
            res["protocolo"][n] = dict(tramas=tr, incompletas=co, fsclk=f)
            a = (antes or {}).get(n, dict(tramas=0, incompletas=0, rapidas=0))
            res["protocolo"][n]["rapidas"] = ra
            blo = "axi_" + n.lower()
            if not {"CS", "SYNC", "SS", "SCK"} & set(dev.get(n.lower()) or {}):
                continue
            cls = n in ("CLS", "OLED")
            if tr == 0:
                sm("aviso", f"Pmod {n}: no ha recibido ninguna trama. Si el programa lo usa, revisa " + (f"{n.lower()}_ctrl.vhd." if blo in ips else "el controlador que lo maneja."))
            if co > a["incompletas"]:
                sm("aviso", f"Pmod {n}: " + ((f"{co - a['incompletas']} bytes cortados" if co - a['incompletas'] != 1 else "1 byte cortado") + ": SS subió antes de los 8 flancos de subida de SCK." if cls else f"{_tramas(co - a['incompletas'])} con menos de 16 flancos de bajada."))
            if ra > a["rapidas"]:
                mhz = f"{f / 1e6:.1f}".replace(".", ",")
                sm("aviso", f"Pmod OLED: SCLK llega a {mhz} MHz; el máximo es 10 MHz." if n == "OLED" else f"Pmod {n}: SCK llega a {f/1e3:.0f} kHz; el máximo es 625 kHz." if cls else f"Pmod {n}: SCLK llega a {mhz} MHz; el máximo es {20 if n == 'AD1' else 30} MHz.")


LIM_TRAZAS = 60000


def ejecuta(p, ips, so, elf, d, res, ruta):
    env = prepara(p, ips, so, elf, d, ruta, _tiempos(p) + "\nquit")
    solo = solo_pl(p, ips, so)
    if p.get("cpu") and p["ms"] > MS_CPU:
        res["mensajes"].append(dict(nivel="error", origen="Simulación", texto=f"Con el procesador NEORV32 cada simulación dura como mucho {MS_CPU:g} ms.")); return
    if not solo and p["ms"] > MS_RENODE:
        res["mensajes"].append(dict(nivel="error", origen="Simulación", texto=AVISO_LARGO)); return
    if solo:
        try:
            rx = f"rx {round(p['rx']['ms'] * p['fclk'] / 1000)} {p['rx']['texto'].encode('latin-1').hex()}\n" if p["rtl"] and p["rx"]["texto"] else ""
            rx += "".join(f"ps2 {round(ms * p['fclk'] / 1000)} {h}\n" for ms, h in p["teclado"]) if p["rtl"] else ""
            r = subprocess.run([solo], input=f"{rx}run {round(p['ms'] * p['fclk'] / 1000)} {d / 'fin'}\nquit\n", cwd=d, env=env, capture_output=True, text=True, timeout=90)
            log, rc = r.stdout + r.stderr + ("Machine paused" if (d / "fin").exists() else ""), r.returncode
        except subprocess.TimeoutExpired:
            log, rc = "", None
    else:
        log, rc = _corre([RENODE / "renode", "--disable-xwt", "--console", "--plain", d / "run.resc"], d, 90, env)
    res["solo_pl"] = bool(solo)
    lee = lambda n: (d / n).read_text(errors="replace") if (d / n).exists() else ""
    crudo = [[int(a), round(float(b) * p['fclk'])] for a, b in (l.split(",") for l in lee("uart_t.txt").splitlines() if l.count(",") == 1)]
    # Como un terminal real: "\r\n", el "\n\r" de las plantillas de Xilinx y el "\r\r\n" de su printf son un solo salto de línea
    res["uart"] = re.sub(r"\r*\n\r?|\r+", "\n", "".join(chr(c) for c, _ in crudo))[:20000] if crudo else lee("uart.txt")[:20000]
    res["uart_t"] = crudo[:4000]
    sm = lambda niv, t, **k: res["mensajes"].append(dict(nivel=niv, texto=t, origen="Simulación", **k))
    avisos_log(log, sm)
    if elf:
        aviso_sleep(p, sm)
    if rc is None:
        sm("error", "La simulación ha superado el tiempo máximo. Reduce la duración.")
    elif "Machine paused" not in log:
        sm("error", "El simulador se ha detenido antes de terminar. ¿Hay un lazo combinacional en el VHDL? " + log.strip()[-300:])
    dig = [list(map(int, x)) for x in (l.split(",") for l in lee("digital.csv").splitlines()) if len(x) == 2 and x[1]]
    ana = [list(map(float, x)) for x in (l.split(",") for l in lee("analogico.csv").splitlines()) if len(x) == 3 and x[2]]
    if len(dig) > LIM_TRAZAS:
        dig = dig[:LIM_TRAZAS]; sm("aviso", "Hay demasiados cambios digitales: el analizador muestra solo el principio.")
    res["trazas"] = dict(fclk=p["fclk"], senales=[s[0] for s in digitales(ips, p)[:MAX_DIG]] + ["_ad1_d0", "_ad1_d1"], digital=dig, dac=ana[:LIM_TRAZAS],
                         ciclos=int(p["ms"] * p["fclk"] / 1000), c0=0)
    protocolo(lee("protocolo.txt"), ips, ruta[1], res, sm)
    res["trazas"]["cls"] = cls_trazas(lee("cls.csv").splitlines(), 0)[0]
    res["trazas"]["oled"] = oled_trazas(lee("oled.csv").splitlines(), 0)[0]
    res["trazas"]["motor"] = motor_trazas(lee("motor.csv").splitlines(), 0)[0]
    res["trazas"]["leds"] = serie_trazas(lee("leds.csv").splitlines(), 0, n=1)[0]
    res["trazas"]["seg7"] = serie_trazas(lee("seg7.csv").splitlines(), 0, n=8)[0]
    res["trazas"]["pmods"] = serie_trazas(lee("pmods.csv").splitlines(), 0, n=1)[0]     # salidas de los Pmod SWT, BTN y ENC (bits en puente.cpp)
    res["trazas"]["vga"] = vga_trazas(d, lee("vga.csv").splitlines(), 0)
    res["trazas"]["audio"] = audio_trazas(lee("audio.csv").splitlines(), 0)
    res["trazas"].update(depura_trazas(lee("ila.csv").splitlines(), lee("axi.csv").splitlines(), lee_ila(so), sm)[0])


def png(rgb12, w=640, h=480):
    """Fotograma de 24 bits (3 bytes por píxel, R G B) a PNG en base64, sin bibliotecas externas."""
    import base64, struct, zlib
    filas = bytearray()
    for y in range(h):
        filas.append(0); filas += rgb12[y * w * 3:(y + 1) * w * 3]
    trozo = lambda k, x: struct.pack(">I", len(x)) + k + x + struct.pack(">I", zlib.crc32(k + x) & 0xFFFFFFFF)
    return "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                                                         + trozo(b"IDAT", zlib.compress(bytes(filas), 6)) + trozo(b"IEND", b"")).decode()


MAX_VGA = 12


def audio_trazas(lineas, c0, c1=None):
    """Salida del filtro de audio a 48 kHz: {c0: primer ciclo, dc: ciclos por muestra, v: [voltios]}, o None."""
    c, v = [], []
    for l in lineas:
        x = l.split(",")
        if len(x) == 2 and x[0].isdigit() and x[1]:
            k = int(x[0])
            if k >= c0 and (c1 is None or k < c1):
                c.append(k); v.append(round(float(x[1]), 3))
    if not c:
        return None
    return dict(c0=c[0], dc=(c[-1] - c[0]) / (len(c) - 1) if len(c) > 1 else 0, v=v[:480000])


def vga_trazas(d, lineas, c0, c1=None):
    """Fotogramas del monitor VGA: [[ciclo, png], ...]; solo los que cambian, y como mucho MAX_VGA (los últimos)."""
    out, prev = [], None
    for l in lineas:
        x = l.split(",")
        if len(x) != 2 or not x[0].isdigit() or not x[1].isdigit():
            continue
        c = int(x[1])
        if c < c0 or (c1 is not None and c >= c1):
            continue
        f = Path(d) / f"vga_{x[0]}.bin"
        if not f.exists():
            continue
        crudo = f.read_bytes()
        if crudo != prev:
            out.append([c - c0, crudo]); prev = crudo
    return [[c, png(b)] for c, b in out[-MAX_VGA:]]


def cls_trazas(lineas, c0, c1=None, previo=None):
    """Estados del Pmod CLS: [ciclo relativo a c0, banderas, línea 1, línea 2]. Banderas: bit 0 pantalla encendida, 1 luz,
    2-3 cursor (0 apagado), 4 fila del cursor y 5-10 su columna visible (63: fuera de la vista). El primero es el estado al empezar."""
    ult, sal = previo, []
    for l in lineas:
        x = l.split(",")
        if len(x) != 3 or not x[0].isdigit() or len(x[2]) != 64:
            continue
        c = int(x[0]); t = bytes.fromhex(x[2]).decode("latin-1"); e = [int(x[1]), t[:16], t[16:]]
        if c < c0: ult = e
        elif c1 is None or c < c1: sal.append([c - c0, *e])
    if sal and sal[0][0] == 0 or ult is None:
        return sal, (sal[-1][1:] if sal else ult)
    return [[0, *ult], *sal], (sal[-1][1:] if sal else ult)


def serie_trazas(lineas, c0, c1=None, previo=None, n=1):
    """Líneas «ciclo,v1,...,vn» del puente (LEDs y display de la placa): [ciclo relativo a c0, v1, ..., vn]."""
    ult, sal = previo, []
    for l in lineas:
        x = l.split(",")
        if len(x) != n + 1 or not x[0].isdigit():
            continue
        c, e = int(x[0]), [int(v) for v in x[1:]]
        if c < c0: ult = e
        elif c1 is None or c < c1: sal.append([c - c0, *e])
    sal = sal[:LIM_TRAZAS]
    if sal and sal[0][0] == 0 or ult is None:
        return sal, (sal[-1][1:] if sal else ult)
    return [[0, *ult], *sal], (sal[-1][1:] if sal else ult)


def motor_trazas(lineas, c0, c1=None, previo=None):
    """Motor del Pmod HB5: [ciclo relativo a c0, rpm del eje de salida, ángulo en grados]."""
    ult, sal = previo, []
    for l in lineas:
        x = l.split(",")
        if len(x) != 3 or not x[0].isdigit():
            continue
        c = int(x[0]); e = [int(x[1]) / 10, int(x[2]) / 10]
        if c < c0: ult = e
        elif c1 is None or c < c1: sal.append([c - c0, *e])
    if len(sal) > 20000:
        sal = sal[::len(sal) // 10000 + 1]
    if sal and sal[0][0] == 0 or ult is None:
        return sal, (sal[-1][1:] if sal else ult)
    return [[0, *ult], *sal], (sal[-1][1:] if sal else ult)


def oled_trazas(lineas, c0, c1=None, previo=None):
    """Imágenes del Pmod OLED: [ciclo relativo a c0, banderas (bit 0 visible, 1-8 contraste), 32 filas de 128 bits en hexadecimal]."""
    ult, sal = previo, []
    for l in lineas:
        x = l.split(",")
        if len(x) != 3 or not x[0].isdigit() or len(x[2]) != 1024:
            continue
        c = int(x[0]); e = [int(x[1]), x[2]]
        if c < c0: ult = e
        elif c1 is None or c < c1: sal.append([c - c0, *e])
    if len(sal) > 2000:
        sal = sal[:2000]
    if sal and sal[0][0] == 0 or ult is None:
        return sal, (sal[-1][1:] if sal else ult)
    return [[0, *ult], *sal], (sal[-1][1:] if sal else ult)


def depura_trazas(lin_i, lin_x, sondas, sm, c0=0, c1=None, previo=None):
    """Sondas de la ILA (valores en hexadecimal: pueden pasar de 53 bits) y transacciones AXI, con ciclos relativos a c0."""
    ini, cam, axi = dict(previo or {}), [], []
    for l in lin_i:
        x = l.split(",")
        if len(x) == 3 and x[0].isdigit() and x[1].isdigit():
            c, k = int(x[0]), int(x[1])
            if c < c0: ini[k] = x[2]
            elif c1 is None or c < c1: cam.append([c - c0, k, x[2]])
    for l in lin_x:
        x = l.split(",")
        if len(x) == 4 and x[0].isdigit() and x[1] in "WR":
            c = int(x[0])
            if c >= c0 and (c1 is None or c < c1): axi.append([c - c0, x[1], BASE_AXI + int(x[2], 16), int(x[3], 16)])   # el puente ve la dirección dentro de la zona de la PL
    if len(cam) > LIM_TRAZAS:
        cam = cam[:LIM_TRAZAS]; sm("aviso", "La ILA tiene demasiados cambios: muestra solo el principio. Acorta la duración.")
    if len(axi) > LIM_TRAZAS:
        axi = axi[:LIM_TRAZAS]; sm("aviso", "Hay demasiadas transacciones AXI: se muestran solo las primeras.")
    return dict(ila=dict(sondas=sondas, inicio=[[k, v] for k, v in sorted(ini.items())], cambios=cam), axi=axi), ini


@con_placa
def simula(proyecto):
    p = revisa(proyecto)
    res = dict(ok=False, mensajes=comprueba_diagrama(p), uart="", trazas=None, protocolo={}, pines={})
    if any(m["nivel"] == "error" for m in res["mensajes"]):
        return res
    ips = activas(p)
    with _cerrojo:
        CACHE.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="sidilab_") as t:
            d = Path(t)
            try:
                diseno(p, res)
                ruta = rutas(p, ips, res)
                if any(m["nivel"] == "error" for m in res["mensajes"]):
                    raise Fallo
                so = compila_pl(p, ips, res)
                compila_rv(p, d, res)
                elf = compila_ps(p, ips, d, res)
                ejecuta(p, ips, so, elf, d, res, ruta)
            except Fallo:
                return res
    res["ok"] = not any(m["nivel"] == "error" for m in res["mensajes"])
    return res


def cabeceras():
    """Las cabeceras de Xilinx con las que se compila el C, para consultarlas en solo lectura (como bsp/include en Vitis)."""
    d, s = ESW / "XilinxProcessorIPLib/drivers", ESW / "lib/bsp/standalone/src"
    fs = [d / "gpio/src/xgpio.h", AQUI / "bsp/tmrctr/xtmrctr.h", AQUI / "bsp/tmrctr/xtmrctr_l.h", d / "scugic/src/xscugic.h", d / "scutimer/src/xscutimer.h", d / "uartps/src/xuartps_hw.h",
          s / "arm/cortexa9/xtime_l.h", s / "common/sleep.h", s / "arm/common/xil_exception.h", s / "common/xil_io.h", s / "common/xil_printf.h"]
    return {f.name: f.read_text(encoding="utf-8", errors="replace") for f in fs if f.is_file()}


@con_placa
def generados(proyecto):
    """Ficheros que se muestran en solo lectura."""
    p = revisa(proyecto)
    ips = activas(p)
    m = dict(mensajes=[])
    try:
        diseno(p, m)
    except Fallo:
        p["D"] = None     # con errores en los componentes propios se enseña lo que se pueda
    err = [x["texto"] for x in m["mensajes"] if x["nivel"] == "error"]
    cab = "".join(f"-- ERROR: {t}\n" for t in err) + ("-- Los componentes propios no aparecen hasta que se corrijan.\n\n" if err else "")
    r = {"sistema.vhd": cab + genera_vhdl(ips, p), **({"xbus.h": genera_xbus(p)} if p.get("cpu") else {"xparameters.h": genera_xparameters(p, ips)})}
    r.update(drivers(p))
    if "ps7" in p["bloques"]:
        r.update(cabeceras())
    return r


@con_placa
def vivado(proyecto):
    """«Llevar a Vivado»: {ruta en el .zip: texto} con crear_proyecto.tcl y las cabeceras para Vitis."""
    p = revisa(proyecto); ips = activas(p); m = dict(mensajes=[])
    try:
        diseno(p, m)
        return dict(ok=True, ficheros={"crear_proyecto.tcl": EX.tcl(p, ips, sys.modules[__name__]), **EX.vitis(p, ips, sys.modules[__name__])}, mensajes=m["mensajes"])
    except EX.NoExporta as e:
        return dict(ok=False, mensajes=[dict(nivel="error", origen="Vivado", texto=str(e))])
    except Fallo:
        return dict(ok=False, mensajes=m["mensajes"])


def plantilla(q):
    """Asistente «Nuevo componente»: ficheros VHDL como los de Vivado y la interfaz del bloque."""
    q = q if isinstance(q, dict) else {}
    try:
        fs, top = CO.plantilla(str(q.get("nombre", "")).strip(), bool(q.get("axi", True)), int(q.get("registros", 4)),
                               [list(x)[:3] for x in (q.get("puertos") or []) if isinstance(x, (list, tuple)) and len(x) >= 3])
    except (CO.ErrorVHDL, ValueError, TypeError) as e:
        return dict(ok=False, error=e.mensaje() if isinstance(e, CO.ErrorVHDL) else dict(nivel="error", texto=f"Datos no válidos: {e}"))
    r = interfaz(fs, top)
    return dict(ok=True, ficheros=fs, componente=r["componentes"][0])


def solucion_guia(gid, placa="zybo"):
    """Solo en modo profesor: el proyecto de partida de una guía con la solución de soluciones/guias/<id>/ (como prueba_motor.py)."""
    if not re.fullmatch(r"[a-z0-9-]+", str(gid)) or placa not in ("zybo", "nexys4", "nexys4ddr"):
        raise ErrorProyecto("Guía no válida")
    f = AQUI / "enunciados" / (f"{gid}.json" if placa == "zybo" else f"{gid}.{placa}.json")
    d = AQUI / "soluciones" / "guias" / gid
    if not f.is_file() or not d.is_dir():
        raise ErrorProyecto("Esta guía no tiene solución para esta placa")
    g = json.loads(f.read_text(encoding="utf-8"))
    fu = g["fuentes"]
    for b, x in g.get("propios", {}).items():
        if x.get("xtmrctr"):       # AXI Timer: IP del catálogo, igual en la partida y en la solución
            continue
        fu[b] = {y.name: y.read_text(encoding="utf-8") for y in (d / "nexys" if placa != "zybo" and (d / "nexys").is_dir() else d).glob("*.vhd")}
        c = next((c for c in interfaz(fu[b], x.get("top")).get("componentes", []) if c["top"] == x.get("top")), None)
        if c and "puertos" in c:
            x["puertos"] = c["puertos"]
    if (d / "main.c").exists():
        fu["neorv32" if "neorv32" in g["bloques"] else "ps7"] = {"main.c": (d / "main.c").read_text(encoding="utf-8")}
    if (d / f"{placa}.xdc").exists():
        fu["pines"] = {f"{placa}.xdc": (d / f"{placa}.xdc").read_text(encoding="utf-8")}
    return g


def interfaz(fuentes, top=None):
    """Para la interfaz: entidades superiores de unos ficheros y, con top, sus puertos."""
    fs = {str(k): str(v) for k, v in (fuentes or {}).items() if str(k).lower().endswith((".vhd", ".vhdl"))}
    if sum(map(len, fs.values())) > 2_000_000:
        raise ErrorProyecto("Los ficheros VHDL son demasiado grandes")
    try:
        sup = [e["nombre"] for e in CO.superiores(fs)]
        r = dict(ok=True, superiores=sup, componentes=[])
        tops = [top] if top else sup
        reparto = CO.reparte(fs, tops) if tops else {}
        for t in tops:
            try:
                i = CO.interfaz({k: fs[k] for k in reparto.get(t, fs)}, t)
                r["componentes"].append(dict(top=i["top"], ip=i["ip"], axi=i["axi"]["nombre"] if i["axi"] else None, wb=i["wb"]["nombre"] if i["wb"] else None, registros=i["registros"] if i["axi"] else 0,
                                             puertos=[[x["nombre"], x["dir"], x["ancho"]] for x in i["puertos"]], ficheros=sorted(reparto.get(t, fs))))
            except CO.ErrorVHDL as e:
                r["componentes"].append(dict(top=t, error=e.mensaje()))
        return r
    except CO.ErrorVHDL as e:
        return dict(ok=False, error=e.mensaje())


def ip_timer():
    """AXI Timer del catálogo: el componente y su envoltorio, para añadirlo al diagrama."""
    txt = CO.envoltorio_timer("axi_timer")
    r = interfaz({"axi_timer.vhd": txt}, "axi_timer")
    return dict(componente=r["componentes"][0], ficheros={"axi_timer.vhd": txt})


def catalogo(profesor=False):
    with _placa_cerrojo:
        usa_placa()
        return _catalogo(profesor)


def _catalogo(profesor):
    lee = lambda c, f: (AQUI / c / f).read_text(encoding="utf-8")
    r = {i: {f: lee("modulos", f) for f in IPS[i]["ficheros"]} for i in IPS if not IPS[i].get("cerrado")}
    r["ps7"] = {"main.c": lee("modulos", "main.c")}
    r[CPU] = {"main.c": lee("modulos", "neorv32_main.c")}
    r["pines"] = {XDC: lee("modulos", XDC)}
    sol = {}
    if profesor and (AQUI / "soluciones").is_dir():
        sol = {i: {f: lee("soluciones", f) for f in fs if (AQUI / "soluciones" / f).exists()} for i, fs in r.items()}
    # Los ejemplos son del profesor (soluciones/ejemplos): los alumnos no ven ninguno e implementan cada módulo y su
    # programa ellos mismos, como en Vivado y Vitis.
    ej = {}
    if profesor and (AQUI / "soluciones" / "ejemplos").is_dir():
        ej.update({"menu": dict(titulo="Menú por el terminal", texto="main.c con un menú por la UART para probar el AD1 y el DA2. Escribe 1 a 5 en el terminal y pulsa Simular.",
                       fuentes={"ps7": {"main.c": lee("soluciones/ejemplos/menu", "main.c")}}),
          "pmods": dict(titulo="Pmods SSD, 8LD, BTN y SWT", texto="Contador de 8 bits sin la PS: el 8LD lo muestra en binario y el SSD en hexadecimal. SW1 cambia el sentido, SW2 lo pausa y BTN0 lo pone a cero. Pulsa Simular y luego Reproducir en el banco.",
                        proyecto=dict(bloques=["ps7", "pines", "demo"], fclk=50, mesa=["ssd", "8ld", "btn", "swt"],
                                      propios={"demo": dict(top="pmods_demo", axi=False, puertos=[["clk", "in", 1], ["nrst", "in", 1], ["btn", "in", 4], ["sw", "in", 4], ["led", "out", 8], ["seg", "out", 7], ["c", "out", 1]])},
                                      fuentes={"demo": {"pmods_demo.vhd": lee("soluciones/ejemplos/pmods", "pmods_demo.vhd")}, "pines": {"zybo.xdc": lee("soluciones/ejemplos/pmods", "zybo.xdc")}, "ps7": {"main.c": "/* Este ejemplo no usa la PS: solo da el reloj y el reset a la PL. */\nint main(void) { while (1); }\n"}},
                                      conexiones=[["ps7.FCLK_CLK0", "demo.clk"], ["ps7.FCLK_RESET0_N", "demo.nrst"], ["pines.EXT", "demo.btn"], ["pines.EXT", "demo.sw"], ["demo.led", "pines.EXT"], ["demo.seg", "pines.EXT"], ["demo.c", "pines.EXT"]],
                                      banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None, ssd="JC.1", **{"8ld": "JD.1"}, btn="JE.1", swt="JE.7"),
                                      bpos=dict(swt=[1150, 850]), bposv=7, bdir=dict(ssd=True, btn=True, **{"8ld": True}),
                                      ins=dict(ms=10, sw=0, psw=0, btn=[None] * 4, pbtn=[[6, 6.5], None, None, None]))),
          "teclado": dict(titulo="Teclado y codificador (KYPD y ENC)", texto="Sin la PS: se barre el teclado y la última tecla sale en el dígito derecho del SSD; el codificador cuenta pasos (16 con SWT) y BTN pone la cuenta a cero. El 8LD muestra la cuenta. Pulsa Simular y luego Reproducir.",
                          proyecto=dict(bloques=["ps7", "pines", "tec"], fclk=50, mesa=["kypd", "ssd", "8ld", "enc"],
                                        propios={"tec": dict(top="teclado_enc", axi=False, puertos=[["clk", "in", 1], ["nrst", "in", 1], ["col", "out", 4], ["row", "in", 4], ["enc", "in", 4], ["led", "out", 8], ["seg", "out", 7], ["c", "out", 1]])},
                                        fuentes={"tec": {"teclado_enc.vhd": lee("soluciones/ejemplos/teclado", "teclado_enc.vhd")}, "pines": {"zybo.xdc": lee("soluciones/ejemplos/teclado", "zybo.xdc")}, "ps7": {"main.c": "/* Este ejemplo no usa la PS: solo da el reloj y el reset a la PL. */\nint main(void) { while (1); }\n"}},
                                        conexiones=[["ps7.FCLK_CLK0", "tec.clk"], ["ps7.FCLK_RESET0_N", "tec.nrst"], ["tec.col", "pines.EXT"], ["pines.EXT", "tec.row"], ["pines.EXT", "tec.enc"], ["tec.led", "pines.EXT"], ["tec.seg", "pines.EXT"], ["tec.c", "pines.EXT"]],
                                        banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None, kypd="JC.1", ssd="JD.1", enc="JA.1", **{"8ld": "JE.1"}),
                                        bpos=dict(enc=[340, 1010]), bposv=7, bdir=dict(kypd=True, ssd=True, **{"8ld": True}),
                                        ins=dict(ms=20, sw=0, psw=0, btn=[None] * 4, kypd={"5": [2, 5], "A": [9, 12]}, enc=dict(giro=[1, 12, 5], btn=[15, 15.5], sw=0)))),
          "cls": dict(titulo="Pantalla de texto (CLS)", texto="Sin la PS: escribe un saludo en el Pmod CLS y, en la segunda línea, el valor de SW3-SW0. Cambia los interruptores con «Continuo» en marcha y la pantalla se reescribe. cls_spi.vhd es un controlador SPI que puedes reutilizar.",
                      proyecto=dict(bloques=["ps7", "pines", "cls"], fclk=50, mesa=["cls"],
                                    propios={"cls": dict(top="cls_demo", axi=False, puertos=[["clk", "in", 1], ["nrst", "in", 1], ["sw", "in", 4], ["ss", "out", 1], ["mosi", "out", 1], ["sck", "out", 1]])},
                                    fuentes={"cls": {"cls_demo.vhd": lee("soluciones/ejemplos/cls", "cls_demo.vhd"), "cls_spi.vhd": lee("soluciones/ejemplos/cls", "cls_spi.vhd")}, "pines": {"zybo.xdc": lee("soluciones/ejemplos/cls", "zybo.xdc")}, "ps7": {"main.c": "/* Este ejemplo no usa la PS: solo da el reloj y el reset a la PL. */\nint main(void) { while (1); }\n"}},
                                    conexiones=[["ps7.FCLK_CLK0", "cls.clk"], ["ps7.FCLK_RESET0_N", "cls.nrst"], ["pines.EXT", "cls.sw"], ["cls.ss", "pines.EXT"], ["cls.mosi", "pines.EXT"], ["cls.sck", "pines.EXT"]],
                                    banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None, cls="JE.1"),
                                    bdir=dict(cls=True), ins=dict(ms=5, sw=5, psw=0, btn=[None] * 4))),
          "oled": dict(titulo="Pantalla gráfica (OLED)", texto="Sin la PS: enciende el Pmod OLED con la secuencia de Digilent (tarda unos 100 ms) y dibuja un marco con una caja por interruptor, rellena si está a 1. Cambia los interruptores con «Continuo» en marcha y se redibuja.",
                       proyecto=dict(bloques=["ps7", "pines", "ole"], fclk=50, mesa=["oled"],
                                     propios={"ole": dict(top="oled_demo", axi=False, puertos=[["clk", "in", 1], ["nrst", "in", 1], ["sw", "in", 4], *([n, "out", 1] for n in ("cs", "sdin", "sclk", "dc", "res", "vbatc", "vddc"))])},
                                     fuentes={"ole": {"oled_demo.vhd": lee("soluciones/ejemplos/oled", "oled_demo.vhd"), "spi_tx.vhd": lee("soluciones/ejemplos/oled", "spi_tx.vhd")}, "pines": {"zybo.xdc": lee("soluciones/ejemplos/oled", "zybo.xdc")}, "ps7": {"main.c": "/* Este ejemplo no usa la PS: solo da el reloj y el reset a la PL. */\nint main(void) { while (1); }\n"}},
                                     conexiones=[["ps7.FCLK_CLK0", "ole.clk"], ["ps7.FCLK_RESET0_N", "ole.nrst"], ["pines.EXT", "ole.sw"], *([f"ole.{n}", "pines.EXT"] for n in ("cs", "sdin", "sclk", "dc", "res", "vbatc", "vddc"))],
                                     banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None, oled="JC.1"),
                                     bdir=dict(oled=True), ins=dict(ms=120, sw=9, psw=0, btn=[None] * 4))),
          "hb5": dict(titulo="Motor con el HB5 (solo PL)", texto="Proyecto solo de PL, como en Vivado: reloj de 125 MHz en K17 y sin procesador. SW3-SW0 fijan el ciclo de trabajo del PWM en EN; BTN0 invierte el sentido sin cambiar DIR con EN a 1. El 8LD muestra los pulsos de SA en cada 0,1 s.",
                      proyecto=dict(bloques=["pines", "mot"], mesa=["hb5", "8ld"],
                                    propios={"mot": dict(top="hb5_demo", axi=False, puertos=[["clk", "in", 1], ["sw", "in", 4], ["btn", "in", 1], ["dir", "out", 1], ["en", "out", 1], ["sa", "in", 1], ["sb", "in", 1], ["led", "out", 8]])},
                                    fuentes={"mot": {"hb5_demo.vhd": lee("soluciones/ejemplos/hb5", "hb5_demo.vhd")}, "pines": {"zybo.xdc": lee("soluciones/ejemplos/hb5", "zybo.xdc")}},
                                    conexiones=[], banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None, hb5="JE.1", **{"8ld": "JC.1"}),
                                    bdir=dict(hb5=True, **{"8ld": True}), ins=dict(ms=300, sw=9, psw=0, btn=[None] * 4)))})
        # Nexys 4 y Nexys 4 DDR (fase N1): proyecto solo de PL con la placa en el proyecto
        PN = [["clk", "in", 1], ["cpu_resetn", "in", 1], ["btnc", "in", 1], ["sw", "in", 16], ["led", "out", 16], ["seg", "out", 7], ["dp", "out", 1], ["an", "out", 8], ["uart_rx", "in", 1], ["uart_tx", "out", 1]]
        for i, nom in (("nexys4", "Nexys 4"), ("nexys4ddr", "Nexys 4 DDR")):
            q = placas.carga(i)
            ej[i] = dict(titulo=f"Contador y eco ({nom})", placa=i,
                         texto=f"Proyecto solo de PL para la {nom}, con el reloj de 100 MHz en {q['reloj']['pin']}: un contador hexadecimal en el display de 8 dígitos, los LEDs siguen a los interruptores, CPU_RESET pone la cuenta a cero y lo que escribas en el terminal (115200 baudios) vuelve como eco.",
                         proyecto=dict(placa=i, bloques=["pines", "demo"], conexiones=[], mesa=[],
                                       propios={"demo": dict(top="nexys_demo", axi=False, puertos=PN)},
                                       fuentes={"demo": {"nexys_demo.vhd": lee("soluciones/ejemplos/nexys", "nexys_demo.vhd")}, "pines": {q["xdc"]: lee("soluciones/ejemplos/nexys", q["xdc"])}},
                                       banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None),
                                       tx="Hola", ins=dict(ms=20, sw=0xA5C3, psw=0, btn=[None] * len(q["btn"]))))
            PV = [["clk", "in", 1], ["vga_r", "out", 4], ["vga_g", "out", 4], ["vga_b", "out", 4], ["vga_hs", "out", 1], ["vga_vs", "out", 1], ["ps2_clk", "in", 1], ["ps2_data", "in", 1], ["seg", "out", 7], ["dp", "out", 1], ["an", "out", 8]]
            ej[i + "_vga"] = dict(titulo=f"VGA y teclado ({nom})", placa=i,
                                  texto="Barras de color en el monitor VGA (640 × 480 a 60 Hz) y, en el display, el código PS/2 de la última tecla. Activa el teclado del banco, escribe y pulsa Simular: hacen falta unos 35 ms para ver la primera imagen.",
                                  proyecto=dict(placa=i, bloques=["pines", "vga"], conexiones=[], mesa=[],
                                                propios={"vga": dict(top="nexys_vga", axi=False, puertos=PV)},
                                                fuentes={"vga": {"nexys_vga.vhd": lee("soluciones/ejemplos/nexys", "nexys_vga.vhd")}, "pines": {q["xdc"]: lee("soluciones/ejemplos/nexys", i + "_vga.xdc")}},
                                                banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None),
                                                teclado=[[2, "1c"], [3, "f01c"]], ins=dict(ms=36, sw=0, psw=0, btn=[None] * len(q["btn"]))))
            PA = [["clk", "in", 1], ["acl_csn", "out", 1], ["acl_sclk", "out", 1], ["acl_mosi", "out", 1], ["acl_miso", "in", 1], ["seg", "out", 7], ["dp", "out", 1], ["an", "out", 8]]
            ej[i + "_acl"] = dict(titulo=f"Acelerómetro ({nom})", placa=i,
                                  texto="El ADXL362 de la placa por SPI a 1 MHz: activa el modo medida y muestra en el display el identificador (AD) y los ejes X, Y y Z (8 bits, 16 mg por unidad). Inclina la placa con el panel de sensores y vuelve a simular.",
                                  proyecto=dict(placa=i, bloques=["pines", "acl"], conexiones=[], mesa=[],
                                                propios={"acl": dict(top="nexys_acl", axi=False, puertos=PA)},
                                                fuentes={"acl": {"nexys_acl.vhd": lee("soluciones/ejemplos/nexys", "nexys_acl.vhd")}, "pines": {q["xdc"]: lee("soluciones/ejemplos/nexys", i + "_acl.xdc")}},
                                                banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None),
                                                ins=dict(ms=6, sw=0, psw=0, btn=[None] * len(q["btn"]), sens=dict(x=30, y=-15, temp=25))))
            PT = [["clk", "in", 1], ["tmp_scl", "out", 1], ["tmp_sda", "inout", 1], ["seg", "out", 7], ["dp", "out", 1], ["an", "out", 8]]
            ej[i + "_temp"] = dict(titulo=f"Sensor de temperatura ({nom})", placa=i,
                                   texto="El ADT7420 de la placa por I²C (dirección 0x4B, unos 400 kHz): un maestro sencillo lee la temperatura y la muestra en el display con una décima. SDA es inout y se maneja con '0' o 'Z'. Cambia la temperatura en el panel de sensores y vuelve a simular.",
                                   proyecto=dict(placa=i, bloques=["pines", "temp"], conexiones=[], mesa=[],
                                                 propios={"temp": dict(top="nexys_temp", axi=False, puertos=PT)},
                                                 fuentes={"temp": {"nexys_temp.vhd": lee("soluciones/ejemplos/nexys", "nexys_temp.vhd")}, "pines": {q["xdc"]: lee("soluciones/ejemplos/nexys", i + "_temp.xdc")}},
                                                 banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None),
                                                 ins=dict(ms=6, sw=0, psw=0, btn=[None] * len(q["btn"]), sens=dict(x=0, y=0, temp=25))))
            PU = [["clk", "in", 1], ["sw", "in", 2], ["aud_pwm", "out", 1], ["aud_sd", "out", 1], ["mic_clk", "out", 1], ["mic_data", "in", 1], ["mic_lrsel", "out", 1], ["led", "out", 2]]
            ej[i + "_audio"] = dict(titulo=f"Audio y micrófono ({nom})", placa=i,
                                    texto="SW0 abajo: un tono senoidal por PWM (SW1 abajo 1 kHz, arriba 440 Hz). SW0 arriba: lo que oye el micrófono va directo al altavoz (el micrófono oye el generador CH1). Simula 10 ms, toca el altavoz para escucharlo y mide la salida con el osciloscopio en el punto AUDIO de la placa.",
                                    proyecto=dict(placa=i, bloques=["pines", "audio"], conexiones=[], mesa=[],
                                                  propios={"audio": dict(top="nexys_audio", axi=False, puertos=PU)},
                                                  fuentes={"audio": {"nexys_audio.vhd": lee("soluciones/ejemplos/nexys", "nexys_audio.vhd")}, "pines": {q["xdc"]: lee("soluciones/ejemplos/nexys", i + "_audio.xdc")}},
                                                  banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1="TP.AUD", m1=None, s2=None, m2=None),
                                                  ins=dict(ms=10, sw=0, psw=0, btn=[None] * len(q["btn"]), mic=1)))
            # Procesador RISC-V NEORV32 (fase N6) con un periférico Wishbone propio: el display
            ej[i + "_neorv32"] = dict(titulo=f"Procesador RISC-V NEORV32 ({nom})", placa=i,
                                      texto="El NEORV32 saluda por el terminal (printf a 115200 baudios), copia los interruptores en los LEDs (GPIO) y escribe una cuenta en el display, que es un periférico propio en su bus externo (XBUS, Wishbone): display_wb, con su dirección en xbus.h. Cambia el C y vuelve a simular: el procesador no se recompila.",
                                      proyecto=dict(placa=i, bloques=["neorv32", "pines", "display"], conexiones=[["neorv32.XBUS", "display.WB"]], mesa=[],
                                                    propios={"display": dict(top="display_wb", axi=False, wb="WB", puertos=[["seg", "out", 7], ["dp", "out", 1], ["an", "out", 8]])},
                                                    fuentes={"neorv32": {"main.c": lee("soluciones/ejemplos/neorv32", "main.c")}, "display": {"display_wb.vhd": lee("soluciones/ejemplos/neorv32", "display_wb.vhd")},
                                                             "pines": {q["xdc"]: lee("soluciones/ejemplos/neorv32", i + ".xdc")}},
                                                    banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None),
                                                    ins=dict(ms=8, sw=0xA5C3, psw=0, btn=[None] * len(q["btn"]))))
        # Zybo: HDMI con el Clocking Wizard y el rgb2dvi de Digilent (proyecto solo de PL)
        PH = [["clk", "in", 1], ["hdmi_tx_clk_p", "out", 1], ["hdmi_tx_clk_n", "out", 1], ["hdmi_tx_p", "out", 3], ["hdmi_tx_n", "out", 3]]
        ej["zybo_hdmi"] = dict(titulo="Barras por HDMI (Zybo)", placa="zybo",
                               texto="Proyecto solo de PL: barras de color en el monitor HDMI (640 × 480 a 60 Hz) con dos IP, como en Vivado: el Clocking Wizard (clk_wiz_0, 25 MHz en clk_out1) y el rgb2dvi de Digilent (rgb2dvi_0). Simula 36 ms y toca el monitor de la pared.",
                               proyecto=dict(placa="zybo", bloques=["pines", "hdmi"], conexiones=[], mesa=[],
                                             propios={"hdmi": dict(top="zybo_hdmi", axi=False, puertos=PH)},
                                             fuentes={"hdmi": {"zybo_hdmi.vhd": lee("soluciones/ejemplos/hdmi", "zybo_hdmi.vhd")}, "pines": {"zybo.xdc": lee("soluciones/ejemplos/hdmi", "zybo_hdmi.xdc")}},
                                             banco=dict(ad1=None, da2=None, g1=None, gm1=None, s1=None, m1=None, s2=None, m2=None),
                                             ins=dict(ms=36, sw=0, psw=0, btn=[None] * 4)))
    pl = {i: dict(placas.publica(q), plantilla=lee("modulos", q["xdc_rtl"])) for i in placas.disponibles() for q in [placas.carga(i)]}
    # ext_reservados: nombres que el motor no da a los puertos unidos a EXT (los de los IP); la web calcula con ellos
    # el nombre {puerto}_{k} que muestra en el diagrama, con la misma regla que generar()
    return dict(profesor=bool(profesor), axi_timer=ip_timer(), plantillas=r, soluciones=sol, ejemplos=ej, ext_reservados=sorted({n.lower() for i in IPS for n, _, _ in IPS[i]["puertos"]}), xdc_rtl=lee("modulos", PLACA["xdc_rtl"]), placa=placas.publica(PLACA), placas=pl, placa_defecto=PLACA_DEFECTO)
