"""Parámetros tributarios editables: UVT por año, bases mínimas por vigencia y categorías de cuentas.

Se guardan en la carpeta compartida; si no está disponible se usa la copia local y, en último caso, config.py.
"""
import re
from datetime import date

from core.config import (
    ARCHIVO_CATEGORIAS, ARCHIVO_CATEGORIAS_LOCAL, ARCHIVO_CONCEPTOS, ARCHIVO_CONCEPTOS_LOCAL, ARCHIVO_PARAMETROS,
    ARCHIVO_PARAMETROS_LOCAL, BASES_MINIMAS_RETENCION_UVT, CATEGORY_COLORS, CONCEPTO_POR_CUENTA_RETENCION,
    CONCEPTO_RETENCION_POR_CUENTA, CONCEPTOS_BASE_MINIMA, ETIQUETAS_CONCEPTOS, REGLAS_CATEGORIAS_PUC, UVT_POR_ANIO,
)
from core.errors import logger
from data.almacen import guardar_json, leer_json
from shared.fechas import leer_fecha

def por_defecto():
    return {
        "uvt": dict(UVT_POR_ANIO),
        "bases": [(desde, dict(bases)) for desde, bases in BASES_MINIMAS_RETENCION_UVT],
    }


def _base_fabrica(desde, concepto):
    """UVT de fábrica del concepto en la vigencia que rige a la fecha 'desde' (para columnas nuevas)."""
    vigente = next((v for d, v in reversed(BASES_MINIMAS_RETENCION_UVT) if str(desde) >= d), BASES_MINIMAS_RETENCION_UVT[0][1])
    return float(vigente.get(concepto, 0))


def _desde_json(datos):
    uvt = {int(a): float(v) for a, v in datos["uvt"].items()}
    faltantes = {c for b in datos["bases"] for c in CONCEPTOS_BASE_MINIMA if c not in b}
    if faltantes:
        logger.info(f"Parámetros tributarios sin columna {', '.join(sorted(faltantes))}: se usan los valores de fábrica "
                    "de cada vigencia hasta que se guarden desde 'Parámetros tributarios'.")
    bases = [(b["desde"], {c: float(b[c]) if c in b else _base_fabrica(b["desde"], c) for c in CONCEPTOS_BASE_MINIMA})
             for b in datos["bases"]]
    if not uvt or not bases:
        raise ValueError("Parámetros incompletos")
    return {"uvt": uvt, "bases": sorted(bases, key=lambda b: b[0])}


RUTAS_PARAMETROS = (ARCHIVO_PARAMETROS, ARCHIVO_PARAMETROS_LOCAL)
RUTAS_CATEGORIAS = (ARCHIVO_CATEGORIAS, ARCHIVO_CATEGORIAS_LOCAL)
RUTAS_CONCEPTOS = (ARCHIVO_CONCEPTOS, ARCHIVO_CONCEPTOS_LOCAL)


def cargar():
    return leer_json(RUTAS_PARAMETROS, _desde_json, "los parámetros tributarios") or por_defecto()


def normalizar_fecha(valor):
    fecha = leer_fecha(valor)
    if fecha is None:
        raise ValueError(f"Fecha inválida: '{str(valor).strip()}'. Usa AAAA-MM-DD o DD/MM/AAAA.")
    return fecha.isoformat()


def validar(uvt, bases):
    """uvt: {año: valor}; bases: [(desde, {concepto: uvts})]. Devuelve los datos normalizados o lanza ValueError."""
    if not uvt:
        raise ValueError("Debe existir al menos un año con valor de UVT.")
    limpio_uvt = {}
    for anio, valor in uvt.items():
        anio, valor = int(anio), float(valor)
        if not 2000 <= anio <= date.today().year + 1:
            raise ValueError(f"Año fuera de rango: {anio}.")
        if valor <= 0:
            raise ValueError(f"La UVT del año {anio} debe ser mayor a cero.")
        limpio_uvt[anio] = valor
    if not bases:
        raise ValueError("Debe existir al menos una vigencia de bases mínimas.")
    limpio_bases = {}
    for desde, valores in bases:
        desde = normalizar_fecha(desde)
        if desde in limpio_bases:
            raise ValueError(f"La vigencia {desde} está repetida.")
        fila = {c: float(valores.get(c, 0)) for c in CONCEPTOS_BASE_MINIMA}
        if any(v < 0 for v in fila.values()):
            raise ValueError(f"Las bases de la vigencia {desde} no pueden ser negativas.")
        limpio_bases[desde] = fila
    return {"uvt": limpio_uvt, "bases": sorted(limpio_bases.items())}


def guardar(datos):
    """Guarda en la carpeta compartida y en la copia local. Devuelve la ruta principal usada."""
    contenido = {
        "uvt": {str(a): v for a, v in sorted(datos["uvt"].items())},
        "bases": [{"desde": d, **b} for d, b in datos["bases"]],
    }
    return guardar_json(RUTAS_PARAMETROS, contenido, "los parámetros tributarios")


def anio_uvt(datos, anio):
    """Año cuya UVT se aplica: el pedido; si no está cargado, el más cercano anterior (o el primero, si es anterior a
    todos). Nunca un año posterior: la UVT crece cada año y usar una futura subestimaría las retenciones."""
    anios = sorted(datos["uvt"])
    if anio in datos["uvt"]:
        return anio
    anteriores = [a for a in anios if a < anio]
    return anteriores[-1] if anteriores else anios[0]


