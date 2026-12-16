"""La app sobre la librería motor_auditor: datos compartidos de la app (data/auditoria.py) y conciliación completa."""
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import pandas as pd
from openpyxl import load_workbook

from tests.base import PruebaBase
from tests.libro_prueba import HOJAS, SERIALES, crear_libro

from data.auditoria import datos_auditoria
from data.autorretenedores_repo import GestorAutorretenedores
from motor_auditor import ColumnasAuditoria, ConciliadorAuditoria, FormateadorToken
from motor_auditor.datos import SIN_LISTADO


def listado(origen):
    df = pd.DataFrame([{"NIT": "860001942", "COMENTARIO": "AUTORRETENEDORES"}])
    df.attrs["origen"] = origen
    return df


class TestDatosDeLaApp(PruebaBase):
    def test_origen_del_listado(self):
        for origen, esperado in (("", str(GestorAutorretenedores.ARCHIVO_DATOS)), ("copia local", "copia local"),
                                 ("sin listado", SIN_LISTADO)):
            with mock.patch.object(GestorAutorretenedores, "como_dataframe", return_value=listado(origen)):
                self.assertEqual(datos_auditoria().origenes["autorretenedores"], esperado)

    def test_conciliacion_completa_con_los_datos_de_la_app(self):
        carpeta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, carpeta, True)
        ruta = crear_libro(carpeta / "libro.xlsx")
        with mock.patch.object(GestorAutorretenedores, "como_dataframe", return_value=listado("")):
            datos = datos_auditoria()
        FormateadorToken(ruta, HOJAS).ejecutar()
        columnas = ColumnasAuditoria(iva=[SERIALES["iva"]], base=[SERIALES["base"]], retefuente=[SERIALES["ret"]])
        for _ in range(2):  # re-proceso: mismo resultado, sin columnas duplicadas
            resultado = ConciliadorAuditoria(ruta, HOJAS, columnas=columnas, datos=datos).ejecutar()
        self.assertEqual(resultado.filas_procesadas, 4)
        encabezados = [c.value for c in load_workbook(ruta, read_only=True)["AUD-COMP"][1]]
        self.assertEqual(len(encabezados), len(set(encabezados)))
        self.assertTrue(list(self.carpeta_respaldos.iterdir()), "los respaldos van a la carpeta de la app")
