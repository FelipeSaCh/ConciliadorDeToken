"""Errores y registro de la aplicación: los errores vienen de la librería; aquí se configura el archivo de log."""
import logging
import traceback

from core.config import LOG_DIR, LOG_FILE
from motor_auditor.errores import (  # noqa: F401 (re-exportados para la app)
    ColumnaFaltanteError, ConciliacionError, ErrorSistema, ErrorUsuario, HojaNoEncontradaError, Reportador,
)

NOMBRES_LOGGER = ("conciliador", "motor_auditor")  # el de la app y el de la librería van al mismo archivo


def configurar_logger():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s")
    for nombre in NOMBRES_LOGGER:
        registro = logging.getLogger(nombre)
        registro.setLevel(logging.DEBUG)
        if not any(isinstance(h, logging.FileHandler) for h in registro.handlers):
            fh = logging.FileHandler(LOG_FILE, encoding="utf-8")
            fh.setLevel(logging.DEBUG)
            fh.setFormatter(formato)
            registro.addHandler(fh)
    return logging.getLogger("conciliador")


logger = configurar_logger()


def registrar_excepcion_no_controlada(exc_type, exc_value, exc_traceback):
    mensaje = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
    logger.critical(f"Excepción no controlada:\n{mensaje}")
