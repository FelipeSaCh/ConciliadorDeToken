"""Regresiones de las fallas críticas corregidas antes de extraer el motor como librería (diciembre 2026)."""
import json
import tempfile
import time
from pathlib import Path
from unittest import mock

import pandas as pd
from openpyxl import Workbook

from tests.base import PruebaBase

from core.config import IMPUESTOS_ADICIONALES, ORDEN
from data.autorretenedores_repo import GestorAutorretenedores
from motor_auditor.conciliacion import escritura, preparacion as prep
from motor_auditor.conciliacion.alertas import a_fecha
from motor_auditor.conciliacion.emparejamiento import NOVEDAD_CEROS, unificar_dian_vs_cont
from motor_auditor.movimientos import TransformadorMovimientos
from motor_auditor.excel import io_excel as excel_io
from motor_auditor.comun.archivos import respaldar
from motor_auditor.comun.dataframes import a_numero, sumar_columnas


def token(filas):
    """filas: [(num_ext, nit_emisor, base)] -> hoja 'auditoria' (DIAN) como la arma el motor."""
    df = pd.DataFrame([{**{c: '' for c in ORDEN}, 'Num.Ext': n, 'NIT Emisor': nit, 'NIT Receptor': '900000001',
                        'Nombre Emisor': f'EMISOR {nit}', 'BASE': base, 'IVA': 0, 'Tipo de documento': 'Factura'}
                       for n, nit, base in filas])
    df['Novedad'] = ''
    for col in IMPUESTOS_ADICIONALES:
        df[col] = 0
    return df


def aud_comp(filas):
    """filas: [(num_ext, nit, base)] -> AUD-COMP leída y su resultado de seriales."""
    df = pd.DataFrame([{'Tipo': 'FC1', 'Número': i + 1, 'Num.Ext': n, 'Fecha': '2026-09-10', 'Nit/C.C.': nit,
                        'Tercero': f'TERCERO {nit}', 'DETALLE': 'compra', '143505': base}
                       for i, (n, nit, base) in enumerate(filas)])
    if df.empty:
        df = pd.DataFrame(columns=['Tipo', 'Número', 'Num.Ext', 'Fecha', 'Nit/C.C.', 'Tercero', 'DETALLE', '143505'])
    return df, prep.procesar_seriales(df, [], ['143505'], [])


def conciliar(dian, cont):
    df_aud, df_res = aud_comp(cont)
    return unificar_dian_vs_cont(token(dian), df_aud, df_res, pd.DataFrame(columns=['NIT', 'COMENTARIO'])).df_completo


def novedad(df, num, prioridad):
    return df.loc[(df['Num.Ext'] == num) & (df['Prioridad_Fila'] == prioridad), 'Novedad'].tolist()


class TestParejaExigeDianYContabilidad(PruebaBase):
    def test_dos_facturas_dian_con_el_mismo_folio_no_son_pareja(self):
        df = conciliar([('100', '111', 1000), ('100', '222', 2000)], [])
        self.assertEqual(novedad(df, '100', prep.PRIORIDAD_DIAN), ['DIAN - Sin Pareja en Contabilidad'] * 2)

    def test_dos_registros_contables_con_el_mismo_folio_no_son_pareja(self):
        df = conciliar([], [('200', '111', 1000), ('200', '222', 2000)])
        self.assertEqual(novedad(df, '200', prep.PRIORIDAD_CONT), ['CONT - Sin Pareja en DIAN'] * 2)

    def test_dian_y_contabilidad_siguen_siendo_pareja(self):
        df = conciliar([('300', '111', 1000)], [('300', '111', 1000)])
        self.assertTrue((df.loc[df['Num.Ext'] == '300', 'Conteo_Pareja'] == 2).all())
        self.assertEqual(novedad(df, '300', prep.PRIORIDAD_DIAN), [''])


class TestFolioDeCeros(PruebaBase):
    def test_queda_visible_con_novedad(self):
        df = conciliar([('FE0000000000', '111', 1000)], [])
        filas = df[df['Num.Ext'] == 'FE0000000000']
        self.assertEqual(len(filas), 1, "la fila ya no se elimina en silencio")
        self.assertIn(NOVEDAD_CEROS, filas['Novedad'].iloc[0])


