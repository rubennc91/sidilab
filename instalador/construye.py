"""Crea el instalador de Windows a partir de la imagen de alumno publicada.

  python instalador/construye.py

1. Descarga ghcr.io/rubennc91/sidilab:latest (la publicada, sin soluciones) y la exporta como sistema de ficheros.
2. Le añade /etc/wsl.conf, /etc/wsl-distribution.conf (sin entrada propia en el menú Inicio) y /etc/sidilab/version.json (capas instaladas, para las actualizaciones).
3. Compila sidilab.iss con Inno Setup: %LOCALAPPDATA%\\SiDiLab-construccion\\SiDiLab-URJC-instalador.exe.

Publica antes la imagen (LEEME.md): el instalador lleva lo que haya en el registro, no lo de app/.
"""
import datetime, io, json, os, shutil, subprocess, sys, tarfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "app" / "windows"))
import actualiza  # noqa: E402

# Fuera de OneDrive: el .tar ocupa 1 GB.
SAL = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SiDiLab-construccion"
IMAGEN = "ghcr.io/" + actualiza.REPO


def anade(tf, nombre, datos, modo=0o644):
    i = tarfile.TarInfo(nombre)
    i.size, i.mode, i.mtime = len(datos), modo, int(datetime.datetime.now().timestamp())
    tf.addfile(i, io.BytesIO(datos))


def iscc():
    for p in (shutil.which("iscc"), r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe")):
        if p and os.path.isfile(p):
            return p
    return None


def main():
    SAL.mkdir(exist_ok=True)
    tok = actualiza._token()
    r = actualiza.remota(tok)
    base = actualiza.cola(tok, r["capas"])[0]
    print(f"Imagen {r['digest'][:19]}…, {len(r['capas'])} capas; el programa empieza en la capa {base}.")
    ref = f"{IMAGEN}@{r['digest']}"
    subprocess.run(["docker", "pull", "--platform", "linux/amd64", ref], check=True)
    cid = subprocess.run(["docker", "create", "--platform", "linux/amd64", ref], check=True, capture_output=True, text=True).stdout.strip()
    tar = SAL / "sidilab.tar"
    try:
        subprocess.run(["docker", "export", "-o", str(tar), cid], check=True)
    finally:
        subprocess.run(["docker", "rm", cid], capture_output=True)
    with tarfile.open(tar, "a") as tf:
        if any(n.lstrip("./") == "app/soluciones" or n.lstrip("./").startswith("app/soluciones/") for n in tf.getnames()):
            sys.exit("La imagen lleva app/soluciones: no se reparte.")
        anade(tf, "etc/wsl.conf", (AQUI / "wsl.conf").read_bytes())
        anade(tf, "etc/wsl-distribution.conf", (AQUI / "wsl-distribution.conf").read_bytes())
        v = {"imagen": IMAGEN, "digest": r["digest"], "capas": r["capas"], "base": base, "fecha": r.get("fecha", "")}
        anade(tf, "etc/sidilab/version.json", json.dumps(v, indent=1).encode())
    hoy = datetime.date.today()
    print(f"{tar.name}: {tar.stat().st_size / 1e9:.2f} GB")
    c = iscc()
    if not c:
        sys.exit("Falta Inno Setup 6 (https://jrsoftware.org/isinfo.php) para compilar sidilab.iss.")
    subprocess.run([c, "/Q", f"/O{SAL}", f"/DVersion={hoy.year}.{hoy.month}.{hoy.day}", f"/DTar={tar}", str(AQUI / "sidilab.iss")], check=True)
    exe = SAL / "SiDiLab-URJC-instalador.exe"
    print(f"{exe}: {exe.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
