import importlib.util
import shutil
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from motor_auditor.errores import ErrorSistema, ErrorUsuario, logger
from motor_auditor.comun.archivos import ArchivoOcupadoError, escritura_atomica, respaldar
from motor_auditor.excel.xlsx_cache import restaurar_resultados

MOTOR_RAPIDO = (
    "calamine"
    if importlib.util.find_spec("python_calamine") is not None
    and tuple(int(p) for p in pd.__version__.split(".")[:2]) >= (2, 2)
    else None
)


def leer_excel(ruta, rapido=False, **kwargs):
    return pd.read_excel(ruta, engine=MOTOR_RAPIDO if rapido else None, **kwargs)


def hojas_de(ruta):
    with pd.ExcelFile(ruta) as xls:
        return list(xls.sheet_names)


def muestra_libro(ruta, filas=30):
    """{hoja: [tuplas]} con las primeras filas de cada hoja en una sola lectura (celdas vacías = None). Libro que no
    se puede leer: ErrorUsuario."""
    try:
        muestras = leer_excel(ruta, rapido=True, sheet_name=None, header=None, nrows=filas)
    except Exception:
        try:
            muestras = pd.read_excel(ruta, sheet_name=None, header=None, nrows=filas)
        except Exception as e:
            raise ErrorUsuario(f"No se pudo leer el libro '{ruta}': {e}") from e
    return {str(h): [tuple(None if pd.isna(v) else v for v in fila) for fila in df.itertuples(index=False)]
            for h, df in muestras.items()}


def cargar_hoja_encabezado_variable(ruta, hoja):
    """Usa como encabezado la primera fila (de las 10 primeras) con 3+ valores no nulos."""
    try:
        df_temp = pd.read_excel(ruta, sheet_name=hoja, header=None, nrows=10)
        filas_validas = df_temp.dropna(thresh=3)
        header_idx = filas_validas.index[0] if not filas_validas.empty else 0
        return pd.read_excel(ruta, sheet_name=hoja, header=header_idx)
    except Exception as e:
        raise ErrorSistema(f"Error leyendo la hoja '{hoja}' con encabezado variable: {e}") from e


def leer_hoja_por_palabra_clave(ruta, hoja, keyword="NIT", max_filas=50):
    """Usa como encabezado la primera fila que contenga exactamente `keyword`."""
    df = pd.read_excel(ruta, sheet_name=hoja, header=None)
    keyword = keyword.upper()
    header_idx = next(
        (i for i in range(min(max_filas, len(df)))
         if keyword in df.iloc[i].astype(str).str.strip().str.upper().values),
        0,
    )
    df.columns = df.iloc[header_idx]
    return df.iloc[header_idx + 1:].reset_index(drop=True)


# ---------------------------------------------------------------- escritura segura con openpyxl
VALORES_FORMULA = "_valores_formula"  # atributo del Workbook: {(hoja, celda): valor} de fórmulas nuevas


def registrar_valor_formula(ws, celda, valor):
    """Guarda el resultado de una fórmula escrita por el programa para que el archivo lo muestre sin recalcular."""
    wb = ws.parent
    if not hasattr(wb, VALORES_FORMULA):
        setattr(wb, VALORES_FORMULA, {})
    getattr(wb, VALORES_FORMULA)[(ws.title, celda)] = valor


def _kwargs_libro(ruta):
    return {'keep_vba': True} if Path(ruta).suffix.lower() == '.xlsm' else {}


def _preparar_vista(wb, hoja_activa=None):
    """Una sola pestaña seleccionada y visible (evita libros que abren en modo [Grupo] o sobre una hoja oculta)."""
    visibles = [ws for ws in wb.worksheets if ws.sheet_state == 'visible']
    if not visibles:
        wb.worksheets[0].sheet_state = 'visible'
        visibles = [wb.worksheets[0]]
    activa = wb[hoja_activa] if hoja_activa and hoja_activa in wb.sheetnames else wb.active
    if activa is None or activa.sheet_state != 'visible':
        activa = visibles[0]
    for ws in wb.worksheets:
        for vista in ws.views.sheetView:
            vista.tabSelected = ws is activa
    wb.active = wb.worksheets.index(activa)
    wb.calculation.fullCalcOnLoad = True


