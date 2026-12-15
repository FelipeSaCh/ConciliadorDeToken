"""Configuración de la aplicación de escritorio: rutas, modo portable, servidor y textos de interfaz.

Las reglas de negocio vienen de la librería (motor_auditor.constantes) y se re-exportan aquí."""
import sys
from pathlib import Path

from motor_auditor.constantes import *  # noqa: F401,F403
from version import __version__

APP_NAME = "Conciliador DIAN vs Contabilidad"

APP_VERSION = __version__

# Versión portable: programa compilado que no fue instalado (sin el desinstalador de Inno Setup junto al .exe), o
# carpeta datos\portable.txt junto al programa (pruebas). Usa solo sus datos en datos\, sin servidor.
CARPETA_PROGRAMA = Path(sys.argv[0]).resolve().parent

CARPETA_PORTABLE = CARPETA_PROGRAMA / "datos"

COMPILADO = "__compiled__" in globals() or bool(getattr(sys, "frozen", False))

PORTABLE = (CARPETA_PORTABLE / "portable.txt").exists() or (
    COMPILADO and not any(CARPETA_PROGRAMA.glob("unins*.exe")))

CLAVE_PORTABLE_SHA256 = "030d20733c28e882f51b7bca213ec630e1f3b1b78280b47938f504be7f82421b"  # SHA-256 de SAL_CLAVE_PORTABLE + contraseña

SAL_CLAVE_PORTABLE = "Auditor-ACT-portable"

INTENTOS_CLAVE_PORTABLE = 3

BASE_DIR = CARPETA_PORTABLE if PORTABLE else Path.home() / "ConciliadorDIAN"

LOG_DIR = BASE_DIR / "logs"

LOG_FILE = LOG_DIR / "conciliador.log"

# Copia del libro del usuario antes de cada guardado (el programa reemplaza el archivo): últimas N por libro
CARPETA_RESPALDOS = BASE_DIR / "respaldos"

RESPALDOS_POR_LIBRO = 5

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

ICON_FILE = ASSETS_DIR / "icon.ico"

CARPETA_SERVIDOR = Path(r"\\SRV-CONTAB\Servidor de Archivos\2025 SERVIDOR\APLICATIVO FELIPE\Documentos_auditor")

CARPETA_AUTORRETENEDORES = CARPETA_PORTABLE if PORTABLE else CARPETA_SERVIDOR

ARCHIVO_AUTORRETENEDORES = "autorretenedores.json"

SHEET_LABELS = {
    "principal": "Hoja Principal (Token)",
    "contabilidad": "Hoja Contabilidad",
    "terceros": "Hoja Terceros",
    "aud_comp": "Hoja Auditoría Comprobantes (AUD-COMP)",
    "Aud_dc": "Hoja Auditoría de Devoluciones (opcional)",
}

SHEET_ORDER = ["principal", "contabilidad", "terceros", "aud_comp", "Aud_dc"]

OPTIONAL_SHEETS = ["contabilidad", "terceros", "Aud_dc"]

PREVIEW_MAX_ROWS = 300

PREVIEW_MAX_COLS = 60

CATEGORIAS_EXCLUYENTES = tuple(c for c in ("iva", "base", "autorretenedor", "reteiva") if c in CATEGORY_COLORS)


# Parámetros tributarios editables desde la app (UVT y bases mínimas). Los valores de arriba son los de fábrica.
ARCHIVO_PARAMETROS = CARPETA_AUTORRETENEDORES / "parametros_tributarios.json"

ARCHIVO_PARAMETROS_LOCAL = BASE_DIR / "parametros_tributarios.json"

# Tabla de retenciones: tarifa y base (UVT) por cuenta de retención (col. F) o por concepto de la cuenta
ARCHIVO_TABLA_RETENCIONES = CARPETA_AUTORRETENEDORES / "TABLA_DE_RETENCIONES.xlsx"

ARCHIVO_TABLA_RETENCIONES_LOCAL = BASE_DIR / "TABLA_DE_RETENCIONES.xlsx"

