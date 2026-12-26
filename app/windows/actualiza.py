"""Actualizaciones de SiDiLab instalado en Windows (distribución WSL «SiDiLab»).

La distribución es la imagen de Docker de los alumnos (ghcr.io/rubennc91/sidilab) exportada.
El programa vive en las últimas capas de la imagen, que solo tocan /app y /cache y pesan menos de 1 MB.
Si solo cambian esas capas, se descargan y se aplican aquí («rápida»); si cambia algo más
(herramientas, Renode...), hay que descargar el instalador nuevo.

  python3 actualiza.py --comprueba     dice si hay versión nueva (como usuario normal)
  python3 actualiza.py --aplica        la instala (como root; lo hace el lanzador de Windows)
  python3 actualiza.py --version F     escribe en F la versión de la imagen (al crear el instalador)
"""
import hashlib, io, json, os, shutil, sys, tarfile, urllib.request

REPO = "rubennc91/sidilab"
ETIQUETA = "latest"
VERSION = "/etc/sidilab/version.json"
DESCARGA = "https://github.com/rubennc91/sidilab/releases/latest"  # página del instalador nuevo
PERMITIDO = ("app", "cache")  # lo único que puede tocar una actualización rápida
MAX_CAPA = 20_000_000
ACEPTA = ",".join(("application/vnd.oci.image.index.v1+json", "application/vnd.oci.image.manifest.v1+json",
                   "application/vnd.docker.distribution.manifest.list.v2+json", "application/vnd.docker.distribution.manifest.v2+json"))


def _token():
    with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{REPO}:pull", timeout=10) as r:
        return json.load(r)["token"]


def _pide(tok, ruta, acepta=ACEPTA, json_=True):
    q = urllib.request.Request(f"https://ghcr.io/v2/{REPO}/{ruta}", headers={"Authorization": "Bearer " + tok, "Accept": acepta, "User-Agent": "SiDiLab"})
    with urllib.request.urlopen(q, timeout=30) as r:
        return (r.headers.get("Docker-Content-Digest"), json.load(r)) if json_ else r.read()


def remota(tok=None):
    """Versión publicada: resumen de la imagen y capas (digest, tamaño) de linux/amd64."""
    tok = tok or _token()
    dig, m = _pide(tok, "manifests/" + ETIQUETA)
    if "manifests" in m:
        x = next(x for x in m["manifests"] if x.get("platform", {}).get("architecture") == "amd64" and x.get("platform", {}).get("os") == "linux")
        _, m = _pide(tok, "manifests/" + x["digest"])
    fecha = ""
    try:  # fecha de publicación de la imagen (campo «created» de su configuración), para enseñarla al usuario
        fecha = (_pide(tok, "blobs/" + m["config"]["digest"], "*/*") or ("", {}))[1].get("created", "")[:10]
    except Exception:
        pass
    return {"digest": dig, "capas": [[l["digest"], l["size"]] for l in m["layers"]], "fecha": fecha}


def _miembros(tf):
    """Comprueba que la capa solo toca /app y /cache, sin rutas raras ni enlaces."""
    ms = tf.getmembers()
    for m in ms:
        n = m.name.lstrip("./")
        partes = n.split("/")
        if not n or n.startswith("/") or ".." in partes or partes[0] not in PERMITIDO or not (m.isreg() or m.isdir()):
            raise ValueError(n)
    return ms


def _capa(tok, dig, tam):
    if tam > MAX_CAPA:
        raise ValueError("capa grande")
    b = _pide(tok, "blobs/" + dig, "*/*", json_=False)
    if "sha256:" + hashlib.sha256(b).hexdigest() != dig:
        raise ValueError("resumen distinto")
    return b


def cola(tok, capas):
    """Índice de la primera de las capas finales que solo tocan /app y /cache, y esas capas descargadas."""
    datos = []
    i = len(capas)
    while i > 0:
        try:
            b = _capa(tok, *capas[i - 1])
            with tarfile.open(fileobj=io.BytesIO(b)) as tf:
                _miembros(tf)
        except (ValueError, tarfile.TarError):
            break
        datos.insert(0, b)
        i -= 1
    return i, datos


