"""Archivos JSON de configuración compartida: carpeta del servidor primero, copia local de este equipo después.

Lectura: el primer archivo que se pueda leer (servidor > copia local); si ninguno, el llamador usa los valores de
fábrica. Escritura: se guarda en TODAS las ubicaciones disponibles, con bloqueo entre usuarios y reemplazo atómico,
para que la copia local sea un respaldo real del servidor.
"""
import json

from motor_auditor.errores import logger
from motor_auditor.comun.archivos import bloqueo, guardar_json_atomico


def leer_json(rutas, convertir, descripcion):
    """convertir(datos_json) del primer archivo legible de 'rutas'; None si no hay ninguno.

    Un archivo corrupto o con un formato inesperado se registra y se pasa al siguiente."""
    for ruta in rutas:
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                return convertir(json.load(f))
        except FileNotFoundError:
            continue
        except (OSError, ValueError, KeyError, AttributeError, TypeError) as e:
            logger.warning(f"No se pudieron leer {descripcion} de {ruta}: {e}")
    return None


def guardar_json(rutas, contenido, descripcion, indent=2):
    """Guarda 'contenido' en cada ruta disponible. Devuelve la primera en que se guardó (la compartida, si hay red);
    lanza OSError si no se pudo guardar en ninguna."""
    guardadas = []
    for ruta in dict.fromkeys(rutas):  # en modo portable servidor y copia local son la misma ruta
        try:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            with bloqueo(ruta):
                guardar_json_atomico(ruta, contenido, indent)
            guardadas.append(ruta)
        except OSError as e:
            logger.warning(f"No se pudieron guardar {descripcion} en {ruta}: {e}")
    if not guardadas:
        raise OSError(f"No se pudieron guardar {descripcion} en ninguna ubicación.")
    return guardadas[0]
