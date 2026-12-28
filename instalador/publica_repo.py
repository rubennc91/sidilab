"""Copia al repositorio público (github.com/rubennc91/sidilab) solo lo que se puede repartir.

  python instalador/publica_repo.py C:/Users/rubni/zybolab-publico

Nunca copia app/soluciones, spike, las notas internas (*.md de la raíz), los lanzadores del profesor ni entregas (*.zip).
Después: git add -A, git commit y git push en esa carpeta.
"""
import os, re, shutil, stat, sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent.parent
LISTA = ["app", "instalador", "reparto", "Dockerfile", ".dockerignore", "instalar.sh", "arrancar.sh", "windows.sh"]
NUNCA = {"licencias", "soluciones", "__pycache__", ".cache", "herramientas", "build", "compilado"}
README = Path(__file__).resolve().parent / "README_repo.md"


def quita_solo_lectura(f, p, _):
    # Algunas carpetas llegan de OneDrive con el atributo de solo lectura y Windows no las borra.
    os.chmod(p, stat.S_IWRITE)
    f(p)


def ignora(d, nombres):
    return [n for n in nombres if n in NUNCA or n.endswith((".zip", ".pyc"))]


def main(destino):
    dst = Path(destino)
    if not (dst / ".git").is_dir():
        sys.exit(f"{dst} no es un repositorio git (git init o git clone primero).")
    for x in dst.iterdir():  # se rehace todo menos .git
        if x.name != ".git":
            shutil.rmtree(x, onexc=quita_solo_lectura) if x.is_dir() else x.unlink()
    for n in LISTA:
        s = AQUI / n
        shutil.copytree(s, dst / n, ignore=ignora) if s.is_dir() else shutil.copy2(s, dst / n)
    shutil.copy2(README, dst / "README.md")
    (dst / ".github" / "workflows").mkdir(parents=True)  # construye y publica la imagen al subir una etiqueta v*
    shutil.copy2(README.parent / "github" / "imagen.yml", dst / ".github" / "workflows" / "imagen.yml")
    lic = README.parent / "licencias"  # AGPL-3.0 para el código y CC BY-SA 4.0 para los enunciados
    shutil.copy2(lic / "LICENSE", dst / "LICENSE")
    shutil.copy2(lic / "LICENSE-enunciados.txt", dst / "app" / "enunciados" / "LICENSE")
    # .sh con LF y .bat/.cmd con CRLF, aunque quien clone tenga core.autocrlf.
    (dst / ".gitattributes").write_text("* text=auto eol=lf\n*.bat text eol=crlf\n*.cmd text eol=crlf\n*.ico binary\n*.png binary\n*.webp binary\n", encoding="utf-8")
    (dst / ".gitignore").write_text("__pycache__\n.cache\nherramientas\nbuild\n*.zip\n", encoding="utf-8")
    i = dst / "app" / "web" / "index.html"
    i.write_text(re.sub(r'<meta name="[a-z]+:search"[^>]*>\n?', "", i.read_text(encoding="utf-8")), encoding="utf-8", newline="")
    malos = [str(p) for p in dst.rglob("*") if ".git" not in p.parts and (p.name in NUNCA or p.suffix == ".zip")]
    if malos:
        sys.exit("No debería estar: " + ", ".join(malos))
    print(f"Copiado en {dst}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
