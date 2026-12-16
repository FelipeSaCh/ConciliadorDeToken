import tkinter as tk
from tkinter import ttk

from core.config import (
    COLUMNAS_EXCLUIDAS_AUD_COMP, DEFAULT_SHEET_NAMES, INFO_PARAMETROS_UVT, JERARQUIA_SERIALES, OPTIONAL_SHEETS,
    SHEET_LABELS, SHEET_ORDER,
)
from core.errors import logger
from data import parametros_repo
from ui.dialogs import configurar_categorias_cuentas, configurar_parametros_tributarios
from motor_auditor.comun.cuentas import ordenar_por_prefijos
from motor_auditor.excel.io_excel import cargar_hoja_encabezado_variable
from ui.pages.base import Pagina, aplicar_reconocimiento, asignar_hojas
from ui.theme import PALETTE, fuente
from ui.widgets import (
    SerialesChecklist, boton_contorno, boton_primario, card, chip_info, encabezado_card, habilitar_boton,
)

FILTROS_GRUPO = ["Solo Recibidos", "Solo Emitidos", "Ambos"]


class IndicadorHoja(ttk.Label):
    """Ícono junto al combo; el detalle de avisos y errores va debajo del combo para no ensanchar la columna."""

    def __init__(self, parent, detalle):
        super().__init__(parent, text="", style="SubheaderCard.TLabel", font=(fuente(), 11))
        self.detalle = detalle
        self.detalle.grid_remove()

    def configure(self, cnf=None, **kw):
        texto = kw.pop("text", None)
        color = kw.get("foreground")
        if texto is not None:
            if not texto:
                kw["text"] = ""
                self.detalle.grid_remove()
            elif texto.startswith("✓"):
                kw["text"] = "✓"
                self.detalle.grid_remove()
            else:
                kw["text"] = texto[0] if texto[0] in "⚠✗" else ""
                self.detalle.configure(text=texto.lstrip("⚠✗ "), **({"foreground": color} if color else {}))
                self.detalle.grid()
        return super().configure(cnf, **kw)

    config = configure


