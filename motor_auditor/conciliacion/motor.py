"""Conciliación DIAN vs Contabilidad en dos capas.

- `conciliar_dataframes`: capa pura. Recibe el Token ya formateado y las hojas de auditoría como DataFrames y devuelve
  los resultados en memoria, sin leer ni escribir archivos.
- `ConciliadorAuditoria`: adaptador de Excel. Ubica las hojas, formatea el Token, lee el libro, llama a la capa pura y
  escribe los resultados en el mismo libro (con respaldo, macros y colores del usuario).
"""
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from motor_auditor.comun.dataframes import limpiar_encabezados, quitar_filas_vacias
from motor_auditor.comun.totales import quitar_fila_totales
from motor_auditor.conciliacion import preparacion as prep
from motor_auditor.conciliacion.alertas import (
    SEPARADOR_ALERTAS, alertas_retencion, diccionario_autorretenedores, tipo_alerta,
)
from motor_auditor.conciliacion.emparejamiento import NOVEDAD_CEROS, ResultadoConciliacion, unificar_dian_vs_cont
from motor_auditor.conciliacion.escritura import escribir_resultados
from motor_auditor.constantes import TOKEN_SHEETS
from motor_auditor.datos import FABRICA, SIN_LISTADO, DatosAuditoria
from motor_auditor.errores import ErrorSistema, ErrorUsuario, HojaNoEncontradaError, Reportador, logger
from motor_auditor.reconocimiento import reconocer_hojas, resolver_hojas
from motor_auditor.excel.io_excel import cargar_hoja_encabezado_variable, hojas_de, respaldo_unico
from motor_auditor.token import FormateadorToken

FILTROS_GRUPO = ("Ambos", "Solo Recibidos", "Solo Emitidos")


@dataclass
class ColumnasAuditoria:
    """Columnas (seriales) de AUD-COMP y de la hoja de devoluciones asignadas a cada categoría."""
    iva: list = field(default_factory=list)
    base: list = field(default_factory=list)
    base2: list = field(default_factory=list)
    retefuente: list = field(default_factory=list)
    reteiva: list = field(default_factory=list)
    iva_dc: list = field(default_factory=list)
    base_dc: list = field(default_factory=list)
    base2_dc: list = field(default_factory=list)


@dataclass
class ResultadoAuditoria:
    """Resultado en memoria de una conciliación."""
    conciliacion: ResultadoConciliacion   # DIAN VS CONT y las marcas de cada fila
    resultados_token: pd.DataFrame        # hoja 'Resultados'
    auditoria_token: pd.DataFrame         # hoja 'auditoria' (Token preparado)
    resultados_aud_comp: pd.DataFrame     # columnas a inyectar en AUD-COMP (por posición de fila)
    filas_procesadas: int
    filas_personales: int
    avisos: list = field(default_factory=list)

    @property
    def filas_sin_pareja(self):
        return int(sum(self.conciliacion.incompletas))


def _sin_avisos(_mensaje):
    return None