class TestFechasEnEspanol(PruebaBase):
    def test_abreviaturas_de_movs_aud(self):
        fechas = a_fecha(pd.Series(['Ene-05-2025', 'Abr-10-2025', 'Ago-01-2025', 'Dic-31-2025', 'Mar-03-2025']))
        self.assertEqual([f.strftime('%Y-%m-%d') for f in fechas],
                         ['2025-01-05', '2025-04-10', '2025-08-01', '2025-12-31', '2025-03-03'])

    def test_iso_y_dia_primero_sin_cambios(self):
        fechas = a_fecha(pd.Series(['2025-09-10', '10/09/2025']))
        self.assertEqual([f.strftime('%Y-%m-%d') for f in fechas], ['2025-09-10', '2025-09-10'])

    def test_movs_aud_sin_fecha_no_escribe_na(self):
        df = pd.DataFrame({'Año': pd.array([2025, None], dtype='Int64'), 'Mes': pd.array([1, None], dtype='Int64'),
                           'Dia': pd.array([5, None], dtype='Int64')})
        TransformadorMovimientos._consolidar_fecha(df)
        self.assertEqual(df['Fecha'].tolist(), ['Ene-05-2025', ''])


class TestListadoNoSeEscribeAlLeer(PruebaBase):
    def setUp(self):
        super().setUp()
        self.dir = Path(tempfile.mkdtemp())
        for nombre, valor in (("CARPETA_DATOS", self.dir), ("ARCHIVO_DATOS", self.dir / "autorretenedores.json"),
                              ("COPIA_LOCAL", self.dir / "copia.json")):
            parche = mock.patch.object(GestorAutorretenedores, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)

    def test_archivo_ausente_no_se_crea_y_se_usa_la_copia(self):
        GestorAutorretenedores.COPIA_LOCAL.write_text(json.dumps([{"NIT": "860001942", "COMENTARIO": "AUTO"}]),
                                                      encoding="utf-8")
        df = GestorAutorretenedores.como_dataframe()
        self.assertFalse(GestorAutorretenedores.ARCHIVO_DATOS.exists(), "una lectura no debe crear el listado")
        self.assertEqual(df["NIT"].tolist(), ["860001942"])
        self.assertTrue(df.attrs["origen"].startswith("copia local"))


class TestInyeccionDeColumnas(PruebaBase):
    def _libro(self, encabezado):
        wb = Workbook()
        ws = wb.active
        ws.title = "AUD"
        ws.append(encabezado)
        ws.append(["FC1", "1", "2026-09-10", "111", "TERCERO A", "compra", "nota", 1000])
        return wb

    def test_columnas_despues_de_detalle_aunque_haya_otra_con_detalle(self):
        wb = self._libro(["Tipo", "Número", "Fecha", "Nit/C.C.", "Tercero", "DETALLE", "DETALLE ADICIONAL", "143505"])
        escritura.inyectar_columnas(wb, "AUD", pd.DataFrame([{"BASE": 1000, "ALERTA": ""}]), {})
        ws = wb["AUD"]
        self.assertEqual(ws.cell(row=1, column=7).value, escritura.COLUMNAS_INYECTADAS[0][0])
        self.assertEqual(ws.cell(row=1, column=7 + len(escritura.COLUMNAS_INYECTADAS)).value, "DETALLE ADICIONAL")

    def test_sin_encabezado_es_error_y_no_exito_silencioso(self):
        wb = self._libro(["Tipo", "Número", "Fecha", "Nit/C.C.", "Tercero", "Concepto", "Nota", "143505"])
        with self.assertRaises(escritura.ErrorUsuario):
            escritura.inyectar_columnas(wb, "AUD", pd.DataFrame([{"BASE": 1000, "ALERTA": ""}]), {})


class TestImpuestosAdicionalesPorTercero(PruebaBase):
    def _token(self, filas):
        df = pd.DataFrame([{'Num.Ext': n, 'NIT Emisor': nit, 'NIT Receptor': '900000001',
                            'OTROS IMPUESTOS': v, 'RETENCIONES': 0} for n, nit, v in filas])
        return prep.mapas_impuestos(df)

    def _cont(self, mapas, filas):
        df = pd.DataFrame([{'Num.Ext': n, 'Nit/C.C.': nit, '143505': 1} for n, nit in filas])
        return prep.procesar_seriales(df, [], ['143505'], [], mapas)['OTROS IMPUESTOS'].tolist()

    def test_mismo_folio_de_terceros_distintos_no_se_suma(self):
        mapas = self._token([('10', '111', 100), ('10', '222', 300)])
        self.assertEqual(self._cont(mapas, [('10', '111'), ('10', '222')]), [100, 300])

    def test_factura_repetida_cuenta_una_vez(self):
        mapas = self._token([('10', '111', 100), ('10', '111', 100)])
        self.assertEqual(self._cont(mapas, [('10', '111')]), [100])

    def test_registro_sin_nit_usa_el_folio_si_es_de_un_solo_tercero(self):
        mapas = self._token([('10', '111', 100), ('20', '111', 50), ('20', '222', 70)])
        self.assertEqual(self._cont(mapas, [('10', ''), ('20', '')]), [100, 0])


