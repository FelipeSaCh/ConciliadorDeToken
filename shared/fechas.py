"""Fechas escritas a mano en formularios y archivos de configuración (vigencias, resoluciones)."""
from datetime import date, datetime

FORMATOS_FECHA = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y")


def leer_fecha(texto):
    """date de un texto en AAAA-MM-DD, DD/MM/AAAA o DD-MM-AAAA; None si no tiene ninguno de esos formatos."""
    texto = str(texto).strip()
    for fmt in FORMATOS_FECHA:
        try:
            return datetime.strptime(texto, fmt).date()
        except ValueError:
            continue
    return None


def es_futura(fecha):
    return fecha > date.today()