def conciliar_dataframes(df_token, df_aud_comp, columnas=None, datos=None, df_devoluciones=None,
                         filtro_grupo="Ambos", progreso=None):
    """Concilia el Token (ya formateado: CONCEPTO, TERCERO, TIPO, BASE, Num.Ext) contra AUD-COMP y, si se da, la hoja
    de devoluciones. No toca archivos. progreso(mensaje) recibe los mensajes de avance y avisos."""
    columnas = columnas or ColumnasAuditoria()
    datos = datos or DatosAuditoria.de_fabrica()
    reportar = progreso or _sin_avisos
    if filtro_grupo not in FILTROS_GRUPO:
        raise ErrorUsuario(f"Filtro de grupo inválido: '{filtro_grupo}'. Use uno de: {', '.join(FILTROS_GRUPO)}.")

    df_token = prep.completar_columnas_token(df_token.copy())
    df_token = quitar_filas_vacias(
        df_token, [c for c in ('CONCEPTO', 'TERCERO', 'TIPO', 'BASE', 'Num.Ext') if c in df_token.columns]
    )
    df_aud_comp = prep.limpiar_hoja_auditoria(df_aud_comp)
    if df_devoluciones is not None:
        df_devoluciones = prep.limpiar_hoja_auditoria(df_devoluciones)

    df_auto = datos.autorretenedores
    if df_auto.empty:
        reportar("ATENCIÓN: el listado de autorretenedores no está disponible o está vacío: autorretenedores y "
                 "régimen SIMPLE se validarán como sujetos a retención.")

    reportar("Filtrando registros y mapeando motivos de diferencias...")
    df_token, personales, n_duplicados = prep.marcar_novedades_token(df_token, filtro_grupo)
    reportar(f"Se detectaron {n_duplicados} registros duplicados en Token (excluyendo Personales)")
    mapas_impuestos = prep.mapas_impuestos(df_token)
    df_resultado = prep.construir_resultado(df_token, personales)
    df_auditoria = prep.construir_auditoria(df_token)

    reportar("Procesando hoja de auditoría de comprobantes...")
    df_res_auditoria = prep.procesar_seriales(df_aud_comp, columnas.iva, columnas.base, columnas.base2,
                                              mapas_impuestos)
    if not columnas.retefuente:
        reportar("Sin columnas de retefuente marcadas: se omite la validación de retención en la fuente.")
    if not columnas.reteiva:
        reportar("Sin columnas de reteIVA marcadas: se omite la validación de reteIVA.")
    reportar("Validando retención en la fuente vs. autorretenedores...")
    reportar(f"  Tabla de retenciones: {len(datos.tabla_retenciones)} concepto(s) revisado(s)"
             if datos.tabla_retenciones else "  Tabla de retenciones no disponible: no se revisan retenciones.")
    ret = alertas_retencion(df_aud_comp, columnas.base, columnas.iva, columnas.retefuente, columnas.reteiva,
                            diccionario_autorretenedores(df_auto), datos)
    avisos = list(ret.attrs.get('avisos', []))
    for aviso in avisos:
        reportar(f"  {aviso}")
    df_res_auditoria[ret.columns] = ret

    reportar("Unificando y conciliando DIAN vs Contabilidad...")
    res = unificar_dian_vs_cont(
        df_auditoria, df_aud_comp, df_res_auditoria, df_auto, df_aud_dc=df_devoluciones,
        seriales_iva_dc=columnas.iva_dc, seriales_base_dc=columnas.base_dc, seriales_base2_dc=columnas.base2_dc,
        mapa_otros_imp=mapas_impuestos,
    )
    n_ceros = int(res.df_completo['Novedad'].astype(str).str.contains(NOVEDAD_CEROS, regex=False).sum())
    if n_ceros:
        aviso = (f"ATENCIÓN: {n_ceros} registro(s) con Num.Ext de ceros de relleno quedan fuera del cruce; "
                 f"revíselos en 'DIAN VS CONT' (novedad '{NOVEDAD_CEROS}').")
        avisos.append(aviso)
        reportar(aviso)
    reportar("Alertas tributarias detectadas:")
    for texto, cantidad in contar_alertas(res.df_completo['Alertas']).items():
        reportar(f"  Alerta - {texto}: {cantidad}")

    return ResultadoAuditoria(
        conciliacion=res, resultados_token=df_resultado,
        auditoria_token=df_auditoria.drop(columns=['Novedad'], errors='ignore'),
        resultados_aud_comp=df_res_auditoria, filas_procesadas=len(df_token),
        filas_personales=int(personales.sum()), avisos=avisos,
    )


def contar_alertas(alertas):
    """{tipo de alerta: cantidad} de una columna de alertas (varias por fila, separadas con ' / ')."""
    textos = alertas[alertas != ''].str.split(SEPARADOR_ALERTAS).explode()
    return textos.map(lambda t: tipo_alerta(t) or t.split(':')[0]).value_counts().to_dict()


