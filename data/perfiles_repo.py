"""Perfil tributario por empresa auditada (JSON local, clave = NIT sin DV)."""
from core.config import ARCHIVO_PERFILES
from core.errors import logger
from data.almacen import leer_json
from shared.archivos import guardar_json_atomico, respaldar
from shared.texto import normalizar_nit


def _cargar():
    return leer_json([ARCHIVO_PERFILES], dict, "los perfiles de empresa")


def obtener(nit):
    return (_cargar() or {}).get(normalizar_nit(nit))


def guardar(nit, perfil):
    clave = normalizar_nit(nit)
    if not clave:
        return
    datos = _cargar()
    if datos is None:
        if ARCHIVO_PERFILES.exists():  # dañado: se aparta en vez de sobrescribir los perfiles de las demás empresas
            try:
                respaldar(ARCHIVO_PERFILES, ARCHIVO_PERFILES.parent / "respaldos", conservar=0)
            except OSError as e:
                logger.warning(f"No se pudo guardar el perfil de la empresa {clave}: {e}")
                return
        datos = {}
    datos[clave] = {k: v for k, v in perfil.items() if k != "nit"}
    try:
        guardar_json_atomico(ARCHIVO_PERFILES, datos)
    except OSError as e:
        logger.warning(f"No se pudo guardar el perfil de la empresa {clave}: {e}")