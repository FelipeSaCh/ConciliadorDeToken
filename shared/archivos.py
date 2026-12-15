"""Escritura segura de archivos, compartida por el libro de Excel, los JSON de la carpeta de red y los scripts.

- escritura_atomica: se escribe en un temporal ÚNICO de la misma carpeta y solo al final se reemplaza el destino. Si
  algo falla, el destino queda como estaba; dos procesos nunca comparten el temporal.
- bloqueo: exclusión entre usuarios/equipos con un archivo .lock (funciona en carpetas de red).
- respaldar: copia con fecha del archivo antes de reemplazarlo, conservando las últimas N.

Sin dependencias del resto del proyecto: lo usan también publicar.py y empaquetar_portable.py.
"""
import json
import os
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path


class ArchivoOcupadoError(PermissionError):
    """Otro usuario o proceso tiene el archivo bloqueado (abierto en Excel, o guardando el mismo JSON). Hereda de
    PermissionError para que el código que ya atrapa ese error lo siga tratando igual."""


REINTENTOS_REEMPLAZO = 4


@contextmanager
def escritura_atomica(destino, prefijo="~tmp_"):
    """Entrega la ruta de un temporal en la carpeta del destino; al salir sin error lo pone en lugar del destino.

    Un PermissionError al reemplazar (archivo abierto en Excel, o leído en ese instante por otro usuario de la red)
    se reintenta unas veces y, si persiste, se traduce en ArchivoOcupadoError."""
    destino = Path(destino)
    fd, tmp = tempfile.mkstemp(suffix=destino.suffix, prefix=prefijo, dir=destino.parent)
    os.close(fd)
    try:
        yield Path(tmp)
        for intento in range(REINTENTOS_REEMPLAZO):
            try:
                os.replace(tmp, destino)
                break
            except PermissionError as e:
                if intento == REINTENTOS_REEMPLAZO - 1:
                    raise ArchivoOcupadoError(
                        f"No se pudo reemplazar '{destino.name}': está abierto o bloqueado.") from e
                time.sleep(0.25)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def guardar_json_atomico(ruta, datos, indent=2):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with escritura_atomica(ruta) as tmp:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=indent, ensure_ascii=False)


@contextmanager
def bloqueo(ruta, espera=15.0, vencimiento=120.0):
    """Exclusión mutua sobre 'ruta' mediante 'ruta.lock' (creación exclusiva). Un .lock más viejo que 'vencimiento'
    segundos se considera abandonado (programa cerrado a la fuerza) y se reemplaza."""
    lock = Path(f"{ruta}.lock")
    limite = time.monotonic() + espera
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except (FileExistsError, PermissionError):  # en Windows, un .lock que se está borrando da PermissionError
            try:
                if time.time() - lock.stat().st_mtime > vencimiento:
                    lock.unlink(missing_ok=True)
                    continue
            except OSError:
                pass
            if time.monotonic() > limite:
                raise ArchivoOcupadoError(
                    f"Otro usuario está guardando '{Path(ruta).name}'. Espere unos segundos e intente de nuevo.")
            time.sleep(0.2)
            continue
        try:
            os.write(fd, f"{os.getenv('USERNAME', '')} {os.getpid()} {datetime.now().isoformat()}".encode())
        finally:
            os.close(fd)
        break
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def respaldar(ruta, carpeta, conservar=5):
    """Copia 'ruta' a 'carpeta' como <nombre>_<AAAAMMDD-HHMMSS-microsegundos><ext> y borra las copias más viejas del mismo archivo
    (deja 'conservar'). Devuelve la ruta de la copia."""
    ruta, carpeta = Path(ruta), Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ahora = datetime.now()
    sello, micro = ahora.strftime('%Y%m%d-%H%M%S'), ahora.microsecond
    copia = carpeta / f"{ruta.stem}_{sello}-{micro:06d}{ruta.suffix}"
    while copia.exists():  # dos copias en el mismo instante: nunca se pisa una anterior
        micro += 1
        copia = carpeta / f"{ruta.stem}_{sello}-{micro:06d}{ruta.suffix}"
    shutil.copy2(ruta, copia)
    patron = re.compile(re.escape(ruta.stem) + r"_(\d{8}-\d{6})(?:-(\d+))?" + re.escape(ruta.suffix), re.I)
    coincidencias = [(m, p) for p in carpeta.iterdir() if (m := patron.fullmatch(p.name))]
    anteriores = [p for m, p in sorted(coincidencias, key=lambda x: (x[0].group(1), int(x[0].group(2) or 0)))]
    for vieja in anteriores[:-conservar] if conservar else ():
        try:
            vieja.unlink()
        except OSError:
            pass
    return copia
