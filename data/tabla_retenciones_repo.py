"""Tabla de retenciones de la app: servidor, copia local o la de fábrica de la librería."""
from core.config import ARCHIVO_TABLA_RETENCIONES, ARCHIVO_TABLA_RETENCIONES_LOCAL
from core.errors import logger
from motor_auditor.constantes import ARCHIVO_TABLA_FABRICA
from motor_auditor.datos.tabla_retenciones import desde_excel


def cargar():
    """[{concepto, uvt, tarifa, tipo ('PJ'/'PN'/''), cuenta ('' si no tiene)}] con tarifa numérica."""
    for ruta in (ARCHIVO_TABLA_RETENCIONES, ARCHIVO_TABLA_RETENCIONES_LOCAL, ARCHIVO_TABLA_FABRICA):
        try:
            if ruta.exists():
                return desde_excel(ruta)
        except Exception as e:
            logger.warning(f"No se pudo leer la tabla de retenciones de {ruta}: {e}")
    return []
