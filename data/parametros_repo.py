"""Parámetros tributarios editables desde la app: se leen y guardan en la carpeta compartida y en la copia local.

Las reglas (validación, UVT, vigencias) están en la librería: motor_auditor.datos.parametros."""
from functools import lru_cache

from core.config import (
    ARCHIVO_CATEGORIAS, ARCHIVO_CATEGORIAS_LOCAL, ARCHIVO_CONCEPTOS, ARCHIVO_CONCEPTOS_LOCAL, ARCHIVO_PARAMETROS,
    ARCHIVO_PARAMETROS_LOCAL,
)
from motor_auditor.datos.almacen import guardar_json, leer_json
from motor_auditor.datos.parametros import (  # noqa: F401 (la UI y las pruebas los usan desde aquí)
    anio_uvt, bases_vigentes, concepto_de, conceptos_desde_json, conceptos_por_defecto, desde_json, normalizar_fecha,
    por_defecto, reglas_desde_json, reglas_por_defecto, uvt_en_fecha, uvt_vigente, validar, validar_conceptos,
    validar_reglas,
)

RUTAS_PARAMETROS = (ARCHIVO_PARAMETROS, ARCHIVO_PARAMETROS_LOCAL)
RUTAS_CATEGORIAS = (ARCHIVO_CATEGORIAS, ARCHIVO_CATEGORIAS_LOCAL)
RUTAS_CONCEPTOS = (ARCHIVO_CONCEPTOS, ARCHIVO_CONCEPTOS_LOCAL)


def cargar():
    return leer_json(RUTAS_PARAMETROS, desde_json, "los parámetros tributarios") or por_defecto()


def guardar(datos):
    """Guarda en la carpeta compartida y en la copia local. Devuelve la ruta principal usada."""
    contenido = {
        "uvt": {str(a): v for a, v in sorted(datos["uvt"].items())},
        "bases": [{"desde": d, **b} for d, b in datos["bases"]],
    }
    return guardar_json(RUTAS_PARAMETROS, contenido, "los parámetros tributarios")


def cargar_reglas():
    return leer_json(RUTAS_CATEGORIAS, reglas_desde_json, "las categorías de cuentas") or reglas_por_defecto()


@lru_cache(maxsize=1)
def reglas_actuales():
    """Reglas de categorías para la interfaz (preselección de columnas), leídas una vez hasta recargar_reglas()."""
    return cargar_reglas()


def recargar_reglas():
    reglas_actuales.cache_clear()


def guardar_reglas(reglas):
    return guardar_json(RUTAS_CATEGORIAS, reglas, "las categorías de cuentas")


def cargar_conceptos():
    return leer_json(RUTAS_CONCEPTOS, conceptos_desde_json, "los conceptos de retención") or conceptos_por_defecto()


def guardar_conceptos(conceptos):
    return guardar_json(RUTAS_CONCEPTOS, conceptos, "los conceptos de retención")
