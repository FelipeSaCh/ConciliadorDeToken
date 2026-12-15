from tkinter import messagebox, ttk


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