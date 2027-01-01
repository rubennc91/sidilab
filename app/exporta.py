"""«Llevar a Vivado»: crear_proyecto.tcl, que monta en Vivado el diseño del diagrama, y las cabeceras que necesita Vitis.
Los .vhd, el .xdc y los .c los pone el navegador en el mismo .zip (vivado/src/<módulo>/, vivado/constraints/ y vitis/src/)."""
import re
import componentes as CO

PLACAS = {"zybo": ("zybo-z7-10", "Zybo Z7-10"), "nexys4": ("nexys4", "Nexys 4"), "nexys4ddr": ("nexys4_ddr", "Nexys 4 DDR")}
AVISO_PLACA = "https://github.com/Digilent/vivado-boards"


class NoExporta(ValueError):
    pass


def _generico(txt, n):
    m = re.search(rf"\b{n}\s*=>\s*(\w+(?:\"\w+\")?)", txt)
    return m[1] if m else None


def _config_gpio(b, txt):
    """CONFIG y pines del AXI GPIO de Xilinx a partir del envoltorio que hizo el importador."""
    c = {}
    doble = _generico(txt, "DOBLE") == "true"
    for k, (g, sfx) in enumerate((("GPIO", ""), ("GPIO2", "_2")), 1):
        if k == 2 and not doble:
            break
        modo = int(_generico(txt, f"MODO{k}"))
        if modo == 0:
            raise NoExporta(f"{b}: es un AXI GPIO con patillas de entrada y salida a la vez, y el script aún no lo monta.")
        c.update({f"C_{g}_WIDTH": _generico(txt, f"ANCHO{k}"), f"C_ALL_INPUTS{sfx}": int(modo == 1), f"C_ALL_OUTPUTS{sfx}": int(modo == 2)})
        d = _generico(txt, f"DOUT{k}")
        if modo == 2 and d:
            c[f"C_DOUT_DEFAULT{sfx}"] = "0x" + d[2:-1]
    c.update(C_IS_DUAL=int(doble), C_INTERRUPT_PRESENT=int(_generico(txt, "CON_IRQ") == "true"))
    return c


def _config_timer(txt):
    act = lambda n: "Active_High" if _generico(txt, n) != "false" else "Active_Low"
    return dict(COUNT_WIDTH=_generico(txt, "ANCHO") or 32, enable_timer2=int(_generico(txt, "DOS") != "false"),
                TRIG0_ASSERT=act("CAP0_ALTO"), TRIG1_ASSERT=act("CAP1_ALTO"), GEN0_ASSERT=act("GEN0_ALTO"), GEN1_ASSERT=act("GEN1_ALTO"))


