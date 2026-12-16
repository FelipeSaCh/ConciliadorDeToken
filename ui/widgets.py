import tkinter as tk
from tkinter import messagebox, ttk

from core.config import CATEGORIAS_EXCLUYENTES, CATEGORY_COLORS
from data import parametros_repo
from motor_auditor.comun.cuentas import nombre_cuenta, pertenece_a_categoria
from ui.theme import PALETTE, fuente, fuente_titulo


def _desplazar(canvas, event):
    num = getattr(event, "num", None)
    if num == 4:
        canvas.yview_scroll(-3, "units")
    elif num == 5:
        canvas.yview_scroll(3, "units")
    else:
        canvas.yview_scroll(int(-1 * (event.delta / 120) * 3), "units")


class _CanvasDesplazable(ttk.Frame):
    """Frame con canvas + scrollbar vertical y rueda del mouse acotada al propio widget."""

    def __init__(self, parent, bg, estilo, height=None, **kwargs):
        super().__init__(parent, style=estilo, **kwargs)
        opciones = {"height": height} if height else {}
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, **opciones)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style=estilo)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.actualizar_scrollregion())
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._window, width=e.width))
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind_all(seq, self._on_wheel, add="+")

    def actualizar_scrollregion(self):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _contenedor_del_evento(self, event):
        try:
            w = self.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return None
        while w is not None:
            if w is self or self._cede_a(w):
                return w
            w = getattr(w, "master", None)
        return None

    def _cede_a(self, widget):
        return False

    def _on_wheel(self, event):
        if self._contenedor_del_evento(event) is self:
            _desplazar(self.canvas, event)


class PaginaDesplazable(tk.Frame):
    """Contenedor de página que se adapta a la ventana: llena el espacio disponible y, si el contenido no cabe
    (pantallas pequeñas o ventana reducida), muestra barras de desplazamiento vertical/horizontal.

    La rueda del mouse desplaza la página salvo sobre widgets con desplazamiento propio (listas, tablas, consola).
    """

    CON_SCROLL_PROPIO = (tk.Text, tk.Listbox, ttk.Treeview)

    def __init__(self, parent, bg=None, horizontal=True):
        bg = bg or PALETTE["bg"]
        self._horizontal = horizontal
        super().__init__(parent, bg=bg)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, width=1, height=1)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self._sy = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self._sx = ttk.Scrollbar(self, orient="horizontal", command=self.canvas.xview)
        self._sy.grid(row=0, column=1, sticky="ns")
        self._sx.grid(row=1, column=0, sticky="ew")
        self._sy.grid_remove()
        self._sx.grid_remove()
        self.canvas.configure(yscrollcommand=self._sy.set, xscrollcommand=self._sx.set)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._ventana = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", self._ajustar, add="+")
        self.canvas.bind("<Configure>", self._ajustar, add="+")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.bind_all(seq, self._rueda, add="+")
        self.canvas.bind_all("<Shift-MouseWheel>", lambda e: self._rueda(e, horizontal=True), add="+")

    def _ajustar(self, _e=None):
        req_w, req_h = self.inner.winfo_reqwidth(), self.inner.winfo_reqheight()
        vis_w, vis_h = self.canvas.winfo_width(), self.canvas.winfo_height()
        if vis_w <= 1 or vis_h <= 1:
            return
        if not self._horizontal:
            req_w = vis_w
        ancho, alto = max(req_w, vis_w), max(req_h, vis_h)
        self.canvas.itemconfigure(self._ventana, width=ancho, height=alto)
        self.canvas.configure(scrollregion=(0, 0, ancho, alto))
        for barra, sobra in ((self._sy, req_h > vis_h), (self._sx, req_w > vis_w)):
            if sobra and not barra.winfo_ismapped():
                barra.grid()
            elif not sobra and barra.winfo_ismapped():
                barra.grid_remove()
        if req_h <= vis_h:
            self.canvas.yview_moveto(0)
        if req_w <= vis_w:
            self.canvas.xview_moveto(0)

    def _rueda(self, event, horizontal=False):
        barra = self._sx if horizontal else self._sy
        if not self.winfo_ismapped() or not barra.winfo_ismapped():
            return
        try:
            w = self.winfo_containing(event.x_root, event.y_root)
        except (KeyError, tk.TclError):
            return
        while w is not None and w is not self:
            if isinstance(w, self.CON_SCROLL_PROPIO) or (isinstance(w, tk.Canvas) and w is not self.canvas):
                return
            w = getattr(w, "master", None)
        if w is not self:
            return
        if horizontal:
            num = getattr(event, "num", None)
            self.canvas.xview_scroll(-3 if num == 4 else 3 if num == 5 else int(-1 * (event.delta / 120) * 3), "units")
        else:
            _desplazar(self.canvas, event)


