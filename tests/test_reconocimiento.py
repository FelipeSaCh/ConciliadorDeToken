"""Reconocimiento de hojas por puntaje: estados CONFIABLE / AMBIGUA / DEBIL / AUSENTE y asignación sin repetir hojas."""
import shutil
import tempfile
from pathlib import Path

from tests.base import PruebaBase
from tests.libro_prueba import COLUMNAS_TOKEN, HOJAS, SERIALES, crear_libro

from motor_auditor import ErrorUsuario
from motor_auditor.reconocimiento import AMBIGUA, AUSENTE, CONFIABLE, DEBIL, fila_encabezado, reconocer_hojas, FIRMAS

TOKEN = [tuple(COLUMNAS_TOKEN), ("Factura", "c1", "100", "FE", "COP") + (None,) * 13]
CONTA = [("Conceptos por tercero",), (), ("NIT", "NOMBRE", "TIPO", "DETALLE", "TIPO-DETALLE"), ("800", "x", "GASTO", "P")]
TERCEROS = [("NIT", "NOMBRE"), ("800", "x")]
AUD = [("Tipo", "Número", "Num.Ext", "Fecha", "Nit/C.C.", "Tercero", "Detalle", SERIALES["base"], SERIALES["iva"]),
       ("FC1", "1", "FE100", "2026-09-03", 800, "x", "COMPRA", 100, 19)]
MOVS = [("Informe de movimientos",), ("Cuenta", "Nombre cuenta", "Tipo", "Número", "Débito", "Crédito", "Nit"),
        ("143505", "MERCANCIAS", "FC1", "1", 100, 0, "800")]
OTRA = [("Resumen",), ("Mes", "Total")]


def reconocer(muestra, **kw):
    return reconocer_hojas(None, muestra=muestra, **kw)


class TestReconocimiento(PruebaBase):
    def test_libro_completo_es_confiable(self):
        rec = reconocer({"Token": TOKEN, "contabilidad": CONTA, "TERCEROS": TERCEROS, "AUD-COMP": AUD,
                         "Auxiliar": MOVS, "Resumen": OTRA})
        self.assertEqual(rec.hojas(), {"principal": "Token", "contabilidad": "contabilidad", "terceros": "TERCEROS",
                                       "aud_comp": "AUD-COMP", "movimientos": "Auxiliar"})
        self.assertEqual(rec["Aud_dc"].estado, AUSENTE)
        self.assertEqual(rec["contabilidad"].fila_encabezado, 2)

    def test_por_contenido_con_otros_nombres(self):
        rec = reconocer({"Facturas recibidas": TOKEN, "Hoja1": CONTA, "Hoja2": AUD})
        self.assertEqual(rec["principal"].hoja, "Facturas recibidas")
        self.assertEqual(rec["contabilidad"].hoja, "Hoja1")
        self.assertEqual(rec["aud_comp"].hoja, "Hoja2")

    def test_dos_token_iguales_es_ambigua(self):
        rec = reconocer({"Hoja A": TOKEN, "Hoja B": TOKEN}, tipos=("principal",))
        self.assertEqual(rec["principal"].estado, AMBIGUA)
        self.assertEqual(set(rec["principal"].alternativas), {"Hoja A", "Hoja B"})
        with self.assertRaises(ErrorUsuario) as e:
            rec.exigir(["principal"])
        self.assertIn("'Hoja A'", str(e.exception))

    def test_la_indicada_resuelve_la_ambiguedad(self):
        rec = reconocer({"Hoja A": TOKEN, "Hoja B": TOKEN}, configuradas={"principal": "Hoja B"}, tipos=("principal",))
        self.assertEqual((rec["principal"].estado, rec["principal"].hoja), (CONFIABLE, "Hoja B"))

    def test_terceros_sin_nombre_es_debil(self):
        rec = reconocer({"Listado": TERCEROS}, tipos=("terceros",))
        self.assertEqual(rec["terceros"].estado, DEBIL)
        self.assertEqual(rec["terceros"].alternativas, ["Listado"])

    def test_faltan_columnas_es_debil_con_motivo(self):
        sin_tipo = [("NIT", "NOMBRE", "CLASE", "DETALLE"), ("800", "x", "GASTO", "P")]
        rec = reconocer({"Conceptos": sin_tipo}, tipos=("contabilidad",))
        self.assertEqual(rec["contabilidad"].estado, DEBIL)
        self.assertIn("tipo", rec["contabilidad"].motivo)

    def test_devoluciones_y_aud_comp_no_se_confunden(self):
        rec = reconocer({"AUD-COMP": AUD, "AUDITORIA DE DEVOLUCIONES": AUD}, tipos=("aud_comp", "Aud_dc"))
        self.assertEqual(rec.hojas(), {"aud_comp": "AUD-COMP", "Aud_dc": "AUDITORIA DE DEVOLUCIONES"})

    def test_una_hoja_no_sirve_a_dos_tipos(self):
        rec = reconocer({"contabilidad": CONTA}, tipos=("contabilidad", "terceros"))
        self.assertEqual(rec["contabilidad"].hoja, "contabilidad")
        self.assertEqual(rec["terceros"].estado, AUSENTE)

    def test_hojas_generadas_y_excluidas_no_cuentan(self):
        rec = reconocer({"DIAN VS CONT": TOKEN, "Token": TOKEN, "Copia": TOKEN}, excluir=("Copia",),
                        tipos=("principal",))
        self.assertEqual(rec["principal"].hoja, "Token")

    def test_encabezado_bajo_titulos(self):
        filas = [("EMPRESA S.A.S.",), ("Auditoría de comprobantes", None, "2026"), ()] + AUD
        self.assertEqual(fila_encabezado(filas, FIRMAS["aud_comp"])[0], 3)

    def test_un_anio_no_es_columna_de_cuenta(self):
        con_anio = [("NIT", "TIPO", "DETALLE", "2025", "2026"), ("800", "GASTO", "P", 1, 2)]
        self.assertEqual(reconocer({"Hoja1": con_anio}, tipos=("contabilidad",))["contabilidad"].estado, CONFIABLE)

    def test_sobre_el_libro(self):
        carpeta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, carpeta, True)
        rec = reconocer_hojas(crear_libro(carpeta / "libro.xlsx"))
        self.assertEqual(rec.exigir(["principal", "contabilidad", "terceros", "aud_comp"]),
                         {"principal": "Token", "contabilidad": "contabilidad", "terceros": "TERCEROS",
                          "aud_comp": "AUD-COMP"})
        self.assertEqual(rec.pendientes(), ["Aud_dc", "movimientos"])

    def test_conciliar_sin_indicar_hojas(self):
        import pandas as pd
        from motor_auditor import ColumnasAuditoria, ConciliadorAuditoria, DatosAuditoria
        carpeta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, carpeta, True)
        ruta = crear_libro(carpeta / "libro.xlsx")
        listado = pd.DataFrame([{"NIT": "860001942", "COMENTARIO": "AUTORRETENEDORES"}])
        columnas = ColumnasAuditoria(iva=[SERIALES["iva"]], base=[SERIALES["base"]])
        sola = ConciliadorAuditoria(ruta, columnas=columnas, datos=DatosAuditoria.de_fabrica(listado))
        res = sola.ejecutar()
        self.assertEqual((sola.sheet_names["principal"], sola.sheet_names["aud_comp"]), ("Token", "AUD-COMP"))
        indicada = ConciliadorAuditoria(ruta, HOJAS, columnas=columnas, datos=DatosAuditoria.de_fabrica(listado))
        self.assertEqual(res.filas_procesadas, indicada.ejecutar().filas_procesadas)
