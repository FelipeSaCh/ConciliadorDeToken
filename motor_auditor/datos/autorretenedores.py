"""Listado de autorretenedores: registros JSON (lista de diccionarios) -> DataFrame NIT/COMENTARIO del motor."""
import json

import pandas as pd

ARCHIVO_LISTADO = "autorretenedores.json"
COLUMNAS = ['NIT', 'COMENTARIO']


def _valor(registro, *claves):
    for k in claves:
        if k in registro and str(registro[k]).strip().lower() not in ('', 'nan', 'none'):
            return str(registro[k]).strip()
    return ''


def como_dataframe(registros, origen=''):
    """DataFrame NIT/COMENTARIO desde los registros del listado (acepta las variantes de nombre de columna que han
    tenido los archivos). 'origen' queda en df.attrs['origen'] para avisar de dónde salió."""
    filas = [{'NIT': _valor(d, 'nit', 'NIT', 'Nit'),
              'COMENTARIO': _valor(d, 'COMENT/COMENTARIO', 'comentario', 'COMENTARIO', 'nombre', 'NOMBRE')}
             for d in registros]
    df = pd.DataFrame(filas, columns=COLUMNAS)
    df.attrs['origen'] = origen
    return df


def leer_registros(ruta):
    """Registros de un archivo del listado; ValueError si no es una lista de diccionarios."""
    with open(ruta, "r", encoding="utf-8") as f:
        datos = json.load(f)
    if not isinstance(datos, list) or not all(isinstance(d, dict) for d in datos):
        raise ValueError(f"El archivo '{ruta}' no tiene el formato esperado (una lista de registros).")
    return datos
