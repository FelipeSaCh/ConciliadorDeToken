from xml.sax.saxutils import escape as escapar_xml

import pandas as pd


def fmt_moneda(valor):
    try:
        return f"$ {float(valor):,.2f}"
    except (TypeError, ValueError):
        return escapar_xml(str(valor))


def fmt_entero(valor):
    if pd.isna(valor):
        return ""
    try:
        val_float = float(valor)
        return str(int(val_float)) if val_float.is_integer() else str(valor)
    except (TypeError, ValueError):
        return escapar_xml(str(valor))


def texto_celda(valor):
    if pd.isna(valor):
        return ""
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y")
    return escapar_xml(str(valor))


def nit_texto(valor):
    """NIT para mostrar: sin el '.0' final que deja Excel. Solo el final: '900.050.123' se conserva."""
    if pd.isna(valor):
        return ""
    texto = str(valor).strip()
    return texto[:-2] if texto.endswith('.0') and texto[:-2].isdigit() else texto
