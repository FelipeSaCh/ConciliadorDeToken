"""Regresiones de la revisión contable de diciembre de 2026 (docs/revision-contable-y-arquitectura.md)."""
import pandas as pd

from tests.base import PruebaBase
from tests.test_alertas_retencion import GASTO, LISTADO, PJ, RETE, evaluar, tipos

from data import parametros_repo, tabla_retenciones_repo
from motor_auditor.conciliacion.alertas import alertas_retencion
from motor_auditor.movimientos import TransformadorMovimientos
from motor_auditor.reportes.informe_iva import es_tipo_por_defecto
from motor_auditor.comun.dataframes import es_personal
from motor_auditor.comun.formato import nit_texto
from motor_auditor.comun.texto import mascara_duplicados, normalizar_num_ext


class TestBaseMinimaPorVigencia(PruebaBase):
    """C1: la base mínima sigue la vigencia que regía en la fecha del comprobante, no solo la tabla actual."""

    def test_compras_antes_del_decreto_572_usan_27_uvt(self):
        self.assertEqual(evaluar([(PJ, 800_000, 0)], fecha="2025-03-10"), [[]])  # 27 UVT 2025 = $1.345.000

    def test_compras_despues_del_decreto_572_usan_10_uvt(self):
        [a] = evaluar([(PJ, 800_000, 0)], fecha="2025-09-10")  # 10 UVT 2025 = $498.000
        self.assertEqual(tipos(a), ["Sin retención"])
        self.assertIn("$498.000", a[0])

    def test_ventana_de_suspension_2026(self):
        self.assertEqual(evaluar([(PJ, 800_000, 0)], fecha="2026-05-20"), [[]])  # 27 UVT 2026 = $1.414.000
        [a] = evaluar([(PJ, 800_000, 0)], fecha="2026-07-15")
        self.assertIn("$524.000", a[0])

    def test_fila_de_la_tabla_con_otra_base_se_escala_por_su_valor(self):
        datos = parametros_repo.por_defecto()
        # Transporte terrestre (10 UVT hoy, concepto servicios) equivale a compras: 27 UVT antes del decreto
        self.assertEqual(parametros_repo.uvt_en_fecha(datos, 10, "servicios", "2025-03-10", "2026-12-15"), 27)
        self.assertEqual(parametros_repo.uvt_en_fecha(datos, 2, "servicios", "2025-03-10", "2026-12-15"), 4)
        self.assertEqual(parametros_repo.uvt_en_fecha(datos, 0, "honorarios", "2025-03-10", "2026-12-15"), 0)
        self.assertEqual(parametros_repo.uvt_en_fecha(datos, 48, "compras", "2025-03-10", "2026-12-15"), 48)


class TestUvtYFechas(PruebaBase):
    """C5 y C6: UVT de un año sin cargar y comprobantes sin fecha se avisan."""

    def _avisos(self, fecha):
        df = pd.DataFrame([{"Nit/C.C.": PJ, "Tipo": "FC1", "Fecha": fecha, GASTO: 5_000_000, RETE: 0}])
        return alertas_retencion(df, [GASTO], [], [RETE], [], LISTADO).attrs["avisos"]

    def test_anio_sin_uvt_usa_el_anterior_mas_cercano(self):
        datos = parametros_repo.por_defecto()
        self.assertEqual(parametros_repo.anio_uvt(datos, 2027), 2026)
        self.assertEqual(parametros_repo.anio_uvt(datos, 2025), 2025)
        self.assertEqual(parametros_repo.anio_uvt(datos, 2020), 2024)
        self.assertTrue(any("2027" in a for a in self._avisos("2027-02-10")))

    def test_sin_fecha_se_avisa(self):
        self.assertTrue(any("sin fecha" in a for a in self._avisos("")))
        self.assertEqual(self._avisos("2026-09-10"), [])


class TestTablaDeRetenciones(PruebaBase):
    """C4: celdas vacías o con coma decimal en la tabla."""

    def test_numeros(self):
        from motor_auditor.datos.tabla_retenciones import _numero as numero
        self.assertIsNone(numero(float("nan")))
        self.assertIsNone(numero(None))
        self.assertIsNone(numero("texto"))
        self.assertEqual(numero("2,5"), 2.5)
        self.assertEqual(numero("10"), 10)


class TestNumExt(PruebaBase):
    """C2 y C10: Num.Ext numérico leído como float y diferencias de mayúsculas."""

    def test_num_ext(self):
        serie = pd.Series([1234.0, "1234", "FE-0012", "fe12", None])
        self.assertEqual(normalizar_num_ext(serie).tolist(), ["1234", "1234", "FE0012", "FE12", ""])

    def test_ceros_a_la_izquierda(self):
        self.assertEqual(normalizar_num_ext(pd.Series(["00123", "0.0"])).tolist(), ["123", ""])

    def test_duplicados_sin_importar_mayusculas(self):
        self.assertEqual(mascara_duplicados(pd.Series(["fe12", "FE12", "FE13"])).tolist(), [True, True, False])


class TestGastoPersonal(PruebaBase):
    """C3: 'PERSONAL' solo marca gasto personal al inicio del TIPO o del concepto."""

    def test_personal(self):
        df = pd.DataFrame({"CONCEPTO": ["PERSONAL RESTAURANTE", "GASTOS PERSONALES VARIOS", "GASTO PERSONAL",
                                        "GASTO SERVICIOS DE PERSONAL TEMPORAL", "COSTO DOTACION PERSONAL",
                                        "GASTO ELEMENTOS DE PROTECCION PERSONAL", "PERSONALIZADO"]})
        self.assertEqual(es_personal(df).tolist(), [True, True, True, False, False, False, False])


class TestInformeIva(PruebaBase):
    """E12: tipos de documento por defecto, se escriban como se escriban."""

    def test_tipos_por_defecto(self):
        for tipo in ("Factura electrónica", "Nota credito", "Nota de crédito electrónica", "Nota débito",
                     "Factura electrónica de venta"):
            with self.subTest(tipo=tipo):
                self.assertTrue(es_tipo_por_defecto(tipo))
        for tipo in ("Application response", "Documento soporte", "nan"):
            with self.subTest(tipo=tipo):
                self.assertFalse(es_tipo_por_defecto(tipo))


class TestMovimientos(PruebaBase):
    """E9: el formato estándar con encabezados con tildes toma los nombres estándar."""

    def test_formato_estandar_con_tildes(self):
        columnas = ["Débito", "Crédito", "Cuenta", "Nom. Cuenta", "Tipo", "NUMERO"]
        nombre, mapeo = TransformadorMovimientos.detectar_formato(columnas)
        self.assertEqual(nombre, "estandar")
        df = pd.DataFrame([[1, 0, "5105", "X", "FC", 1]], columns=columnas)
        normalizado = TransformadorMovimientos("x.xlsx", "h")._normalizar_formato(df)
        self.assertTrue({"DEBITO", "CREDITO", "CUENTA", "NOM. CUENTA", "TIPO"} <= set(normalizado.columns))


class TestFormato(PruebaBase):
    """E14: el NIT con puntos de miles no se corrompe."""

    def test_nit_texto(self):
        self.assertEqual(nit_texto("900.050.123"), "900.050.123")
        self.assertEqual(nit_texto(800111222.0), "800111222")
        self.assertEqual(nit_texto("800111222"), "800111222")
        self.assertEqual(nit_texto(float("nan")), "")
