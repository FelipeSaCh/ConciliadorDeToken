import re
import unicodedata

from motor_auditor.constantes import CARACTERES_ESPECIALES

PATRON_CARACTERES_ESPECIALES = f"[{re.escape(''.join(CARACTERES_ESPECIALES))}]"
VALORES_NULOS = ('nan', 'none', 'nat', 'null')
CARACTERES_INVALIDOS_ARCHIVO = '\\/:*?"<>|'

MESES_ES = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio",
    7: "Julio", 8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
}


def normalizar_ascii(texto):
    return unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().strip().lower()


def clave_columna(nombre):
    return "".join(ch for ch in normalizar_ascii(nombre) if ch.isalnum())


def limpiar_codigo(serie, strip=True):
    """Texto sin el sufijo '.0' que deja Excel en números enteros."""
    s = serie.fillna('').astype(str).str.replace(r'\.0$', '', regex=True)
    return s.str.strip() if strip else s


def normalizar_nit(valor):
    s = str(valor).strip()
    if s.lower() in ('', 'nan', 'none', 'nat'):
        return ''
    s = re.sub(r'^(\d+)\.0+$', r'\1', s)
    s = s.split('-')[0]
    return re.sub(r'\D', '', s)


def normalizar_num_ext(serie):
    """Clave de cruce del Num.Ext: sin el '.0' de los números de Excel (1234.0 -> 1234, no 12340), sin caracteres
    especiales, en mayúsculas y sin ceros a la izquierda (solo esos: evita falsos duplicados)."""
    return (
        limpiar_codigo(serie)
        .str.replace(PATRON_CARACTERES_ESPECIALES, '', regex=True)
        .str.upper()
        .str.replace(r'^0+', '', regex=True)
    )


def es_nota_credito(tipo_documento):
    """Regla única para reconocer una nota crédito por su tipo de documento ('Nota crédito', 'Nota de crédito
    electrónica'...), sin importar tildes ni mayúsculas."""
    return "credito" in normalizar_ascii(tipo_documento) if tipo_documento is not None else False


def tiene_caracter_especial(serie):
    return serie.fillna('').astype(str).str.contains(PATRON_CARACTERES_ESPECIALES, regex=True, na=False)


def mascara_duplicados(serie_num_ext, serie_nit=None):
    """Duplicado = mismo Num.Ext y, si se indica, mismo NIT (folios iguales de terceros distintos no lo son)."""
    limpio = normalizar_num_ext(serie_num_ext)
    clave = limpio if serie_nit is None else limpio + '|' + serie_nit.map(normalizar_nit)
    return clave.duplicated(keep=False) & (limpio != '')


def nombre_archivo_seguro(nombre):
    return "".join(ch for ch in nombre if ch not in CARACTERES_INVALIDOS_ARCHIVO)