class ConciliadorAuditoria(Reportador):
    """Conciliación completa sobre un libro de Excel: escribe 'DIAN VS CONT', 'Resultados', 'auditoria' y las columnas
    de resultados en AUD-COMP (y devoluciones) del mismo libro.

    sheet_names: {'principal', 'contabilidad', 'terceros', 'aud_comp', 'Aud_dc'} -> nombre de hoja. Las del Token se
    ubican solas si no se indican o no existen. Con None, todas se reconocen en el libro (motor_auditor.reconocimiento):
    Token y AUD-COMP deben reconocerse con seguridad (si no, ErrorUsuario con las alternativas); Contabilidad,
    Terceros y devoluciones se usan solo si se reconocen con seguridad."""

    def __init__(self, file_path, sheet_names=None, columnas=None, datos=None, filtro_grupo="Ambos",
                 progress_callback=None):
        self.file_path = Path(file_path)
        self.sheet_names = dict(sheet_names) if sheet_names is not None else None
        self.columnas = columnas or ColumnasAuditoria()
        self.datos = datos or DatosAuditoria.de_fabrica()
        self.filtro_grupo = filtro_grupo
        self.progress_callback = progress_callback

    def _validar_archivo(self):
        if not self.file_path.exists():
            raise ErrorUsuario(f"El archivo no existe: {self.file_path}")
        try:
            hojas = hojas_de(self.file_path)
        except Exception as e:
            raise ErrorSistema(f"No se pudo abrir el archivo Excel: {e}") from e
        if self.sheet_names is None:
            self._reportar("Reconociendo las hojas del libro...")
            rec = reconocer_hojas(self.file_path, tipos=('principal', 'contabilidad', 'terceros', 'aud_comp', 'Aud_dc'))
            self.sheet_names = {**dict.fromkeys(rec.resultados, ''), **rec.hojas(),
                                **rec.exigir(['principal', 'aud_comp'])}
        self._reportar("Ubicando las hojas Token, Contabilidad y Terceros en el libro...")
        self.sheet_names, mensajes = resolver_hojas(self.file_path, self.sheet_names)
        for mensaje in mensajes:
            self._reportar(mensaje)
        for clave, etiqueta in (('principal', 'Token'), ('aud_comp', 'auditoría de comprobantes (AUD-COMP)')):
            nombre = self.sheet_names.get(clave)
            if not nombre:
                raise ErrorUsuario(f"No se indicó la hoja de {etiqueta}.")
            if nombre not in hojas:
                raise HojaNoEncontradaError(nombre, hojas)
        return hojas

    def _cargar_token(self):
        try:
            df = quitar_fila_totales(pd.read_excel(self.file_path, sheet_name=self.sheet_names['principal']))
            ultimo = df.dropna(how='all').index.max()
            if pd.notna(ultimo):
                df = df.loc[:ultimo].copy()
            return limpiar_encabezados(df)
        except Exception as e:
            raise ErrorSistema(f"Error leyendo la hoja principal: {e}") from e

    def _asegurar_token_formateado(self):
        """Formatea SIEMPRE el Token con la Contabilidad/Terceros actuales, también en re-procesos de auditorías ya
        hechas: nunca se reutilizan CONCEPTO, TERCERO, BASE ni Num.Ext de una ejecución anterior."""
        self._reportar("Formateando el Token con los datos actuales de Contabilidad y Terceros...")
        FormateadorToken(
            self.file_path, {k: self.sheet_names.get(k) for k in TOKEN_SHEETS}, progress_callback=self.progress_callback,
            hojas_resueltas=True,
        ).ejecutar()

    def _cargar_auditoria(self, nombre):
        return limpiar_encabezados(cargar_hoja_encabezado_variable(self.file_path, nombre))

    def _cargar_devoluciones(self, nombre, hojas):
        if not nombre or nombre not in hojas:
            return None
        try:
            return self._cargar_auditoria(nombre)
        except Exception as e:
            logger.warning(f"No se pudo leer la hoja de auditoría de devoluciones '{nombre}': {e}")
            self._reportar(f"ATENCIÓN: no se pudo leer la hoja de devoluciones '{nombre}' ({e}): se concilia sin ella.")
            return None

    def _reportar_origenes(self):
        origen = self.datos.origenes.get('autorretenedores', '')
        if origen and origen not in (FABRICA, SIN_LISTADO) and not self.datos.autorretenedores.empty:
            self._reportar(f"Listado de autorretenedores: {origen} ({len(self.datos.autorretenedores)} terceros).")

    def ejecutar(self):
        # Un solo respaldo por ejecución: el del libro original, antes del primer guardado (formateo del Token)
        with respaldo_unico():
            return self._ejecutar()

    def _ejecutar(self):
        hojas = self._validar_archivo()
        self._asegurar_token_formateado()

        self._reportar("Cargando hoja de Token procesado...")
        df_token = self._cargar_token()
        self._reportar("Cargando hoja de auditoría de comprobantes...")
        df_aud_comp = self._cargar_auditoria(self.sheet_names['aud_comp'])
        nombre_dc = self.sheet_names.get('Aud_dc')
        df_aud_dc = self._cargar_devoluciones(nombre_dc, hojas)
        self._reportar_origenes()

        resultado = conciliar_dataframes(df_token, df_aud_comp, self.columnas, self.datos, df_aud_dc,
                                         self.filtro_grupo, progreso=self._reportar)

        self._reportar("Escribiendo resultados en el archivo Excel...")
        escribir_resultados(
            self.file_path, self.sheet_names, nombre_dc, resultado.resultados_token, resultado.auditoria_token,
            resultado.resultados_aud_comp, self.datos.autorretenedores, resultado.conciliacion,
        )
        self._reportar("Proceso completado con éxito.")
        return resultado
