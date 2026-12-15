"""Lectura de fechas: columnas de Excel (a_fecha) y fechas escritas a mano en formularios (leer_fecha)."""
import re
from datetime import date, datetime

import pandas as pd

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


_MESES_EN = {'ene': 'Jan', 'feb': 'Feb', 'mar': 'Mar', 'abr': 'Apr', 'may': 'May', 'jun': 'Jun', 'jul': 'Jul',
             'ago': 'Aug', 'sep': 'Sep', 'set': 'Sep', 'oct': 'Oct', 'nov': 'Nov', 'dic': 'Dec'}
_PATRON_MES_ES = re.compile(
    r'\b(ene(?:ro)?|feb(?:rero)?|mar(?:zo)?|abr(?:il)?|may(?:o)?|jun(?:io)?|jul(?:io)?|ago(?:sto)?|'
    r'sep(?:t(?:iembre)?)?|set(?:iembre)?|oct(?:ubre)?|nov(?:iembre)?|dic(?:iembre)?)\.?\b', re.IGNORECASE)
SERIAL_EXCEL_MAXIMO = 2958465  # 31/12/9999


def _meses_en_ingles(texto):
    """'Ene-05-2025' / '5 de agosto de 2025' -> nombres de mes que entiende pandas (MOVS_AUD escribe 'Mes-Dia-Año'
    con meses en español: 'Ene', 'Abr', 'Ago' y 'Dic' quedaban sin fecha)."""
    return (texto.str.replace(_PATRON_MES_ES, lambda m: _MESES_EN[m.group(1)[:3].lower()], regex=True)
            .str.replace(r'\s+de\s+', ' ', regex=True))


def a_fecha(serie):
    """Regla única para leer una columna de fechas de Excel: fechas reales, seriales de Excel (45000), ISO
    (AAAA-MM-DD, con o sin hora), día primero (DD/MM/AAAA) y meses en español. Lo que no se entiende queda NaT."""
    if pd.api.types.is_datetime64_any_dtype(serie):
        return serie
    fechas = pd.Series(pd.NaT, index=serie.index, dtype='datetime64[ns]')
    seriales = pd.to_numeric(serie.where(serie.map(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool))),
                             errors='coerce')
    es_serial = seriales.between(1, SERIAL_EXCEL_MAXIMO)
    if es_serial.any():
        fechas[es_serial] = pd.to_datetime(seriales[es_serial], unit='D', origin='1899-12-30')
    resto = ~es_serial & serie.notna()
    if resto.any():
        texto = serie[resto].map(lambda v: v.isoformat() if hasattr(v, 'isoformat') else str(v)).str.strip()
        texto = _meses_en_ingles(texto)
        iso = texto.str.match(r'^\d{4}-\d{1,2}-\d{1,2}')
        fechas.loc[iso[iso].index] = pd.to_datetime(texto[iso].str[:10], errors='coerce', format='%Y-%m-%d')
        otras = iso[~iso].index
        fechas.loc[otras] = pd.to_datetime(texto[~iso], errors='coerce', dayfirst=True, format='mixed')
    return fechas
