"""Contraseña de acceso de la versión portable."""
import hashlib
import hmac

from core.config import APP_NAME, CLAVE_PORTABLE_SHA256, INTENTOS_CLAVE_PORTABLE, SAL_CLAVE_PORTABLE


def clave_valida(clave):
    huella = hashlib.sha256((SAL_CLAVE_PORTABLE + str(clave)).encode("utf-8")).hexdigest()
    return hmac.compare_digest(huella, CLAVE_PORTABLE_SHA256)


def solicitar_clave():
    """Pide la contraseña de la versión portable. True si es correcta; False si se cancela o se agotan los intentos."""
    import tkinter as tk
    from tkinter import messagebox, ttk

    from ui.theme import aplicar_icono, configurar_estilos

    raiz = tk.Tk()
    raiz.title(f"{APP_NAME} - Versión portable")
    raiz.resizable(False, False)
    try:
        configurar_estilos(raiz)
        aplicar_icono(raiz)
    except Exception:
        pass
    estado = {"ok": False, "intentos": 0}
    marco = ttk.Frame(raiz, padding=24)
    marco.pack(fill=tk.BOTH, expand=True)
    ttk.Label(marco, text="Versión portable", font=("Segoe UI", 12, "bold")).pack(anchor="w")
    ttk.Label(marco, text="Ingresa la contraseña para continuar.").pack(anchor="w", pady=(4, 12))
    clave = tk.StringVar()
    entrada = ttk.Entry(marco, textvariable=clave, show="•", width=32)
    entrada.pack(fill=tk.X)
    aviso = ttk.Label(marco, text="", foreground="#C00000")
    aviso.pack(anchor="w", pady=(6, 0))

    def aceptar(_=None):
        if clave_valida(clave.get()):
            estado["ok"] = True
            raiz.destroy()
            return
        estado["intentos"] += 1
        restantes = INTENTOS_CLAVE_PORTABLE - estado["intentos"]
        if restantes <= 0:
            messagebox.showerror("Acceso denegado", "Contraseña incorrecta. Se agotaron los intentos.", parent=raiz)
            raiz.destroy()
            return
        clave.set("")
        aviso.config(text=f"Contraseña incorrecta. Intentos restantes: {restantes}.")
        entrada.focus_set()

    botones = ttk.Frame(marco)
    botones.pack(fill=tk.X, pady=(16, 0))
    ttk.Button(botones, text="Cancelar", command=raiz.destroy).pack(side=tk.RIGHT)
    ttk.Button(botones, text="Ingresar", command=aceptar).pack(side=tk.RIGHT, padx=(0, 8))
    entrada.bind("<Return>", aceptar)
    raiz.bind("<Escape>", lambda _: raiz.destroy())
    raiz.update_idletasks()
    raiz.geometry(f"+{(raiz.winfo_screenwidth() - raiz.winfo_width()) // 2}"
                  f"+{(raiz.winfo_screenheight() - raiz.winfo_height()) // 3}")
    entrada.focus_force()
    raiz.mainloop()
    return estado["ok"]