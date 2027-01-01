"""Pruebas del motor completo. Uso: RENODE=... EMBEDDEDSW=... python3 prueba_motor.py"""
import base64, copy, os, re, time, zlib
import motor
cat = motor.catalogo(True)
CON = [["ps7.M_AXI", "axi_ad1.S_AXI"], ["ps7.M_AXI", "axi_da2.S_AXI"], ["axi_ad1.IRQ", "ps7.IRQ_F2P"], ["axi_ad1.PMOD", "pines.AD1"], ["axi_da2.PMOD", "pines.DA2"]]
def proy(sol, ips=("axi_ad1", "axi_da2")):
    f = {i: dict(cat["plantillas"][i]) for i in (*ips, "ps7", "pines")}
    if sol:
        for i in f: f[i].update(cat["soluciones"].get(i, {}))
    return dict(bloques=["ps7", "pines", *ips], conexiones=CON, fuentes=f, banco=dict(ad1="JC.1", da2="JD.1", g1="ad1.A0", gm1="ad1.G3", j1a="da2.OA", j1b="ad1.A1"),
                instrumentos=dict(gen=[dict(forma="seno", frec=1000, amp=1.2, offset=1.65), dict(forma="continua", offset=1)], sw=5, ms=3))
def corre(n, p):
    t = time.time(); r = motor.simula(p); print(f"--- {n}: ok={r['ok']} {time.time()-t:.1f}s", r["protocolo"], repr(r["uart"][-60:]))
    for m in r["mensajes"]: print("   ", m)
    return r
def tramas(r, pre):
    """Decodifica las tramas a partir de los pines, sin usar el modelo del Pmod."""
    s = r["trazas"]["senales"]; k = [s.index(x) for x in pre]; out, cur, ant = [], None, [1, 1, 0, 0]
    for _, d in r["trazas"]["digital"]:
        v = [d >> i & 1 for i in k]
        if ant[0] and not v[0]: cur = [0, 0]
        elif cur and not v[0] and ant[1] and not v[1]: cur = [cur[0]*2+ant[2], cur[1]*2+ant[3]]
        if cur and v[0] and not ant[0]: out.append(tuple(cur)); cur = None
        ant = v
    return out
