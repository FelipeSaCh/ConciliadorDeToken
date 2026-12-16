"""Protección de los datos compartidos de la app (revisión de diciembre de 2026, fase 2). La protección del libro
del usuario se prueba en la librería motor_auditor."""
import json
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from tests.base import PruebaBase

from data.autorretenedores_repo import GestorAutorretenedores


class TestAutorretenedores(PruebaBase):
    """Repositorio real del listado (las conciliaciones lo simulan), en una carpeta temporal y no en la de red."""

    def setUp(self):
        super().setUp()
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.srv = self.dir / "srv"
        self.srv.mkdir()
        for nombre, valor in (("CARPETA_DATOS", self.srv), ("ARCHIVO_DATOS", self.srv / "autorretenedores.json"),
                              ("COPIA_LOCAL", self.dir / "copia.json")):
            parche = mock.patch.object(GestorAutorretenedores, nombre, valor)
            parche.start()
            self.addCleanup(parche.stop)
        GestorAutorretenedores.ARCHIVO_DATOS.write_text(json.dumps([{"NIT": "860001942", "COMENTARIO": "AUTORRET"}]),
                                                        encoding="utf-8")

    def test_sin_red_usa_la_copia_local(self):
        self.assertEqual(GestorAutorretenedores.como_dataframe().attrs["origen"], "")
        shutil.rmtree(self.srv)
        df = GestorAutorretenedores.como_dataframe()
        self.assertEqual(df["NIT"].tolist(), ["860001942"])
        self.assertTrue(df.attrs["origen"].startswith("copia local"))

    def test_listado_con_formato_invalido(self):
        GestorAutorretenedores.ARCHIVO_DATOS.write_text(json.dumps({"no": "lista"}), encoding="utf-8")
        with self.assertRaises(ValueError):
            GestorAutorretenedores._cargar_datos()