INFO_PARAMETROS_UVT = (
    "UVT por año: valor fijado cada año por resolución de la DIAN.\n\n"
    "Bases mínimas por vigencia: número de UVT a partir del cual se practica retención en la fuente. "
    "Cada fila rige desde su fecha hasta la siguiente vigencia.\n\n"
    "Para cada comprobante se toma su fecha, se busca la UVT de ese año y la vigencia aplicable, y "
    "base mínima = UVT del año × UVT del concepto.\n\n"
    "Concepto: se toma de la cuenta de retención usada (2365xx); si no hay, del concepto que tuvo el "
    "mismo tercero en el periodo; si no, de la cuenta de gasto. 0 UVT = sin base mínima.\n\n"
    "Agropecuario: se aplica a los terceros marcados \"AGRICOLA\" en Autorretenedores (compra de productos "
    "agropecuarios sin procesamiento industrial, tarifa 1,5 %). Si un archivo de parámetros guardado antes no trae "
    "esta columna, se usa el valor de fábrica de la vigencia.\n\n"
    "Los cambios se guardan en la carpeta compartida y aplican a todos los usuarios."
)

# Reglas de categorías de cuentas editables desde la app (valores de fábrica: REGLAS_CATEGORIAS_PUC)
ARCHIVO_CATEGORIAS = CARPETA_AUTORRETENEDORES / "categorias_cuentas.json"

ARCHIVO_CATEGORIAS_LOCAL = BASE_DIR / "categorias_cuentas.json"

ETIQUETAS_CATEGORIAS = {"iva": "IVA", "base": "Base", "base2": "Base 2", "autorretenedor": "Retefuente",
                        "reteiva": "ReteIVA"}

INFO_CATEGORIAS = (
    "Define qué cuentas se marcan automáticamente en cada categoría de seriales.\n\n"
    "• Incluir: prefijos de cuenta que pertenecen a la categoría (ej. 2365 = toda la retención en la fuente).\n\n"
    "• Excluir: prefijos que, aun estando dentro de uno incluido, no pertenecen (ej. 236505 = retención laboral).\n\n"
    "Gana el prefijo más largo: si se incluye 51 y se excluye 5105, la 510506 queda excluida y la 513520 incluida.\n\n"
    "Una cuenta no puede quedar en IVA y Base a la vez: si se marca en una, se desmarca la otra.\n\n"
    "Los cambios se guardan en la carpeta compartida y aplican a todos los usuarios al recargar las hojas."
)

# Cuentas por concepto de base mínima (editable desde la app; valores de fábrica arriba)
ARCHIVO_CONCEPTOS = CARPETA_AUTORRETENEDORES / "conceptos_retencion.json"

ARCHIVO_CONCEPTOS_LOCAL = BASE_DIR / "conceptos_retencion.json"

INFO_CONCEPTOS = (
    "Define qué columna de bases mínimas (UVT) se aplica a cada comprobante.\n\n"
    "• Cuentas de retención (2365xx): si el comprobante tiene retención, su cuenta decide el concepto. "
    "Es el criterio más confiable porque refleja lo que aplicó el contador.\n\n"
    "• Cuentas de gasto/costo: se usan cuando el comprobante no tiene retención ni historial del tercero. "
    "Decide la cuenta de base de mayor valor.\n\n"
    "• Compras es el concepto por defecto: toda cuenta de gasto sin asignar se trata como compra.\n\n"
    "• Mixto: cuentas que pueden ser compra o servicio (mantenimiento, reparaciones). Para 'sin retención' se "
    "usa la base de compras y para 'bajo base mínima' la de servicios.\n\n"
    "Gana el prefijo más largo (ej. 236540 = compras, 236540004 = combustibles)."
)

# La librería guarda los respaldos del libro donde la app indique
from motor_auditor.excel.io_excel import configurar_respaldos  # noqa: E402

configurar_respaldos(CARPETA_RESPALDOS, RESPALDOS_POR_LIBRO)