class TestRespaldos(PruebaBase):
    def test_dos_copias_en_el_mismo_segundo_no_se_pisan(self):
        origen = Path(tempfile.mkdtemp()) / "libro.xlsx"
        origen.write_bytes(b"original")
        carpeta = origen.parent / "respaldos"
        primera = respaldar(origen, carpeta)
        origen.write_bytes(b"intermedio")
        segunda = respaldar(origen, carpeta)
        self.assertNotEqual(primera, segunda)
        self.assertEqual(primera.read_bytes(), b"original")

    def test_un_solo_respaldo_por_ejecucion(self):
        origen = Path(tempfile.mkdtemp()) / "libro.xlsx"
        origen.write_bytes(b"original")
        with excel_io.respaldo_unico():
            excel_io.respaldar_libro(origen)
            origen.write_bytes(b"intermedio")
            excel_io.respaldar_libro(origen)
        copias = list(self.carpeta_respaldos.iterdir())
        self.assertEqual(len(copias), 1)
        self.assertEqual(copias[0].read_bytes(), b"original")

    def test_conserva_las_mas_recientes(self):
        origen = Path(tempfile.mkdtemp()) / "libro.xlsx"
        carpeta = origen.parent / "respaldos"
        for i in range(4):
            origen.write_bytes(str(i).encode())
            respaldar(origen, carpeta, conservar=2)
            time.sleep(0.01)
        self.assertEqual(sorted(p.read_bytes() for p in carpeta.iterdir()), [b"2", b"3"])


class TestDineroEnFormatoLocal(PruebaBase):
    def test_formatos(self):
        serie = pd.Series(['1.234.567,89', '$ 500.000', '(1.000)', 1500, None, ''])
        self.assertEqual(a_numero(serie).tolist(), [1234567.89, 500000.0, -1000.0, 1500.0, 0.0, 0.0])

    def test_decimales_con_punto(self):
        self.assertEqual(a_numero(pd.Series(['1234.5', '10'])).tolist(), [1234.5, 10.0])

    def test_sumar_columnas(self):
        df = pd.DataFrame({'a': ['1.000,50', '2'], 'b': [1, '3']})
        self.assertEqual(sumar_columnas(df, ['a', 'b']).tolist(), [1001.5, 5.0])


class TestFilasFantasmaConColumnaAVacia(PruebaBase):
    def test_lectura_y_escritura_coinciden(self):
        import os
        from motor_auditor.excel.io_excel import cargar_hoja_encabezado_variable
        ruta = os.path.join(tempfile.mkdtemp(), "libro.xlsx")
        wb = Workbook()
        ws = wb.active
        ws.title = "AUD"
        ws.append([None, "Tipo", "Número", "Fecha", "Nit/C.C.", "Tercero", "DETALLE", "143505"])
        ws.append([None, "FC1", "1", "2026-09-10", "111", "TERCERO A", "compra", 1000])
        ws.append([None, None, None, None, None, None, "nota suelta", None])  # solo G: fantasma para pandas
        wb.save(ruta)
        df = prep.limpiar_hoja_auditoria(cargar_hoja_encabezado_variable(ruta, "AUD"))
        self.assertEqual(len(df), 1)
        escritura.inyectar_columnas(wb, "AUD", pd.DataFrame([{"BASE": 1000, "ALERTA": ""}]), {})  # no debe fallar


class TestLecturaUnicaDeFechas(PruebaBase):
    def test_seriales_fechas_reales_y_texto(self):
        from datetime import datetime
        from motor_auditor.comun.fechas import a_fecha as leer
        fechas = leer(pd.Series([45000, datetime(2025, 9, 10), '2025-09-10 08:00:00', '10/09/2025', None, 'x']))
        self.assertEqual([f.strftime('%Y-%m-%d') if pd.notna(f) else None for f in fechas],
                         ['2023-03-15', '2025-09-10', '2025-09-10', '2025-09-10', None, None])