if __name__ == "__main__":
    # Perfil de placa (placas/zybo/placa.json): los mismos pines y reloj que antes de separar las placas
    import placas
    assert motor.PLACA["id"] == "zybo" and motor.XDC == "zybo.xdc" and (motor.RELOJ_PIN, motor.RELOJ_MHZ) == ("K17", 125.0)
    assert motor.PMOD["JC"][1] == "V15" and motor.PMOD["JE"][10] == "Y17" and motor.SW == ["G15", "P15", "W13", "T16"] and motor.BTN[3] == "Y16"
    assert motor.PINES["M17"] == "LD6 azul" and motor.PINES["K17"] == "reloj de 125 MHz" and len(motor.PINES) == 4 * 8 + 4 + 4 + 7 + 1 + 12 and motor.PINES["H16"] == "HDMI TX reloj +"
    assert motor.HUECOS[-1] == "JF.7" and len(motor.HUECOS) == 10 and cat["placa"]["id"] == "zybo" and "zybo.xdc" in cat["plantillas"]["pines"]
    for ident, pines in (("nexys4", ("U9", "E16", "B13", "T8")), ("nexys4ddr", ("J15", "N17", "C17", "H17"))):   # SW0, BTNC, JA1 y LD0
        q = placas.carga(ident); assert q["reloj"] == dict(pin="E3", mhz=100) and q["procesador"] is None and len(q["sw"]) == 16 and len(q["led"]) == 22
        assert (q["sw"][0][0], q["btn"][0][0], q["pmod"]["JA"].split()[0], q["led"][0][0]) == pines and q["btn"][0][1] == "BTNC", (ident, q["sw"][0], q["btn"][0])
        todos = [x[0] for k in ("sw", "btn", "led") for x in q[k]] + " ".join(q["pmod"].values()).split()
        assert len(todos) == len(set(todos)) and (motor.AQUI / "modulos" / q["xdc"]).is_file(), f"{ident}: pines repetidos o sin XDC"
    for mal in ("../zybo", "nexys9"):
        try: placas.carga(mal); raise SystemExit("placa desconocida aceptada")
        except ValueError: pass
    print("    placa:", motor.PLACA["nombre"], "| disponibles:", placas.disponibles())
    r = corre("solución", proy(True)); assert r["ok"] and "100 muestras" in r["uart"]
    a, d = tramas(r, ("ad1_cs", "ad1_sclk", "ad1_d0", "ad1_d1")), tramas(r, ("da2_sync", "da2_sclk", "da2_dina", "da2_dinb"))
    n = min(len(a), len(d)); assert n > 250 and all(a[i][0] == d[i][0] and d[i][1] == 4095 - a[i][0] for i in range(n-1)), "DAC != ADC"
    assert all(a[i+1][1] == d[i][0] for i in range(n-2)), "lazo DA2 -> AD1"
    print("    tramas comprobadas:", n)
    # Errores y ruido medidos en la placa: desviación del lazo DA2 -> AD1 de unos pocos LSB, ruido de ±1 y resultado repetible
    p = proy(True); p["instrumentos"]["real"] = True; p["instrumentos"]["gen"][0] = dict(forma="continua", offset=1.65 + 3.3 / 8192)
    R1, R2 = corre("errores y ruido de la placa", p), corre("errores y ruido, repetida", p); assert R1["ok"] and not R1["mensajes"], R1["mensajes"]
    a, a2, d = tramas(R1, ("ad1_cs", "ad1_sclk", "ad1_d0", "ad1_d1")), tramas(R2, ("ad1_cs", "ad1_sclk", "ad1_d0", "ad1_d1")), tramas(R1, ("da2_sync", "da2_sclk", "da2_dina", "da2_dinb"))
    n = min(len(a), len(d), len(a2)) - 2; dif = [a[i+1][1] - d[i][0] for i in range(5, n)]
    assert a[:n] == a2[:n] and {x[0] for x in a[5:n]} <= {2047, 2048, 2049} and 0 < min(dif) and max(dif) <= 3, (set(x[0] for x in a), set(dif))
    print("    con errores y ruido: AD1 a 1,65 V lee", sorted({x[0] for x in a[5:n]}), "| DA2 -> AD1 se desvía", sorted(set(dif)), "LSB")
    a, d = tramas(r, ("ad1_cs", "ad1_sclk", "ad1_d0", "ad1_d1")), tramas(r, ("da2_sync", "da2_sclk", "da2_dina", "da2_dinb"))
    k = [r["trazas"]["senales"].index(x) for x in ("ad1_sclk", "ad1_d0")]; u, ant, ret = None, (1, 0), set()
    for c, x in r["trazas"]["digital"]:       # retardo de salida del AD1: en la placa, 1 ciclo a 50 MHz tras bajar SCLK
        v = tuple(x >> i & 1 for i in k)
        if ant[0] and not v[0]: u = c
        if v[1] != ant[1]: ret.add(c - u)
        ant = v
    assert ret == {1}, ("retardo de D0", ret)
    ax = r["trazas"]["axi"]; assert any(x[1] == "W" for x in ax) and any(x[1] == "R" for x in ax), ax[:4]
    print(f"    AXI: {len(ax)} transacciones; primera {ax[0][1]} 0x{ax[0][2]:08X} = 0x{ax[0][3]:X}")
    # Botón «Comprobar» de las guías: cada hito resuelto cumple todo y cada fallo se ve en el punto que toca
    import comprueba
    from pathlib import Path
    def hito(h, c=None, **cambios):
        q = proy(True)
        if c: q["fuentes"]["ps7"] = {"main.c": (motor.AQUI / "soluciones" / "comprueba" / c).read_text(encoding="utf-8")}
        for f_, (x, y) in cambios.items():
            b_ = "axi_da2" if f_ == "da2_ctrl" else "axi_ad1"; s_ = q["fuentes"][b_][f_ + ".vhd"]; assert x in s_, x
            q["fuentes"][b_][f_ + ".vhd"] = s_.replace(x, y)
        z = comprueba.comprueba(q, h); mal_ = [x["texto"] + " | " + x["medida"] for x in z["puntos"] if x["ok"] is False]
        print(f"--- comprobar {h} {c or ''} {', '.join(cambios)}: ok={z['ok']}", mal_, z["mensajes"]); return z["ok"], mal_, z["mensajes"]
    for h, c in (("da2-1", None), ("ad1-1", None), ("da2-2", "da2-2.c"), ("da2-3", "da2-3.c"), ("ad1-2", "ad1-2.c"), ("ad1-3", "ad1-3.c")):
        z = hito(h, c); assert z[0] and not z[1] and not z[2], z
    z = hito("ad1-1", muestreo=("cuenta + 1 >= unsigned(periodo)", "cuenta >= unsigned(periodo)")); assert len(z[1]) == 2 and "501" in z[1][0], z
    z = hito("ad1-1", ad1_ctrl=("desp0(11 downto 0)", "desp0(15 downto 4)")); assert len(z[1]) == 1 and "canal 0" in z[1][0], z
    z = hito("ad1-1", ad1_ctrl=(":= 2)", ":= 1)")); assert len(z[1]) == 1 and "25,0 MHz" in z[1][0], z
    z = hito("da2-1", ad1_ctrl=("bits <= bits + 1;", "bits <= bits + 1")); assert z[0], ("un error en el AD1 no afecta al hito del DA2", z)
    z = hito("ad1-1", ad1_ctrl=("bits <= bits + 1;", "bits <= bits + 1")); assert not z[0] and not z[1] and z[2][0]["fichero"] == "ad1_ctrl.vhd", z
    z = hito("ad1-2", None); assert "100,00 kS/s" in z[1][0], z
    z = comprueba.comprueba({**proy(True), "banco": {}}, "da2-1"); assert not z["ok"] and "Conecta el Pmod DA2" in z["mensajes"][0]["texto"], z
    try: comprueba.comprueba(proy(True), "../x"); raise SystemExit("comprobación desconocida aceptada")
    except motor.ErrorProyecto: pass
    # «Encuentra el error»: la solución pasa, cada fallo por separado se detecta y cada avería de banco falla hasta que se arregla
    import json, importlib.util, ejercicios
    lj = ejercicios.lista()["ejercicios"]; assert [x["clase"] for x in lj] == ["examen"] * 6 + ["banco"] * 4, lj
    assert not any(k in x for x in lj for k in ("fallo", "bien", "por_que", "donde", "vhdl_bien")), "la lista no debe llevar respuestas"
    for x in lj[:6]:
        ej = ejercicios.carga(x["id"]); z = ejercicios.ejercicio(dict(id=x["id"], accion="arregla", vhdl=ej["bien"])); assert z["ok"], (x["id"], z)
        assert not ejercicios.ejercicio(dict(id=x["id"], accion="arregla", vhdl=x["vhdl"]))["ok"]
        for fa in ej["fallo"]:
            assert fa["tipo"] in ejercicios.TIPOS and 1 <= len(fa["lineas"]) <= 3, fa
            z = ejercicios.ejercicio(dict(id=x["id"], accion="arregla", vhdl=ejercicios.con_fallos(ej, [fa]))); assert not z["ok"], (x["id"], fa["tipo"])
            assert fa["tipo"] != "latch" or any("latch en" in q["medida"] for q in z["puntos"]), ("el latch no se ve al sintetizar", x["id"], z)
        z = ejercicios.ejercicio(dict(id=x["id"], accion="marca", marcas=[dict(linea=fa["lineas"][0], tipo=fa["tipo"]) for fa in ej["fallo"]])); assert z["ok"], z
        z = ejercicios.ejercicio(dict(id=x["id"], accion="marca", marcas=[dict(linea=1, tipo="sens"), dict(linea=ej["fallo"][0]["lineas"][0], tipo="nada")])); assert [m["estado"] for m in z["marcas"]] == ["no", "tipo"], z
        so = ejercicios.ejercicio(dict(id=x["id"], accion="solucion"))["cronograma"]; z = ejercicios.ejercicio(dict(id=x["id"], accion="cronograma", celdas=so)); assert z["ok"], z
        z = ejercicios.ejercicio(dict(id=x["id"], accion="cronograma", celdas={})); assert not z["ok"] and z["bien"] == 0
    ej = ejercicios.carga("e4-pasos")["bien"]
    for malo, dice in ((ej.replace("  inicio <=", "  process begin loop null; end loop; end process;\n  inicio <="), "no termina"), (ej.replace("use ieee.numeric_std.all;", "use ieee.numeric_std.all;\nuse std.textio.all;"), "textio"),
                       (ej.replace("inicio          : out", "ini0            : out").replace("inicio <=", "ini0 <="), "conservar su nombre")):
        z = ejercicios.ejercicio(dict(id="e4-pasos", accion="arregla", vhdl=malo)); assert not z["ok"] and any(dice in m["texto"] for m in z["mensajes"]), (dice, z)
    print("    ejercicios de examen: 6 soluciones correctas y sus 13 fallos detectados uno a uno")
    _sj = importlib.util.spec_from_file_location("genera", motor.AQUI / "soluciones" / "ejercicios" / "genera.py"); GE = importlib.util.module_from_spec(_sj); _sj.loader.exec_module(GE)
    buenos, averiados = GE.buenos(), GE.averiados()
    for x in ejercicios.BANCO:
        ej = ejercicios.carga(x); assert json.loads((ejercicios.DIR / f"{x}.json").read_text(encoding="utf-8")) == averiados[x], f"{x}.json no está al día: ejecuta genera.py"
        de = lambda g: dict(bloques=g["bloques"], conexiones=g["conexiones"], propios=g.get("propios", {}), fuentes=g["fuentes"], banco=g["banco"], instrumentos=g["ins"])
        z = ejercicios.ejercicio(dict(id=x, accion="comprueba", proyecto=de(averiados[x]), donde=ej["donde"])); assert not z["ok"] and z["puntos"] and "por_que" not in z, z
        z = ejercicios.ejercicio(dict(id=x, accion="comprueba", proyecto=de(buenos[x]), donde=ej["donde"])); assert z["ok"] and z["donde"], z
        assert not ejercicios.ejercicio(dict(id=x, accion="comprueba", proyecto=de(buenos[x]), donde="nada"))["donde"]
        print(f"    avería {x}: falla averiada y pasa arreglada")
    # Latches de un case, que GHDL no avisa (latches.py): directo, a través de otra señal y de un solo bit; los registros no lo son
    vl = """library ieee;
use ieee.std_logic_1164.all;
entity mando is
  port (clk : in std_logic; sw : in std_logic_vector(3 downto 0); ld : out std_logic_vector(7 downto 0));
end mando;
architecture rtl of mando is
  signal m : std_logic_vector(1 downto 0);
  signal r : std_logic := '0';
begin
  process (all) begin
    case sw(1 downto 0) is
      when "00" => ld(0) <= '1';
      when "01" => ld(0) <= '0';
      when others => null;
    end case;
  end process;
  process (all) begin
    case sw(3 downto 2) is
      when "00" => m <= "01";
      when "01" => m <= "10";
      when others => null;
    end case;
  end process;
  process (clk) begin
    if rising_edge(clk) then
      case sw(1 downto 0) is
        when "00" => r <= '1';
        when "01" => r <= '0';
        when others => null;
      end case;
    end if;
  end process;
  ld(7 downto 1) <= "0000" & r & m;
end rtl;
"""
    xl = "".join(f"set_property -dict {{ PACKAGE_PIN {pi} IOSTANDARD LVCMOS33 }} [get_ports {{ {n} }}];\n" for n, pi in
                 [("clk", motor.PLACA["reloj"]["pin"])] + [(f"sw[{k}]", motor.SW[k]) for k in range(4)] + [(f"ld[{k}]", pi) for k, pi in enumerate(motor.PMOD["JC"].values())])
    xl += "create_clock -period 8.00 [get_ports { clk }];\n"
    pla = lambda v: dict(bloques=["pines", "mando"], conexiones=[], propios={"mando": {}}, fuentes={"mando": {"mando.vhd": v}, "pines": {"zybo.xdc": xl}}, banco={}, instrumentos=dict(ms=0.1, sw=0))
    def avl(v):
        r = motor.simula(pla(v)); assert r["ok"], r["mensajes"]
        return [(m["texto"].split(" no recibe")[0], m["fichero"], m["linea"]) for m in r["mensajes"] if "latch" in m["texto"]]
    bien = vl.replace("  process (all) begin\n    case sw(1", "  process (all) begin\n    ld(0) <= '0';\n    case sw(1").replace("  process (all) begin\n    case sw(3", "  process (all) begin\n    m <= \"00\";\n    case sw(3")
    for vez in (1, 2):         # la segunda vez ya está compilado y el aviso tiene que salir igual
        z = avl(vl); assert sorted(z) == [("ld(0)", "mando.vhd", 11), ("m", "mando.vhd", 18)], z
    assert avl(bien) == [], avl(bien)
    print("    latches de un case: avisa de ld(0) y m, y calla con valor por defecto y en los registros")
    # «Llevar a Vivado»: el Tcl de la práctica, de un diseño con AXI Timer, de otro solo de PL y los que aún no admite
    viv = lambda p: (lambda r: (r["ok"], r.get("ficheros", {}), r["mensajes"]))(motor.vivado(p))
    b, f, m = viv(proy(True)); t = f["crear_proyecto.tcl"]; assert b and not m, m
    for x in ("create_bd_cell -type module -reference axi_ad1 axi_ad1_0", "axi_ad1_0 0x43C00000", "axi_da2_0 0x43C10000", "[get_bd_pins axi_ad1_0/irq] [get_bd_pins processing_system7_0/IRQ_F2P]",
              "create_bd_port -dir I ad1_d0", "PCW_FPGA0_PERIPHERAL_FREQMHZ 50 ", "set_property top sistema_wrapper"): assert x in t, x
    assert '#include_next "xparameters.h"' in f["vitis/src/xparameters.h"] and "#define XPAR_AXI_AD1_0_S_AXI_BASEADDR 0x43C00000" in f["vitis/src/xparameters.h"]
    guia = lambda g, pl="zybo": (lambda q: {"placa": pl, **q.get("proyecto", q)})(motor.solucion_guia(g, pl))
    b, f, m = viv(guia("51-s12-axi-timer")); t = f["crear_proyecto.tcl"]
    assert b and "xilinx.com:ip:axi_timer axi_timer_1" in t and "[get_bd_pins axi_timer_0/interrupt] [get_bd_pins xlconcat_0/In1]" in t and "sidilab_axi" not in t
    b, f, m = viv(guia("29-h10-da2-fijo")); t = f["crear_proyecto.tcl"]
    assert b and list(f) == ["crear_proyecto.tcl"] and "set_property top dac_fijo" in t and "create_bd_design" not in t
    b, f, m = viv(guia("76-n7-temp", "nexys4ddr")); assert b and "-part xc7a100tcsg324-1" in f["crear_proyecto.tcl"] and "nexys4ddr.xdc" in f["crear_proyecto.tcl"]
    b, f, m = viv(guia("78-n9-riscv", "nexys4ddr")); assert not b and "NEORV32" in m[0]["texto"]
    q = proy(True); q["fuentes"]["axi_da2"]["da2_ctrl.vhd"] = q["fuentes"]["axi_da2"]["da2_ctrl.vhd"].replace("architecture rtl of da2_ctrl is", "architecture rtl of da2_ctrl is\n  component clk_wiz_0 port (clk_in1 : in std_logic; clk_out1 : out std_logic); end component;")
    b, f, m = viv(q); assert not b and "clk_wiz_0" in m[0]["texto"], m
    print("    Llevar a Vivado: práctica, AXI Timer, solo PL en Zybo y Nexys, y avisos de lo que no admite")
    p = proy(True); p["fuentes"]["axi_ad1"]["ad1_ctrl.vhd"] += "-- salto del reloj\n"; corre0, veces = motor._corre, []
    def con_salto(cmd, *a, **k):       # la primera vez, el error falso que da GHDL si el reloj de WSL salta hacia atrás
        if cmd[:2] == ["ghdl", "-m"]:
            veces.append(1)
            if len(veces) == 1: return 'sistema.vhd:1:1:error: entity "sistema" is obsoleted by package "p"', 1
        return corre0(cmd, *a, **k)
    motor._corre = con_salto
    try: r = corre("salto del reloj en GHDL", p)
    finally: motor._corre = corre0
    assert r["ok"] and len(veces) == 2 and not r["mensajes"], (veces, r["mensajes"])
    r = corre("plantilla sin completar", proy(False)); assert any("ninguna trama" in m["texto"] for m in r["mensajes"])
    p = proy(True); p["fuentes"]["axi_ad1"]["ad1_ctrl.vhd"] = p["fuentes"]["axi_ad1"]["ad1_ctrl.vhd"].replace("bits <= bits + 1;", "bits <= bits + 1", 1)
    r = corre("error de VHDL", p); assert not r["ok"] and r["mensajes"][-1]["fichero"] == "ad1_ctrl.vhd"
    p = proy(True); p["fuentes"]["ps7"]["main.c"] = p["fuentes"]["ps7"]["main.c"].replace("muestras++;", "muestra++;")
    r = corre("error de C", p); assert not r["ok"] and any(m.get("fichero") == "main.c" for m in r["mensajes"])
    p = proy(True); p["conexiones"] = [c for c in CON if c[1] != "axi_da2.S_AXI"]; assert not corre("AXI sin conectar", p)["ok"]
    p = proy(True); p["fuentes"]["axi_da2"]["da2_ctrl.vhd"] = p["fuentes"]["axi_da2"]["da2_ctrl.vhd"].replace("if bits = 16 then", "if bits = 12 then")
    r = corre("trama corta", p); assert any("menos de 16" in m["texto"] for m in r["mensajes"])
    p = proy(True); p["fuentes"]["axi_ad1"]["ad1_ctrl.vhd"] = p["fuentes"]["axi_ad1"]["ad1_ctrl.vhd"].replace(":= 2)", ":= 1)")
    r = corre("SCLK a 25 MHz", p); assert any("25,0 MHz" in m["texto"] for m in r["mensajes"])
    p = proy(True); p["banco"]["ad1"] = "JE.7"
    r = corre("AD1 en un conector que no es el del XDC", p); assert any("no asigna ningún puerto" in m["texto"] for m in r["mensajes"]) and "100 muestras" in r["uart"]
    for a, b in zip("V15 W15 T11 T10".split(), "V13 U17 T17 Y17".split()): p["fuentes"]["pines"]["zybo.xdc"] = p["fuentes"]["pines"]["zybo.xdc"].replace(f"PACKAGE_PIN {a} ", f"PACKAGE_PIN {b} ")
    r = corre("AD1 en JE con el XDC corregido", p); assert r["ok"] and not r["mensajes"] and tramas(r, ("ad1_cs", "ad1_sclk", "ad1_d0", "ad1_d1"))[100][0] > 100
    p = proy(True); p["fuentes"]["pines"]["zybo.xdc"] = p["fuentes"]["pines"]["zybo.xdc"].replace("PACKAGE_PIN W15 ", "PACKAGE_PIN V15 ")
    r = corre("pin repetido", p); assert not r["ok"] and any(m.get("fichero") == "zybo.xdc" for m in r["mensajes"])
    p = proy(True); p["banco"]["da2"] = "JF.1"; r = corre("DA2 en JF", p); assert any("MIO" in m["texto"] for m in r["mensajes"])
    x = cat["plantillas"]["pines"]["zybo.xdc"].replace("#set_property", "set_property").replace("set_property -dict { PACKAGE_PIN V15", "#").replace("set_property -dict { PACKAGE_PIN T14", "#")
    x = "\n".join(l for l in x.splitlines() if "ad1_" not in l and "da2_" not in l)
    p = dict(bloques=["ps7", "axi_leds", "pines"], conexiones=[["ps7.M_AXI", "axi_leds.S_AXI"], ["axi_leds.PLACA", "pines.GPIO"]], instrumentos=dict(sw=5, ms=1, btn=[None, [0.4, 0.7]]),
             fuentes=dict(axi_leds={**cat["plantillas"]["axi_leds"], **cat["soluciones"]["axi_leds"]}, pines={"zybo.xdc": x}, ps7={"main.c": '#include "xparameters.h"\n#include "xil_io.h"\n#include "xil_printf.h"\nint main(void){xil_printf("sw=%d\\r\\n",Xil_In32(XPAR_AXI_LEDS_0_S_AXI_BASEADDR+4)&15);while(1){u32 v=Xil_In32(XPAR_AXI_LEDS_0_S_AXI_BASEADDR+4);Xil_Out32(XPAR_AXI_LEDS_0_S_AXI_BASEADDR,(v>>4)?15:(v&15));}}\n'}))
    r = corre("LEDs, interruptores y botones", p); s = r["trazas"]["senales"].index("led0")
    en = lambda ms: [d for c, d in r["trazas"]["digital"] if c <= ms * 50000][-1] >> s & 15
    assert r["ok"] and "sw=5" in r["uart"] and (en(.35), en(.6), en(.9)) == (5, 15, 5), (en(.35), en(.6), en(.9))
    p = proy(True); p["instrumentos"]["gen"][0]["out"] = False; r = corre("generador sin Output", p); assert any("Output" in m["texto"] for m in r["mensajes"]) and tramas(r, ("ad1_cs", "ad1_sclk", "ad1_d0", "ad1_d1"))[50][0] == 0
    p = proy(True); p["banco"]["gm1"] = None; r = corre("generador sin masa", p); assert any("pinza de masa" in m["texto"] for m in r["mensajes"])
    p = proy(True); p["instrumentos"]["gen"][0].update(amp=2.5, offset=0); r = corre("5 Vpp sin offset", p); assert any("satura" in m["texto"] for m in r["mensajes"])
    eco = '#include "xparameters.h"\n#include "xil_printf.h"\n#include "xuartps_hw.h"\nint main(void){xil_printf("listo\\r\\n");while(1){char c=XUartPs_RecvByte(STDIN_BASEADDRESS);xil_printf("[%c]",c);}}\n'
    p = proy(True); p["fuentes"]["ps7"] = {"main.c": eco}; p["uart_rx"] = dict(texto="Hola 12\r", ms=1); r = corre("eco por UART", p); assert "[H][o][l][a][ ][1][2]" in r["uart"] and "".join(chr(c) for c, _ in r["uart_t"]).startswith("listo") and 50000 <= next(t for c, t in r["uart_t"] if c == 72) < 60000
    # Ejemplo del menú y C al estilo de las entregas reales: sondeo, usleep, math.h, printf con decimales, XTime, platform.h
    menu = cat["ejemplos"]["menu"]["fuentes"]["ps7"]
    p = proy(True); p["fuentes"]["ps7"] = dict(menu); p["uart_rx"] = dict(texto="15", ms=1); p["instrumentos"]["ms"] = 4
    r = corre("ejemplo menú: leer AD1 y registros", p); assert r["ok"] and r["uart"].count("A0 (mV)") == 1 and "PERIODO=500" in r["uart"]
    p["uart_rx"] = dict(texto="2", ms=0.5); r = corre("ejemplo menú: seno en el DA2", p); oa = [x[1] for x in r["trazas"]["dac"]]
    assert r["ok"] and len(oa) > 100 and max(oa) > 3.0 and min(oa[10:]) < 0.3, (len(oa), max(oa), min(oa))
    c = '#include <stdio.h>\n#include <math.h>\n#include "platform.h"\n#include "sleep.h"\n#include "xtime_l.h"\n#include "xil_printf.h"\n#include "xparameters.h"\n' \
        'int main(void){init_platform();XTime a,b;XTime_GetTime(&a);usleep(100);XTime_GetTime(&b);volatile double x=0.5;' \
        'printf("us=%d sin=%.3f\\r\\n",(int)((b-a)/(COUNTS_PER_SECOND/1000000)),sin(x));xil_printf("uart=%x\\r\\n",XPAR_PS7_UART_1_BASEADDR);cleanup_platform();while(1);}\n'
    p = proy(True); p["fuentes"]["ps7"] = {"main.c": c}; p["instrumentos"]["ms"] = 1
    r = corre("C como en Vitis", p); assert r["ok"] and "us=100 sin=0.479" in r["uart"] and "\nuart=E0001000" in r["uart"] and "\n\n" not in r["uart"], repr(r["uart"])
    # axi_leds con la plantilla del XDC sin tocar: los pines están comentados y hay que decir dónde
    _, ms = motor.lee_xdc(cat["plantillas"]["pines"]["zybo.xdc"], ["led[0]", "led[1]", "sw[0]", "extra"])
    t = " | ".join(x["texto"] for x in ms); print("    XDC comentado:", t)
    assert any(x["nivel"] == "error" and x["linea"] == 17 and "led[0], led[1], sw[0]" in x["texto"] and "quita el #" in x["texto"] for x in ms) and "extra" in t, ms
    # Componentes propios: el VHDL de la solución subido como IP del alumno. Con los nombres de instancia de Vivado
    # (AXI_AD1_0, AXI_DA2_0) salen los mismos XPAR_..._BASEADDR e IRQ, así que el mismo main.c debe dar lo mismo
    import re
    sol = proy(True)["fuentes"]
    xdc = re.sub(r"\b((?:ad1|da2)_\w+)\b", r"\1_0", sol["pines"]["zybo.xdc"])
    pe = dict(bloques=["ps7", "pines", "AXI_AD1_0", "AXI_DA2_0"], propios={"AXI_AD1_0": {}, "AXI_DA2_0": {}},
              fuentes={"AXI_AD1_0": sol["axi_ad1"], "AXI_DA2_0": sol["axi_da2"], "ps7": sol["ps7"], "pines": {"zybo.xdc": xdc}},
              conexiones=[["ps7.M_AXI", "AXI_AD1_0.S_AXI"], ["ps7.M_AXI", "AXI_DA2_0.S_AXI"], ["AXI_AD1_0.irq", "ps7.IRQ_F2P"]]
              + [["AXI_AD1_0." + n, "pines.EXT"] for n in ("ad1_cs", "ad1_sclk")] + [["pines.EXT", "AXI_AD1_0." + n] for n in ("ad1_d0", "ad1_d1")]
              + [["AXI_DA2_0." + n, "pines.EXT"] for n in ("da2_sync", "da2_sclk", "da2_dina", "da2_dinb")],
              banco=proy(True)["banco"], instrumentos=proy(True)["instrumentos"])
    g = motor.generados(pe)
    assert "#define XPAR_AXI_AD1_0_S_AXI_BASEADDR 0x43C00000" in g["xparameters.h"] and "#define XPAR_FABRIC_AXI_AD1_0_IRQ_INTR 61U" in g["xparameters.h"], g["xparameters.h"]
    assert "axi_ad1.h" in g and "AXI_AD1_S_AXI_SLV_REG3_OFFSET 12" in g["axi_ad1.h"] and "axi_ad1_mWriteReg AXI_AD1_mWriteReg" in g["axi_ad1.h"] and "ad1_cs_0 : out std_logic" in g["sistema.vhd"]
    r = corre("componentes propios (solución subida como IP del alumno)", pe); assert r["ok"] and "100 muestras" in r["uart"], r["mensajes"]
    a, d = tramas(r, ("ad1_cs_0", "ad1_sclk_0", "ad1_d0_0", "ad1_d1_0")), tramas(r, ("da2_sync_0", "da2_sclk_0", "da2_dina_0", "da2_dinb_0"))
    n = min(len(a), len(d)); assert n > 250 and all(a[i][0] == d[i][0] and d[i][1] == 4095 - a[i][0] for i in range(n-1)), "DAC != ADC (propios)"
    # Módulo sin AXI con reloj de FCLK a 100 MHz, std_logic_unsigned (-fsynopsys) y una ILA: sus sondas llegan al analizador,
    # también la de una señal que solo va a la ILA (dbg), que la síntesis no debe eliminar
    cnt = ("library ieee;\nuse ieee.std_logic_1164.all;\nuse ieee.std_logic_unsigned.all;\nentity contador is\n  generic (N : integer := 4);\n"
           "  port (clk, nrst : in std_logic; en : in std_logic; led : out std_logic_vector(N-1 downto 0));\nend contador;\n"
           "architecture a of contador is\n  signal c : std_logic_vector(N+9 downto 0) := (others => '0');\n"
           "  signal dbg : std_logic_vector(7 downto 0) := (others => '0');\n"
           "  component ila_0 port (clk : in std_logic; probe0 : in std_logic_vector(13 downto 0); probe1 : in std_logic_vector(7 downto 0)); end component;\nbegin\n"
           "  process(clk) begin if rising_edge(clk) then if nrst = '0' then c <= (others => '0'); else c <= c + 1; dbg <= dbg + 3; end if; end if; end process;\n"
           "  led <= c(N+9 downto 10);\n  u_ila : ila_0 port map (clk => clk, probe0 => c, probe1 => dbg);\nend a;\n")
    xl = re.sub(r"#(set_property .*)\[get_ports \{ led\[(\d)\] \}\]", r"\1[get_ports { led_0[\2] }]", cat["plantillas"]["pines"]["zybo.xdc"]); xl = re.sub(r"(?m)^set_property(?!.*led_0).*$", "", xl)
    pc = dict(bloques=["ps7", "pines", "cont"], propios={"cont": {}}, ps7={"fclk": 100}, instrumentos=dict(ms=0.1),
              fuentes={"cont": {"contador.vhd": cnt}, "ps7": {"main.c": "int main(void){while(1);}\n"}, "pines": {"zybo.xdc": xl}},
              conexiones=[["ps7.FCLK_CLK0", "cont.clk"], ["ps7.FCLK_RESET0_N", "cont.nrst"], ["cont.led", "pines.EXT"]])
    r = corre("módulo sin AXI a 100 MHz con ILA", pc); s = r["trazas"]["senales"]
    assert r["ok"] and r["trazas"]["fclk"] == 100e6 and s[:4] == ["led_00", "led_01", "led_02", "led_03"], (s, r["mensajes"])
    assert any("en está sin conectar" in m["texto"] for m in r["mensajes"]) and any("led_0[2]" in m["texto"] and "Sin pin" in m["texto"] for m in r["mensajes"]) is False
    sube = [c for (c, d), (_, e) in zip(r["trazas"]["digital"][1:], r["trazas"]["digital"]) if (d & 1) and not (e & 1)]
    assert len(sube) > 3 and all(abs(b - a - 2048) <= 1 for a, b in zip(sube, sube[1:])), sube[:6]
    il = r["trazas"]["ila"]; ca = [(c, int(v, 16)) for c, k, v in il["cambios"] if k == 1]
    assert [(x["n"], x["c"], x["w"]) for x in il["sondas"]] == [("u_ila/probe0", "c", 14), ("u_ila/probe1", "dbg", 8)], il["sondas"]
    assert len(ca) > 5000 and all((b - a) % 256 == 3 for (_, a), (_, b) in zip(ca[:100], ca[1:101])), ca[:5]
    assert not any("not bound" in m["texto"] or "default configuration" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    print(f"    ILA: {len(il['cambios'])} cambios en {len(il['sondas'])} sondas")
    # Errores del diagrama con componentes propios (sin simular)
    for con, txt in (([["cont.led", "ps7.IRQ_F2P"]], "solo llegan señales de 1 bit"), ([["cont.nada", "pines.EXT"]], "ningún puerto nada"),
                     ([["pines.EXT", "cont.led"]], "es una salida"), ([["ps7.FCLK_CLK0", "cont.led"]], "es una salida")):
        q = copy.deepcopy(pc); q["conexiones"] = con; rr = motor.simula(q)
        assert not rr["ok"] and any(txt in m["texto"] for m in rr["mensajes"]), (txt, rr["mensajes"])
    q = copy.deepcopy(pc); q["fuentes"]["cont"]["contador.vhd"] = cnt.replace("led : out", "led : in"); q["conexiones"] = [["cont.led", "pines.EXT"]]
    assert any("es una entrada" in m["texto"] for m in motor.simula(q)["mensajes"])
    # Asistente «Nuevo componente»: plantilla AXI de Vivado con 8 registros, driver y SelfTest, más un módulo sin AXI
    q = motor.plantilla(dict(nombre="mi_ip", axi=True, registros=8, puertos=[["leds", "out", 4]])); assert q["ok"], q
    q2 = motor.plantilla(dict(nombre="filtro", axi=False, puertos=[["clk", "in", 1], ["x", "in", 12], ["y", "out", 12]])); assert q2["ok"], q2
    c = ('#include "xparameters.h"\n#include "xil_printf.h"\n#include "mi_ip.h"\nint main(void){int r=mi_ip_Reg_SelfTest((void*)XPAR_MI_IP_0_S00_AXI_BASEADDR);'
         'mi_ip_mWriteReg(XPAR_MI_IP_0_S00_AXI_BASEADDR,mi_ip_S00_AXI_SLV_REG7_OFFSET,0xCAFE);'
         'xil_printf("selftest=%d reg7=%x\\r\\n",r,mi_ip_mReadReg(XPAR_MI_IP_0_S00_AXI_BASEADDR,mi_ip_S00_AXI_SLV_REG7_OFFSET));while(1);}\n')
    pn = dict(bloques=["ps7", "pines", "mi_ip_0", "filtro_0"], propios={"mi_ip_0": {}, "filtro_0": {}}, instrumentos=dict(ms=1),
              fuentes={"mi_ip_0": q["ficheros"], "filtro_0": q2["ficheros"], "ps7": {"main.c": c}, "pines": {"zybo.xdc": "\n"}},
              conexiones=[["ps7.M_AXI", "mi_ip_0.S00_AXI"], ["ps7.FCLK_CLK0", "filtro_0.clk"]])
    r = corre("asistente: plantilla AXI de 8 registros y driver", pn)
    assert r["ok"] and "selftest=0 reg7=CAFE" in r["uart"].replace("cafe", "CAFE"), (r["uart"], r["mensajes"])
    # Pmods sin protocolo: BTN y SWT mandan entradas de la FPGA y el 8LD recibe sus salidas (eco combinacional)
    eco = ("library ieee;\nuse ieee.std_logic_1164.all;\nentity eco is port (b, s : in std_logic_vector(3 downto 0); l : out std_logic_vector(7 downto 0)); end;\n"
           "architecture a of eco is begin l <= s & b; end;\n")
    pin = lambda po, ps: "".join(f"set_property -dict {{ PACKAGE_PIN {x} IOSTANDARD LVCMOS33 }} [get_ports {{ {po}[{i}] }}]\n" for i, x in enumerate(ps.split()))
    xe = pin("b_0", "V12 W16 J15 H15") + pin("s_0", "V13 U17 T17 Y17") + pin("l_0", "V15 W15 T11 T10 W14 Y14 T12 U12")
    pp = dict(bloques=["ps7", "pines", "eco"], propios={"eco": {}}, instrumentos=dict(ms=0.2, psw=0b1010, pbtn=[[0.05, 0.1], None, None, [0.12, 0.15]]),
              fuentes={"eco": {"eco.vhd": eco}, "ps7": {"main.c": "int main(void){while(1);}\n"}, "pines": {"zybo.xdc": xe}},
              conexiones=[["pines.EXT", "eco.b"], ["pines.EXT", "eco.s"], ["eco.l", "pines.EXT"]], banco={"btn": "JE.1", "swt": "JE.7", "8ld": "JC.1"})
    r = corre("Pmod BTN, SWT y 8LD", pp); s = r["trazas"]["senales"]; li = [s.index(f"l_0{i}") for i in range(8)]
    led = lambda c: next(sum((d >> k & 1) << i for i, k in enumerate(li)) for cy, d in reversed(r["trazas"]["digital"]) if cy <= c)
    f = r["trazas"]["fclk"] / 1000      # ciclos por ms
    assert r["ok"] and [led(int(f * t)) for t in (0.02, 0.07, 0.11, 0.13, 0.18)] == [0xA0, 0xA1, 0xA0, 0xA8, 0xA0], ([hex(led(int(f * t))) for t in (0.02, 0.07, 0.11, 0.13, 0.18)], r["mensajes"])
    assert not any(m["origen"] == "Banco" for m in r["mensajes"]), r["mensajes"]
    try: motor.simula({**pp, "banco": {"ssd": "JE.1", "btn": "JE.7"}}); raise SystemExit("debía rechazarse")
    except motor.ErrorProyecto as e: print("    rechazado:", e)
    print("    Pmod BTN, SWT y 8LD correctos")
    ej = cat["ejemplos"]["pmods"]["proyecto"]; pe = dict(bloques=ej["bloques"], propios={"demo": {}}, fuentes=ej["fuentes"], conexiones=ej["conexiones"], banco=ej["banco"], instrumentos=ej["ins"], ps7={"fclk": 50})
    r = corre("ejemplo de los Pmods", pe); s = r["trazas"]["senales"]; li = [s.index(f"led_0{i}") for i in range(8)]; f = r["trazas"]["fclk"] / 1000
    led = lambda t: next(sum((d >> k & 1) << i for i, k in enumerate(li)) for cy, d in reversed(r["trazas"]["digital"]) if cy <= int(f * t))
    v = [led(t) for t in (5.9, 6.4, 9.9)]; assert r["ok"] and v[0] in (10, 11) and v[1] == 0 and v[2] in (6, 7), (v, r["mensajes"])
    assert all(n in s for n in ("seg_00", "seg_06", "c_0")) and not any(m["origen"] == "Banco" for m in r["mensajes"]), (s, r["mensajes"])
    print("    ejemplo de los Pmods: 8LD", v)
    # Sin Renode cuando la PS no habla con la PL: mismas trazas que con Renode, y tramos largos
    assert r["solo_pl"], "el ejemplo de los Pmods debía ir sin Renode"
    pr = copy.deepcopy(pp); pr["fuentes"]["ps7"]["main.c"] = '#include "xil_printf.h"\nint main(void){xil_printf("hola\\r\\n");while(1);}\n'
    pp["instrumentos"]["ms"] = pr["instrumentos"]["ms"] = 0.2
    a1, a2 = corre("Pmod BTN, SWT y 8LD sin Renode", pp), corre("Pmod BTN, SWT y 8LD con Renode (usa el terminal)", pr)
    assert a1["solo_pl"] and not a2["solo_pl"] and "hola" in a2["uart"], (a1.get("solo_pl"), a2.get("solo_pl"), a2["uart"])
    assert a1["trazas"]["digital"] == a2["trazas"]["digital"], (a1["trazas"]["digital"][:6], a2["trazas"]["digital"][:6])
    pe["instrumentos"] = dict(pe["instrumentos"], ms=200); t = time.time(); r = corre("ejemplo de los Pmods, 200 ms sin Renode", pe); dt = time.time() - t
    assert r["ok"] and r["trazas"]["ciclos"] == 10_000_000 and len(r["trazas"]["digital"]) > 1000, (r["mensajes"], len(r["trazas"]["digital"]))
    pr["instrumentos"]["ms"] = 20; r = corre("20 ms con Renode", pr); assert not r["ok"] and any("10 ms" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    print(f"    sin Renode: trazas iguales que con Renode; 200 ms en {dt:.1f} s")
    # KYPD (filas según las columnas que maneja la FPGA) y ENC (cuadratura, pulsador e interruptor)
    te = ("library ieee;\nuse ieee.std_logic_1164.all;\nentity te is port (col : out std_logic_vector(3 downto 0); row, enc : in std_logic_vector(3 downto 0); l : out std_logic_vector(7 downto 0)); end;\n"
          "architecture a of te is begin col <= \"1110\"; l <= row & enc; end;\n")
    xk = pin("col_0", "T10 T11 W15 V15") + pin("row_0", "U12 T12 Y14 W14") + pin("enc_0", "V12 W16 J15 H15") + pin("l_0", "T14 T15 P14 R14 U14 U15 V17 V18")
    pk = dict(bloques=["ps7", "pines", "te"], propios={"te": {}}, fuentes={"te": {"te.vhd": te}, "ps7": {"main.c": "int main(void){while(1);}\n"}, "pines": {"zybo.xdc": xk}},
              conexiones=[["te.col", "pines.EXT"], ["pines.EXT", "te.row"], ["pines.EXT", "te.enc"], ["te.l", "pines.EXT"]], banco={"kypd": "JC.1", "enc": "JE.1", "8ld": "JD.1"},
              instrumentos=dict(ms=0.2, kypd={"4": [0.05, 0.1], "5": [0.05, 0.1]}, enc=dict(giro=[0.1, 0.18, 2], btn=[0.02, 0.04], sw=1)))
    r = corre("Pmod KYPD y ENC", pk); s = r["trazas"]["senales"]; li = [s.index(f"l_0{i}") for i in range(8)]; f = r["trazas"]["fclk"] / 1000
    val = [sum((d >> k & 1) << i for i, k in enumerate(li)) for _, d in r["trazas"]["digital"]]; cyc = [c for c, _ in r["trazas"]["digital"]]
    en = lambda t: next(v for c, v in zip(reversed(cyc), reversed(val)) if c <= int(f * t))
    assert r["ok"] and r["solo_pl"] and [en(t) for t in (0.01, 0.03, 0.07, 0.19)] == [0xF9 + 2, 0xFF, 0xDB, 0xFB], ([hex(en(t)) for t in (0.01, 0.03, 0.07, 0.19)], r["mensajes"])
    ab = [(v & 1, v >> 1 & 1) for c, v in zip(cyc, val) if int(f * 0.1) <= c < int(f * 0.185)]
    cambios = [x for x, y in zip(ab[1:], ab) if x != y]
    assert cambios[:4] == [(0, 1), (0, 0), (1, 0), (1, 1)] and len(cambios) == 8, ab[:10]
    print("    Pmod KYPD y ENC correctos")
    ej = cat["ejemplos"]["teclado"]["proyecto"]; pt = dict(bloques=ej["bloques"], propios={"tec": {}}, fuentes=ej["fuentes"], conexiones=ej["conexiones"], banco=ej["banco"], instrumentos=ej["ins"], ps7={"fclk": 50})
    r = corre("ejemplo del teclado", pt); s = r["trazas"]["senales"]; li = [s.index(f"led_0{i}") for i in range(8)]; f = r["trazas"]["fclk"] / 1000
    led = lambda t: next(sum((d >> k & 1) << i for i, k in enumerate(li)) for cy, d in reversed(r["trazas"]["digital"]) if cy <= int(f * t))
    v = [led(t) for t in (0.5, 6, 12.5, 15.2, 19)]; assert r["ok"] and r["solo_pl"] and v == [0, 3, 5, 0, 0], (v, r["mensajes"])
    print("    ejemplo del teclado: 8LD", v)
    ej = cat["ejemplos"]["cls"]["proyecto"]; pc = dict(bloques=ej["bloques"], propios={"cls": {}}, fuentes=ej["fuentes"], conexiones=ej["conexiones"], banco=ej["banco"], instrumentos=ej["ins"], ps7={"fclk": 50})
    r = corre("ejemplo del CLS", pc); cl = r["trazas"]["cls"]
    assert r["ok"] and r["solo_pl"] and cl and cl[-1][2:] == ["Hola, SiDiLab   ", "SW = 0101       "] and cl[-1][1] & 3 == 3, (cl[-1:], r["mensajes"])
    assert r["protocolo"]["CLS"]["tramas"] == 31 and not any("CLS" in m["texto"] for m in r["mensajes"]), (r["protocolo"], r["mensajes"])
    rapido = {**pc, "fuentes": {**pc["fuentes"], "cls": {**pc["fuentes"]["cls"], "cls_spi.vhd": pc["fuentes"]["cls"]["cls_spi.vhd"].replace("MEDIO : natural := 50", "MEDIO : natural := 10")}}}
    r = corre("CLS con SCK demasiado rápido", rapido); assert any("625 kHz" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    print("    ejemplo del CLS:", cl[-1][2:])
    ej = cat["ejemplos"]["oled"]["proyecto"]; po = dict(bloques=ej["bloques"], propios={"ole": {}}, fuentes=ej["fuentes"], conexiones=ej["conexiones"], banco=ej["banco"], instrumentos=ej["ins"], ps7={"fclk": 50})
    t = time.time(); r = corre("ejemplo del OLED", po); ol = r["trazas"]["oled"]; dt = time.time() - t
    fila = lambda y: bin(int(ol[-1][2][y * 32:(y + 1) * 32], 16))[2:].zfill(128)
    assert r["ok"] and r["solo_pl"] and ol and ol[-1][1] & 1 and not any("OLED" in m["texto"] for m in r["mensajes"]), (ol[-1][:2] if ol else None, r["mensajes"], r["protocolo"])
    assert fila(0) == "1" * 128 and fila(15)[8:32] == "1" * 24 and fila(15)[38:62] == "1" + "0" * 22 + "1" and fila(15)[98:122] == "1" * 24, [fila(y) for y in (0, 15)]
    assert not ol[0][1] & 1 and r["protocolo"]["OLED"]["tramas"] == 20 + 512, (ol[0][:2], r["protocolo"])
    mal = {**po, "fuentes": {**po["fuentes"], "ole": {**po["fuentes"]["ole"], "oled_demo.vhd": po["fuentes"]["ole"]["oled_demo.vhd"].replace("vbatc <= '0';", "vbatc <= '1';")}}}
    r = corre("OLED sin el panel", mal); assert any("AF" in m["texto"] for m in r["mensajes"]) and not r["trazas"]["oled"][-1][1] & 1, r["mensajes"]
    print(f"    ejemplo del OLED: imagen correcta; 120 ms en {dt:.1f} s")
    # Proyecto solo de PL (sin procesador), como un proyecto RTL de Vivado: reloj de 125 MHz en K17, puertos con su nombre
    vr = ("library ieee;\nuse ieee.std_logic_1164.all;\nuse ieee.numeric_std.all;\n"
          "entity cuenta is port (clk, rst_n : in std_logic; led : out std_logic_vector(3 downto 0)); end;\n"
          "architecture a of cuenta is signal t : natural range 0 to 12499 := 0; signal c : unsigned(3 downto 0) := (others => '0'); begin\n"
          "process (clk) begin if rising_edge(clk) then if rst_n = '0' then t <= 0; c <= (others => '0'); elsif t = 12499 then t <= 0; c <= c + 1; else t <= t + 1; end if; end if; end process;\n"
          "led <= std_logic_vector(c); end;\n")
    xr = cat["xdc_rtl"].replace("#set_property -dict { PACKAGE_PIN K17", "set_property -dict { PACKAGE_PIN K17").replace("#create_clock", "create_clock")
    xr = xr.replace("#set_property -dict { PACKAGE_PIN G15  IOSTANDARD LVCMOS33 } [get_ports { sw[0] }]", "set_property -dict { PACKAGE_PIN G15  IOSTANDARD LVCMOS33 } [get_ports { rst_n }]")
    for i, q in enumerate(("M14", "M15", "G14", "D18")):
        xr = xr.replace(f"#set_property -dict {{ PACKAGE_PIN {q}", f"set_property -dict {{ PACKAGE_PIN {q}")
    pr = dict(bloques=["pines", "cuenta"], propios={"cuenta": {}}, conexiones=[], fuentes={"cuenta": {"cuenta.vhd": vr}, "pines": {"zybo.xdc": xr}}, instrumentos=dict(ms=0.55, sw=1))
    r = corre("solo PL con K17", pr); s = r["trazas"]["senales"]
    assert r["ok"] and r["solo_pl"] and r["trazas"]["fclk"] == 125_000_000 and "clk" not in s and "rst_n" in s, (r["mensajes"], s)
    li = [s.index(f"led{i}") for i in range(4)]; fin = sum((r["trazas"]["digital"][-1][1] >> k & 1) << i for i, k in enumerate(li))
    assert fin == 5 and not any(m["nivel"] != "info" and m["origen"] in ("XDC", "Diagrama") for m in r["mensajes"]), (fin, r["mensajes"])
    r = corre("solo PL sin K17", {**pr, "fuentes": {**pr["fuentes"], "pines": {"zybo.xdc": xr.replace("set_property -dict { PACKAGE_PIN K17", "#set_property -dict { PACKAGE_PIN K17")}}})
    assert not r["ok"] and any("K17" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    print("    proyecto solo de PL: reloj de 125 MHz en K17, LEDs", fin)
    # Nexys 4 y Nexys 4 DDR (fase N1): la placa va en el proyecto. Display de 8 dígitos, LEDs, interruptores, CPU_RESET y eco por UART
    CIFRA = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F, 0x77, 0x7C, 0x39, 0x5E, 0x79, 0x71]
    EN = motor.AQUI / "soluciones" / "ejemplos" / "nexys"; vn = (EN / "nexys_demo.vhd").read_text(encoding="utf-8")
    for ident in ("nexys4", "nexys4ddr"):
        q = cat["placas"][ident]
        pn = dict(placa=ident, bloques=["pines", "demo"], propios={"demo": {}}, conexiones=[], uart_rx=dict(texto="Hola", ms=0.2), instrumentos=dict(ms=12.5, sw=0xA5C3),
                  fuentes={"demo": {"nexys_demo.vhd": vn}, "pines": {q["xdc"]: (EN / f"{ident}.xdc").read_text(encoding="utf-8")}})
        r = corre(f"{q['nombre']}: cuenta, LEDs y eco", pn); T = r["trazas"]
        assert r["ok"] and r["solo_pl"] and T["fclk"] == 100_000_000 and r["uart"] == "Hola" and r["protocolo"]["UART"] == dict(bytes=4, errores=0), (r["mensajes"], r["uart"])
        assert T["leds"][-1][1] & 0xFFFF == 0xA5C3 and T["seg7"][-1][1:] == [CIFRA[0xB]] + [CIFRA[0]] * 7, (T["leds"][-1], T["seg7"][-1])
        assert not any(m["nivel"] == "aviso" for m in r["mensajes"]), r["mensajes"]
        r = corre(f"{q['nombre']}: CPU_RESET de 5 a 7 ms", {**pn, "instrumentos": dict(pn["instrumentos"], btn=[None] * 5 + [[5, 7]])})
        assert r["trazas"]["seg7"][-1][1] == CIFRA[4], r["trazas"]["seg7"][-1]
        r = corre(f"{q['nombre']}: terminal a 230400 baudios", {**pn, "instrumentos": dict(pn["instrumentos"], baudios=230400)})
        assert r["uart"] != "Hola" and any("error de trama" in m["texto"] for m in r["mensajes"]), (r["uart"], r["mensajes"])
        # fase N2: barras de color en la VGA y la tecla A (código 1C del set 2) en el display
        pv = dict(placa=ident, bloques=["pines", "vga"], propios={"vga": {}}, conexiones=[], instrumentos=dict(ms=36), teclado=[[2, "1c"], [3, "f01c"]],
                  fuentes={"vga": {"nexys_vga.vhd": (EN / "nexys_vga.vhd").read_text(encoding="utf-8")}, "pines": {q["xdc"]: (EN / f"{ident}_vga.xdc").read_text(encoding="utf-8")}})
        r = corre(f"{q['nombre']}: VGA y teclado PS/2", pv); T = r["trazas"]
        assert r["ok"] and r["protocolo"]["VGA"]["lineas"] == 525 and r["protocolo"]["VGA"]["fotogramas"] >= 1 and len(T["vga"]) == 1, (r["mensajes"], r["protocolo"].get("VGA"))
        assert T["seg7"][-1][1:3] == [CIFRA[0xC], CIFRA[1]], T["seg7"][-1]
        assert not any(m["nivel"] == "aviso" for m in r["mensajes"]), r["mensajes"]
        im = base64.b64decode(T["vga"][0][1].split(",", 1)[1]); i, dat = 8, b""
        while i < len(im):
            n = int.from_bytes(im[i:i + 4], "big"); dat += im[i + 8:i + 8 + n] if im[i + 4:i + 8] == b"IDAT" else b""; i += 12 + n
        raw = zlib.decompress(dat); px = lambda x, y: tuple(raw[y * 1921 + 1 + x * 3:y * 1921 + 4 + x * 3])
        assert [px(40 + 80 * k, 240) for k in range(8)] == [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0)]
        r = corre(f"{q['nombre']}: VGA con 10 ms (sin imagen completa)", {**pv, "instrumentos": dict(ms=10), "teclado": []})
        assert r["ok"] and not r["trazas"]["vga"] and any("ninguna imagen completa" in m["texto"] for m in r["mensajes"]), r["mensajes"]
        # fase N3: acelerómetro ADXL362 (placa y Pmod ACL2). 30° en X y -15° en Y a ±2 g: X = 500 mg, Y = -259 mg, Z = 837 mg; en 8 bits (>> 4) 1F, EF y 34
        va = (EN / "nexys_acl.vhd").read_text(encoding="utf-8"); xa = (EN / f"{ident}_acl.xdc").read_text(encoding="utf-8")
        pa = dict(placa=ident, bloques=["pines", "acl"], propios={"acl": {}}, conexiones=[], instrumentos=dict(ms=6, sens=dict(x=30, y=-15, temp=25)), fuentes={"acl": {"nexys_acl.vhd": va}, "pines": {q["xdc"]: xa}})
        VA = [CIFRA[4], CIFRA[3], CIFRA[0xF], CIFRA[0xE], CIFRA[0xF], CIFRA[1], CIFRA[0xD], CIFRA[0xA]]
        r = corre(f"{q['nombre']}: acelerómetro inclinado", pa); A = r["protocolo"].get("ACL") or {}
        assert r["ok"] and A.get("midiendo") == 1 and A.get("bytes", 0) > 20 and r["trazas"]["seg7"][-1][1:] == VA, (r["mensajes"], A, r["trazas"]["seg7"][-1:])
        assert not any(m["nivel"] == "aviso" for m in r["mensajes"]), r["mensajes"]
        r = corre(f"{q['nombre']}: acelerómetro sin modo medida", {**pa, "fuentes": {**pa["fuentes"], "acl": {"nexys_acl.vhd": va.replace('return x"02"', 'return x"00"')}}})
        assert r["ok"] and r["trazas"]["seg7"][-1][1:7] == [CIFRA[0]] * 6 and any("modo medida" in m["texto"] for m in r["mensajes"]), (r["mensajes"], r["trazas"]["seg7"][-1:])
        ja = q["pmod"]["JA"].split()
        xp = re.sub(r"PACKAGE_PIN \w+ (IOSTANDARD LVCMOS33 \} \[get_ports \{ acl_(csn|mosi|miso|sclk) \}\])", lambda m: f"PACKAGE_PIN {ja[('csn', 'mosi', 'miso', 'sclk').index(m.group(2))]} {m.group(1)}", xa)
        r = corre(f"{q['nombre']}: Pmod ACL2 en JA", {**pa, "fuentes": {**pa["fuentes"], "pines": {q["xdc"]: xp}}, "banco": dict(acl2="JA.1")}); A = r["protocolo"].get("ACL2") or {}
        assert r["ok"] and "ACL" not in r["protocolo"] and A.get("midiendo") == 1 and r["trazas"]["seg7"][-1][1:] == VA, (r["mensajes"], r["protocolo"], r["trazas"]["seg7"][-1:])
        # pines bidireccionales y sensor de temperatura ADT7420 por I²C: SDA inout con pull-up; el display muestra la temperatura
        vt = (EN / "nexys_temp.vhd").read_text(encoding="utf-8")
        pt = dict(placa=ident, bloques=["pines", "temp"], propios={"temp": {}}, conexiones=[], instrumentos=dict(ms=6, sens=dict(temp=25)),
                  fuentes={"temp": {"nexys_temp.vhd": vt}, "pines": {q["xdc"]: (EN / f"{ident}_temp.xdc").read_text(encoding="utf-8")}})
        N_, MEN = 0, 0x40
        for tc, esp in ((25, [CIFRA[0xC], CIFRA[0], CIFRA[5] | 0x80, CIFRA[2], N_]), (36.6, [CIFRA[0xC], CIFRA[6], CIFRA[6] | 0x80, CIFRA[3], N_]), (-5.3, [CIFRA[0xC], CIFRA[3], CIFRA[5] | 0x80, N_, MEN])):
            r = corre(f"{q['nombre']}: temperatura {tc} °C por I²C", {**pt, "instrumentos": dict(ms=6, sens=dict(temp=tc))}); A = r["protocolo"].get("ADT") or {}
            assert r["ok"] and A.get("lecturas", 0) >= 2 and A.get("nack") == 0 and r["trazas"]["seg7"][-1][1:6] == esp, (r["mensajes"], A, r["trazas"]["seg7"][-1:])
            assert not any(m["nivel"] in ("aviso", "error") for m in r["mensajes"]), r["mensajes"]
        r = corre(f"{q['nombre']}: I²C a la dirección 0x48", {**pt, "fuentes": {**pt["fuentes"], "temp": {"nexys_temp.vhd": vt.replace('x"96", x"00", x"00", x"97"', 'x"90", x"00", x"00", x"91"')}}})
        assert r["ok"] and any("0x48" in m["texto"] and "0x4B" in m["texto"] for m in r["mensajes"]) and r["trazas"]["seg7"][-1][1:4] == [0x50, 0x50, CIFRA[0xE]], (r["mensajes"], r["trazas"]["seg7"][-1:])
        r = corre(f"{q['nombre']}: SDA declarado out", {**pt, "instrumentos": dict(ms=1), "fuentes": {**pt["fuentes"], "temp": {"nexys_temp.vhd": vt.replace("tmp_sda : inout", "tmp_sda : out  ")}}})
        assert any("Decláralo inout" in m["texto"] for m in r["mensajes"]), r["mensajes"]
        # audio: tono por PWM tras el filtro de la placa y el micrófono (oye el generador CH1: seno de 1 kHz, 2,4 Vpp) directo al altavoz
        def onda(r, desde=1e-3):
            A = r["trazas"]["audio"]; v = A["v"][int(desde * 48000):]; m = sum(v) / len(v)
            cruces = [i for i in range(1, len(v)) if v[i - 1] < m <= v[i]]
            return (len(cruces) - 1) / ((cruces[-1] - cruces[0]) / 48000) if len(cruces) > 2 else 0, max(v) - m, min(v) - m
        pu = dict(placa=ident, bloques=["pines", "audio"], propios={"audio": {}}, conexiones=[], instrumentos=dict(ms=8, sw=0),
                  fuentes={"audio": {"nexys_audio.vhd": (EN / "nexys_audio.vhd").read_text(encoding="utf-8")}, "pines": {q["xdc"]: (EN / f"{ident}_audio.xdc").read_text(encoding="utf-8")}})
        for sw, fe, am in ((0, 1000, 1.55), (2, 440, 1.55), (1, 1000, 1.2)):
            r = corre(f"{q['nombre']}: audio con SW = {sw}", {**pu, "instrumentos": dict(ms=8, sw=sw)}); f_, hi, lo = onda(r)
            assert r["ok"] and abs(f_ - fe) < fe * 0.03 and abs(hi - am) < 0.2 and abs(-lo - am) < 0.2, (r["mensajes"], f_, hi, lo, r["protocolo"].get("AUDIO"), r["protocolo"].get("MIC"))
            assert not any(m["nivel"] in ("aviso", "error") for m in r["mensajes"]), r["mensajes"]
        r = corre(f"{q['nombre']}: micrófono con el generador apagado", {**pu, "instrumentos": dict(ms=4, sw=1, gen=[{"out": False}, {"out": False}])})
        v = r["trazas"]["audio"]["v"][48:]
        assert r["ok"] and max(v) - min(v) < 0.2 and any("no oye nada" in m["texto"] for m in r["mensajes"]), (r["mensajes"], max(v), min(v))
        r = corre(f"{q['nombre']}: audio con AUD_SD a 0", {**pu, "instrumentos": dict(ms=2, sw=0), "fuentes": {**pu["fuentes"], "audio": {"nexys_audio.vhd": pu["fuentes"]["audio"]["nexys_audio.vhd"].replace("aud_sd <= '1';", "aud_sd <= '0';")}}})
        assert r["ok"] and max(r["trazas"]["audio"]["v"]) == 0 and any("amplificador está apagado" in m["texto"] for m in r["mensajes"]), r["mensajes"]
        r = corre(f"{q['nombre']}: con el procesador", {**pn, "bloques": ["ps7", "pines", "demo"]})
        assert not r["ok"] and any("no tiene procesador" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    import sesion
    r = sesion.inicia({**pn, "instrumentos": dict(pn["instrumentos"], ms=3), "uart_rx": None}); assert r["ok"] and r["sesion"] and r["uart"] == "", (r["mensajes"], r["uart"])
    r = sesion.avanza({**pn, "instrumentos": dict(pn["instrumentos"], ms=3, sw=0x0F0F), "uart_rx": dict(texto="eco", ms=0)})
    assert r["uart"] == "eco" and r["trazas"]["leds"][-1][1] & 0xFFFF == 0x0F0F and r["trazas"]["seg7"][-1][1] in (CIFRA[4], CIFRA[5]), (r["uart"], r["trazas"]["leds"][-1:], r["trazas"]["seg7"][-1:])
    sesion.para()
    print("    Nexys 4 y Nexys 4 DDR: display, LEDs, CPU_RESET, eco por UART (también en sesión continua) y aviso de baudios")
    # HDMI en la Zybo: Clocking Wizard y rgb2dvi como IP del catálogo; el monitor lee las entradas del rgb2dvi
    EH = motor.AQUI / "soluciones" / "ejemplos" / "hdmi"; vh = (EH / "zybo_hdmi.vhd").read_text(encoding="utf-8"); xh = (EH / "zybo_hdmi.xdc").read_text(encoding="utf-8")
    ph = dict(placa="zybo", bloques=["pines", "hdmi"], propios={"hdmi": {}}, conexiones=[], instrumentos=dict(ms=36), fuentes={"hdmi": {"zybo_hdmi.vhd": vh}, "pines": {"zybo.xdc": xh}})
    r = corre("Zybo: barras por HDMI", ph); T = r["trazas"]; H = r["protocolo"]["HDMI"]
    assert r["ok"] and H["pixel_mhz"] == 25 and (H["pixeles_linea"], H["visibles"], H["lineas"], H["lineas_visibles"]) == (800, 640, 525, 480) and T["vga"], (r["mensajes"], H)
    assert not any(m["nivel"] == "aviso" for m in r["mensajes"]), r["mensajes"]
    im = base64.b64decode(T["vga"][-1][1].split(",", 1)[1]); i, dat = 8, b""
    while i < len(im):
        n = int.from_bytes(im[i:i + 4], "big"); dat += im[i + 8:i + 8 + n] if im[i + 4:i + 8] == b"IDAT" else b""; i += 12 + n
    raw = zlib.decompress(dat); px = lambda x, y: tuple(raw[y * 1921 + 1 + x * 3:y * 1921 + 4 + x * 3])
    assert [px(40 + 80 * k, 240) for k in range(8)] == [(255, 255, 255), (255, 255, 0), (0, 255, 255), (0, 255, 0), (255, 0, 255), (255, 0, 0), (0, 0, 255), (0, 0, 0)]
    # errores típicos: PixelClk al reloj de la placa (125 MHz) y el HDMI sin pines
    r = corre("Zybo: HDMI con PixelClk a 125 MHz", {**ph, "instrumentos": dict(ms=2), "fuentes": {**ph["fuentes"], "hdmi": {"zybo_hdmi.vhd": vh.replace("PixelClk => pclk", "PixelClk => clk")}}})
    assert r["ok"] and any("125,00 MHz" in m["texto"] and "Clocking Wizard" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    r = corre("Zybo: HDMI sin pines", {**ph, "instrumentos": dict(ms=1), "fuentes": {**ph["fuentes"], "pines": {"zybo.xdc": "\n".join(l for l in xh.splitlines() if "hdmi" not in l)}}})
    assert not r["ok"] and any("hdmi_tx" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    print("    HDMI: 25 MHz, 800 x 525, barras correctas; avisos de PixelClk y pines")
    ej = cat["ejemplos"]["hb5"]["proyecto"]; ph = dict(bloques=ej["bloques"], propios={"mot": {}}, fuentes=ej["fuentes"], conexiones=[], banco=ej["banco"], instrumentos=ej["ins"])
    t = time.time(); r = corre("ejemplo del HB5", ph); dt = time.time() - t; s = r["trazas"]["senales"]; mt = r["trazas"]["motor"]
    li = [s.index(f"led{i}") for i in range(8)]; v = sum((r["trazas"]["digital"][-1][1] >> k & 1) << i for i, k in enumerate(li))
    assert r["ok"] and r["solo_pl"] and 23 <= v <= 27 and 255 < mt[-1][1] < 275 and not any("HB5" in m["texto"] for m in r["mensajes"]), (v, mt[-1], r["mensajes"])
    rev = {**ph, "instrumentos": {**ph["instrumentos"], "btn": [[150, 300], None, None, None]}}
    r = corre("HB5 invirtiendo con cuidado", rev); assert r["trazas"]["motor"][-1][1] < -200 and not any("HB5" in m["texto"] for m in r["mensajes"]), (r["trazas"]["motor"][-1], r["mensajes"])
    mal = {**rev, "fuentes": {**rev["fuentes"], "mot": {"hb5_demo.vhd": rev["fuentes"]["mot"]["hb5_demo.vhd"].replace("SEGURO  : boolean := true", "SEGURO  : boolean := false")}}}
    r = corre("HB5 cambiando DIR con EN a 1", mal); assert any("DIR ha cambiado" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    print(f"    ejemplo del HB5: {v} pulsos en 0,1 s, {mt[-1][1]:.0f} rpm; 300 ms en {dt:.1f} s")

    # Guías: el proyecto de partida de cada una (enunciados/<id>.json), completado con la solución del profesor
    # (soluciones/guias/<id>: sus .vhd, main.c y zybo.xdc), y lo que promete el enunciado.
    import json, importlib.util
    _sp = importlib.util.spec_from_file_location("partidas", motor.AQUI / "soluciones" / "guias" / "partidas.py"); PG = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(PG)
    def guia(gid, placa="zybo", **ins):
        """En la Nexys: enunciados/<id>.<placa>.json, la solución de soluciones/guias/<id>/nexys/ y <placa>.xdc."""
        g = json.loads((motor.AQUI / "enunciados" / (f"{gid}.json" if placa == "zybo" else f"{gid}.{placa}.json")).read_text(encoding="utf-8")); d = motor.AQUI / "soluciones" / "guias" / gid
        fu = {k: dict(v) for k, v in g["fuentes"].items()}
        for b in [b for b, x in g.get("propios", {}).items() if not x.get("xtmrctr")]:
            fu[b] = {x.name: x.read_text(encoding="utf-8") for x in (d / "nexys" if placa != "zybo" and (d / "nexys").is_dir() else d).glob("*.vhd")}
        if (d / "main.c").exists(): fu["neorv32" if "neorv32" in g["bloques"] else "ps7"] = {"main.c": (d / "main.c").read_text(encoding="utf-8")}
        fu["pines"] = {f"{placa}.xdc": (d / f"{placa}.xdc").read_text(encoding="utf-8")}
        return dict(placa=g.get("placa", "zybo"), bloques=g["bloques"], propios={b: {"top": x["top"], "xtmrctr": True} if x.get("xtmrctr") else {} for b, x in g.get("propios", {}).items()}, fuentes=fu, conexiones=g["conexiones"], banco=g["banco"], instrumentos={**g["ins"], **ins},
                    **{k: g[k] for k in ("uart_rx", "teclado") if k in g})
    def bus(r, n, w, k=-1):
        s_ = r["trazas"]["senales"]; return sum((r["trazas"]["digital"][k][1] >> s_.index(f"{n}{i}") & 1) << i for i in range(w))
    SEG7 = {0x3F: 0, 0x06: 1, 0x5B: 2, 0x4F: 3, 0x66: 4, 0x6D: 5, 0x7D: 6, 0x07: 7, 0x7F: 8, 0x6F: 9, 0x77: 10, 0x7C: 11, 0x39: 12, 0x5E: 13, 0x79: 14, 0x71: 15}
    def ssd(r, ult=40, seg="seg", c="c"):
        """Cifra que se ve en cada dígito (C = 1 y C = 0) en los últimos cambios de la traza."""
        s_ = r["trazas"]["senales"]; v = {}
        for _, d in r["trazas"]["digital"][-ult:]:
            v[d >> s_.index(c) & 1] = SEG7.get(sum((d >> s_.index(f"{seg}{i}") & 1) << i for i in range(7)))
        return v
    def ok(r, cond, *x):
        assert r["ok"] and cond, (x, [m for m in r["mensajes"] if m["nivel"] == "error"])
    h1 = guia("20-h1-8ld")
    r = corre("guía H1, contador", {**h1, "instrumentos": {**h1["instrumentos"], "ms": 2.05, "sw": 0}}); ok(r, bus(r, "ld", 8) == 20, bus(r, "ld", 8))
    r = corre("guía H1, vaivén", {**h1, "instrumentos": {**h1["instrumentos"], "ms": 0.75, "sw": 1}}); ok(r, bus(r, "ld", 8) == 128, bus(r, "ld", 8))
    r = corre("guía H1, vuelta", {**h1, "instrumentos": {**h1["instrumentos"], "ms": 1.45, "sw": 1}}); ok(r, bus(r, "ld", 8) == 1, bus(r, "ld", 8))
    p1 = guia("20-h1-8ld"); p1["fuentes"]["pines"]["zybo.xdc"] = PG.xdc(PG.vec("jc", "ld", 8), reloj=False)
    p1["fuentes"]["luces"] = {"luces.vhd": "library ieee;\nuse ieee.std_logic_1164.all;\nentity luces is\n  port (ld : out std_logic_vector(7 downto 0));\nend luces;\narchitecture rtl of luces is\nbegin\n  ld <= \"10100101\";\nend rtl;\n"}
    r = corre("guía H1, paso 1 sin reloj", p1); ok(r, bus(r, "ld", 8) == 0xA5)
    print("    guía H1 (8LD): contador 20 a 2,05 ms; vaivén LD7 a 0,75 ms y LD0 a 1,45 ms; paso 1 sin reloj")
    # Las guías de PL en la Nexys 4 y la Nexys 4 DDR: mismo resultado con el reloj de 100 MHz y el XDC de cada placa
    for pl in ("nexys4", "nexys4ddr"):
        hn = guia("20-h1-8ld", pl)
        r = corre(f"guía H1 en {pl}, contador", {**hn, "instrumentos": {**hn["instrumentos"], "ms": 2.05, "sw": 0}}); ok(r, bus(r, "ld", 8) == 20 and not any(m["nivel"] == "aviso" for m in r["mensajes"]), bus(r, "ld", 8), r["mensajes"])
        r = corre(f"guía H1 en {pl}, vaivén", {**hn, "instrumentos": {**hn["instrumentos"], "ms": 0.75, "sw": 1}}); ok(r, bus(r, "ld", 8) == 128, bus(r, "ld", 8))
    print("    guía H1 en la Nexys 4 y la Nexys 4 DDR: contador 20 a 2,05 ms y LD7 a 0,75 ms")
    # Guías H2-H15 en las tres placas: en la Nexys, su proyecto de partida, la solución de nexys/ (100 MHz) y su XDC
    def con(p, **ins): return {**p, "instrumentos": {**p["instrumentos"], **ins}}
    def filas(r):
        ol = r["trazas"]["oled"]; return ol, [bin(int(ol[-1][2][y * 32:(y + 1) * 32], 16))[2:].zfill(128) for y in range(32)]
    for PLX in ("zybo", "nexys4", "nexys4ddr"):
        SUF = "" if PLX == "zybo" else f"[{PLX}] "
        def BT(*b, n=4 if PLX == "zybo" else PG.BTN_N[PLX]): return list(b) + [None] * (n - len(b))
        h2 = guia("21-h2-entradas", PLX)
        r = corre(SUF + "guía H2, antirrebote", h2); ok(r, bus(r, "ld", 8) == 0x11, hex(bus(r, "ld", 8)))
        sin = guia("21-h2-entradas", PLX); sin["fuentes"]["entradas"]["entradas.vhd"] = re.sub(r"ESTABLE : natural := [0-9_]+", "ESTABLE : natural := 1", sin["fuentes"]["entradas"]["entradas.vhd"])
        r = corre(SUF + "guía H2, sin antirrebote", sin); n_reb = bus(r, "ld", 8) & 15; ok(r, n_reb > 1, n_reb)
        print(f"    {SUF}guía H2 (SWT y BTN): 1 pulsación con antirrebote; sin él cuenta {n_reb}; Pmod BTN 1")
        h3 = guia("22-h3-ssd1", PLX)
        r = corre(SUF + "guía H3", h3); ok(r, ssd(r) == {1: 5}, ssd(r))
        r = corre(SUF + "guía H3, BTN0", {**h3, "instrumentos": {**h3["instrumentos"], "sw": 10, "btn": BT([0, 2])}}); ok(r, ssd(r, 1) == {0: 10}, ssd(r))
        h4 = guia("23-h4-ssd2", PLX)
        r = corre(SUF + "guía H4", {**h4, "instrumentos": {**h4["instrumentos"], "ms": 12.25}}); ok(r, ssd(r) == {1: 2, 0: 4}, ssd(r))
        print(f"    {SUF}guía H3 (un dígito): 5 con C = 1 y A con C = 0; guía H4 (dos dígitos): 24 a 12,25 ms")
        h5 = guia("24-h5-enc", PLX)
        r = corre(SUF + "guía H5, horario", h5); ok(r, bus(r, "ld", 8) == 5, bus(r, "ld", 8))
        # el puente registra las salidas del ENC (bits 8 y 9 de pmods) para el osciloscopio: 5 detenciones = 10 cambios de A y 10 de B
        cam = lambda r, k: sum(1 for x, y in zip(r["trazas"]["pmods"], r["trazas"]["pmods"][1:]) if (x[1] ^ y[1]) >> k & 1)
        ok(r, (cam(r, 8), cam(r, 9)) == (10, 10), (cam(r, 8), cam(r, 9)))
        r = corre(SUF + "guía H5, antihorario con SWT", con(h5, enc=dict(giro=[1, 9, -3], btn=None, sw=1))); ok(r, bus(r, "ld", 8) == 256 - 12, bus(r, "ld", 8))
        r = corre(SUF + "guía H5, BTN a cero", con(h5, enc=dict(giro=[1, 5, 5], btn=[6, 7], sw=0))); ok(r, bus(r, "ld", 8) == 0, bus(r, "ld", 8))
        print(f"    {SUF}guía H5 (ENC): +5, -12 con SWT y 0 con el pulsador")
        r = corre(SUF + "guía H6", guia("25-h6-kypd1", PLX)); ok(r, ssd(r) == {1: 5}, ssd(r))
        r = corre(SUF + "guía H6, tecla E", con(guia("25-h6-kypd1", PLX), kypd={"E": [1, 2.5]})); ok(r, ssd(r) == {1: 14}, ssd(r))
        r = corre(SUF + "guía H7", guia("26-h7-kypd2", PLX)); ok(r, ssd(r) == {1: 4, 0: 2}, ssd(r))
        print(f"    {SUF}guía H6 (KYPD): 5 y E; guía H7: «42» tecleado")
        h8 = guia("27-h8-hb5-pwm", PLX)
        r = corre(SUF + "guía H8", h8); mt = r["trazas"]["motor"]; ok(r, 255 < mt[-1][1] < 275 and not any("DIR" in m["texto"] for m in r["mensajes"]), mt[-1])
        r = corre(SUF + "guía H8, invierte", con(h8, btn=BT([150, 300]))); ok(r, r["trazas"]["motor"][-1][1] < -200 and not any("DIR" in m["texto"] for m in r["mensajes"]), r["trazas"]["motor"][-1])
        r = corre(SUF + "guía H9", guia("28-h9-hb5-vel", PLX)); v9 = bus(r, "ld", 8); ok(r, 22 <= v9 <= 26, v9, r["trazas"]["motor"][-1])
        print(f"    {SUF}guía H8 (HB5 PWM): {mt[-1][1]:.0f} rpm e invierte sin avisos; guía H9: {v9} pulsos en 0,1 s con consigna 24, {r['trazas']['motor'][-1][1]:.0f} rpm")
        r = corre(SUF + "guía H10", guia("29-h10-da2-fijo", PLX)); da = r["trazas"]["dac"][-1]; ok(r, abs(da[1] - 1.65) < 0.02 and abs(da[2] - 1.65) < 0.02 and not any("DA2" in m["texto"] for m in r["mensajes"]), da, r["mensajes"])
        r = corre(SUF + "guía H11", guia("30-h11-da2-ondas", PLX)); oa = [x[1] for x in r["trazas"]["dac"][20:]]; ob = [x[2] for x in r["trazas"]["dac"][20:]]
        ok(r, max(oa) > 3.1 and min(oa) < 0.1 and max(ob) > 3.1 and min(ob) < 0.2 and not any("DA2" in m["texto"] for m in r["mensajes"]), (max(oa), min(oa), max(ob), min(ob)), r["mensajes"])
        h12 = guia("31-h12-ad1", PLX)
        r = corre(SUF + "guía H12, A0", h12); a0 = bus(r, "ld", 8); ok(r, abs(a0 - 77) <= 1 and not any("AD1" in m["texto"] for m in r["mensajes"]), a0, r["mensajes"])
        r = corre(SUF + "guía H12, A1", con(h12, sw=1)); a1 = bus(r, "ld", 8); ok(r, abs(a1 - 155) <= 1, a1)
        print(f"    {SUF}guía H10 (DA2): {da[1]:.3f} V con SW = 8; guía H11: sierra y triángulo; guía H12 (AD1): {a0} y {a1} con 1 y 2 V")
        if PLX == "zybo":   # avisos de protocolo del AD1 y el DA2, con las soluciones de H10 y H12 estropeadas a propósito
            def mal(p, b_, f_, *cambios):
                t = p["fuentes"][b_][f_]
                for v_, n_ in cambios: assert v_ in t, v_; t = t.replace(v_, n_)
                return {**p, "fuentes": {**p["fuentes"], b_: {f_: t}}}
            def dice(r, *txt): return [m["texto"] for m in r["mensajes"] if all(x in m["texto"] for x in txt)]
            h10 = guia("29-h10-da2-fijo", PLX)
            r = corre("DA2 con PD = 01", mal(h10, "dac_fijo", "dac_fijo.vhd", ('"0000" & sw', '"0001" & sw')))
            ok(r, dice(r, "PD1 PD0", "00 01 100000000000") and r["trazas"]["dac"][-1][1] < 0.01 and r["protocolo"]["DA2"]["apagadas"] > 0, r["mensajes"], r["trazas"]["dac"][-1])
            # Modos de apagado, como se midieron en una Zybo: 01 (1 kΩ) da 0 V; 10 (100 kΩ) cae con 4,7 us; 11 (alta impedancia) mantiene la tensión.
            # La salida está a 3,094 V y a los 0,4 ms (50000 ciclos) cambian PD1 PD0. Se mira 4,7 y 50 us después de empezar a caer.
            for pd, bien in (("01", lambda x, y: x < 0.001 and y == 0), ("10", lambda x, y: 1.0 < x < 1.25 and y == 0), ("11", lambda x, y: x > 3 and y > 3)):
                q = mal(h10, "dac_fijo", "dac_fijo.vhd", ('"0000" & sw', '"00" & modo & sw'),
                        ("  signal palabra ", '  signal modo : std_logic_vector(1 downto 0) := "00";\n  signal nt : natural := 0;\n  signal palabra '),
                        ("      if t = PERIODO - 1", f'      if nt < 50000 then nt <= nt + 1; else modo <= "{pd}"; end if;\n      if t = PERIODO - 1'))
                r = corre(f"DA2, apagado con PD = {pd}", con(q, sw=15, ms=1)); D = r["trazas"]["dac"]
                k = next((c for c, a, *_ in D if c > 50000 and a < 3.09), 0); en = lambda c: [a for c0, a, *_ in D if c0 <= c][-1]
                ok(r, k and bien(en(k + 588), en(k + 6250)) and len(D) < 1000 and dice(r, "PD1 PD0", f"00 {pd} 111100000000"), k, len(D), D[-4:], r["mensajes"])
            r = corre("DA2 con 17 flancos", mal(h10, "dac_fijo", "dac_fijo.vhd", ("1 + 32 * MEDIO", "1 + 34 * MEDIO"),
                      ("dina <= palabra(15 - k); dinb <= palabra(15 - k);", "if k < 16 then dina <= palabra(15 - k); dinb <= palabra(15 - k); end if;")))
            ok(r, dice(r, "DA2", "más de 16 flancos") and abs(r["trazas"]["dac"][-1][1] - 1.65) < 0.02 and not dice(r, "menos de 16"), r["mensajes"])
            r = corre("DA2 con SYNC siempre a 0", mal(h10, "dac_fijo", "dac_fijo.vhd", ("sync <= '1'; sclk", "sync <= '0'; sclk")))
            ok(r, dice(r, "DA2", "SYNC sigue a 0"), r["mensajes"])
            r = corre("AD1 con CS siempre a 0", mal(h12, "adc_lee", "adc_lee.vhd", ("cs <= not activo;", "cs <= '0';")))
            ok(r, dice(r, "AD1", "CS sigue a 0") and r["protocolo"]["AD1"]["tramas"] == 1, r["mensajes"], r["protocolo"]["AD1"])
            r = corre("AD1 a más de 1 MSPS", mal(h12, "adc_lee", "adc_lee.vhd", ("PERIODO : natural := 1_250", "PERIODO : natural := 60"), ("MEDIO   : natural := 4", "MEDIO   : natural := 1")))
            ok(r, dice(r, "AD1", "menos de 1 µs") and r["protocolo"]["AD1"]["ciclos_por_trama"] == 60, r["mensajes"], r["protocolo"]["AD1"])
            ok(r, not dice(r, "AD1", "más de 16"), r["mensajes"])
            print("    avisos de protocolo: DA2 con PD = 01 (y salida a 0 V), con 17 flancos y con SYNC fijo; AD1 con CS fijo y a más de 1 MSPS")
            # Errores llevados al fichero y la línea del alumno: sistema.vhd (generado), señal con dos asignaciones, enlace de C y cabeceras
            def err(r): return [(m.get("fichero"), m.get("linea"), m["texto"]) for m in r["mensajes"] if m["nivel"] == "error"]
            P_ = proy(True); ax = P_["fuentes"]["axi_ad1"]["axi_ad1.vhd"]
            r = corre("IP AXI con un puerto renombrado", {**P_, "fuentes": {**P_["fuentes"], "axi_ad1": {**P_["fuentes"]["axi_ad1"], "axi_ad1.vhd": ax.replace("ad1_cs", "ad1_cs_x")}}})
            e = err(r); assert e and e[0][0] == "axi_ad1.vhd" and "puerto ad1_cs de axi_ad1" in e[0][2] and not any(x[0] == "sistema.vhd" for x in e), e
            h1b = guia("20-h1-8ld"); v_ = h1b["fuentes"]["luces"]["luces.vhd"]; v2_ = v_.replace("  process (clk) begin", "  ld(0) <= '1';\n  process (clk) begin", 1)
            r = corre("señal con dos asignaciones", {**h1b, "fuentes": {**h1b["fuentes"], "luces": {"luces.vhd": v2_}}}); e = err(r)
            ls_ = [k for k, l in enumerate(v2_.split("\n"), 1) if re.search(r"\bld\b.*<=", l)]
            assert e and e[0][0] == "luces.vhd" and e[0][1] == ls_[-1] and f"líneas {ls_[0]} y {ls_[-1]}" in e[0][2], (e, ls_)
            c_ = P_["fuentes"]["ps7"]["main.c"]; ps = lambda **f: {**P_, "fuentes": {**P_["fuentes"], "ps7": f}}
            r = corre("C: función sin definir", ps(**{"main.c": c_ + "\nvoid f(void) { no_existe(); }\n"})); e = err(r)
            assert e == [("main.c", c_.count("\n") + 2, e[0][2])] and "no_existe()" in e[0][2] and not any("collect2" in x[2] for x in e), e
            r = corre("C: sin main", ps(**{"main.c": c_.replace("int main", "int main2", 1)})); e = err(r); assert len(e) == 1 and "No hay función main" in e[0][2], e
            r = corre("C: cabecera sin ;", ps(**{"util.h": "#define A 1\nint h(void)\n", "main.c": '#include "util.h"\n' + c_})); e = err(r)
            assert len(e) == 1 and e[0][0] == "main.c" and "cabecera del sistema" in e[0][2], e
            print("    errores en el fichero del alumno: puerto renombrado (no sistema.vhd), dos asignaciones, función sin definir, sin main y cabecera sin ;")
        r = corre(SUF + "guía H13", guia("32-h13-cls", PLX)); cl = r["trazas"]["cls"]; ok(r, cl and cl[-1][2:] == ["Hola, SiDiLab   ", "SW = 0101       "] and not any("CLS" in m["texto"] for m in r["mensajes"]), cl[-1:], r["mensajes"])
        r = corre(SUF + "guía H14", guia("33-h14-oled1", PLX)); ol, fi = filas(r)
        ok(r, ol[-1][1] & 1 and all(f == "1" * 128 for f in fi) and r["protocolo"]["OLED"]["tramas"] == 13 and not any("OLED" in m["texto"] for m in r["mensajes"]), ol[-1][:2], r["mensajes"])
        r = corre(SUF + "guía H15", guia("34-h15-oled2", PLX)); ol, fi = filas(r)
        ok(r, ol[-1][1] & 1 and all(f == "1" * 32 + "0" * 64 + "1" * 32 for f in fi) and r["protocolo"]["OLED"]["tramas"] == 20 + 512 and not any("OLED" in m["texto"] for m in r["mensajes"]), fi[0], r["mensajes"])
        print(f"    {SUF}guía H13 (CLS): saludo y SW; guía H14 (OLED): todo encendido; guía H15: franjas 1 y 4 con SW = 1001")
    # Itinerario de la Nexys (N1-N8), en la Nexys 4 y la Nexys 4 DDR: lo que promete cada enunciado
    def png_px(T):
        im = base64.b64decode(T["vga"][-1][1].split(",", 1)[1]); i, dat = 8, b""
        while i < len(im):
            n = int.from_bytes(im[i:i + 4], "big"); dat += im[i + 8:i + 8 + n] if im[i + 4:i + 8] == b"IDAT" else b""; i += 12 + n
        raw = zlib.decompress(dat); return lambda x, y: tuple(raw[y * 1921 + 1 + x * 3:y * 1921 + 4 + x * 3])
    def tono(r, desde=1e-3):
        v = r["trazas"]["audio"]["v"][int(desde * 48000):]; m = sum(v) / len(v)
        cr = [i for i in range(1, len(v)) if v[i - 1] < m <= v[i]]
        return (len(cr) - 1) / ((cr[-1] - cr[0]) / 48000) if len(cr) > 2 else 0, max(v) - m
    sin_aviso = lambda r: not any(m["nivel"] in ("aviso", "error") for m in r["mensajes"])
    C = CIFRA
    for pl in ("nexys4", "nexys4ddr"):
        S = f"[{pl}] "
        n1 = guia("70-n1-display8", pl)
        r = corre(S + "guía N1", n1); ok(r, r["trazas"]["seg7"][-1][1:] in ([C[3], C[0xC], C[5], C[0xA], C[k] | 0x80, C[0], C[0], C[0]] for k in (5, 6)) and sin_aviso(r), r["trazas"]["seg7"][-1], r["mensajes"])
        r = corre(S + "guía N1, BTNC", con(n1, btn=[[3, 7]] + [None] * 5)); ok(r, r["trazas"]["seg7"][-1][5:] == [C[0] | 0x80, C[0], C[0], C[0]], r["trazas"]["seg7"][-1])
        r = corre(S + "guía N2", guia("71-n2-uart-tx", pl)); ok(r, r["uart"].replace("\r", "") == "Hola, SiDiLab\nA5\n" and r["protocolo"]["UART"]["errores"] == 0 and sin_aviso(r), repr(r["uart"]), r["protocolo"].get("UART"))
        r = corre(S + "guía N3", guia("72-n3-uart-rx", pl)); sg = r["trazas"]["seg7"][-1]
        ok(r, r["uart"] == "HOLA" and r["trazas"]["leds"][-1][1] & 0xFF == 0x61 and sg[1:3] == [C[1], C[6]] and sg[5] == C[4] and sin_aviso(r), repr(r["uart"]), sg, r["mensajes"])
        n4 = guia("73-n4-ps2", pl)
        r = corre(S + "guía N4", n4); sg = r["trazas"]["seg7"][-1]; ld = r["trazas"]["leds"][-1][1]
        ok(r, sg[1:7] == [C[0xC], C[1], C[0], C[0xF], C[0xC], C[1]] and ld & 0xC0FF == 0x1C and sin_aviso(r), sg, hex(ld), r["mensajes"])
        r = corre(S + "guía N4, tecla pulsada", con(n4, ms=3.5)); ld = r["trazas"]["leds"][-1][1]; ok(r, ld & 0xC0FF == 0x401C, hex(ld))
        r = corre(S + "guía N5", guia("74-n5-vga", pl)); px = png_px(r["trazas"])
        ok(r, r["protocolo"]["VGA"]["lineas"] == 525 and [px(40, 240), px(120, 240), px(132, 132), px(132, 200), px(600, 240)] == [(255, 255, 255), (255, 255, 0), (0, 0, 0), (255, 255, 0), (0, 0, 0)] and sin_aviso(r),
           [px(40, 240), px(120, 240), px(132, 132), px(132, 200)], r["mensajes"])
        n6 = guia("75-n6-acl", pl)
        r = corre(S + "guía N6", n6); ok(r, r["trazas"]["seg7"][-1][1:] == [C[4], C[3], C[0xF], C[0xE], C[0xF], C[1], C[0xD], C[0xA]] and r["trazas"]["leds"][-1][1] & 0xFFFF == 1 << 11 and sin_aviso(r), r["trazas"]["seg7"][-1], r["trazas"]["leds"][-1], r["mensajes"])
        r = corre(S + "guía N6, inclinada a la izquierda", con(n6, sens=dict(x=-30, y=0, temp=25))); ok(r, r["trazas"]["leds"][-1][1] & 0xFFFF == 1 << 4, r["trazas"]["leds"][-1])   # X = -32 (0xE0): LD4
        r = corre(S + "guía N7", guia("76-n7-temp", pl)); ok(r, r["trazas"]["seg7"][-1][1:6] == [C[0xC], C[0], C[5] | 0x80, C[2], 0] and sin_aviso(r), r["trazas"]["seg7"][-1], r["mensajes"])
        n8 = guia("77-n8-audio", pl)
        for sw, fe in ((5, 440), (7, 523), (2, 330)):
            r = corre(S + f"guía N8, SW = {sw}", con(n8, sw=sw)); f_, am = tono(r); ok(r, abs(f_ - fe) < fe * 0.03 and abs(am - 1.55) < 0.2 and r["trazas"]["leds"][-1][1] & 0xFF == 1 << sw and sin_aviso(r), f_, am, r["mensajes"])
        print(f"    {S}itinerario de la Nexys: N1 display, N2 y N3 UART, N4 PS/2, N5 VGA, N6 acelerómetro, N7 temperatura y N8 escala musical")
        # Procesador RISC-V NEORV32 (fase N6): «Hola» por el UART, GPIO a los LEDs y un periférico Wishbone propio en el XBUS
        EJ = motor.AQUI / "soluciones/ejemplos/neorv32"; ej = lambda f: (EJ / f).read_text(encoding="utf-8")
        rv = dict(placa=pl, bloques=["neorv32", "pines", "display"], propios={"display": {}}, conexiones=[["neorv32.XBUS", "display.WB"]],
                  fuentes={"neorv32": {"main.c": ej("main.c")}, "display": {"display_wb.vhd": ej("display_wb.vhd")}, "pines": {f"{pl}.xdc": ej(f"{pl}.xdc")}},
                  instrumentos=dict(sw=0xA5C3, ms=8))
        t0 = time.time(); r = corre(S + "NEORV32: hola y periférico Wishbone", rv); sg = r["trazas"]["seg7"][-1]
        ok(r, r["uart"].startswith("Hola desde el NEORV32\nSW = a5c3, ") and r["trazas"]["leds"][-1][1] == 0xA5C3 and sg[1:5] == [C[3], C[0xC], C[5], C[0xA]] and sg[5] & 0x80
           and not any(m["nivel"] in ("aviso", "error") for m in r["mensajes"]), repr(r["uart"]), sg, r["mensajes"])
        t0 = time.time(); r = corre(S + "NEORV32: solo cambia el C", {**rv, "fuentes": {**rv["fuentes"], "neorv32": {"main.c": ej("main.c").replace("desde el", "otra vez desde el")}}})
        ok(r, r["uart"].startswith("Hola otra vez desde el NEORV32") and time.time() - t0 < 10, repr(r["uart"]), time.time() - t0)     # el modelo no se reconstruye
        eco = dict(rv, uart_rx=dict(texto="sidi", ms=1), instrumentos=dict(sw=0, ms=3), fuentes={**rv["fuentes"], "neorv32": {"main.c": "#include <stdio.h>\n#include <ctype.h>\n"
                   "int main(void) {\n  puts(\"listo\");\n  for (;;) putchar(toupper(getchar()));\n}\n"}})
        r = corre(S + "NEORV32: eco del terminal", eco); ok(r, r["uart"] == "listo\nSIDI", repr(r["uart"]))
        r = corre(S + "NEORV32: error de C", {**rv, "fuentes": {**rv["fuentes"], "neorv32": {"main.c": "int main(void) {\n  return x;\n}\n"}}})
        assert not r["ok"] and any(m["origen"] == "C" and m.get("fichero") == "main.c" and m.get("linea") == 2 for m in r["mensajes"]), r["mensajes"]
        r = corre(S + "NEORV32: programa demasiado grande", {**rv, "fuentes": {**rv["fuentes"], "neorv32": {"main.c": "volatile const char t[40000] = {1};\nint main(void) { return t[5]; }\n"}}})
        assert not r["ok"] and any("no cabe" in m["texto"] for m in r["mensajes"]), r["mensajes"]
        r = corre(S + "NEORV32: Wishbone sin unir", {**rv, "conexiones": []}); assert not r["ok"] and any("XBUS" in m["texto"] for m in r["mensajes"]), r["mensajes"]
        r = corre(S + "NEORV32: demasiado largo", {**rv, "instrumentos": dict(sw=0, ms=600)}); assert not r["ok"] and any("500 ms" in m["texto"] for m in r["mensajes"]), r["mensajes"]
        print(f"    {S}NEORV32: hola, LEDs, periférico Wishbone en el display, eco del terminal y errores")
        # Guías N9 (C en el NEORV32) y N10 (periférico Wishbone propio); los proyectos de partida compilan tal cual
        for gid in ("78-n9-riscv", "79-n10-wishbone"):
            g = json.loads((motor.AQUI / "enunciados" / f"{gid}.{pl}.json").read_text(encoding="utf-8"))
            r = corre(S + f"partida de {gid}", dict(placa=pl, bloques=g["bloques"], propios={b: {} for b in g["propios"]}, fuentes=g["fuentes"], conexiones=g["conexiones"], banco=g["banco"], instrumentos=g["ins"]))
            ok(r, not any(m["nivel"] == "error" for m in r["mensajes"]), r["mensajes"])
        r = corre(S + "guía N9", guia("78-n9-riscv", pl)); ld = r["trazas"]["leds"][-1][1]
        ok(r, r["uart"] == "Hola desde el NEORV32\nt = 1 ms\nt = 2 ms\nt = 3 ms\nRISCV" and ld & 0xFF == 0xA5 and ld >> 8 in (5, 6) and sin_aviso(r), repr(r["uart"]), hex(ld), r["mensajes"])
        r = corre(S + "guía N10", guia("79-n10-wishbone", pl)); sg = r["trazas"]["seg7"][-1]
        ok(r, r["uart"] == "VALOR = 1234abcd\n" and sg[1:5] == [C[0xC], C[6], C[0xB], C[2]] and sg[5] in (C[5] | 0x80, C[6] | 0x80, C[7] | 0x80) and sin_aviso(r), repr(r["uart"]), sg, r["mensajes"])
        print(f"    {S}guías N9 (C en el NEORV32: GPIO, CLINT y eco) y N10 (periférico Wishbone propio en el display)")
    # Itinerario de software: el AXI GPIO cerrado; las salidas son gpio_o0..7 y las entradas gpio_i0..7
    def cambios(r, n):
        s_ = r["trazas"]["senales"]; k = s_.index(n); out, ant = [], None
        for t, d in r["trazas"]["digital"]:
            if (d >> k & 1) != ant: ant = d >> k & 1; out.append((t, ant))
        return out
    # El botón «Cargar solución» de todas las guías, en todas sus placas
    for f_ in sorted((motor.AQUI / "enunciados").glob("*.json")):
        gid_, _, pl_ = f_.stem.partition("."); sg_ = motor.solucion_guia(gid_, pl_ or "zybo")
        assert all(sg_["fuentes"].get(b_) or x_.get("xtmrctr") for b_, x_ in sg_.get("propios", {}).items()) and (gid_ != "51-s12-axi-timer" or sg_["fuentes"]["axi_timer_0"]), f_.name
    assert "PACKAGE_PIN U14  IOSTANDARD LVCMOS33 } [get_ports { pwm0_0 }]" in guia("51-s12-axi-timer")["fuentes"]["pines"]["zybo.xdc"]      # el paso 4 mide el PWM en el pin 7 de JD
    gen_ = motor.generados(guia("51-s12-axi-timer"))
    assert all("#define" in gen_.get(f_, "") for f_ in ("xparameters.h", "xgpio.h", "xtmrctr.h", "xtmrctr_l.h", "xscugic.h", "xil_exception.h", "xscutimer.h", "xtime_l.h", "sleep.h", "xuartps_hw.h", "xil_printf.h", "xil_io.h")), list(gen_)
    s1 = guia("40-s1-uart"); s1["uart_rx"] = dict(texto="ab", ms=1)
    r = corre("guía S1", s1); ok(r, "Hola, SiDiLab" in r["uart"] and "Tecla 1: A (97)" in r["uart"] and "Tecla 2: B (98)" in r["uart"], r["uart"])
    r = corre("guía S2", guia("41-s2-gpio")); ok(r, bus(r, "gpio_o", 8) == 0x25, hex(bus(r, "gpio_o", 8)))
    r = corre("guía S3", guia("42-s3-temporizador")); c0 = [t for t, v in cambios(r, "gpio_o1") if v]
    ok(r, len(c0) >= 2 and abs((c0[1] - c0[0]) / 50 - 4000) < 20 and "vuelta: 3999 us" in r["uart"], c0, r["uart"])
    print(f"    guía S1 (UART): eco; guía S2 (GPIO): 0x25; guía S3 (temporizador): vuelta de {(c0[1] - c0[0]) / 50:.0f} us")
    s4 = guia("43-s4-botones")
    r = corre("guía S4", s4); ok(r, bus(r, "gpio_o", 8) == 1, bus(r, "gpio_o", 8))
    ing = guia("43-s4-botones"); ing["fuentes"]["ps7"]["main.c"] = ing["fuentes"]["ps7"]["main.c"].replace("#define ESTABLES 10", "#define ESTABLES 1")
    r = corre("guía S4 sin antirrebote", ing); n4 = bus(r, "gpio_o", 8); ok(r, n4 > 1, n4)
    r = corre("guía S5", guia("44-s5-ssd")); ok(r, ssd(r, 20, "gpio_o", "gpio_o7") == {1: 1, 0: 2}, ssd(r, 20, "gpio_o", "gpio_o7"))
    r = corre("guía S6", guia("45-s6-interrupciones")); p6 = bus(r, "gpio_o", 4); l7 = len(cambios(r, "gpio_o7")) - 1
    ok(r, p6 == 2 and 4 <= l7 <= 6, p6, l7)
    print(f"    guía S4 (antirrebote): 1 pulsación; sin él, {n4}; guía S5 (SSD): «12»; guía S6 (interrupciones): 2 pulsaciones y LD7 cambia {l7} veces")
    r = corre("guía S7", guia("46-s7-kypd")); ok(r, r["uart"].count("Tecla 5") == 1 and r["uart"].count("Tecla C") == 1 and bus(r, "gpio_o", 8) >> 4 == 12, r["uart"])
    r = corre("guía S8", guia("47-s8-enc")); ok(r, bus(r, "gpio_o", 8) == 5, bus(r, "gpio_o", 8))
    s9 = guia("48-s9-menu"); s9["uart_rx"] = dict(texto="13sx", ms=1)
    r = corre("guía S9", s9); ok(r, bus(r, "gpio_o", 7) == 0b1010 and "SW = 5" in r["uart"] and "Orden desconocida: x" in r["uart"] and len(cambios(r, "gpio_o7")) > 2, r["uart"])
    print("    guía S7 (KYPD): 5 y C una vez; guía S8 (ENC): 5; guía S9 (menú): LEDs 1 y 3, SW = 5")
    r = corre("guía S10", guia("49-s10-cls")); cl = r["trazas"]["cls"]
    ok(r, cl and cl[-1][2:] == ["Hola, SiDiLab   ", "SW = 0101       "] and not any("CLS" in m["texto"] for m in r["mensajes"]), cl[-1:], r["mensajes"])
    r = corre("guía S11", guia("50-s11-hb5")); en = cambios(r, "gpio_o1"); alto = sum(b[0] - a[0] for a, b in zip(en, en[1:]) if a[1]); total = en[-1][0] - en[1][0]
    ok(r, 0.5 < alto / total < 0.62 and r["trazas"]["motor"][-1][1] > 20 and not any("DIR" in m["texto"] for m in r["mensajes"]), alto / total, r["trazas"]["motor"][-1])
    print(f"    guía S10 (CLS por software): saludo y SW; guía S11 (PWM por software): ciclo de trabajo {alto / total:.2f}, {r['trazas']['motor'][-1][1]:.0f} rpm a los 10 ms")
    # S12: AXI Timer (sidilab_axi_timer) con el controlador xtmrctr de Xilinx: interrupción cada 1 ms, PWM y captura
    r = corre("guía S12", guia("51-s12-axi-timer")); l7 = [t for t, _ in cambios(r, "gpio_o7")][1:]; pw = cambios(r, "pwm0_0")[1:]
    ok(r, len(l7) >= 4 and all(abs(b - a - 50000) < 200 for a, b in zip(l7, l7[1:])), l7)
    ok(r, len(pw) > 60 and {b[0] - a[0] for a, b in zip(pw, pw[1:]) if a[1]} == {1500} and {b[0] - a[0] for a, b in zip(pw, pw[1:]) if not a[1]} == {3500}, pw[:6])
    ok(r, "Periodo: 5000 ciclos, 100.00 us" in r["uart"] and not r["mensajes"], r["uart"], r["mensajes"])
    r = corre("guía S12 con SW = 9", guia("51-s12-axi-timer", sw=9)); pw = cambios(r, "pwm0_0")[1:]; ok(r, {b[0] - a[0] for a, b in zip(pw, pw[1:]) if a[1]} == {4500}, pw[:6])
    print(f"    guía S12 (AXI Timer): interrupción cada {(l7[1] - l7[0]) / 50000:.3f} ms, PWM de 100 us al 30 y al 90 % y periodo medido por captura")
    # Itinerario mixto: periférico propio con la plantilla AXI de Vivado; los puertos externos se llaman <puerto>_0
    r = corre("guía M2", guia("60-m2-ssd")); ok(r, ssd(r, 20, "seg_0", "c_0") == {1: 4, 0: 2}, ssd(r, 20, "seg_0", "c_0"))
    print("    guía M2 (periférico del SSD): «42»")
    r = corre("guía M3", guia("61-m3-enc")); ok(r, r["uart"].count("cuenta = ") == 5 and "cuenta = 5" in r["uart"], r["uart"])
    r = corre("guía M3, antihorario", con(guia("61-m3-enc"), enc=dict(giro=[1, 9, -2], btn=None, sw=0))); ok(r, "cuenta = -2" in r["uart"], r["uart"])
    r = corre("guía M7", guia("62-m7-cls")); cl = r["trazas"]["cls"]
    ok(r, "Enviado" in r["uart"] and cl and cl[-1][2:] == ["Hola, SiDiLab   ", "FIFO de 16 bytes"] and not any("CLS" in m["texto"] for m in r["mensajes"]), cl[-1:], r["mensajes"])
    r = corre("guía M9", guia("64-m9-oled")); ol, fi = filas(r)
    ok(r, "Imagen enviada" in r["uart"] and ol[-1][1] & 1 and fi[0] == fi[31] == "1" * 128 and all(f[0] == f[-1] == "1" for f in fi) and not any("OLED" in m["texto"] for m in r["mensajes"]), fi[:2], r["mensajes"])
    print("    guía M3 (ENC con interrupción): 5 avisos y -2; guía M7 (CLS con FIFO): dos líneas; guía M9 (OLED): marco")
    # M8: el motor tarda en coger velocidad; 30 tramos de 10 ms en la misma sesión de Renode
    import sesion
    m8 = guia("63-m8-hb5"); t = time.time(); r = sesion.inicia(m8); assert r["ok"], r["mensajes"]
    for _ in range(29):
        r = sesion.avanza(m8); assert r["ok"], r["mensajes"]
    sesion.cierra(); v8 = r["trazas"]["motor"][-1][1]
    assert 235 < v8 < 265 and not any("DIR" in m["texto"] for m in r["mensajes"]), (v8, r["uart"][-200:])
    print(f"    guía M8 (HB5 con PI): {v8:.0f} rpm con consigna 250 a los 300 ms ({time.time() - t:.0f} s)")
    # Simulación continua: Renode sigue abierto, el terminal es interactivo y SW/generador cambian en vivo
    import sesion
    p = proy(True); p["fuentes"]["ps7"] = dict(menu); p["instrumentos"]["ms"] = 1.5
    t = time.time(); r1 = sesion.inicia(p); t1 = time.time() - t
    assert r1["ok"] and r1["sesion"] and "> " in r1["uart"] and r1["trazas"]["c0"] == 0, (r1["uart"], r1["mensajes"])
    p["uart_rx"] = dict(texto="5", ms=0); t = time.time(); r2 = sesion.avanza(p); t2 = time.time() - t
    assert r2["ok"] and "PERIODO=" in r2["uart"] and "Practica" not in r2["uart"] and abs(r2["t0"] - 1.5) < 0.01 and r2["trazas"]["c0"] >= 75000 - 2500, (r2["uart"], r2.get("t0"), r2["trazas"]["c0"])
    p["uart_rx"] = dict(texto="1", ms=0); r3 = sesion.avanza(p); assert r3["ok"] and "A0 (mV)" in r3["uart"] and abs(r3["t1"] - 4.5) < 0.01, r3["uart"]
    print(f"    sesión: primer tramo {t1:.1f} s, siguientes {t2:.1f} s; t1={r3['t1']:.2f} ms")
    pl = dict(bloques=["ps7", "axi_leds", "pines"], conexiones=[["ps7.M_AXI", "axi_leds.S_AXI"], ["axi_leds.PLACA", "pines.GPIO"]], instrumentos=dict(sw=5, ms=0.5),
              fuentes=dict(axi_leds={**cat["plantillas"]["axi_leds"], **cat["soluciones"]["axi_leds"]}, pines={"zybo.xdc": x},
                           ps7={"main.c": '#include "xparameters.h"\n#include "xil_io.h"\nint main(void){while(1){u32 v=Xil_In32(XPAR_AXI_LEDS_0_S_AXI_BASEADDR+4);Xil_Out32(XPAR_AXI_LEDS_0_S_AXI_BASEADDR,v&15);}}\n'}))
    r = sesion.inicia(pl); k = r["trazas"]["senales"].index("led0"); assert r["ok"] and r["trazas"]["digital"][-1][1] >> k & 15 == 5, r["mensajes"]
    pl["instrumentos"]["sw"] = 10; r = sesion.avanza(pl); assert r["ok"] and r["trazas"]["digital"][-1][1] >> k & 15 == 10, r["trazas"]["digital"][-3:]
    pl["fuentes"]["ps7"]["main.c"] += "\n"; r = sesion.avanza(pl); assert any("empezar de nuevo" in m["texto"] for m in r["mensajes"])
    assert sesion.para()["ok"] and not sesion.avanza(pl)["sesion"]
    # botones sujetos en vivo (Continuo): Pmod BTN0 es el bit 4 de la máscara
    pv = {**pp, "instrumentos": dict(ms=0.2, psw=0, pbtn=[None] * 4)}; r = sesion.inicia(pv); s = r["trazas"]["senales"]; k0 = s.index("l_00")
    assert r["ok"] and not r["trazas"]["digital"][-1][1] >> k0 & 1
    assert sesion.pulsa({"mascara": 1 << 4})["ok"]; r = sesion.avanza(pv); assert r["ok"] and r["trazas"]["digital"][-1][1] >> k0 & 1, r["mensajes"]
    sesion.pulsa({"mascara": 0}); r = sesion.avanza(pv); assert r["ok"] and not r["trazas"]["digital"][-1][1] >> k0 & 1
    # ENC girado a mano en Continuo: 2 detenciones (una cada 0,2 ms) dan 4 cambios de A en la traza de los Pmod, con B detrás
    assert sesion.pulsa({"mascara": 0, "giro": 2})["ok"]; pm = []
    for _ in range(4):
        r = sesion.avanza(pv); assert r["ok"], r["mensajes"]; pm += [x[1] for x in r["trazas"]["pmods"]]
    ca = sum(1 for x, y in zip(pm, pm[1:]) if (x ^ y) >> 8 & 1); cb = sum(1 for x, y in zip(pm, pm[1:]) if (x ^ y) >> 9 & 1)
    assert (ca, cb) == (4, 4) and pm[-1] >> 8 & 3 == 3, (ca, cb, pm[-6:])
    try: sesion.pulsa({"mascara": 0, "giro": 5000}); raise SystemExit("debía rechazarse")
    except motor.ErrorProyecto: pass
    try: sesion.pulsa({"mascara": -1}); raise SystemExit("debía rechazarse")
    except motor.ErrorProyecto: pass
    sesion.para(); print("    botón sujeto y ENC girado en vivo: correctos")
    print("    sesión: interruptores en vivo y aviso de cambios correctos")
    # Depuración: puntos de parada en el C con GDB y el tiempo congelado en la parada
    p = proy(True); p["fuentes"]["ps7"] = dict(menu); p["instrumentos"]["ms"] = 1
    dep = lambda bps, acc="seguir", ex=(): dict(activa=True, puntos={"main.c": bps}, accion=acc, expresiones=list(ex))
    p["depuracion"] = dep([117]); t = time.time(); r = sesion.inicia(p)
    assert r["ok"] and r["depura"] and r["parada"] is None and "> " in r["uart"], (r["mensajes"], r.get("parada"))
    abiertos = [l.split()[1] for f in ("/proc/net/tcp", "/proc/net/tcp6") if os.path.exists(f) for l in open(f).read().splitlines()[1:]
                if l.split()[1].endswith(":0D05") and l.split()[3] == "0A" and l.split()[1].split(":")[0] not in ("0100007F", "0000000000000000FFFF00000100007F")]
    assert not abiertos, f"el puerto GDB escucha fuera de 127.0.0.1: {abiertos}"
    print(f"    depuración: arranque {time.time()-t:.1f} s ({'espacio de red propio' if sesion.red_propia() else 'solo_local.so'}; puerto solo en local)")
    p["uart_rx"] = dict(texto="5", ms=0); r = sesion.avanza(p); q = r["parada"]
    assert r["ok"] and q and q["motivo"] == "punto" and q["linea"] == 117 and q["funcion"] == "main", q
    assert any(v["nombre"] == "c" and "53" in v["valor"] for v in q["variables"]), q["variables"]
    p["uart_rx"] = None; p["depuracion"] = dep([117, 100]); r = sesion.avanza(p); q = r["parada"]
    assert q and q["linea"] == 100 and [f["funcion"] for f in q["pila"][:2]] == ["registros", "main"], q
    p["depuracion"] = dep([117, 100], "paso", ["*(volatile unsigned int*)0x43C00004", "f(1)", "c"]); r = sesion.avanza(p); q = r["parada"]
    assert q and q["motivo"] == "paso" and q["linea"] == 102 and "PERIODO=500" in r["uart"], (q, r["uart"])
    assert q["expresiones"][0].get("valor") == "500" and "error" in q["expresiones"][1] and "error" in q["expresiones"][2], q["expresiones"]
    p["depuracion"] = dep([117, 100], "ver", ["1+2"]); r = sesion.avanza(p); assert r["parada"]["linea"] == 102 and r["parada"]["expresiones"][0]["valor"] == "3", r["parada"]
    p["depuracion"] = dep([117, 100], "sale"); r = sesion.avanza(p); q = r["parada"]
    assert q and q["motivo"] == "sale" and q["funcion"] == "main", q
    t1 = r["t1"]; p["depuracion"] = dep([]); r = sesion.avanza(p)
    assert r["ok"] and r["parada"] is None and "Ver los registros" in r["uart"] and r["t1"] > t1, (r.get("parada"), r["uart"])
    p["depuracion"] = dep([117]); p["uart_rx"] = dict(texto="9", ms=0); r = sesion.avanza(p); q = r["parada"]
    assert q and q["linea"] == 117 and any(v["nombre"] == "c" and "57" in v["valor"] for v in q["variables"]), q
    sesion.para()
    print(f"    depuración: parada, paso, salida, expresiones y puntos nuevos entre tramos correctos (t={r['t1']:.2f} ms)")
    i = motor.interfaz({"AXI_AD1_0.vhd": sol["axi_ad1"]["axi_ad1.vhd"], "ad1_ctrl.vhd": sol["axi_ad1"]["ad1_ctrl.vhd"], "muestreo.vhd": sol["axi_ad1"]["muestreo.vhd"], "tb.vhd": "entity tb is end;\narchitecture a of tb is begin u: entity work.axi_ad1; end;"})
    assert i["ok"] and i["superiores"] == ["axi_ad1"] and i["componentes"][0]["axi"] == "S_AXI" and ["irq", "out", 1] in i["componentes"][0]["puertos"], i
    for mal in (dict(bloques=["x"]), dict(bloques=["ps7"], fuentes=dict(ps7={"../a.c": ""})), dict(bloques=["ps7"], conexiones=[["ps7.M_AXI", "x.y"]]),
                dict(bloques=["ps7", "sistema"], propios={"sistema": {}}), dict(bloques=["ps7", "a"], propios={"a": {}}, fuentes={"a": {"../x.vhd": ""}})):
        try: motor.simula(mal); raise SystemExit("debía rechazarse")
        except motor.ErrorProyecto as e: print("    rechazado:", e)
    # Importar de Vivado: el block design de soluciones/importa/libre (IP propia axi_ssd y AXI GPIO con 8 entradas, Vivado 2019.2)
    import base64, importa
    D = motor.AQUI / "soluciones" / "importa" / "libre"
    if D.is_dir():
        r = importa.importa(dict(ficheros=[dict(nombre=n, datos=base64.b64encode((D / n).read_bytes()).decode()) for n in ("sidilab_exportado.zip", "main.c")]))
        assert r["ok"], r["mensajes"]
        q = r["proyecto"]; pr = q["propios"]
        assert q["bloques"] == ["ps7", "axi_gpio_0", "axi_ssd_0", "pines"] and q["fclk"] == 50, q["bloques"]
        assert pr["axi_ssd_0"]["base"] == 0x43C00000 and "base" not in pr["axi_gpio_0"] and pr["axi_gpio_0"]["xgpio"] == dict(doble=False, irq=True), pr
        assert ["axi_gpio_0.ip2intc_irpt", "ps7.IRQ_F2P"] in q["conexiones"] and "gpio_io_i_0[7]" in q["fuentes"]["pines"]["zybo.xdc"], q["conexiones"]
        assert any("0x41200000" in m["texto"] for m in r["mensajes"]), r["mensajes"]
        s = dict(bloques=q["bloques"], conexiones=q["conexiones"], fuentes=q["fuentes"], ps7=dict(fclk=q["fclk"]), banco={"ssd": "JC.1"},
                 propios={b: {k: v[k] for k in ("top", "base", "xgpio") if k in v} for b, v in pr.items()}, instrumentos=dict(ms=1.5, sw=0b0101))
        x = motor.generados(s)["xparameters.h"]
        assert "XPAR_AXI_GPIO_0_BASEADDR 0x43C10000" in x and "XPAR_XGPIO_NUM_INSTANCES 1" in x and "XPAR_AXI_SSD_0_S00_AXI_BASEADDR 0x43C00000" in x, x
        r = corre("proyecto importado de Vivado", s); sg = r["trazas"]["senales"]
        SEG = {0x3F: 0, 0x6D: 5}; v = {}
        for _, d in r["trazas"]["digital"][-40:]:
            v[d >> sg.index("c_0") & 1] = SEG.get(sum((d >> sg.index(f"seg_0{i}") & 1) << i for i in range(7)))
        assert v == {0: 5, 1: 0}, v
        mal = importa.importa(dict(ficheros=[dict(nombre="x.zip", datos=base64.b64encode(b"no").decode())]))
        assert not mal["ok"] and "zip" in mal["mensajes"][0]["texto"], mal
        print("    importar de Vivado: block design con IP propia y AXI GPIO; los interruptores (0101) salen en el display (05)")
    # Fallos encontrados con proyectos reales de Vivado (30-12-2026)
    import io, os, zipfile, importa, componentes as CO
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as zz:       # XSA con la flash dentro (31 a 67 MB en las entregas): solo se lee el .hwh
        zz.writestr("design_1.hwh", "<X/>"); zz.writestr("BOOT.bin", os.urandom(31_000_000))
    q = importa.lee([dict(nombre="a.xsa", datos=base64.b64encode(z.getvalue()).decode())])
    assert len(q["a.xsa"]) < 1000 and importa._hwh(q) == "<X/>"
    if D.is_dir():       # sin el VHDL de una IP hay que decirlo, no coger otra entidad del proyecto
        z = io.BytesIO()
        with zipfile.ZipFile(D / "sidilab_exportado.zip") as a, zipfile.ZipFile(z, "w") as zz:
            for i in a.infolist():
                if "/ip/" not in "/" + i.filename.replace("\\", "/"): zz.writestr(i, a.read(i))
            zz.writestr("otro.vhd", "entity otro is port (seg : out bit; x : in bit); end; architecture a of otro is begin seg <= x; end;")
        r = importa.importa(dict(ficheros=[dict(nombre="x.zip", datos=base64.b64encode(z.getvalue()).decode())]))
        assert not r["ok"] and "falta el VHDL de la IP axi_ssd" in r["mensajes"][-1]["texto"], r["mensajes"]
    # dos IP con la misma entidad dentro (en Vivado cada una va en su biblioteca) y abs() de integer, que GHDL no sintetiza
    lib = "library ieee; use ieee.std_logic_1164.all; use ieee.numeric_std.all;\n"
    sub = lambda e: lib + f"entity cta is port (e : in std_logic_vector(3 downto 0); s : out std_logic_vector(3 downto 0)); end cta;\narchitecture cta_2 of cta is begin s <= {e}; end cta_2;\n"
    sup = lambda n: lib + (f"entity {n} is port (e_{n} : in std_logic_vector(3 downto 0); s_{n} : out std_logic_vector(3 downto 0)); end {n};\narchitecture a of {n} is\n"
                           f"  component cta is port (e : in std_logic_vector(3 downto 0); s : out std_logic_vector(3 downto 0)); end component;\nbegin\n  u : cta port map (e => e_{n}, s => s_{n});\nend a;\n")
    usados = set(); f1, _ = CO.renombra({"uno.vhd": sup("uno"), "cta.vhd": sub("std_logic_vector(to_unsigned(abs(to_integer(signed(e))), 4))")}, usados)
    f2, cam = CO.renombra({"dos.vhd": sup("dos"), "cta.vhd": sub("not e")}, usados)
    assert cam == {"cta": "cta_3", "cta.vhd": "cta_3.vhd"} or cam == {"cta": "cta_3", "cta.vhd": "cta_2.vhd"}, cam      # cta_2 ya es la arquitectura
    r = corre("dos componentes con la misma entidad y abs() de integer", dict(bloques=["pines", "uno", "dos"], propios=dict(uno={}, dos={}), conexiones=[],
              fuentes=dict(uno=f1, dos=f2, pines={"zybo.xdc": "\n".join(f"set_property -dict {{ PACKAGE_PIN {pk} IOSTANDARD LVCMOS33 }} [get_ports {{ {n}[{i}] }}]" for n, ps in
                       (("e_uno", motor.SW), ("s_uno", "V15 W15 T11 T10".split()), ("e_dos", motor.BTN), ("s_dos", "T14 T15 P14 R14".split())) for i, pk in enumerate(ps))}), instrumentos=dict(ms=0.1, sw=0b1101)))
    assert r["ok"], r["mensajes"]
    sg = r["trazas"]["senales"]; v = r["trazas"]["digital"][-1][1]; lee4 = lambda n: sum((v >> next(k for k, x in enumerate(sg) if x.startswith(n) and x.rstrip("]_0 ").endswith(str(i)) or x in (f"{n}[{i}]", f"{n}{i}", f"{n}_{i}")) & 1) << i for i in range(4))
    assert lee4("s_uno") == 3 and lee4("s_dos") == 15, (sg, bin(v))       # |1101| = |-3| = 3 y not 0000
    ps = lambda c: motor.simula(dict(bloques=["ps7", "axi_gpio"], conexiones=[["ps7.M_AXI", "axi_gpio.S_AXI"]], fuentes=dict(ps7=c), instrumentos=dict(ms=1)))
    r = ps({"main.c": '#include "MI_ip.h"\n#include "sleep.h"\n#include "xil_printf.h"\nint main(void) {\n  xil_printf("n=%d\\r\\n", N);\n  /* sleep(9); */\n  sleep(2);\n  while (1);\n}\n', "mi_ip.h": "#define N 7\n"})
    assert "n=7" in r["uart"] and any("sleep(2) espera 2000 ms" in m["texto"] and m["linea"] == 7 for m in r["mensajes"]), (r["uart"], r["mensajes"])
    r = ps({"a.c": "int main(void) { return 0; }\n", "b.c": "\nint main(void) { return 1; }\n"})
    assert not r["ok"] and any("main está definida en más de un sitio" in m["texto"] and "a.c, línea 1" in m["texto"] and "b.c, línea 2" in m["texto"] for m in r["mensajes"]), r["mensajes"]
    print("    proyectos reales: XSA grande, IP sin su VHDL, entidades repetidas, abs() de integer, #include sin distinguir mayúsculas, sleep() largo y dos main()")
    print("TODO OK")
