"""Base común de las pruebas: ruta del proyecto y parámetros de fábrica (no lee la carpeta de red ni la copia local)."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from motor_auditor.constantes import ARCHIVO_TABLA_FABRICA  # noqa: E402
from data import parametros_repo, tabla_retenciones_repo  # noqa: E402
from motor_auditor.excel import io_excel as excel_io  # noqa: E402


class PruebaBase(unittest.TestCase):
    def setUp(self):
        for nombre, valor in (("cargar", parametros_repo.por_defecto),
                              ("cargar_conceptos", parametros_repo.conceptos_por_defecto),
                              ("cargar_reglas", parametros_repo.reglas_por_defecto)):
            parche = mock.patch.object(parametros_repo, nombre, side_effect=valor)
            parche.start()
            self.addCleanup(parche.stop)
        parche = mock.patch.object(tabla_retenciones_repo, "cargar",
                                   side_effect=lambda: tabla_retenciones_repo.desde_excel(ARCHIVO_TABLA_FABRICA))
        parche.start()
        self.addCleanup(parche.stop)
        # Las copias de respaldo del libro van a una carpeta temporal, no a la del usuario
        self.carpeta_respaldos = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.carpeta_respaldos, True)
        parche = mock.patch.object(excel_io, "CARPETA_RESPALDOS", self.carpeta_respaldos)
        parche.start()
        self.addCleanup(parche.stop)