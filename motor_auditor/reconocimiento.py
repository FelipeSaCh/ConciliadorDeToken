"""Reconocimiento de las hojas del libro: a qué proceso pertenece cada hoja, con un puntaje y un estado.

Cada tipo de hoja tiene una firma (columnas obligatorias y opcionales, nombre de hoja, columnas de cuentas PUC). Se
lee una sola vez una muestra de cada hoja (primeras filas), se busca su fila de encabezado y se puntúa contra cada
firma. Una hoja se asigna a un solo tipo.

Estados por tipo:
- CONFIABLE: una sola hoja cumple la firma con claridad (o la indicada por el usuario cumple la firma).
- AMBIGUA: dos o más hojas la cumplen casi igual: hay que indicar cuál (ver `alternativas`).
- DEBIL: hay una candidata, pero no basta (p. ej. Terceros sin ese nombre de hoja: muchas hojas tienen NIT).
- AUSENTE: ninguna hoja se parece.

La librería solo decide sola con CONFIABLE; en los demás casos quien la usa debe indicar la hoja.
"""
import re
from dataclasses import dataclass, field

from motor_auditor.comun.texto import clave_columna as clave
from motor_auditor.constantes import COLUMNAS_TOKEN_REQUERIDAS, DEFAULT_SHEET_NAMES, TOKEN_SHEETS
from motor_auditor.errores import ErrorUsuario
from motor_auditor.excel.io_excel import muestra_libro
from motor_auditor.movimientos import TransformadorMovimientos

CONFIABLE, AMBIGUA, DEBIL, AUSENTE = "CONFIABLE", "AMBIGUA", "DEBIL", "AUSENTE"
FILAS_ENCABEZADO = 30
UMBRAL_CONFIABLE = 0.7
MARGEN = 0.1  # diferencia mínima con la segunda candidata para no ser ambigua
HOJAS_GENERADAS = {'dianvscont', 'resultados', 'auditoria', 'resultadosauditoria', 'informeiva'}
ETIQUETAS = {'principal': 'Token', 'contabilidad': 'Contabilidad', 'terceros': 'Terceros',
             'aud_comp': 'Auditoría de comprobantes (AUD-COMP)', 'Aud_dc': 'Auditoría de devoluciones',
             'movimientos': 'Movimientos contables'}
TIPOS = tuple(ETIQUETAS)


@dataclass(frozen=True)
class Firma:
    requeridas: tuple            # cada elemento: claves alternativas de una columna obligatoria
    opcionales: tuple = ()
    nombres: tuple = ()          # claves de nombre de hoja que la identifican
    exige_nombre: bool = False   # sin ese nombre nunca es CONFIABLE
    min_cuentas: int = 0         # columnas con código PUC (AUD-COMP: una por cuenta)
    max_cuentas: int = None
    prohibidas: tuple = ()       # columnas que indican otro tipo de hoja
    descripcion: str = ''


def _c(*nombres):
    return tuple(clave(n) for n in nombres)


FIRMAS = {
    'principal': Firma(
        requeridas=tuple((clave(c),) for c in COLUMNAS_TOKEN_REQUERIDAS),
        opcionales=_c('Tipo de documento', 'CUFE/CUDE', 'Fecha Emisión', 'Nombre Emisor', 'Estado', 'Divisa',
                      'Forma de Pago'),
        nombres=_c('token', 'dian', 'facturas'),
        descripcion="tiene las columnas de la factura electrónica (NIT Emisor, Prefijo, Folio, Total, IVA…)"),
    'contabilidad': Firma(
        requeridas=(_c('NIT'), _c('TIPO'), _c('DETALLE')), opcionales=_c('TIPO-DETALLE', 'NOMBRE'),
        nombres=_c('contabilidad'), max_cuentas=1, prohibidas=_c('Num.Ext', 'Folio', 'NIT Emisor'),
        descripcion="tiene las columnas NIT, TIPO y DETALLE"),
    'terceros': Firma(
        requeridas=(_c('NIT'),), opcionales=_c('NOMBRE', 'RAZON SOCIAL', 'DIRECCION', 'TELEFONO'),
        nombres=_c('terceros', 'tercero'), exige_nombre=True, max_cuentas=1,
        prohibidas=_c('Num.Ext', 'Folio', 'NIT Emisor'), descripcion="tiene la columna NIT y su nombre lo indica"),
    'aud_comp': Firma(
        requeridas=(_c('Tipo'), _c('Número', 'Numero', 'Num'), _c('Num.Ext', 'No.Ext'), _c('Nit/C.C.', 'NIT'),
                    _c('Detalle')),
        opcionales=_c('Fecha', 'Tercero', 'DOCRELA', 'Sumas', 'Año', 'Mes', 'Dia'),
        nombres=_c('AUD-COMP', 'MOVS_AUD', 'auditoria comprobantes', 'auditoria'), min_cuentas=1,
        prohibidas=_c('NIT Emisor', 'Folio'),
        descripcion="tiene las columnas Tipo, Número, Num.Ext, NIT y Detalle y una columna por cuenta"),
    'Aud_dc': Firma(
        requeridas=(_c('Tipo'), _c('Número', 'Numero', 'Num'), _c('Num.Ext', 'No.Ext'), _c('Nit/C.C.', 'NIT'),
                    _c('Detalle')),
        opcionales=_c('Fecha', 'Tercero', 'DOCRELA', 'Sumas'),
        nombres=_c('AUDITORIA DE DEVOLUCIONES', 'devoluciones', 'devolucion', 'devol', 'aud_dc'), exige_nombre=True,
        min_cuentas=1, prohibidas=_c('NIT Emisor', 'Folio'),
        descripcion="tiene la estructura de AUD-COMP y su nombre indica devoluciones"),
    'movimientos': Firma(
        requeridas=(), nombres=_c('movimientos', 'movimiento', 'auxiliar', 'movs'), max_cuentas=2,
        descripcion="tiene las columnas de movimientos contables (cuenta, débito y crédito)"),
}