class ScrollableChecklist(_CanvasDesplazable):
    def __init__(self, parent, height=300, **kwargs):
        super().__init__(parent, PALETTE["surface"], "Card.TFrame", height=height, **kwargs)
        self.scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

    def limpiar(self):
        for w in self.inner.winfo_children():
            w.destroy()

    def mensaje(self, texto):
        ttk.Label(self.inner, text=texto, style="SubheaderCard.TLabel").pack(anchor="w", padx=8, pady=12)

    def actualizar_scrollregion(self):
        self.canvas.update_idletasks()
        super().actualizar_scrollregion()


def card(parent, **pack_kwargs):
    outer = tk.Frame(parent, bg=PALETTE["border"])
    inner = ttk.Frame(outer, style="Card.TFrame", padding=20)
    inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
    outer.pack(**pack_kwargs)
    return inner


def encabezado_card(parent, titulo, subtitulo=None, pady_sub=(4, 16)):
    ttk.Label(parent, text=titulo, style="CardHeader.TLabel").pack(anchor="w")
    if subtitulo:
        ttk.Label(parent, text=subtitulo, style="SubheaderCard.TLabel").pack(anchor="w", pady=pady_sub)


def boton_primario(parent, text, command):
    btn = tk.Button(
        parent, text=text, command=command, font=fuente_titulo(10),
        bg=PALETTE["primary"], fg=PALETTE["primary_fg"],
        activebackground=PALETTE["primary_active"], activeforeground=PALETTE["primary_fg"],
        disabledforeground="#F3F4F6", relief="flat", bd=0, highlightthickness=0, padx=18, pady=8, cursor="hand2",
    )
    btn.bind("<Enter>", lambda e: btn.configure(bg=PALETTE["primary_hover"]) if btn["state"] != "disabled" else None)
    btn.bind("<Leave>", lambda e: btn.configure(bg=PALETTE["primary"]) if btn["state"] != "disabled" else None)
    return btn


def boton_contorno(parent, text, command, color_hover=None):
    hover = color_hover or PALETTE["text_muted"]
    btn = tk.Button(parent, text=text, command=command, font=(fuente(), 10), bg=PALETTE["surface"], fg=PALETTE["text"],
                    activebackground=PALETTE["surface_alt"], activeforeground=color_hover or PALETTE["text"],
                    disabledforeground=PALETTE["disabled"], relief="flat", bd=0,
                    highlightthickness=1, highlightbackground=PALETTE["border_strong"],
                    highlightcolor=PALETTE["primary"], padx=14, pady=7, cursor="hand2")

    def _entrar(_e):
        if btn["state"] != "disabled":
            btn.configure(bg=PALETTE["surface_alt"], highlightbackground=hover, fg=color_hover or PALETTE["text"])

    btn.bind("<Enter>", _entrar)
    btn.bind("<Leave>", lambda e: btn.configure(bg=PALETTE["surface"], highlightbackground=PALETTE["border_strong"],
                                                fg=PALETTE["text"]))
    return btn


def boton_secundario(parent, text, command, **kwargs):
    return ttk.Button(parent, text=text, style="Secondary.TButton", command=command, cursor="hand2", **kwargs)


def habilitar_boton(btn, habilitado):
    btn.configure(state="normal" if habilitado else "disabled",
                  bg=PALETTE["primary"] if habilitado else PALETTE["disabled"])


def leyenda_categorias(parent):
    for etiqueta, clave in (("IVA", "iva"), ("Base", "base"), ("Base 2", "base2"), ("Retefuente", "autorretenedor"),
                            ("ReteIVA", "reteiva")):
        if clave not in CATEGORY_COLORS:
            continue
        item = tk.Frame(parent, bg=PALETTE["surface"])
        item.pack(side=tk.LEFT, padx=(0, 18))
        tk.Frame(item, bg=CATEGORY_COLORS[clave], width=10, height=10).pack(side=tk.LEFT, padx=(0, 6))
        tk.Label(item, text=etiqueta, bg=PALETTE["surface"], fg=PALETTE["text_muted"], font=(fuente(), 9)).pack(side=tk.LEFT)


def chip_info(parent, titulo, texto, bg=None):
    """Ícono ⓘ que muestra una explicación al hacer clic."""
    bg = bg or PALETTE["surface"]
    chip = tk.Label(parent, text="ⓘ", bg=bg, fg=PALETTE["primary"], cursor="hand2", font=(fuente(), 11))
    chip.bind("<Button-1>", lambda _e: messagebox.showinfo(titulo, texto, parent=chip.winfo_toplevel()))
    chip.bind("<Enter>", lambda _e: chip.configure(fg=PALETTE["primary_hover"]))
    chip.bind("<Leave>", lambda _e: chip.configure(fg=PALETTE["primary"]))
    return chip


