"""Servidor local de SiDiLab. Uso: python3 servidor.py [--profesor] [--puerto 8000]"""
import re, argparse, json, os, sys, threading, traceback, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import motor
import sesion
import comprueba
import ejercicios
import importa

arg = argparse.ArgumentParser(description="SiDiLab URJC: laboratorio virtual de diseño digital con FPGA")
arg.add_argument("--puerto", type=int, default=8000)
arg.add_argument("--escucha", default="127.0.0.1", help="usa 0.0.0.0 solo dentro del contenedor Docker")
arg.add_argument("--profesor", action="store_true", help="permite cargar las soluciones")
A = arg.parse_args()
WEB = motor.AQUI / "web"
ENUN = motor.AQUI / "enunciados"
# Instalado con el instalador de Windows: se busca una versión nueva en segundo plano.
sys.path.insert(0, str(motor.AQUI / "windows"))
import actualiza
ACTU = {"nueva": False}
SALIDA = 0
SRV = None


def busca_actualizacion():
    v = actualiza.instalada()
    if v:
        ACTU["instalada"] = v["digest"][7:19]
        # fecha legible: la de publicación de la imagen o, en instalaciones antiguas, la de la última instalación
        f = v.get("fecha") or ""
        if not f:
            try:
                import datetime
                f = datetime.date.fromtimestamp(os.path.getmtime(actualiza.VERSION)).isoformat()
            except OSError:
                pass
        ACTU["fecha"] = f
        ACTU.update(actualiza.comprueba())


def reinicia_para_actualizar():
    """El lanzador de Windows instala la actualización al ver el código 3 y vuelve a arrancar."""
    global SALIDA
    SALIDA = 3
    threading.Timer(0.3, SRV.shutdown).start()


def enunciados():
    """Lista de enunciados (app/enunciados/*.md) con los datos de su cabecera «clave: valor» entre líneas ---."""
    r = []
    for f in sorted(ENUN.glob("*.md")):
        if f.name == "README.md":   # guía para el profesorado: se lee en el repositorio, no en la lista
            continue
        d = {"id": f.stem}
        t = f.read_text(encoding="utf-8")
        if t.startswith("---\n"):
            for l in t[4:].split("\n---", 1)[0].splitlines():
                k, _, v = l.partition(":")
                if v:
                    d[k.strip()] = v.strip()
        d.setdefault("titulo", f.stem)
        d.setdefault("tipo", "practica")
        r.append(d)
    return r


