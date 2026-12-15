from tkinter import messagebox, ttk

from motor_auditor.reconocimiento import AMBIGUA, AUSENTE, CONFIABLE
from ui.theme import PALETTE


class Pagina(ttk.Frame):
    """Página de la app. Recibe la app (contexto compartido) y reacciona a la carga/liberación del archivo."""

    titulo = ""
    descripcion = ""

    def __init__(self, master, app):
        super().__init__(master, style="TFrame")
        self.app = app
        self.ocupada = False
        self.construir()

    def encabezado(self, parent=None):
        destino = parent or self
        ttk.Label(destino, text=self.titulo, style="Header.TLabel").pack(anchor="w", pady=(0, 4 if self.descripcion else 20))
        if self.descripcion:
            ttk.Label(destino, text=self.descripcion, style="PageDesc.TLabel").pack(anchor="w", pady=(0, 20))

    def construir(self):
        raise NotImplementedError

    @staticmethod
    def mostrar_error(mensaje, es_sistema, titulo="Error"):
        """Error del sistema (fallo inesperado) en rojo; error del usuario (dato o archivo a corregir) como aviso."""
        (messagebox.showerror if es_sistema else messagebox.showwarning)(titulo, mensaje)

    def puede_iniciar(self):
        """False (con aviso) si esta u otra página ya tiene un proceso en curso. Todos los procesos escriben el mismo
        archivo: dos a la vez se pisarían los cambios (gana el último que guarda)."""
        if self.app.ocupada():
            messagebox.showwarning("Proceso en curso", "Espera a que finalice el proceso actual: dos procesos sobre el "
                                   "mismo archivo se pisarían los cambios.")
            return False
        return True

    def on_archivo_cargado(self, hojas):
        pass

    def on_archivo_liberado(self):
        pass


def asignar_hojas(combo, var, hojas, opcional=False, reiniciar=True):
    """Actualiza las opciones del combo y, si la hoja actual ya no existe, la reinicia."""
    combo['values'] = ([""] if opcional else []) + list(hojas)
    if not reiniciar:
        return
    actual = var.get()
    if actual not in hojas and actual != "":
        # Mismo nombre con otras mayúsculas/espacios ("Contabilidad" vs "contabilidad"): se conserva la hoja
        clave = "".join(actual.split()).upper()
        igual = next((h for h in hojas if "".join(str(h).split()).upper() == clave), None)
        var.set(igual if igual else ("" if opcional else (hojas[0] if hojas else "")))

def indicador_hoja(parent, combo):
    """Etiqueta junto al combo que dice si la hoja se reconoció; se borra cuando el usuario elige otra."""
    lbl = ttk.Label(parent, text="", style="SubheaderCard.TLabel")
    combo.bind("<<ComboboxSelected>>", lambda _e: lbl.configure(text=""), add="+")
    return lbl


def aplicar_reconocimiento(var, lbl, reconocida, hojas, opcional=False):
    """Preselecciona la hoja solo si se reconoció con seguridad; si hay duda la deja para que el usuario la elija
    (conserva la que ya tenía si existe en el libro) y lo indica en la etiqueta."""
    if reconocida is None:  # sin reconocimiento (el libro no se pudo muestrear): comportamiento anterior
        lbl.configure(text="")
        return
    actual = var.get().strip()
    if reconocida.estado == CONFIABLE:
        var.set(reconocida.hoja)
        lbl.configure(text="✓ Reconocida", foreground=PALETTE["success"])
        return
    if reconocida.estado == AMBIGUA:
        texto = "⚠ Elige: varias posibles (" + ", ".join(reconocida.alternativas[:3]) + ")"
    elif reconocida.estado == AUSENTE:
        texto = "No se encontró" if opcional else "✗ No se encontró: selecciónala"
    else:
        texto = "⚠ Verifica: " + reconocida.motivo
    if actual not in hojas or reconocida.estado == AMBIGUA and actual not in reconocida.alternativas:
        var.set("")
    elif actual:
        texto = f"⚠ '{actual}' no tiene la estructura esperada; verifícala"
    color = PALETTE["text_muted"] if opcional and reconocida.estado == AUSENTE else PALETTE["warning"]
    lbl.configure(text=texto if len(texto) <= 90 else texto[:87] + "…", foreground=color)