def tcl(p, ips, M):
    """Texto de crear_proyecto.tcl para el proyecto revisado p (con p["D"] resuelto). M es el módulo motor."""
    D, ps = p["D"], not p.get("rtl")
    if p.get("cpu"):
        raise NoExporta("El script aún no monta proyectos con el procesador NEORV32. Usa «Descargar ficheros (.zip)».")
    if not ips and not D["ifz"]:
        raise NoExporta("El diagrama no tiene ningún módulo que llevar a Vivado.")
    placa, nombre = PLACAS[M.PLACA["id"]]
    cerr = {b: "gpio" if p["propios"][b].get("xgpio") else "timer" for b in D["ifz"] if p["propios"][b].get("xgpio") or p["propios"][b].get("xtmrctr")}
    fuente = {b: "\n".join(p["fuentes"].get(b, {}).values()) for b in cerr}
    mod = {f"{i}_0": i for i in ips if not M.IPS[i].get("cerrado")} | {b: I["top"] for b, I in D["ifz"].items() if b not in cerr}
    vhd = {f"{b}/{f}": t for b in [*(i for i in ips if not M.IPS[i].get("cerrado")), *(b for b in D["ifz"] if b not in cerr)] for f, t in p["fuentes"].get(b, {}).items()}
    faltan = sorted({n for k, (f, n, _) in CO.componentes_declarados({f.split("/")[1]: t for f, t in vhd.items()}).items()
                     if k not in CO.entidades({f.split("/")[1]: t for f, t in vhd.items()})})
    if faltan:
        raise NoExporta(f"Tu VHDL usa IP del catálogo de Vivado ({', '.join(faltan)}), y el script aún no las crea. Usa «Descargar ficheros (.zip)».")
    # Vivado no admite un fichero VHDL-2008 como módulo del block design, pero sí los que cuelgan de él
    tops = {t.lower() for t in mod.values()}
    def es_top(t):
        return any(re.search(rf"\bentity\s+{n}\s+is\b", t, re.I) for n in tops)
    # Solo PL con un módulo cuyos puertos son los del XDC: proyecto RTL, sin block design
    rtl = None
    if not ps and len(D["ifz"]) == 1:
        (b, I), = D["ifz"].items()
        if all(D["ext"].get((b, x["nombre"].lower())) == x["nombre"] for x in I["puertos"]):
            rtl = I["top"]
    o = [f"# {nombre}: monta en Vivado el diseño hecho en SiDiLab URJC. Generado a partir del diagrama; puedes leerlo y cambiarlo.", "#",
         "# Cómo se usa:", "#   1. Extrae TODO el .zip en una carpeta con una ruta corta y sin espacios ni acentos (por ejemplo, C:/practica).",
         "#   2. Abre Vivado y elige Tools > Run Tcl Script... y este fichero. No hace falta tener un proyecto abierto.",
         "#   3. Al terminar, pulsa Generate Bitstream. El proyecto queda en la carpeta proyecto_vivado." + ("" if not ps else " Después, File > Export > Export Hardware (con el bitstream)."), "#",
         "# Probado con Vivado 2019.2.", "",
         "# Pon un 1 para que el script genere también el bitstream" + (" y el .xsa para Vitis" if ps else "") + " (tarda varios minutos).",
         "if {![info exists con_bitstream]} { set con_bitstream 0 }", "",
         "set aqui [file normalize [file dirname [info script]]]",
         "if {![file isdirectory $aqui/vivado/constraints]} { error \"No encuentro la carpeta vivado junto a este script. Extrae el .zip completo antes de ejecutarlo.\" }",
         "if {[file exists $aqui/proyecto_vivado]} { error \"Ya existe la carpeta proyecto_vivado. Cambiale el nombre o borrala si quieres volver a crear el proyecto.\" }", ""]
    if ps:
        o += [f"# Los ficheros de placa de Digilent dan la configuración del procesador y de la memoria DDR de la {nombre}.",
              f"set placa [lindex [lsort [get_board_parts -quiet -filter {{NAME =~ \"*:{placa}:*\"}}]] end]",
              f"if {{$placa eq \"\"}} {{ error \"Vivado no tiene los ficheros de la placa {nombre}. Descargalos de {AVISO_PLACA}, copialos en data/boards/board_files de tu instalacion y reinicia Vivado.\" }}", ""]
    o += ["# ---------- 1. Proyecto, VHDL y XDC ----------", f"create_project practica $aqui/proyecto_vivado -part {M.PLACA['fpga']}"]
    if ps:
        o.append("set_property board_part $placa [current_project]")
    o += ["set_property target_language VHDL [current_project]", "set_property simulator_language VHDL [current_project]"]
    if vhd:
        o += ["add_files [list \\"] + [f"  $aqui/vivado/src/{f} \\" for f in vhd] + ["]"]
        n08 = [f for f, t in vhd.items() if rtl or not es_top(t)]
        if n08:
            o += ["# SiDiLab compila en VHDL-2008" + ("." if rtl else "; los módulos que van en el diagrama se dejan como VHDL normal, porque Vivado no admite 2008 en ellos."),
                  "set_property file_type {VHDL 2008} [get_files [list \\"] + [f"  $aqui/vivado/src/{f} \\" for f in n08] + ["]]"]
    o += [f"add_files -fileset constrs_1 $aqui/vivado/constraints/{M.XDC}", *(["update_compile_order -fileset sources_1"] if vhd else []), ""]
    if rtl:
        o += [f"# ---------- 2. Módulo superior ----------", f"set_property top {rtl} [current_fileset]", "update_compile_order -fileset sources_1", ""]
        return "\n".join(o + _final(rtl, False))
    o += ["# ---------- 2. Block design ----------", "create_bd_design sistema", ""]
    if ps:
        irq = list(M.irqs(p, ips))
        o += ["# Procesador, con la configuración de la placa y sus pines fijos (DDR y MIO)",
              "create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7 processing_system7_0",
              "apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 -config {make_external \"FIXED_IO, DDR\" apply_board_preset \"1\"} [get_bd_cells processing_system7_0]",
              f"set_property -dict [list CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {p['fclk'] / 1e6:g}"
              + (" CONFIG.PCW_USE_FABRIC_INTERRUPT 1 CONFIG.PCW_IRQ_F2P_INTR 1" if irq else "")
              + ("" if ips or D["base"] else " CONFIG.PCW_USE_M_AXI_GP0 0") + "] [get_bd_cells processing_system7_0]", ""]
    if mod:
        o.append("# Tus módulos VHDL (como Add Module)")
        o += [f"create_bd_cell -type module -reference {t} {c}" for c, t in mod.items()] + [""]
    ip = []
    if "axi_gpio" in ips:
        ip.append(("axi_gpio_0", "axi_gpio", dict(C_GPIO_WIDTH=8, C_ALL_OUTPUTS=1, C_IS_DUAL=1, C_GPIO2_WIDTH=8, C_ALL_INPUTS_2=1, C_INTERRUPT_PRESENT=1)))
    ip += [(b, "axi_gpio", _config_gpio(b, fuente[b])) if t == "gpio" else (b, "axi_timer", _config_timer(fuente[b])) for b, t in cerr.items()]
    if ip:
        o.append("# IP del catálogo de Vivado")
        for c, t, cfg in ip:
            o += [f"create_bd_cell -type ip -vlnv xilinx.com:ip:{t} {c}", "set_property -dict [list " + " ".join(f"CONFIG.{k} {v}" for k, v in cfg.items()) + f"] [get_bd_cells {c}]"]
        o.append("")
    axi = [(f"{i}_0", "S_AXI" if M.IPS[i].get("cerrado") else "s_axi", M.IPS[i]["base"]) for i in ips]
    axi += [(b, "S_AXI" if b in cerr else D["ifz"][b]["axi"]["senales"]["awaddr"][:-7], base) for b, base in D["base"].items()]
    if axi:
        o += ["# Bus AXI: el primero crea el interconector y el bloque de reset, como Run Connection Automation"]
        o += [f"apply_bd_automation -rule xilinx.com:bd_rule:axi4 -config {{Master \"/processing_system7_0/M_AXI_GP0\" Clk \"Auto\"}} [get_bd_intf_pins {c}/{s}]" for c, s, _ in axi]
        o += ["", "# Las mismas direcciones que en SiDiLab", "delete_bd_objs [get_bd_addr_segs -of_objects [get_bd_addr_spaces processing_system7_0/Data]]",
              "foreach {modulo direccion} {"] + [f"  {c} 0x{base:08X}" for c, _, base in axi] + ["} {",
              "  create_bd_addr_seg -range 0x10000 -offset $direccion [get_bd_addr_spaces processing_system7_0/Data] [get_bd_addr_segs -of_objects [get_bd_cells $modulo]] SEG_$modulo", "}", ""]
    # Pines: cada puerto unido a EXT, con su nombre en el XDC
    pines, redes, const = [], [], {}
    dirs = {"in": "I", "out": "O", "inout": "IO"}
    for i in ips:
        for n, d, w in M.IPS[i]["puertos"]:
            pines.append((n, dirs[d], w if w > 1 else 0, f"{i}_0/" + ({"gpio_o": "gpio_io_o", "gpio_i": "gpio2_io_i"}[n] if i == "axi_gpio" else n)))
    pin = lambda b, n: f"{b}/" + next(x["nombre"] for x in D["ifz"][b]["puertos"] if x["nombre"].lower() == n)
    for (b, n), nom in D["ext"].items():
        x = next(x for x in D["ifz"][b]["puertos"] if x["nombre"].lower() == n)
        pines.append((nom, dirs[x["dir"]], x["ancho"] if x["tipo"] != "std_logic" else 0, pin(b, n)))
    if pines:
        o.append("# Pines de la FPGA, con los nombres del XDC")
        hechos = set()
        for n, d, w, q in pines:
            if n not in hechos:
                o.append(f"create_bd_port -dir {d}" + (f" -from {w - 1} -to 0" if w else "") + f" {n}")
                hechos.add(n)
            o.append(f"connect_bd_net [get_bd_ports {n}] [get_bd_pins {q}]")
        o.append("")
    for (b, n), f in D["fuente"].items():
        s = "processing_system7_0/FCLK_CLK0" if f == "clk" else "processing_system7_0/FCLK_RESET0_N" if f == "rst_n" else pin(f[1], f[2])
        redes.append(f"connect_bd_net [get_bd_pins {s}] [get_bd_pins {pin(b, n)}]")
    if redes:
        o += ["# Reloj, reset y conexiones entre módulos"] + redes + [""]
    if ps and irq:
        fu = [("axi_gpio_0/ip2intc_irpt" if x == "axi_gpio" else f"{x}_0/irq") if isinstance(x, str) else pin(x[0], x[1].lower()) for x in irq]
        o.append("# Interrupciones, en el mismo orden que en SiDiLab: la primera es la 61")
        if len(fu) == 1:
            o.append(f"connect_bd_net [get_bd_pins {fu[0]}] [get_bd_pins processing_system7_0/IRQ_F2P]")
        else:
            o += ["create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat xlconcat_0", f"set_property CONFIG.NUM_PORTS {len(fu)} [get_bd_cells xlconcat_0]"]
            o += [f"connect_bd_net [get_bd_pins {q}] [get_bd_pins xlconcat_0/In{k}]" for k, q in enumerate(fu)]
            o.append("connect_bd_net [get_bd_pins xlconcat_0/dout] [get_bd_pins processing_system7_0/IRQ_F2P]")
        o.append("")
    sin = [(b, n) for b, n in D["sin"] if b not in cerr]
    if sin:
        o.append("# Entradas sin conectar: a 0, como en SiDiLab")
        for b, n in sin:
            w = next(x["ancho"] for x in D["ifz"][b]["puertos"] if x["nombre"].lower() == n)
            c = f"cero_{w}"
            if c not in const:
                const[c] = 1
                o += [f"create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant {c}", f"set_property -dict [list CONFIG.CONST_WIDTH {w} CONFIG.CONST_VAL 0] [get_bd_cells {c}]"]
            o.append(f"connect_bd_net [get_bd_pins {c}/dout] [get_bd_pins {pin(b, n)}]")
        o.append("")
    o += ["# ---------- 3. Comprobar, guardar y crear el HDL Wrapper ----------", "regenerate_bd_layout", "validate_bd_design", "save_bd_design",
          "make_wrapper -files [get_files sistema.bd] -top -import", "set_property top sistema_wrapper [current_fileset]", "update_compile_order -fileset sources_1", ""]
    return "\n".join(o + _final("sistema_wrapper", ps))