@dataclass
class Candidata:
    hoja: str
    puntaje: float
    completa: bool          # cumple todas las columnas obligatorias
    con_nombre: bool
    fila_encabezado: int    # índice 0 de la fila de encabezado
    faltan: list = field(default_factory=list)


@dataclass
class HojaReconocida:
    tipo: str
    estado: str
    hoja: str = ''
    puntaje: float = 0.0
    fila_encabezado: int = None
    alternativas: list = field(default_factory=list)
    motivo: str = ''

    @property
    def etiqueta(self):
        return ETIQUETAS[self.tipo]


@dataclass
class Reconocimiento:
    resultados: dict  # {tipo: HojaReconocida}
    hojas_libro: list

    def __getitem__(self, tipo):
        return self.resultados[tipo]

    def hojas(self):
        """{tipo: hoja} solo de los tipos CONFIABLES."""
        return {t: r.hoja for t, r in self.resultados.items() if r.estado == CONFIABLE}

    def pendientes(self, tipos=None):
        """Tipos que no se pudieron reconocer con confianza (hay que indicarlos)."""
        return [t for t in (tipos or self.resultados) if self.resultados[t].estado != CONFIABLE]

    def exigir(self, tipos):
        """{tipo: hoja} de los tipos pedidos; ErrorUsuario que explica qué indicar si alguno no es CONFIABLE."""
        faltan = self.pendientes(tipos)
        if faltan:
            raise ErrorUsuario("Indique estas hojas (no se pudieron reconocer con seguridad):\n"
                               + "\n".join(f"  - {self.resultados[t].etiqueta}: {self.resultados[t].motivo}"
                                           for t in faltan))
        return {t: self.resultados[t].hoja for t in tipos}


# ------------------------------------------------------------------ puntaje
def _claves_fila(fila):
    return [clave(v) for v in fila if v is not None and str(v).strip() != '']


def _es_cuenta(clave_col):
    """Encabezado que empieza por un código PUC ('143505 - MERCANCIAS'); un año suelto ('2026') no cuenta."""
    return bool(re.match(r'\d{4,}', clave_col)) and not re.fullmatch(r'(19|20)\d{2}', clave_col)


def fila_encabezado(filas, firma=None):
    """(índice, claves) de la fila de encabezado: la de más columnas esperadas por la firma; sin firma (o sin
    coincidencias), la primera con 3 o más valores. Empate: la primera."""
    esperadas = {c for alternativas in (firma.requeridas if firma else ()) for c in alternativas}
    esperadas |= set(firma.opcionales if firma else ())
    mejor, mejor_claves, mejor_puntos = None, [], 0
    for i, fila in enumerate(filas[:FILAS_ENCABEZADO]):
        claves = _claves_fila(fila)
        puntos = len(esperadas & set(claves)) + (0.5 * sum(map(_es_cuenta, claves)) if firma and firma.min_cuentas else 0)
        if puntos > mejor_puntos:
            mejor, mejor_claves, mejor_puntos = i, claves, puntos
    if mejor is None:
        mejor = next((i for i, f in enumerate(filas[:FILAS_ENCABEZADO]) if len(_claves_fila(f)) >= 3), 0)
        mejor_claves = _claves_fila(filas[mejor]) if filas else []
    return mejor, mejor_claves


