"""Regresión de la app: leer el listado de autorretenedores nunca crea el archivo en el servidor (diciembre 2026).
Las demás regresiones de las fallas críticas están en las pruebas de la librería motor_auditor."""
import json
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from tests.base import PruebaBase

from data.autorretenedores_repo import GestorAutorretenedores


class TestListadoNoSeEscribeAlLeer(PruebaBase):
    def setUp(self):
        super().setUp()
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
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
