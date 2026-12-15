"""Datos que necesita una auditoría además del libro: parámetros UVT, reglas de categorías, conceptos de retención,
tabla de retenciones y listado de autorretenedores.

`cargar_datos(carpetas)` busca CADA archivo en las carpetas, en orden (p. ej. la del servidor y luego una carpeta
`datos` local), y usa el primero que se pueda leer; si no está en ninguna, el valor de fábrica que trae la librería.
Leer nunca escribe en esas carpetas.
"""
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from motor_auditor.constantes import ARCHIVO_TABLA_FABRICA
from motor_auditor.datos import autorretenedores, parametros
from motor_auditor.datos.almacen import leer_json
from motor_auditor.datos.tabla_retenciones import ARCHIVO_TABLA, desde_excel
from motor_auditor.errores import logger

FABRICA = "valores de fábrica"
SIN_LISTADO = "sin listado"


@dataclass
class DatosAuditoria:
    parametros: dict
    reglas_categorias: dict
    conceptos: dict
    tabla_retenciones: list
    autorretenedores: pd.DataFrame
    origenes: dict = field(default_factory=dict)  # {dato: de dónde salió (ruta, FABRICA o SIN_LISTADO)}

    @classmethod
    def de_fabrica(cls, autorretenedores_df=None):
        """Valores de fábrica; sin listado de autorretenedores salvo que se entregue uno (DataFrame NIT/COMENTARIO)."""
        listado = autorretenedores_df if autorretenedores_df is not None else autorretenedores.como_dataframe([])
        return cls(parametros.por_defecto(), parametros.reglas_por_defecto(), parametros.conceptos_por_defecto(),
                   _tabla_fabrica(), listado,
                   {'parametros': FABRICA, 'reglas_categorias': FABRICA, 'conceptos': FABRICA,
                    'tabla_retenciones': FABRICA,
                    'autorretenedores': FABRICA if autorretenedores_df is not None else SIN_LISTADO})


def _tabla_fabrica():
    try:
        return desde_excel(ARCHIVO_TABLA_FABRICA)
    except Exception as e:  # la librería se instaló sin su tabla: se informa y no se revisan retenciones
        logger.warning(f"No se pudo leer la tabla de retenciones de fábrica ({ARCHIVO_TABLA_FABRICA}): {e}")
        return []


def _primero(rutas, leer):
    """(valor, ruta) del primer archivo que exista y se pueda leer; (None, None) si ninguno."""
    for ruta in rutas:
        if not ruta.exists():
            continue
        try:
            return leer(ruta), ruta
        except Exception as e:
            logger.warning(f"No se pudo leer {ruta}: {e}")
    return None, None


def cargar_datos(carpetas=()):
    """DatosAuditoria leyendo cada archivo de la primera carpeta que lo tenga (ver el docstring del módulo)."""
    carpetas = [Path(c) for c in carpetas if c]
    datos, origenes = DatosAuditoria.de_fabrica(), {}

    for atributo, archivo, convertir, descripcion in (
            ('parametros', parametros.ARCHIVO_PARAMETROS, parametros.desde_json, "los parámetros tributarios"),
            ('reglas_categorias', parametros.ARCHIVO_CATEGORIAS, parametros.reglas_desde_json,
             "las categorías de cuentas"),
            ('conceptos', parametros.ARCHIVO_CONCEPTOS, parametros.conceptos_desde_json, "los conceptos de retención")):
        for carpeta in carpetas:
            valor = leer_json([carpeta / archivo], convertir, descripcion)
            if valor is not None:
                setattr(datos, atributo, valor)
                origenes[atributo] = str(carpeta / archivo)
                break

    tabla, ruta = _primero([c / ARCHIVO_TABLA for c in carpetas], desde_excel)
    if tabla is not None:
        datos.tabla_retenciones, origenes['tabla_retenciones'] = tabla, str(ruta)

    registros, ruta = _primero([c / autorretenedores.ARCHIVO_LISTADO for c in carpetas],
                               autorretenedores.leer_registros)
    if registros is not None:
        datos.autorretenedores = autorretenedores.como_dataframe(registros, str(ruta))
        origenes['autorretenedores'] = str(ruta)

    datos.origenes.update(origenes)
    return datos