def _final(top, ps):
    o = ["# ---------- Bitstream (opcional) ----------", "if {$con_bitstream} {", "  launch_runs impl_1 -to_step write_bitstream -jobs 4", "  wait_on_run impl_1",
         "  if {[get_property PROGRESS [get_runs impl_1]] ne \"100%\"} { error \"No se ha podido generar el bitstream: mira la pestana Messages.\" }"]
    if ps:
        o += ["  write_hw_platform -fixed -include_bit -force $aqui/sistema.xsa", "  puts \"SiDiLab: bitstream generado y hardware exportado en $aqui/sistema.xsa\""]
    else:
        o.append(f"  puts \"SiDiLab: bitstream generado en $aqui/proyecto_vivado/practica.runs/impl_1/{top}.bit\"")
    return o + ["}", f"puts \"SiDiLab: proyecto creado. Modulo superior: {top}\"", ""]


def vitis(p, ips, M):
    """Cabeceras para que el C de SiDiLab compile en Vitis sin cambios."""
    if p.get("rtl"):
        return {}
    r = {}
    # Vitis nombra XPAR_<módulo>_BASEADDR la dirección de un módulo VHDL añadido al block design; SiDiLab, como la de una IP
    # empaquetada (XPAR_<módulo>_S_AXI_BASEADDR). Se añaden los nombres que falten, sin tocar los de Vitis.
    s = ["/* Generado por SiDiLab. Incluye el xparameters.h de Vitis y añade los nombres de SiDiLab que falten, para que tu C valga igual. */",
         "#ifndef SIDILAB_XPARAMETERS_H", "#define SIDILAB_XPARAMETERS_H", '#include_next "xparameters.h"', ""]
    propio = M.genera_xparameters(p, ips)
    for m in re.finditer(r"^#define (XPAR_\w+) (\S+)$", propio, re.M):
        s += [f"#ifndef {m[1]}", f"#define {m[1]} {m[2]}", "#endif"]
    r["vitis/src/xparameters.h"] = "\n".join(s + ["", "#endif", ""])
    r.update({f"vitis/src/{n}": t for n, t in M.drivers(p).items()})
    return r