@contextmanager
def _copia_de_trabajo(ruta):
    """Copia temporal del libro en su misma carpeta. Si el bloque termina bien, la copia reemplaza al original; si
    falla, el original queda intacto (antes se guardaba un libro a medio escribir y las hojas quedaban vacías)."""
    ruta = Path(ruta)
    try:
        with escritura_atomica(ruta) as tmp:
            shutil.copy2(ruta, tmp)
            yield tmp
    except ArchivoOcupadoError as e:
        raise ErrorUsuario(f"No se pudo guardar '{ruta.name}': ciérralo en Excel e inténtalo de nuevo.") from e


def _publicar(ruta, tmp, wb):
    """Últimos pasos antes de reemplazar el original: resultados de fórmulas (openpyxl los deja en blanco), permisos
    del archivo original y copia de respaldo del original."""
    try:
        restaurar_resultados(ruta, tmp, getattr(wb, VALORES_FORMULA, {}))
    except Exception as e:  # nunca impide guardar: solo afecta la vista previa de fórmulas
        logger.warning(f"No se pudieron restaurar los resultados de fórmulas: {e}")
    shutil.copymode(ruta, tmp)
    respaldar_libro(ruta)


# Respaldos del libro antes de cada reemplazo. Quien usa la librería elige la carpeta (configurar_respaldos); por
# defecto, ~/.motor_auditor/respaldos. None desactiva los respaldos.
CARPETA_RESPALDOS = Path.home() / ".motor_auditor" / "respaldos"
RESPALDOS_POR_LIBRO = 5


def configurar_respaldos(carpeta, conservar=5):
    """Carpeta de las copias de respaldo del libro (None: sin respaldos) y cuántas se conservan por libro."""
    global CARPETA_RESPALDOS, RESPALDOS_POR_LIBRO
    CARPETA_RESPALDOS = Path(carpeta) if carpeta else None
    RESPALDOS_POR_LIBRO = conservar


_YA_RESPALDADOS = ContextVar('libros_respaldados', default=None)


@contextmanager
def respaldo_unico():
    """Dentro del bloque, cada libro se respalda solo en su PRIMER guardado. Un proceso que guarda el libro varias
    veces (la conciliación: Token y resultados) deja como respaldo el original, no una copia intermedia."""
    marca = _YA_RESPALDADOS.set(set())
    try:
        yield
    finally:
        _YA_RESPALDADOS.reset(marca)


def respaldar_libro(ruta):
    """Copia del libro del usuario antes de reemplazarlo (carpeta respaldos, últimas N por libro): openpyxl descarta
    gráficos, formas y otros objetos que no soporta, y así siempre hay forma de recuperar el original."""
    if CARPETA_RESPALDOS is None:
        return
    hechos = _YA_RESPALDADOS.get()
    if hechos is not None:
        clave = str(Path(ruta).resolve()).lower()
        if clave in hechos:
            return
        hechos.add(clave)
    try:
        respaldar(ruta, CARPETA_RESPALDOS, conservar=RESPALDOS_POR_LIBRO)
    except OSError as e:  # sin espacio o sin permisos: se avisa, pero no impide guardar
        logger.warning(f"No se pudo crear la copia de respaldo de '{Path(ruta).name}': {e}")


def _guardar_seguro(ruta, escribir):
    """escribir(ruta_temporal) -> Workbook ya guardado en la copia de trabajo."""
    with _copia_de_trabajo(ruta) as tmp:
        _publicar(ruta, tmp, escribir(tmp))


@contextmanager
def escritor_excel(ruta, hoja_activa=None):
    """ExcelWriter (openpyxl, modo append, reemplaza hojas, conserva macros) con guardado seguro.

    Uso: `with escritor_excel(ruta) as writer: df.to_excel(writer, ...)`.
    """
    with _copia_de_trabajo(ruta) as tmp:
        writer = pd.ExcelWriter(tmp, engine='openpyxl', mode='a', if_sheet_exists='replace',
                                engine_kwargs=_kwargs_libro(ruta))
        try:
            yield writer
            _preparar_vista(writer.book, hoja_activa)
            writer.close()
        except BaseException:
            try:
                writer._handles.close()  # libera el temporal para poder borrarlo (no guarda)
            except Exception:
                pass
            raise
        _publicar(ruta, tmp, writer.book)


def guardar_libro_openpyxl(ruta, modificar, hoja_activa=None):
    """Abre el libro con openpyxl, aplica modificar(wb) y lo guarda de forma segura (ver _guardar_seguro)."""
    def escribir(tmp):
        wb = load_workbook(tmp, **_kwargs_libro(ruta))
        modificar(wb)
        _preparar_vista(wb, hoja_activa)
        wb.save(tmp)
        return wb
    _guardar_seguro(ruta, escribir)