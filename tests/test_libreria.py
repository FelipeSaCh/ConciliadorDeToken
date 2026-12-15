"""API pública de motor_auditor: capa pura (sin archivos), carga de datos por carpetas y aislamiento de la app."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

from tests.base import RAIZ, PruebaBase
from tests.libro_prueba import AUD_COMP, CONTABILIDAD, FACTURAS, SERIALES, crear_libro

import motor_auditor
from motor_auditor import ColumnasAuditoria, DatosAuditoria, cargar_datos, conciliar_dataframes, formatear_token_df
from motor_auditor.datos import FABRICA, SIN_LISTADO

LISTADO = pd.DataFrame([{"NIT": "860001942", "COMENTARIO": "AUTORRETENEDORES"}])
COLUMNAS = ColumnasAuditoria(iva=[SERIALES["iva"]], base=[SERIALES["base"]], retefuente=[SERIALES["ret"]])


def hojas_en_memoria():
    token = pd.DataFrame([{"Tipo de documento": "Factura electrónica", "Folio": folio, "Prefijo": pref,
                           "Fecha Emisión": "2026-09-01", "NIT Emisor": nit, "Nombre Emisor": nombre,
                           "NIT Receptor": "901999888", "IVA": iva, "Total": total, "Estado": "Aprobado",
                           "Grupo": "Recibido"} for folio, pref, nit, nombre, iva, total in FACTURAS])
    conta = pd.DataFrame([{"NIT": n, "TIPO": t, "DETALLE": d} for n, t, d in CONTABILIDAD])
    terceros = pd.DataFrame({"NIT": ["800111222", "860001942"]})
    aud = pd.DataFrame([{"Tipo": "FC1", "Número": num, "Num.Ext": ne, "Fecha": "2026-09-03", "Nit/C.C.": nit,
                         "Tercero": ter, "Detalle": "COMPRA", SERIALES["base"]: b, SERIALES["iva"]: i,
                         SERIALES["ret"]: r} for num, ne, nit, ter, b, i, r in AUD_COMP])
    return token, conta, terceros, aud


class TestCapaPura(PruebaBase):
    def test_formatear_y_conciliar_en_memoria(self):
        token, conta, terceros, aud = hojas_en_memoria()
        formateado, personales, _ = formatear_token_df(token, conta, terceros)
        self.assertEqual(formateado.loc[formateado["Num.Ext"] == "FE100", "CONCEPTO"].iat[0], "GASTO PAPELERIA")
        self.assertEqual(int(personales.sum()), 0)

        mensajes = []
        res = conciliar_dataframes(formateado, aud, COLUMNAS, DatosAuditoria.de_fabrica(LISTADO), progreso=mensajes.append)
        dvc = res.conciliacion.df_dian_vs_cont
        self.assertEqual(set(dvc.loc[dvc["Novedad"] == "", "Num.Ext"]), {"FE100", "FV200", "AB300"})
        self.assertIn("DIAN - Sin Pareja en Contabilidad", dvc.loc[dvc["Num.Ext"] == "XX400", "Novedad"].iat[0])
        self.assertEqual(len(res.resultados_aud_comp), len(aud))
        self.assertTrue(any("Alertas tributarias" in m for m in mensajes))

    def test_misma_conciliacion_que_sobre_el_libro(self):
        carpeta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, carpeta, True)
        ruta = crear_libro(carpeta / "libro.xlsx")
        en_libro = motor_auditor.ConciliadorAuditoria(
            ruta, {"principal": "Token", "contabilidad": "contabilidad", "terceros": "TERCEROS", "aud_comp": "AUD-COMP"},
            columnas=COLUMNAS, datos=DatosAuditoria.de_fabrica(LISTADO)).ejecutar()
        token, conta, terceros, aud = hojas_en_memoria()
        en_memoria = conciliar_dataframes(formatear_token_df(token, conta, terceros)[0], aud, COLUMNAS,
                                          DatosAuditoria.de_fabrica(LISTADO))
        clave = ["Num.Ext", "Novedad", "Alertas"]
        ordenar = lambda df: df[clave].astype(str).sort_values(clave).reset_index(drop=True)  # noqa: E731
        pd.testing.assert_frame_equal(ordenar(en_libro.conciliacion.df_dian_vs_cont),
                                      ordenar(en_memoria.conciliacion.df_dian_vs_cont))

    def test_filtro_invalido(self):
        token, conta, terceros, aud = hojas_en_memoria()
        with self.assertRaises(motor_auditor.ErrorUsuario):
            conciliar_dataframes(formatear_token_df(token, conta, terceros)[0], aud, filtro_grupo="Todos")


class TestCargarDatos(PruebaBase):
    def setUp(self):
        super().setUp()
        self.servidor, self.local = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        for c in (self.servidor, self.local):
            self.addCleanup(shutil.rmtree, c, True)

    def test_sin_carpetas_usa_fabrica(self):
        datos = cargar_datos([])
        self.assertEqual(datos.origenes["parametros"], FABRICA)
        self.assertEqual(datos.origenes["autorretenedores"], SIN_LISTADO)
        self.assertTrue(datos.tabla_retenciones, "la tabla de fábrica viene con la librería")

    def test_cada_archivo_de_la_primera_carpeta_que_lo_tenga(self):
        (self.local / "parametros_tributarios.json").write_text(json.dumps(
            {"uvt": {"2026": 1}, "bases": [{"desde": "2020-01-01", "compras": 1}]}), encoding="utf-8")
        (self.servidor / "autorretenedores.json").write_text(json.dumps([{"NIT": "1", "COMENTARIO": "X"}]),
                                                             encoding="utf-8")
        (self.local / "autorretenedores.json").write_text(json.dumps([{"NIT": "2", "COMENTARIO": "Y"}]),
                                                          encoding="utf-8")
        datos = cargar_datos([self.servidor, self.local])
        self.assertEqual(datos.parametros["uvt"], {2026: 1.0})
        self.assertEqual(datos.origenes["parametros"], str(self.local / "parametros_tributarios.json"))
        self.assertEqual(datos.autorretenedores["NIT"].tolist(), ["1"])
        self.assertEqual(datos.origenes["reglas_categorias"], FABRICA)

    def test_archivo_danado_pasa_al_siguiente_y_no_escribe(self):
        (self.servidor / "autorretenedores.json").write_text("{dañado", encoding="utf-8")
        (self.local / "autorretenedores.json").write_text(json.dumps([{"NIT": "2"}]), encoding="utf-8")
        datos = cargar_datos([self.servidor, self.local])
        self.assertEqual(datos.autorretenedores["NIT"].tolist(), ["2"])
        self.assertEqual((self.servidor / "autorretenedores.json").read_text(encoding="utf-8"), "{dañado")


class TestAislamiento(PruebaBase):
    def test_importar_la_libreria_no_carga_la_app_ni_crea_carpetas(self):
        codigo = ("import sys, motor_auditor; "
                  "print([m for m in ('core', 'data', 'ui', 'version') if m in sys.modules])")
        salida = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, capture_output=True, text=True, check=True)
        self.assertEqual(salida.stdout.strip(), "[]")
