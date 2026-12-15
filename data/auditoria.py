"""Datos de la app para el motor: parámetros, reglas, conceptos y tabla (servidor > copia local > fábrica) y el
listado de autorretenedores (servidor > copia local), con el origen de cada uno para informarlo en la consola."""
from data import parametros_repo, tabla_retenciones_repo
from data.autorretenedores_repo import GestorAutorretenedores
from motor_auditor.datos import SIN_LISTADO, DatosAuditoria


def datos_auditoria():
    listado = GestorAutorretenedores.como_dataframe()
    origen = listado.attrs.get('origen', '')
    if not origen:
        origen = str(GestorAutorretenedores.ARCHIVO_DATOS)
    elif origen == 'sin listado':
        origen = SIN_LISTADO
    return DatosAuditoria(
        parametros=parametros_repo.cargar(), reglas_categorias=parametros_repo.cargar_reglas(),
        conceptos=parametros_repo.cargar_conceptos(), tabla_retenciones=tabla_retenciones_repo.cargar(),
        autorretenedores=listado, origenes={'autorretenedores': origen},
    )
