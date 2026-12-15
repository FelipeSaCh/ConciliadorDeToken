"""Protección del libro del usuario y de los datos compartidos (revisión de diciembre de 2026, fase 2)."""
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from unittest import mock

import pandas as pd
from openpyxl import load_workbook

from tests.base import PruebaBase
from tests.libro_prueba import crear_libro
from tests.test_reproceso import PruebaLibro

from core.errors import ErrorUsuario
from motor_auditor.datos import almacen
from data.autorretenedores_repo import GestorAutorretenedores
from motor_auditor.comun.archivos import ArchivoOcupadoError, bloqueo, escritura_atomica, respaldar


class TestLibro(PruebaLibro):
    def test_resultados_de_formulas_y_respaldo(self):
        ruta = crear_libro(self.dir / "libro.xlsx")
        self.conciliar(ruta)
        # La fila de TOTALES de AUD-COMP es una fórmula SUBTOTAL: su resultado debe quedar guardado en el archivo
        aud = pd.read_excel(ruta, sheet_name="AUD-COMP", header=None)
        totales = aud[aud.iloc[:, 0].astype(str).str.strip().str.upper() == "TOTALES"]
        self.assertEqual(len(totales), 1)
        self.assertTrue(pd.to_numeric(totales.iloc[0], errors="coerce").notna().any())
        # Cada guardado deja una copia del libro anterior en la carpeta de respaldos
        self.assertTrue(list(self.carpeta_respaldos.glob("libro_*.xlsx")))

    def test_filas_desalineadas_no_se_escriben(self):
        ruta = crear_libro(self.dir / "libro.xlsx")
        wb = load_workbook(ruta)
        ws = wb["AUD-COMP"]
        ws.insert_rows(1)
        ws["A1"] = "DETALLE DE COMPROBANTES"  # título encima del encabezado: la escritura lo tomaría como encabezado
        wb.save(ruta)
        antes = (ruta.read_bytes(), load_workbook(ruta).sheetnames)
        with self.assertRaises(ErrorUsuario) as ctx:
            self.conciliar(ruta)
        self.assertIn("No se pudieron alinear", str(ctx.exception))
        self.assertNotIn("DIAN VS CONT", load_workbook(ruta).sheetnames)
        self.assertEqual(load_workbook(ruta).sheetnames, antes[1])


class TestArchivos(PruebaLibro):
    def test_escritura_atomica_no_toca_el_destino_si_falla(self):
        destino = self.dir / "datos.json"
        destino.write_text("original", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            with escritura_atomica(destino) as tmp:
                tmp.write_text("a medias", encoding="utf-8")
                raise RuntimeError("falla")
        self.assertEqual(destino.read_text(encoding="utf-8"), "original")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["datos.json"])

    def test_bloqueo_entre_usuarios(self):
        ruta = self.dir / "datos.json"
        with bloqueo(ruta):
            with self.assertRaises(ArchivoOcupadoError):
                with bloqueo(ruta, espera=0.3):
                    pass
        with bloqueo(ruta, espera=0.3):  # liberado
            pass

    def test_bloqueo_abandonado_se_reemplaza(self):
        ruta = self.dir / "datos.json"
        lock = Path(f"{ruta}.lock")
        lock.write_text("otro equipo", encoding="utf-8")
        viejo = time.time() - 3600
        os.utime(lock, (viejo, viejo))
        with bloqueo(ruta, espera=0.3, vencimiento=60):
            pass
        self.assertFalse(lock.exists())

    def test_respaldos_conserva_los_ultimos(self):
        origen = self.dir / "libro [v1].xlsx"
        origen.write_bytes(b"x")
        carpeta = self.dir / "respaldos"
        carpeta.mkdir()
        for i in range(4):
            (carpeta / f"libro [v1]_2026010{i}-000000.xlsx").write_bytes(b"viejo")
        respaldar(origen, carpeta, conservar=2)
        self.assertEqual(len(list(carpeta.iterdir())), 2)


class TestAlmacen(PruebaLibro):
    def test_guarda_en_todas_las_ubicaciones_y_lee_la_primera_valida(self):
        servidor, local = self.dir / "srv" / "p.json", self.dir / "local" / "p.json"
        self.assertEqual(almacen.guardar_json((servidor, local), {"a": 1}, "prueba"), servidor)
        self.assertTrue(servidor.exists() and local.exists())
        servidor.write_text("{corrupto", encoding="utf-8")
        self.assertEqual(almacen.leer_json((servidor, local), lambda d: d["a"], "prueba"), 1)
        self.assertIsNone(almacen.leer_json((self.dir / "no.json",), lambda d: d, "prueba"))


class TestAutorretenedores(PruebaBase):
    """Repositorio real del listado (PruebaLibro lo simula), en una carpeta temporal en lugar de la de red."""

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