class AuditoriaPage(Pagina):
    titulo = "Configurar auditoría"
    descripcion = "Relaciona las hojas del archivo y clasifica los seriales de IVA, base y autorretención."

    def construir(self):
        wrapper = ttk.Frame(self, style="TFrame")  # el desplazamiento lo da el contenedor de página (app)
        wrapper.pack(fill=tk.BOTH, expand=True)
        cabecera = ttk.Frame(wrapper, style="TFrame")
        cabecera.pack(fill=tk.X)
        textos = ttk.Frame(cabecera, style="TFrame")
        textos.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.encabezado(textos)
        self.btn_continuar = boton_primario(cabecera, "Continuar a Conciliar  →", lambda: self.app.show_page("exec"))
        self.btn_continuar.pack(side=tk.RIGHT, anchor="n", pady=(4, 0))

        paneles = ttk.Frame(wrapper, style="TFrame")
        paneles.pack(fill=tk.BOTH, expand=True)
        col_izq = ttk.Frame(paneles, style="TFrame")
        col_izq.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 16))
        col_der = ttk.Frame(paneles, style="TFrame")
        col_der.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._construir_hojas(col_izq)
        for clave in SHEET_ORDER:
            if clave not in OPTIONAL_SHEETS:
                self.app.sheet_vars[clave].trace_add("write", lambda *_: self._validar_configuracion())
        self.filtro_grupo.trace_add("write", lambda *_: self._validar_configuracion())
        self.app.file_path.trace_add("write", lambda *_: self._validar_configuracion())
        self._validar_configuracion()
        self._construir_parametros(col_izq)

        self._card_dc = card(col_der, fill=tk.BOTH, expand=False, pady=(16, 0))
        self.seriales = {
            "aud_comp": SerialesChecklist(
                card(col_der, fill=tk.BOTH, expand=True, before=self._card_dc.master), "Seriales de compras",
                "Marca a qué categoría pertenece cada columna de la hoja AUD-COMP.",
                "Selecciona un archivo y la hoja AUD-COMP.", 80),
            "Aud_dc": SerialesChecklist(
                self._card_dc, "Seriales de devoluciones",
                "Marca a qué categoría pertenece cada columna de la hoja de auditoría de devoluciones.",
                "Selecciona un archivo y la hoja de Devoluciones.", 60),
        }
        for checklist in self.seriales.values():
            checklist.pack(fill=tk.BOTH, expand=True)

    def _construir_hojas(self, parent):
        c = card(parent, fill=tk.X)
        encabezado_card(c, "Estructura de hojas",
                        "Relaciona cada sección con la pestaña de tu archivo.  * Campo obligatorio", pady_sub=(4, 10))
        grid = ttk.Frame(c, style="Card.TFrame")
        grid.pack(fill=tk.X, anchor="n")

        self.combos, self.indicadores = {}, {}
        for i, clave in enumerate(SHEET_ORDER):
            opcional = clave in OPTIONAL_SHEETS
            etiqueta = SHEET_LABELS[clave]
            if opcional and "(opcional)" not in etiqueta:
                etiqueta += " (opcional)"
            self._etiqueta_campo(grid, etiqueta if opcional else etiqueta + "  *").grid(
                row=2 * i, column=0, sticky="w", pady=6, padx=(0, 16))
            combo = ttk.Combobox(grid, textvariable=self.app.sheet_vars[clave], width=20, state="readonly", cursor="hand2")
            combo.grid(row=2 * i, column=1, sticky="ew", pady=6)
            self.combos[clave] = combo
            detalle = ttk.Label(grid, style="SubheaderCard.TLabel", wraplength=260, justify="left")
            detalle.grid(row=2 * i + 1, column=1, columnspan=3, sticky="w", pady=(0, 6))
            self.indicadores[clave] = IndicadorHoja(grid, detalle)
            self.indicadores[clave].grid(row=2 * i, column=3, sticky="w", padx=(10, 0))
            combo.bind("<<ComboboxSelected>>", lambda _e, ind=self.indicadores[clave]: ind.configure(text=""), add="+")
            if clave in ("aud_comp", "Aud_dc"):
                combo.bind("<<ComboboxSelected>>", lambda _e, k=clave: self.refrescar_seriales(k), add="+")
            if opcional:
                self._boton_limpiar(grid, clave, combo).grid(row=2 * i, column=2, padx=(6, 0))

        fila = 2 * len(SHEET_ORDER)
        ttk.Separator(grid).grid(row=fila, column=0, columnspan=4, sticky="ew", pady=6)
        self._etiqueta_campo(grid, "Grupo a procesar  *").grid(row=fila + 1, column=0, sticky="w", pady=6, padx=(0, 16))
        self.filtro_grupo = tk.StringVar(value="")
        ttk.Combobox(grid, textvariable=self.filtro_grupo, values=FILTROS_GRUPO, state="readonly",
                     width=20, cursor="hand2").grid(row=fila + 1, column=1, sticky="ew", pady=6)
        detalle = ttk.Label(grid, style="SubheaderCard.TLabel", wraplength=260, justify="left")
        detalle.grid(row=fila + 2, column=1, columnspan=3, sticky="w", pady=(0, 6))
        aviso = IndicadorHoja(grid, detalle)
        aviso.grid(row=fila + 1, column=3, sticky="w", padx=(10, 0))

        def _validar_grupo(*_):
            if self.filtro_grupo.get():
                aviso.configure(text="✓", foreground=PALETTE["success"])
            else:
                aviso.configure(text="⚠ Elige qué documentos procesar.", foreground=PALETTE["warning"])
        self.filtro_grupo.trace_add("write", _validar_grupo)
        _validar_grupo()
        grid.columnconfigure(1, weight=1)

    @staticmethod
    def _etiqueta_campo(parent, texto, opcional=False):
        return ttk.Label(parent, text=texto, wraplength=210, justify="left",
                         style="FieldLabelOptional.TLabel" if opcional else "FieldLabel.TLabel")

    def _boton_limpiar(self, parent, clave, combo):
        def limpiar():
            self.app.sheet_vars[clave].set("")
            combo.event_generate("<<ComboboxSelected>>")
        btn = tk.Button(parent, text="✕", command=limpiar, width=2, pady=3,
                        bg=PALETTE["surface"], fg=PALETTE["text_muted"], activebackground=PALETTE["surface_alt"],
                        font=(fuente(), 10), relief="flat", bd=0, highlightthickness=0, cursor="hand2")
        btn.bind("<Enter>", lambda e: btn.configure(fg=PALETTE["danger"]))
        btn.bind("<Leave>", lambda e: btn.configure(fg=PALETTE["text_muted"]))
        return btn

    def _construir_parametros(self, parent):
        c = card(parent, fill=tk.X, pady=(16, 0))
        encabezado_card(c, "Parámetros tributarios")
        fila = ttk.Frame(c, style="Card.TFrame")
        fila.pack(fill=tk.X, pady=(10, 0))
        self.lbl_uvt = ttk.Label(fila, style="FieldLabel.TLabel", wraplength=380, justify="left")
        self.lbl_uvt.pack(side=tk.LEFT)
        chip_info(fila, "Parámetros tributarios", INFO_PARAMETROS_UVT).pack(side=tk.LEFT, padx=(6, 0))
        botones = ttk.Frame(c, style="Card.TFrame")
        botones.pack(fill=tk.X, pady=(12, 0))
        botones.columnconfigure((0, 1), weight=1, uniform="botones")
        boton_contorno(botones, "⚙  UVT y bases mínimas", self._abrir_parametros).grid(
            row=0, column=0, sticky="ew", padx=(0, 4))
        boton_contorno(botones, "Categorías de cuentas", self._abrir_categorias).grid(
            row=0, column=1, sticky="ew", padx=(4, 0))
        self._refrescar_resumen_uvt()

    def _refrescar_resumen_uvt(self):
        datos = parametros_repo.cargar()
        anio = max(datos["uvt"])
        valor = f"{datos['uvt'][anio]:,.0f}".replace(",", ".")
        desde, bases = datos["bases"][-1]
        self.lbl_uvt.configure(text=f"UVT {anio}: ${valor}  ·  Vigencia desde {desde}: "
                                    f"compras {bases['compras']:g} / servicios {bases['servicios']:g} UVT")

    def _abrir_parametros(self):
        if configurar_parametros_tributarios(self.winfo_toplevel()):
            self._refrescar_resumen_uvt()

    def _abrir_categorias(self):
        if configurar_categorias_cuentas(self.winfo_toplevel()):
            for clave in self.seriales:
                self.refrescar_seriales(clave)

    def refrescar_seriales(self, clave):
        ruta = self.app.file_path.get()
        hoja = self.app.sheet_vars[clave].get().strip()
        checklist = self.seriales[clave]
        if not ruta or not hoja or hoja not in self.app.hojas_disponibles:
            checklist.poblar([])
            self._ajustar_devoluciones()
            return
        try:
            df = cargar_hoja_encabezado_variable(ruta, hoja)
        except Exception as e:
            logger.warning(f"No se pudieron leer las columnas de '{hoja}': {e}")
            checklist.poblar([])
            self._ajustar_devoluciones()
            return

        columnas = [
            str(c).strip() for c in df.columns
            if str(c).strip() and not str(c).strip().startswith("Unnamed")
            and str(c).strip() not in COLUMNAS_EXCLUIDAS_AUD_COMP and not df[c].dropna().empty
        ]
        checklist.poblar(ordenar_por_prefijos(columnas, JERARQUIA_SERIALES))
        self._ajustar_devoluciones()

    def _validar_configuracion(self):
        completa = bool(self.app.file_path.get() and self.filtro_grupo.get()) and all(
            self.app.sheet_vars[c].get().strip() for c in SHEET_ORDER if c not in OPTIONAL_SHEETS)
        habilitar_boton(self.btn_continuar, completa)
        if hasattr(self.app, "marcar_paso") and self.app.nav_buttons:
            self.app.marcar_paso("config", completa)

    def _ajustar_devoluciones(self):
        self._card_dc.master.pack_configure(expand=bool(self.seriales["Aud_dc"].vars))

    def obtener_seriales(self):
        """{'iva', 'base', 'base2', 'iva_dc', 'base_dc', 'base2_dc', 'ret', 'reteiva'}: seriales por categoría."""
        res = {}
        for clave, sufijo in (("aud_comp", ""), ("Aud_dc", "_dc")):
            for cat in ("iva", "base", "base2"):
                res[f"{cat}{sufijo}"] = self.seriales[clave].seleccionados(cat)
        res["ret"] = self.seriales["aud_comp"].seleccionados("autorretenedor")
        res["reteiva"] = self.seriales["aud_comp"].seleccionados("reteiva")
        return res

    def on_archivo_cargado(self, hojas):
        rec = self.app.reconocimiento
        for clave, combo in self.combos.items():
            asignar_hojas(combo, self.app.sheet_vars[clave], hojas, clave in OPTIONAL_SHEETS, reiniciar=rec is None)
            aplicar_reconocimiento(self.app.sheet_vars[clave], self.indicadores[clave],
                                   rec.resultados.get(clave) if rec else None, hojas, clave in OPTIONAL_SHEETS)

    def on_archivo_liberado(self):
        for clave, combo in self.combos.items():
            combo['values'] = []
            self.indicadores[clave].configure(text="")
            self.app.sheet_vars[clave].set("" if clave in OPTIONAL_SHEETS else DEFAULT_SHEET_NAMES[clave])
        for checklist in self.seriales.values():
            checklist.poblar([])
        self._ajustar_devoluciones()