"""Perfiles de placa: lo que cambia de una placa a otra (pines, conectores Pmod, reloj, XDC y procesador).

Cada placa vive en placas/<id>/placa.json. La placa activa se elige con la variable ZYBOLAB_PLACA (por defecto, zybo).
El motor, los instrumentos y los modelos de los Pmods son comunes a todas.
"""
import json
import os
import re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
CAMPOS = {"id", "nombre", "fpga", "procesador", "xdc", "xdc_rtl", "reloj", "pmod", "conectores", "conectores_ps", "sw", "btn", "led"}


def disponibles():
    return sorted(p.parent.name for p in AQUI.glob("*/placa.json"))


def carga(ident=None):
    ident = ident or os.environ.get("ZYBOLAB_PLACA", "zybo")
    if not re.fullmatch(r"[a-z0-9_]+", ident) or not (AQUI / ident / "placa.json").is_file():
        raise ValueError(f"Placa desconocida: {ident}. Disponibles: {', '.join(disponibles())}")
    p = json.loads((AQUI / ident / "placa.json").read_text(encoding="utf-8"))
    falta = CAMPOS - set(p)
    if falta or p["id"] != ident:
        raise ValueError(f"placas/{ident}/placa.json incompleto: falta {', '.join(sorted(falta)) or 'un id correcto'}")
    for k, v in p["pmod"].items():
        if len(v.split()) != 8:
            raise ValueError(f"placas/{ident}: el conector {k} debe tener 8 pines (1-4 y 7-10)")
    # SW y BTN admiten "pin" (se llaman SW0, BTN0...) o [pin, nombre] (BTNC, BTNU... en la Nexys)
    for k, pre in (("sw", "SW"), ("btn", "BTN")):
        p[k] = [x if isinstance(x, list) else [x, f"{pre}{i}"] for i, x in enumerate(p[k])]
    p.setdefault("otros", {})
    return p


def publica(p):
    """Lo que necesita la interfaz web de la placa (sin rutas internas)."""
    return {k: p[k] for k in ("id", "nombre", "fpga", "procesador", "xdc", "reloj", "pmod", "conectores", "conectores_ps", "sw", "btn", "led", "otros")}
