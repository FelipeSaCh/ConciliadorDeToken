import re

import numpy as np
import pandas as pd

from motor_auditor.comun.texto import VALORES_NULOS

PATRON_PERSONAL = r'^\s*(?:GASTOS?\s+)?PERSONAL(?:ES)?\b'


def limpiar_encabezados(df, mayus=False):
    cols = df.columns.astype(str).str.replace(r'[\r\n\t]', '', regex=True).str.strip()
    df.columns = cols.str.upper() if mayus else cols
    return df


def a_numero(serie):
    """Numérico tolerante a texto: '1.234.567,89', '$ 1,234.56', '(1.000)' -> float. Convierte sobre valores únicos.

    Antes pd.to_numeric dejaba en 0 los montos escritos como texto en formato local."""
    if pd.api.types.is_numeric_dtype(serie):
        return serie.fillna(0).astype(float)
    num = pd.to_numeric(serie, errors="coerce")
    pendientes = num.isna() & serie.notna()
    es_texto = serie.map(lambda v: isinstance(v, str))
    if serie[es_texto].str.contains(r",\d{1,2}\s*$|\d\.\d{3}\.\d{3}", regex=True).any():
        pendientes |= es_texto  # columna en formato local (1.234,56): '12.500' son miles, no decimales
    if pendientes.any():
        def convertir(v):
            s = re.sub(r"[^\d,.\-()]", "", str(v))
            negativo = s.startswith("(") and s.endswith(")") or s.endswith("-")
            s = s.strip("()-") if negativo else s.strip("()")
            if re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
                s = s.replace(".", "")
            elif "," in s and "." in s:
                s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
            elif "," in s:
                s = s.replace(",", ".") if re.search(r",\d{1,2}$", s) and s.count(",") == 1 else s.replace(",", "")
            elif s.count(".") > 1:
                s = s.replace(".", "")
            try:
                return -float(s) if negativo else float(s)
            except ValueError:
                return np.nan
        unicos = serie[pendientes].astype(str).unique()
        num = num.astype(float)
        num[pendientes] = serie[pendientes].astype(str).map(dict(zip(unicos, map(convertir, unicos))))
    return num.fillna(0).astype(float)


def sumar_columnas(df, columnas):
    if not len(columnas):
        return pd.Series(0.0, index=df.index)
    return df[columnas].apply(a_numero).sum(axis=1)


def buscar_columna(columnas, *nombres):
    objetivos = {n.strip().lower() for n in nombres}
    return next((c for c in columnas if str(c).strip().lower() in objetivos), None)


def columna_o_vacio(df, columna):
    return df[columna] if columna in df.columns else ''


def quitar_filas_vacias(df, columnas):
    """Elimina filas donde todas las columnas indicadas están vacías o con valores nulos textuales."""
    columnas = list(columnas)
    if not columnas:
        return df
    vacias = df[columnas].apply(
        lambda c: c.fillna('').astype(str).str.strip().str.lower().replace(list(VALORES_NULOS), '') == ''
    ).all(axis=1)
    return df[~vacias].reset_index(drop=True)


def contiene(serie, texto):
    return serie.astype(str).str.contains(texto, case=False, na=False)


def es_personal(df):
    """Gasto personal: el TIPO de Contabilidad, o el CONCEPTO (TIPO + DETALLE), EMPIEZA por 'PERSONAL(ES)' o
    'GASTO(S) PERSONAL(ES)'. 'Servicios de personal temporal' o 'dotación personal' no lo son. Los Emitidos (ventas)
    no son gasto personal, salvo el documento soporte (compra a no obligados). Misma regla en el formateo del Token,
    la conciliación y el informe de IVA."""
    marca = pd.Series(False, index=df.index)
    for col in ('CONCEPTO', 'TIPO'):
        if col in df.columns:
            marca |= df[col].fillna('').astype(str).str.upper().str.contains(PATRON_PERSONAL, regex=True)
    col_grupo, col_doc = buscar_columna(df.columns, 'Grupo'), buscar_columna(df.columns, 'Tipo de documento')
    if col_grupo:
        emitido = contiene(df[col_grupo], 'emitido')
        if col_doc:
            emitido &= ~contiene(df[col_doc], 'soporte')
        marca &= ~emitido
    return marca