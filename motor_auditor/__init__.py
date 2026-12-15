"""motor_auditor: motor de conciliación DIAN vs Contabilidad y auditoría tributaria.

Dos formas de uso:

- Sobre un libro de Excel (lee y escribe en el mismo libro, con respaldo):
    datos = cargar_datos([r"\\\\servidor\\Documentos_auditor", r"C:\\auditor\\datos"])
    formatear_token("libro.xlsx", {"principal": "Token", "contabilidad": "contabilidad", "terceros": "TERCEROS"})
    rec = reconocer_hojas("libro.xlsx")      # qué hoja es cada cosa (CONFIABLE / AMBIGUA / DEBIL / AUSENTE)
    ConciliadorAuditoria("libro.xlsx", columnas=ColumnasAuditoria(iva=[...], base=[...]), datos=datos).ejecutar()

- En memoria, sin archivos:
    resultado = conciliar_dataframes(df_token, df_aud_comp, columnas, datos)
"""
from motor_auditor.conciliacion import (
    ColumnasAuditoria, ConciliadorAuditoria, ResultadoAuditoria, conciliar_dataframes, contar_alertas,
)
from motor_auditor.datos import DatosAuditoria, cargar_datos
from motor_auditor.errores import ColumnaFaltanteError, ErrorSistema, ErrorUsuario, HojaNoEncontradaError
from motor_auditor.excel.io_excel import configurar_respaldos
from motor_auditor.reconocimiento import AMBIGUA, AUSENTE, CONFIABLE, DEBIL, Reconocimiento, reconocer_hojas
from motor_auditor.movimientos import TransformadorMovimientos, transformar_movimientos_df
from motor_auditor.token import FormateadorToken, formatear_token_df
from motor_auditor.version import __version__


def formatear_token(ruta, hojas, progreso=None):
    """Formatea la hoja Token del libro (CONCEPTO, TERCERO, TIPO, BASE, Num.Ext) desde Contabilidad y Terceros."""
    return FormateadorToken(ruta, hojas, progress_callback=progreso).ejecutar()


def transformar_movimientos(ruta, hoja_origen, prefijos_permitidos=None, progreso=None):
    """Escribe la hoja MOVS_AUD del libro a partir de la hoja de movimientos contables 'hoja_origen'."""
    return TransformadorMovimientos(ruta, hoja_origen, prefijos_permitidos, progress_callback=progreso).ejecutar()


__all__ = [
    "AMBIGUA", "AUSENTE", "CONFIABLE", "DEBIL", "Reconocimiento", "reconocer_hojas", "ColumnaFaltanteError", "ColumnasAuditoria", "ConciliadorAuditoria", "DatosAuditoria", "ErrorSistema",
    "ErrorUsuario", "FormateadorToken", "HojaNoEncontradaError", "ResultadoAuditoria", "TransformadorMovimientos",
    "__version__", "cargar_datos", "conciliar_dataframes", "configurar_respaldos", "contar_alertas",
    "formatear_token", "formatear_token_df", "transformar_movimientos", "transformar_movimientos_df",
]
