# empaquetar_portable.py — arma la versión portable de Auditor a partir de la compilación de Nuitka (dist\main.dist).
# Copia el programa, crea datos\ con una foto de los datos actuales (servidor > copia local > fábrica) y genera el .zip.
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from core.config import (  # noqa: E402
    ARCHIVO_AUTORRETENEDORES, ASSETS_DIR, BASE_DIR, CARPETA_SERVIDOR, PORTABLE,
)
from version import __version__  # noqa: E402

COMPILADO = RAIZ / "dist" / "main.dist"
SALIDA = RAIZ / "instaladores"
NOMBRE = f"Auditor_Portable_{__version__}"
TABLA = "TABLA_DE_RETENCIONES.xlsx"
ARCHIVOS = (  # (archivo, ¿tiene valor de fábrica?)
    (ARCHIVO_AUTORRETENEDORES, False),
    ("parametros_tributarios.json", True),
    ("categorias_cuentas.json", True),
    ("conceptos_retencion.json", True),
    ("perfiles_empresas.json", True),
    (TABLA, True),
)


def _salir(msg):
    print(f"\n*** {msg}")
    sys.exit(1)


def _origen(nombre):
    """(ruta, etiqueta) del primer origen disponible: servidor, copia local de este equipo o fábrica (assets)."""
    candidatos = [(CARPETA_SERVIDOR / nombre, "servidor"), (BASE_DIR / nombre, "copia local")]
    if nombre == TABLA:
        candidatos.append((ASSETS_DIR / nombre, "fábrica"))
    for ruta, etiqueta in candidatos:
        try:
            if ruta.is_file():
                return ruta, etiqueta
        except OSError:
            continue
    return None, ""


def _cantidad_autorretenedores(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return len(json.load(f))
    except (OSError, ValueError, TypeError):
        return 0


def main():
    if PORTABLE:
        _salir("Ejecuta este script desde el proyecto, no desde una carpeta portable.")
    if not (COMPILADO / "Auditor.exe").exists():
        _salir(f"No existe {COMPILADO / 'Auditor.exe'}. Compila primero con build.bat.")
    sin_confirmar = "--si" in sys.argv

    destino = RAIZ / "dist" / NOMBRE
    if destino.exists():
        shutil.rmtree(destino)
    print(f"Copiando programa a {destino} ...")
    shutil.copytree(COMPILADO, destino)
    for desinstalador in destino.glob("unins*.*"):
        desinstalador.unlink()

    datos = destino / "datos"
    datos.mkdir()
    (datos / "portable.txt").write_text(
        f"Auditor v{__version__} portable. Generado el {datetime.now():%Y-%m-%d %H:%M}.\n"
        "Esta carpeta guarda los datos propios de esta copia: no la borres al actualizar.\n", encoding="utf-8")

    print("\nDatos incluidos:")
    alertas = []
    for nombre, fabrica in ARCHIVOS:
        ruta, etiqueta = _origen(nombre)
        if ruta:
            shutil.copy2(ruta, datos / nombre)
            fecha = datetime.fromtimestamp(ruta.stat().st_mtime)
            extra = ""
            if nombre == ARCHIVO_AUTORRETENEDORES:
                n = _cantidad_autorretenedores(ruta)
                extra = f" - {n} tercero(s)"
                if not n:
                    alertas.append("El listado de autorretenedores está vacío o dañado.")
            print(f"  {nombre:<32} {etiqueta:<12} {fecha:%Y-%m-%d %H:%M}{extra}")
        elif fabrica:
            print(f"  {nombre:<32} {'fábrica':<12} (el programa usa sus valores internos)")
        else:
            print(f"  {nombre:<32} NO ENCONTRADO")
            alertas.append("No se encontró el listado de autorretenedores (ni en el servidor ni en la copia local).")

    if alertas:
        print("\n*** ATENCIÓN ***")
        for a in alertas:
            print(f"  {a}")
        print("  Sin listado, la conciliación tratará a autorretenedores y régimen SIMPLE como sujetos a retención.")
        if not sin_confirmar and input("¿Generar el portable de todas formas? (s/N): ").strip().lower() != "s":
            shutil.rmtree(destino)
            _salir("Portable cancelado.")

    SALIDA.mkdir(exist_ok=True)
    zip_final = SALIDA / f"{NOMBRE}.zip"
    zip_final.unlink(missing_ok=True)
    print(f"\nComprimiendo {zip_final.name} ...")
    shutil.make_archive(str(zip_final.with_suffix("")), "zip", root_dir=destino.parent, base_dir=NOMBRE)
    print(f"Portable listo: {zip_final}")


if __name__ == "__main__":
    main()