def instalada():
    try:
        with open(VERSION, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def comprueba():
    """{'nueva': bool, 'rapida': bool, 'url': ...}; sin red o sin instalación, nueva=False."""
    v = instalada()
    if not v:
        return {"nueva": False}
    try:
        r = remota()
    except Exception:
        return {"nueva": False, "sin_red": True}
    if r["digest"] == v["digest"]:
        return {"nueva": False}
    b = v["base"]
    fn = r.get("fecha", "")
    rapida = [c[0] for c in r["capas"][:b]] == [c[0] for c in v["capas"][:b]] and all(t <= MAX_CAPA for _, t in r["capas"][b:])
    return {"nueva": True, "rapida": rapida, "url": DESCARGA, "fecha_nueva": fn}


def _aplica_capa(tf, raiz):
    for m in _miembros(tf):
        n = m.name.lstrip("./").rstrip("/")
        d, base = os.path.split(n)
        if base == ".wh..wh..opq":  # directorio opaco: se vacía lo de capas anteriores
            p = os.path.join(raiz, d)
            if os.path.isdir(p):
                for x in os.listdir(p):
                    q = os.path.join(p, x)
                    shutil.rmtree(q) if os.path.isdir(q) and not os.path.islink(q) else os.remove(q)
            continue
        if base.startswith(".wh."):  # fichero borrado en esta capa
            p = os.path.join(raiz, d, base[4:])
            if os.path.isdir(p):
                shutil.rmtree(p)
            elif os.path.lexists(p):
                os.remove(p)
            continue
        p = os.path.join(raiz, n)
        if m.isdir():
            os.makedirs(p, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if os.path.isdir(p):
                shutil.rmtree(p)
            with tf.extractfile(m) as src, open(p, "wb") as dst:
                shutil.copyfileobj(src, dst)
        os.chmod(p, m.mode & 0o7777)
        os.chown(p, m.uid, m.gid)
        os.utime(p, (m.mtime, m.mtime))


def aplica():
    v = instalada()
    if not v:
        return "SiDiLab URJC no está instalado con el instalador de Windows."
    tok = _token()
    r = remota(tok)
    if r["digest"] == v["digest"]:
        return None
    b, datos = cola(tok, r["capas"])
    if [c[0] for c in r["capas"][:b]] != [c[0] for c in v["capas"][:b]]:
        return f"Esta versión cambia también las herramientas: descarga el instalador nuevo de {DESCARGA}"
    # Se monta /app y /cache nuevos aparte y después se cambian por los viejos.
    nuevo = "/var/tmp/sidilab-nuevo"
    shutil.rmtree(nuevo, ignore_errors=True)
    os.makedirs(nuevo)
    for x in datos:
        with tarfile.open(fileobj=io.BytesIO(x)) as tf:
            _aplica_capa(tf, nuevo)
    if not os.path.isfile(os.path.join(nuevo, "app", "servidor.py")):
        shutil.rmtree(nuevo, ignore_errors=True)
        return "La versión descargada está incompleta; se mantiene la anterior."
    for d in PERMITIDO:
        viejo, n = f"/{d}.viejo", os.path.join(nuevo, d)
        shutil.rmtree(viejo, ignore_errors=True)
        if d == "cache":  # /cache es de otra capa (dueño «lab»): se cambia solo su contenido
            os.makedirs(n, exist_ok=True)
            st = os.stat("/cache")
            shutil.move("/cache", viejo)
            os.makedirs("/cache")
            os.chown("/cache", st.st_uid, st.st_gid)
            os.chmod("/cache", st.st_mode & 0o7777)
            for x in os.listdir(n):
                shutil.move(os.path.join(n, x), "/cache")
        else:
            shutil.move("/" + d, viejo)
            shutil.move(n, "/" + d)
        shutil.rmtree(viejo, ignore_errors=True)
    shutil.rmtree(nuevo, ignore_errors=True)
    escribe_version(VERSION, r, b)
    return None


def escribe_version(fichero, r, base):
    os.makedirs(os.path.dirname(fichero) or ".", exist_ok=True)
    with open(fichero, "w", encoding="utf-8") as f:
        json.dump({"imagen": "ghcr.io/" + REPO, "digest": r["digest"], "capas": r["capas"], "base": base, "fecha": r.get("fecha", "")}, f, indent=1)


if __name__ == "__main__":
    op = sys.argv[1] if len(sys.argv) > 1 else ""
    if op == "--comprueba":
        print(json.dumps(comprueba(), ensure_ascii=False))
    elif op == "--aplica":
        try:
            e = aplica()
        except Exception as x:
            e = f"No se ha podido actualizar ({x}). Se mantiene la versión anterior."
        print(e or "SiDiLab URJC está actualizado.")
        sys.exit(1 if e else 0)
    elif op == "--version" and len(sys.argv) > 2:
        tok = _token()
        r = remota(tok)
        escribe_version(sys.argv[2], r, cola(tok, r["capas"])[0])
        print(r["digest"])
    else:
        print(__doc__)