ABREV_CATEGORIAS = {"iva": "IVA", "base": "BASE", "base2": "B2", "autorretenedor": "RET", "reteiva": "RIVA"}
ENCABEZADO_CATEGORIAS = {"iva": "IVA", "base": "Base", "base2": "Base 2", "autorretenedor": "Retef.",
                         "reteiva": "ReteIVA"}
ANCHO_CHIP = 7


def texto_contraste(color):
    r, g, b = (int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return "#1F2937" if 0.299 * r + 0.587 * g + 0.114 * b > 160 else "#FFFFFF"


class Tooltip:
    def __init__(self, widget, texto):
        self.widget, self.texto, self._ventana = widget, texto, None
        widget.bind("<Enter>", self._mostrar, add="+")
        widget.bind("<Leave>", self._ocultar, add="+")

    def _mostrar(self, _e=None):
        if self._ventana or self.widget.winfo_reqwidth() <= self.widget.winfo_width():
            return
        self._ventana = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{self.widget.winfo_rootx()}+{self.widget.winfo_rooty() + self.widget.winfo_height() + 2}")
        tk.Label(tw, text=self.texto, bg=PALETTE["text"], fg=PALETTE["surface"], font=(fuente(), 9),
                 padx=8, pady=4).pack()

    def _ocultar(self, _e=None):
        if self._ventana:
            self._ventana.destroy()
            self._ventana = None


def chip_toggle(parent, color, var, texto=" "):
    chip = tk.Label(parent, text=texto, width=ANCHO_CHIP, bg=PALETTE["border"], relief="flat", cursor="hand2",
                    font=(fuente(), 8, "bold"), pady=3)

    def refrescar(*_):
        activo = var.get()
        chip.configure(bg=color if activo else PALETTE["border"],
                       fg=texto_contraste(color) if activo else "#9CA3AF")

    chip.bind("<Button-1>", lambda _e: var.set(not var.get()))
    var.trace_add("write", refrescar)
    refrescar()
    return chip


def categoria_inicial(columna, categoria):
    return pertenece_a_categoria(columna, categoria, parametros_repo.reglas_actuales())


def etiqueta_serial(columna):
    """Agrega el nombre PUC cuando el encabezado solo trae el código."""
    col = str(columna).strip()
    nombre = nombre_cuenta(col)
    return f"{col}  ·  {nombre}" if nombre and not any(ch.isalpha() for ch in col) else col


class SerialesChecklist(ttk.Frame):
    """Buscador + lista de seriales (columnas) con chips por categoría (IVA/BASE/BASE 2/Autorretenedor)."""

    def __init__(self, parent, titulo, subtitulo, texto_vacio, height):
        super().__init__(parent, style="Card.TFrame")
        self.texto_vacio = texto_vacio
        self.vars = {}
        self._filas = {}
        self._columnas = []

        encabezado_card(self, titulo, subtitulo, pady_sub=(4, 0))

        fila_busqueda = ttk.Frame(self, style="Card.TFrame")
        fila_busqueda.pack(fill=tk.X, pady=(14, 8))
        ttk.Label(fila_busqueda, text="Buscar cuenta", style="FieldLabelOptional.TLabel").pack(side=tk.LEFT, padx=(0, 12))
        self.busqueda = tk.StringVar()
        self.busqueda.trace_add("write", lambda *_: self._filtrar())
        self.solo_marcados = tk.BooleanVar(value=False)
        self.solo_marcados.trace_add("write", lambda *_: self._filtrar())
        ttk.Checkbutton(fila_busqueda, text="Solo marcados", variable=self.solo_marcados,
                        style="Card.TCheckbutton", cursor="hand2").pack(side=tk.RIGHT, padx=(12, 0))
        limpiar = tk.Button(fila_busqueda, text="✕", command=lambda: self.busqueda.set(""), bg=PALETTE["surface"],
                            fg=PALETTE["text_muted"], activebackground=PALETTE["surface_alt"], font=(fuente(), 10),
                            relief="flat", bd=0, highlightthickness=0, width=2, pady=2, cursor="hand2")
        limpiar.pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Entry(fila_busqueda, textvariable=self.busqueda).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.lista = ScrollableChecklist(self, height=height)
        cabecera = tk.Frame(self, bg=PALETTE["surface"], padx=10)
        cabecera.pack(fill=tk.X, padx=(0, self.lista.scrollbar.winfo_reqwidth()), pady=(4, 0))
        cabecera.columnconfigure(0, weight=1, minsize=1)
        tk.Label(cabecera, text="Cuenta", bg=PALETTE["surface"], fg=PALETTE["text_muted"], font=(fuente(), 8, "bold"),
                 anchor="w").grid(row=0, column=0, sticky="ew", padx=(0, 16))
        self._contadores = {}
        for i, cat in enumerate(CATEGORY_COLORS, start=1):
            tk.Label(cabecera, text=ENCABEZADO_CATEGORIAS.get(cat, cat), width=ANCHO_CHIP, bg=PALETTE["surface"],
                     fg=PALETTE["text_muted"], font=(fuente(), 8, "bold")).grid(row=0, column=i, padx=(6, 0))
            self._contadores[cat] = tk.Label(cabecera, text="0", width=ANCHO_CHIP, bg=PALETTE["surface"],
                                             fg=PALETTE["text_muted"], font=(fuente(), 8))
            self._contadores[cat].grid(row=1, column=i, padx=(6, 0))
        self._conteo_pendiente = None
        tk.Frame(self, bg=PALETTE["border"], height=1).pack(fill=tk.X, pady=(4, 0))
        self.lista.pack(fill=tk.BOTH, expand=True)
        self.poblar([])

    def poblar(self, columnas):
        self.lista.limpiar()
        self.vars, self._filas, self._columnas = {}, {}, list(columnas)
        self._contar()
        if not columnas:
            self.lista.mensaje(self.texto_vacio)
            self.lista.actualizar_scrollregion()
            return

        for col in columnas:
            fila = tk.Frame(self.lista.inner, bg=PALETTE["surface"])
            contenido = tk.Frame(fila, bg=PALETTE["surface"], padx=10, pady=7)
            contenido.pack(fill=tk.X)
            contenido.columnconfigure(0, weight=1, minsize=1)
            lbl = tk.Label(contenido, text=etiqueta_serial(col), bg=PALETTE["surface"], fg=PALETTE["text"],
                           font=(fuente(), 10), anchor="w", width=1)
            lbl.grid(row=0, column=0, sticky="ew", padx=(0, 16))
            Tooltip(lbl, etiqueta_serial(col))

            vars_col = {}
            for i, (cat, color) in enumerate(CATEGORY_COLORS.items(), start=1):
                var = tk.BooleanVar(value=categoria_inicial(col, cat))
                var.trace_add("write", lambda *_: self._programar_conteo())
                chip_toggle(contenido, color, var, ABREV_CATEGORIAS.get(cat, " ")).grid(row=0, column=i, padx=(6, 0))
                vars_col[cat] = var
            self._hacer_excluyentes(vars_col)
            self.vars[col] = vars_col
            self._filas[col] = (fila, contenido, lbl)

        self._contar()
        if self.busqueda.get() or self.solo_marcados.get():
            self.solo_marcados.set(False)
            self.busqueda.set("")
        else:
            self._filtrar()

    def _programar_conteo(self):
        if self._conteo_pendiente is None:
            self._conteo_pendiente = self.after_idle(self._contar)

    def _contar(self):
        self._conteo_pendiente = None
        for cat, lbl in self._contadores.items():
            n = sum(v[cat].get() for v in self.vars.values())
            lbl.configure(text=str(n), fg=PALETTE["text"] if n else PALETTE["text_muted"],
                          font=(fuente(), 8, "bold" if n else "normal"))

    @staticmethod
    def _hacer_excluyentes(vars_col):
        grupo = [vars_col[c] for c in CATEGORIAS_EXCLUYENTES if c in vars_col]
        for var in grupo:
            def _trace(*_, activa=var):
                if activa.get():
                    for otra in grupo:
                        if otra is not activa:
                            otra.set(False)
            var.trace_add("write", _trace)

    def _filtrar(self):
        termino = self.busqueda.get().strip().lower()
        solo_marcados = self.solo_marcados.get()
        for fila, _, _ in self._filas.values():
            fila.pack_forget()
        visibles = 0
        for col in self._columnas:
            if col not in self._filas:
                continue
            fila, contenido, lbl = self._filas[col]
            marcado = any(v.get() for v in self.vars[col].values())
            if termino in str(lbl.cget("text")).lower() and (marcado or not solo_marcados):
                fondo = PALETTE["surface"] if visibles % 2 == 0 else PALETTE["surface_alt"]
                for w in (fila, contenido, lbl):
                    w.configure(bg=fondo)
                fila.pack(fill=tk.X)
                visibles += 1
        self.lista.actualizar_scrollregion()

    def seleccionados(self, categoria):
        return [col for col, v in self.vars.items() if v[categoria].get()]