"""Versión portable: contraseña de acceso y detección por datos\\portable.txt."""
import subprocess
import sys
import tempfile
from pathlib import Path

from tests.base import PruebaBase, RAIZ

from ui.acceso import clave_valida


class TestPortable(PruebaBase):
    def test_clave(self):
        self.assertTrue(clave_valida("1013456346"))
        for clave in ("", "1013456345", " 1013456346", "10134563461"):
            with self.subTest(clave=clave):
                self.assertFalse(clave_valida(clave))

    def test_deteccion_y_rutas(self):
        with tempfile.TemporaryDirectory() as tmp:
            programa = Path(tmp)
            (programa / "datos").mkdir()
            (programa / "datos" / "portable.txt").write_text("x")
            codigo = ("import sys; sys.path.insert(0, r'%s'); from core import config as c; "
                      "print(c.PORTABLE, c.BASE_DIR, c.CARPETA_AUTORRETENEDORES, sep='|')" % RAIZ)
            script = programa / "lanzador.py"
            script.write_text(codigo)
            salida = subprocess.run([sys.executable, str(script)], capture_output=True, text=True).stdout.strip().split("|")
            self.assertEqual(salida[0], "True")
            self.assertEqual(Path(salida[1]).resolve(), (programa / "datos").resolve())
            self.assertEqual(Path(salida[2]).resolve(), (programa / "datos").resolve())
            (programa / "datos" / "portable.txt").unlink()
            salida = subprocess.run([sys.executable, str(script)], capture_output=True, text=True).stdout.strip().split("|")
            self.assertEqual(salida[0], "False")
            self.assertIn("SRV-CONTAB", salida[2])