def uvt_vigente(datos, anio):
    return datos["uvt"][anio_uvt(datos, anio)]


def bases_vigentes(datos, fecha_iso):
    """{concepto: UVT} de la vigencia de bases mínimas que rige en la fecha 'AAAA-MM-DD'."""
    bases = datos["bases"]
    return next((b for desde, b in reversed(bases) if fecha_iso >= desde), bases[0][1])


def uvt_en_fecha(datos, uvt_tabla, concepto, fecha_iso, referencia_iso):
    """UVT de base mínima de una fila de la tabla de retenciones ajustada a la vigencia de la fecha del comprobante.

    La tabla trae la base de la norma vigente en 'referencia_iso' (hoy). Si esa base coincide con la de un concepto de
    las vigencias (el suyo primero; si no, cualquiera con el mismo valor: transporte terrestre 10 UVT = compras),
    se toma la de ese concepto en la fecha del comprobante (p. ej. compras 27 UVT antes del Dcto. 572/2025).
    Una base que no corresponde a ninguna vigencia (0, loterías, vivienda) se usa tal cual."""
    if not uvt_tabla:
        return 0.0
    actuales, en_fecha = bases_vigentes(datos, referencia_iso), bases_vigentes(datos, fecha_iso)
    candidatos = [concepto] + [c for c in actuales if c != concepto]
    equivalente = next((c for c in candidatos if c in actuales and abs(actuales[c] - uvt_tabla) < 1e-9), None)
    return float(en_fecha.get(equivalente, uvt_tabla)) if equivalente else float(uvt_tabla)


# ---------------------------------------------------------------- reglas de categorías de cuentas
def reglas_por_defecto():
    return {cat: {"incluir": list(REGLAS_CATEGORIAS_PUC.get(cat, {}).get("incluir", ())),
                  "excluir": list(REGLAS_CATEGORIAS_PUC.get(cat, {}).get("excluir", ()))}
            for cat in CATEGORY_COLORS}


def _reglas_desde_json(datos):
    """Reglas de fábrica con las categorías guardadas encima (se arma de cero: un archivo a medio leer no deja mezcla)."""
    reglas = reglas_por_defecto()
    for cat in reglas:
        if cat in datos:
            reglas[cat] = {k: [str(p) for p in datos[cat].get(k, [])] for k in ("incluir", "excluir")}
    return reglas


def cargar_reglas():
    return leer_json(RUTAS_CATEGORIAS, _reglas_desde_json, "las categorías de cuentas") or reglas_por_defecto()


def validar_reglas(reglas):
    limpio = {}
    for cat, r in reglas.items():
        incluir = sorted({str(p).strip() for p in r.get("incluir", []) if str(p).strip()})
        excluir = sorted({str(p).strip() for p in r.get("excluir", []) if str(p).strip()})
        malos = [p for p in incluir + excluir if not re.fullmatch(r"\d{1,12}", p)]
        if malos:
            raise ValueError(f"Prefijos inválidos en {cat}: {', '.join(malos)}. Solo se permiten dígitos.")
        repetidos = set(incluir) & set(excluir)
        if repetidos:
            raise ValueError(f"En {cat} hay prefijos en Incluir y Excluir a la vez: {', '.join(sorted(repetidos))}.")
        limpio[cat] = {"incluir": incluir, "excluir": excluir}
    return limpio


def guardar_reglas(reglas):
    return guardar_json(RUTAS_CATEGORIAS, reglas, "las categorías de cuentas")


# ---------------------------------------------------------------- cuentas por concepto de base mínima
def conceptos_por_defecto():
    return {"gasto": dict(CONCEPTO_RETENCION_POR_CUENTA), "retencion": dict(CONCEPTO_POR_CUENTA_RETENCION)}


def _conceptos_desde_json(datos):
    return {k: {str(p): str(c) for p, c in datos.get(k, {}).items()} for k in ("gasto", "retencion")}


def cargar_conceptos():
    return leer_json(RUTAS_CONCEPTOS, _conceptos_desde_json, "los conceptos de retención") or conceptos_por_defecto()


def validar_conceptos(conceptos):
    limpio = {}
    for tipo in ("gasto", "retencion"):
        mapa = {}
        for prefijo, concepto in conceptos.get(tipo, {}).items():
            prefijo = str(prefijo).strip()
            if not re.fullmatch(r"\d{1,12}", prefijo):
                raise ValueError(f"Prefijo inválido: '{prefijo}'. Solo se permiten dígitos.")
            if concepto not in ETIQUETAS_CONCEPTOS:
                raise ValueError(f"Concepto desconocido para {prefijo}: {concepto}.")
            if tipo == "retencion" and concepto == "mixto":
                raise ValueError(f"Una cuenta de retención no puede ser 'Mixto' ({prefijo}).")
            mapa[prefijo] = concepto
        limpio[tipo] = dict(sorted(mapa.items()))
    return limpio


def guardar_conceptos(conceptos):
    return guardar_json(RUTAS_CONCEPTOS, conceptos, "los conceptos de retención")


def concepto_de(codigo, mapa, defecto):
    """Concepto por el prefijo más largo: (concepto, prefijo que decide o '')."""
    codigo = str(codigo).strip()
    coincidencias = [p for p in mapa if codigo.startswith(p)]
    if not coincidencias:
        return defecto, ''
    prefijo = max(coincidencias, key=len)
    return mapa[prefijo], prefijo