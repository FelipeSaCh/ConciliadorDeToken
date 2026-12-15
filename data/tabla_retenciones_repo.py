"""Tabla de retenciones (TABLA_DE_RETENCIONES.xlsx): conceptos con tarifa numérica; la cuenta (col. F) es opcional."""
import re

import pandas as pd

from core.config import ARCHIVO_TABLA_RETENCIONES, ARCHIVO_TABLA_RETENCIONES_LOCAL, ASSETS_DIR
from core.errors import logger
from shared.cuentas import codigo_cuenta

COLUMNAS = ("concepto", "uvt", "pesos", "tarifa", "tipo", "cuenta")


def _numero(valor):
    """Número de una celda (acepta coma decimal: '2,5'); None si está vacía o no es un número."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    if isinstance(valor, str):
        valor = valor.strip().replace("%", "").replace(",", ".")
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return None if pd.isna(numero) else numero


def _tipo(tipo, concepto):
    """Tipo de NIT de la fila; sin valor en la tabla se deduce del concepto (declarantes/PJ, no declarantes/PN)."""
    tipo = "" if pd.isna(tipo) else str(tipo).strip().upper()
    if tipo:
        return tipo
    if re.search(r"no declarantes", concepto, re.I):
        return "PN"
    return "PJ" if re.search(r"\(declarantes\)|personas jur[ií]dicas", concepto, re.I) else ""


def _desde_excel(ruta):
    df = pd.read_excel(ruta, header=0, usecols="A:F", dtype=object)
    df.columns = COLUMNAS[:len(df.columns)]
    reglas, sin_uvt = [], []
    for f in df.to_dict("records"):
        concepto, tarifa = str(f["concepto"]).strip(), _numero(f["tarifa"])
        if pd.isna(f["concepto"]) or tarifa is None:
            continue
        if tarifa > 1:  # escrita como porcentaje ('2,5' o '2,5 %'): ninguna tarifa supera el 100 %
            tarifa /= 100
        uvt = _numero(f["uvt"])
        if uvt is None:
            sin_uvt.append(concepto)
        cuenta = f.get("cuenta")
        reglas.append({
            "concepto": concepto,
            "uvt": uvt or 0.0,
            "tarifa": tarifa,
            "tipo": _tipo(f.get("tipo"), concepto),
            "cuenta": "" if pd.isna(cuenta) else codigo_cuenta(re.sub(r"\.0+$", "", str(cuenta))),
        })
    if sin_uvt:
        logger.warning(f"Tabla de retenciones {ruta}: {len(sin_uvt)} concepto(s) sin UVT, se toman como 0 (sin base "
                       f"mínima): {'; '.join(sin_uvt[:5])}")
    return reglas


def cargar():
    """[{concepto, uvt, tarifa, tipo ('PJ'/'PN'/''), cuenta ('' si no tiene)}] con tarifa numérica."""
    for ruta in (ARCHIVO_TABLA_RETENCIONES, ARCHIVO_TABLA_RETENCIONES_LOCAL, ASSETS_DIR / ARCHIVO_TABLA_RETENCIONES.name):
        try:
            if ruta.exists():
                return _desde_excel(ruta)
        except Exception as e:
            logger.warning(f"No se pudo leer la tabla de retenciones de {ruta}: {e}")
    return []