def _nombre_coincide(hoja, firma):
    """1.0 si el nombre es exactamente uno de los de la firma, 0.8 si lo contiene, 0 si no."""
    k = clave(hoja)
    if k in firma.nombres:
        return 1.0
    return 0.8 if any(n and n in k for n in firma.nombres) else 0.0


def _encabezado_movimientos(filas):
    """(índice, completa, faltan): primera fila con un formato de movimientos reconocible."""
    motivo = ['cuenta, débito y crédito']
    for i, fila in enumerate(filas[:FILAS_ENCABEZADO]):
        originales = [str(v) for v in fila if v is not None and str(v).strip()]
        if len(originales) < 3:
            continue
        try:
            TransformadorMovimientos.detectar_formato(originales)
            return i, True, []
        except ErrorUsuario as e:
            motivo = [str(e).splitlines()[0]]
    return fila_encabezado(filas)[0], False, motivo


def puntuar(hoja, filas, tipo):
    firma = FIRMAS[tipo]
    if tipo == 'movimientos':
        indice, completa, faltan = _encabezado_movimientos(filas)
        claves = _claves_fila(filas[indice]) if filas else []
    else:
        indice, claves = fila_encabezado(filas, firma)
    presentes = set(claves)
    cuentas = sum(map(_es_cuenta, claves))
    if tipo == 'movimientos':
        cobertura = 1.0 if completa else 0.0
    else:
        faltan = [alt[0] for alt in firma.requeridas if not presentes & set(alt)]
        cobertura = 1 - len(faltan) / len(firma.requeridas)
        completa = not faltan
    if firma.min_cuentas and cuentas < firma.min_cuentas:
        completa, faltan = False, faltan + ['columnas de cuentas (código PUC)']
    if firma.max_cuentas is not None and cuentas > firma.max_cuentas:
        completa, faltan = False, faltan + ['tiene columnas por cuenta (parece AUD-COMP)']
    if presentes & set(firma.prohibidas):
        completa, faltan = False, faltan + ['tiene columnas de otro tipo de hoja']

    nombre = _nombre_coincide(hoja, firma)
    opcionales = len(presentes & set(firma.opcionales)) / len(firma.opcionales) if firma.opcionales else 0.0
    if completa:
        puntaje = 0.7 + 0.15 * opcionales + 0.15 * nombre
        if firma.exige_nombre and not nombre:
            puntaje = min(puntaje, 0.6)
    else:
        puntaje = min(0.5, 0.45 * cobertura + 0.05 * nombre)  # con 2 de 3 columnas ya es candidata (DEBIL)
    return Candidata(hoja, round(puntaje, 4), completa, bool(nombre), indice, faltan)


# ------------------------------------------------------------------ reconocimiento
def _estado(tipo, candidatas):
    """HojaReconocida con las candidatas (ya sin hojas asignadas a otro tipo), de mayor a menor puntaje."""
    completas = [c for c in candidatas if c.completa]
    if completas:
        mejor = completas[0]
        empatadas = [c for c in completas[1:] if mejor.puntaje - c.puntaje < MARGEN]
        if empatadas:
            nombres = [mejor.hoja] + [c.hoja for c in empatadas]
            return HojaReconocida(tipo, AMBIGUA, '', mejor.puntaje, None, nombres,
                                  "varias hojas lo cumplen: " + ", ".join(f"'{n}'" for n in nombres))
        if mejor.puntaje >= UMBRAL_CONFIABLE:
            return HojaReconocida(tipo, CONFIABLE, mejor.hoja, mejor.puntaje, mejor.fila_encabezado, [],
                                  FIRMAS[tipo].descripcion)
        return HojaReconocida(tipo, DEBIL, '', mejor.puntaje, mejor.fila_encabezado, [mejor.hoja],
                              f"'{mejor.hoja}' podría ser, pero no es seguro ({FIRMAS[tipo].descripcion})")
    parciales = [c for c in candidatas if c.puntaje >= 0.3]
    if parciales:
        c = parciales[0]
        return HojaReconocida(tipo, DEBIL, '', c.puntaje, c.fila_encabezado, [x.hoja for x in parciales[:3]],
                              f"'{c.hoja}' se parece, pero le falta: {', '.join(c.faltan)}")
    return HojaReconocida(tipo, AUSENTE, motivo="ninguna hoja del libro se parece")