class H(BaseHTTPRequestHandler):
    def responde(self, cod, cuerpo, tipo="application/json; charset=utf-8"):
        b = cuerpo if isinstance(cuerpo, bytes) else json.dumps(cuerpo, ensure_ascii=False).encode()
        self.send_response(cod)
        for k, v in (("Content-Type", tipo), ("Content-Length", str(len(b))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def local(self):
        # Este servidor compila y ejecuta codigo: solo atiende a la propia maquina, no a otras webs abiertas en el navegador.
        h = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        o = self.headers.get("Origin")
        if h in ("localhost", "127.0.0.1") and (not o or o.split("//")[-1].rsplit(":", 1)[0] in ("localhost", "127.0.0.1")):
            return True
        self.responde(403, {"error": "Solo se admite acceso local"})
        return False

    def do_GET(self):
        # Sin esto, un fallo corta la conexión y el navegador solo dice «NetworkError»
        try:
            if self.local():
                self.atiende_get()
        except (BrokenPipeError, ConnectionResetError):
            pass        # el navegador ha cerrado la página
        except Exception as e:
            self.fallo(e)

    def fallo(self, e):
        traceback.print_exc()
        try:
            self.responde(500, {"error": f"Fallo interno de SiDiLab ({type(e).__name__}: {e}). El detalle está en la ventana negra de SiDiLab."})
        except OSError:
            pass

    def atiende_get(self):
        ruta = self.path.split("?")[0]
        if ruta == "/":
            self.responde(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif ruta in ("/banco.js", "/instrumentos.js", "/rutas.js", "/practicas.js", "/ejercicios.js"):
            self.responde(200, (WEB / ruta[1:]).read_bytes(), "text/javascript; charset=utf-8")
        elif re.fullmatch(r"/img/[a-z0-9_]+\.(webp|png|svg)", ruta) and (WEB / ruta[1:]).is_file():
            self.responde(200, (WEB / ruta[1:]).read_bytes(), {"webp": "image/webp", "png": "image/png", "svg": "image/svg+xml"}[ruta.rsplit(".", 1)[1]])
        elif ruta == "/api/enunciados":
            self.responde(200, enunciados())
        elif re.fullmatch(r"/enunciados/[a-z0-9-]+(\.(nexys4|nexys4ddr))?\.(md|json)", ruta) and (ENUN / ruta[12:]).is_file():
            self.responde(200, (ENUN / ruta[12:]).read_bytes(), "application/json; charset=utf-8" if ruta.endswith(".json") else "text/markdown; charset=utf-8")
        elif ruta == "/api/solucion_guia" and A.profesor:
            q = urllib.parse.parse_qs(self.path.partition("?")[2])
            try:
                self.responde(200, motor.solucion_guia(q.get("id", [""])[0], q.get("placa", ["zybo"])[0]))
            except motor.ErrorProyecto as e:
                self.responde(400, {"error": str(e)})
        elif ruta == "/api/ejercicios":
            self.responde(200, ejercicios.lista())
        elif ruta == "/api/catalogo":
            self.responde(200, motor.catalogo(A.profesor))
        elif ruta == "/vivado/exportar_sidilab.tcl":
            self.responde(200, (motor.AQUI / "vivado" / "exportar_sidilab.tcl").read_bytes(), "application/octet-stream")
        elif ruta == "/api/version":
            self.responde(200, ACTU)
        else:
            self.responde(404, {"error": "No existe"})

    def do_POST(self):
        if not self.local():
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n > (210_000_000 if self.path == "/api/importa" else 3_000_000) or "application/json" not in (self.headers.get("Content-Type") or ""):
            return self.responde(400, {"error": "Petición no válida"})
        try:
            p = json.loads(self.rfile.read(n))
            if self.path == "/api/actualiza":
                if not (ACTU.get("nueva") and ACTU.get("rapida")):
                    return self.responde(400, {"error": "No hay ninguna actualización que instalar desde aquí."})
                self.responde(200, {"ok": True})
                return reinicia_para_actualizar()
            f = {"/api/simular": motor.simula, "/api/generados": motor.generados, "/api/vivado": motor.vivado, "/api/comprobar": lambda q: comprueba.comprueba(q.get("proyecto") or {}, q.get("hito")),
                 "/api/ejercicio": ejercicios.ejercicio, "/api/plantilla": motor.plantilla, "/api/importa": importa.importa, "/api/sesion/iniciar": sesion.inicia, "/api/sesion/avanzar": sesion.avanza, "/api/sesion/parar": sesion.para, "/api/sesion/pulsa": sesion.pulsa, "/api/interfaz": lambda q: motor.interfaz(q.get("fuentes") if isinstance(q, dict) else None, q.get("top") if isinstance(q, dict) else None)}.get(self.path)
            if not f:
                return self.responde(404, {"error": "No existe"})
            self.responde(200, f(p))
        except (motor.ErrorProyecto, json.JSONDecodeError) as e:
            self.responde(400, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self.fallo(e)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print("Preparando las librerías de Xilinx (solo la primera vez)...", flush=True)
    motor.bsp()
    print(f"SiDiLab URJC listo: abre http://localhost:{A.puerto}", flush=True)
    threading.Thread(target=busca_actualizacion, daemon=True).start()
    SRV = ThreadingHTTPServer((A.escucha, A.puerto), H)
    SRV.serve_forever()
    sys.exit(SALIDA)