def reconocer_hojas(ruta, configuradas=None, tipos=TIPOS, excluir=(), muestra=None):
    """Reconocimiento de las hojas del libro para los tipos pedidos.

    configuradas: {tipo: hoja} indicadas por el usuario; se usan si existen y cumplen la firma (sin exigir el
    nombre). excluir: hojas que no pueden ser de ninguno de estos tipos. muestra: {hoja: filas} ya leída."""
    configuradas = {t: (h or '').strip() for t, h in (configuradas or {}).items()}
    muestra = muestra if muestra is not None else muestra_libro(ruta)
    hojas = list(muestra)
    disponibles = [h for h in hojas if h not in set(excluir) and clave(h) not in HOJAS_GENERADAS]
    puntajes = {t: sorted((puntuar(h, muestra[h], t) for h in disponibles), key=lambda c: -c.puntaje) for t in tipos}

    resultados, asignadas = {}, set()
    for t in tipos:  # 1. las indicadas por el usuario, si cumplen la firma
        h = configuradas.get(t, '')
        c = next((c for c in puntajes[t] if c.hoja == h), None)
        if c and c.completa and h not in asignadas:
            resultados[t] = HojaReconocida(t, CONFIABLE, h, max(c.puntaje, UMBRAL_CONFIABLE), c.fila_encabezado,
                                           [], "la indicada, verificada")
            asignadas.add(h)

    while True:  # 2. la asignación más segura primero; una hoja no sirve a dos tipos
        propuestas = [(r.puntaje, t, r) for t in tipos if t not in resultados
                      for r in [_estado(t, [c for c in puntajes[t] if c.hoja not in asignadas])]
                      if r.estado == CONFIABLE]
        if not propuestas:
            break
        _, t, r = max(propuestas, key=lambda p: p[0])
        resultados[t] = r
        asignadas.add(r.hoja)

    for t in tipos:  # 3. el resto: ambigua, débil o ausente
        if t not in resultados:
            resultados[t] = _estado(t, [c for c in puntajes[t] if c.hoja not in asignadas])
    return Reconocimiento({t: resultados[t] for t in tipos}, hojas)


# ------------------------------------------------------------------ uso desde el formateo y la conciliación
SIN_HOJA = {'principal': "Selecciónala en Configurar auditoría.",
            'contabilidad': "Todos los conceptos quedarán 'CONCEPTO NO CREADO' y no se podrán identificar los gastos "
                            "personales.",
            'terceros': "Todos los terceros quedarán 'NO CREADO'."}


def resolver_hojas(ruta, sheet_names):
    """(sheet_names con principal/contabilidad/terceros resueltos, [mensajes para la consola]).

    La hoja indicada se usa si cumple su firma; si no, la reconocida con confianza. Si no se reconoce ninguna y la
    indicada existe, se usa la indicada (su lectura dirá qué columnas le faltan). Si hay varias candidatas igual de
    probables se detiene (ErrorUsuario) en vez de adivinar. Contabilidad y Terceros son opcionales: si no se
    reconocen quedan vacías y se informa."""
    reservadas = {sheet_names.get('aud_comp'), sheet_names.get('Aud_dc')} - {None, ''}
    rec = reconocer_hojas(ruta, {t: sheet_names.get(t) for t in TOKEN_SHEETS}, TOKEN_SHEETS, excluir=reservadas)
    resuelto, mensajes = dict(sheet_names), []
    usadas = {r.hoja for r in rec.resultados.values() if r.estado == CONFIABLE}
    for t in TOKEN_SHEETS:
        r, configurada = rec[t], (sheet_names.get(t) or '').strip()
        etiqueta = r.etiqueta
        if r.estado != CONFIABLE and configurada in rec.hojas_libro and configurada not in usadas | reservadas:
            resuelto[t] = configurada
            usadas.add(configurada)
            mensajes.append(f"  Hoja {etiqueta}: '{configurada}' (la configurada; no tiene la estructura esperada: "
                            f"{r.motivo}).")
            continue
        if r.estado == AMBIGUA:
            raise ErrorUsuario(f"No se sabe cuál es la hoja de {etiqueta}: {r.motivo}. Indíquela en Configurar "
                               "auditoría.")
        resuelto[t] = r.hoja if r.estado == CONFIABLE else ''
        if r.estado != CONFIABLE:
            detalle = f" ({r.motivo})" if r.estado == DEBIL else ''
            mensajes.append(f"  Hoja {etiqueta}: no se encontró en el libro{detalle}. {SIN_HOJA[t]}")
        elif r.hoja == configurada:
            mensajes.append(f"  Hoja {etiqueta}: '{r.hoja}' (la configurada).")
        else:
            previa = (f"la configurada '{configurada}' no existe o no tiene las columnas necesarias" if configurada
                      else "no se configuró ninguna")
            mensajes.append(f"  Hoja {etiqueta}: se usa '{r.hoja}' ({r.motivo}; {previa}).")
    return resuelto, mensajes


__all__ = ["AMBIGUA", "AUSENTE", "CONFIABLE", "DEBIL", "DEFAULT_SHEET_NAMES", "FIRMAS", "HojaReconocida",
           "Reconocimiento", "fila_encabezado", "reconocer_hojas", "resolver_hojas"]
