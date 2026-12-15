# CLAUDE.md

Guidance for working in this repository.

## What this is

**Auditor** ("Conciliador DIAN vs Contabilidad"): a Windows desktop app (Tkinter + pandas + openpyxl) for a
Colombian accounting firm. It reconciles DIAN electronic invoices (the "Token" sheet) against the company's
accounting ledger (AUD-COMP sheet) inside one Excel workbook, and writes results, highlighting and tax alerts
(withholding/retefuente, reteIVA, IVA, invoice support per the Estatuto Tributario) back **into the same workbook**.

- All code, identifiers, UI text, logs and commit messages are in **Spanish**. Keep it that way.
- `README.md` and `CHANGELOG.md` are **out of date**: they describe the old flat layout (`app.py`, `excel_engine.py`)
  and v1.x. Trust the code. The version lives in `version.py` (currently 2.4.x).

## Commands

```powershell
venv\Scripts\activate
pip install -r requirements.txt
python main.py                                   # run the GUI
python run_tests.py                              # all tests (unittest discovery over tests/)
python -m unittest tests.test_alertas_retencion  # one module
python -m unittest tests.test_reproceso.TestReproceso.test_token_siempre_se_reescribe  # one test
build.bat                                        # Nuitka build -> installer (Inno Setup) and/or portable .zip
publicar.bat                                     # publish built installer to the network server (auto-update)
```

- There is no linter or formatter config. Lines run up to about 120 chars.
- `set AUTORRETENEDORES_JSON=path\autorretenedores.json` lets `tests/test_listado_json.py` check a real listing.
  Without it, the test uses the network folder.
- Release flow: bump `version.py` → `build.bat` (builds `dist/main.dist/Auditor.exe`, then
  `instaladores/Auditor_Setup_<ver>.exe` and/or `Auditor_Portable_<ver>.zip`) → `publicar.bat` (copies the installer
  and writes `version.json` on the server; `actualizador.py` in clients picks it up).

## Architecture

Layered packages. Imports go downward only: `ui` → `services` → `data` / `shared` → `core`.

| Package | Role |
|---|---|
| `core/config.py` | **All** constants: sheet names, column lists, PUC category rules, UVT/withholding tables, tax treatments, alert guide text, file paths, portable-mode detection. Change business rules here first. |
| `core/errors.py` | `ErrorUsuario` (user's fault, shown as a warning) vs `ErrorSistema` (bug or IO). Also the file logger `conciliador` and the `Reportador` mixin (`_reportar` = log + progress callback). |
| `services/conciliacion/` | The reconciliation engine. `motor.ConciliadorAuditoria.ejecutar()` orchestrates: `preparacion` (load and normalize Token/AUD-COMP/returns) → `alertas` (withholding and IVA tax alerts) → `emparejamiento` (DIAN↔accounting↔returns matching by Num.Ext + NIT, fuzzy fallback, novelties) → `escritura` (write `DIAN VS CONT`, inject columns into AUD-COMP, colors). |
| `services/token_service.py` | `FormateadorToken`: rebuilds the Token sheet's computed columns (`CONCEPTO, TERCERO, TIPO, TIPO-DETALLE, BASE, Num.Ext`) from the Contabilidad/Terceros sheets. The engine **always** re-runs it first. |
| `services/movimientos_service.py` | `TransformadorMovimientos`: pivots raw ledger movement sheets into `MOVS_AUD` (one column per account, called "serial"). |
| `services/reportes/` | IVA report (sheet + PDF via reportlab) and the PDF error memo (`acta_errores`). |
| `data/` | Repositories for shared editable data: autorretenedores listing (JSON), tax parameters / account categories / withholding concepts (JSON), withholding table (`TABLA_DE_RETENCIONES.xlsx`), per-company profile. `data/almacen.py` (`leer_json`, `guardar_json`) holds the server → local pattern; use it for any new shared JSON. |
| `shared/` | Helpers: Excel IO, header/NIT/Num.Ext normalization, PUC account classification, sheet auto-detection (`hojas.resolver_hojas`), totals rows, hand-typed dates (`fechas`). `shared/archivos.py` (`escritura_atomica`, `guardar_json_atomico`, `bloqueo`, `respaldar`) is the only place that writes files safely, and it has no project imports, because `publicar.py` uses it too. |
| `ui/` | Tkinter app. `app.py` holds the sidebar `NAVEGACION` (pages in `ui/pages/`). `worker.EjecutorSegundoPlano` runs services in a thread and sends callbacks to the UI thread through a queue. `dialogs.py` holds the parameter editors. |
| `actualizador.py` | Auto-update check against the network share (installed mode only). |

The workflow in the UI: **1 Formatear token → 2 Movimientos → 3 Configurar auditoría** (pick sheets and assign
AUD-COMP account columns to categories iva/base/base2/autorretenedor(retefuente)/reteiva, pre-selected by PUC prefix
rules) **→ 4 Conciliar**.

## Key invariants and gotchas

- **Re-processing must be idempotent.** Users run the reconciliation again and again on the same workbook. Injected
  columns (`escritura.COLUMNAS_INYECTADAS`, `NOMBRES_INYECTADOS`) must be removed or replaced, never duplicated.
  Computed Token columns are always rebuilt. Every column the app injects must also be listed in
  `config.COLUMNAS_EXCLUIDAS_AUD_COMP`, so it is never mistaken for an account serial. `tests/test_reproceso.py`
  guards this. Run it after any change to the engine or writing code.
- **Preserve the user's workbook.** All saves go through `shared/excel_io.py` (`escritor_excel`,
  `guardar_libro_openpyxl`). These write to a temp copy, then `os.replace`; macros are kept; a file locked by Excel
  becomes an `ErrorUsuario`. Before each replace, the original is copied to `<BASE_DIR>/respaldos`
  (`respaldar_libro`, last `RESPALDOS_POR_LIBRO` per workbook), because openpyxl drops charts, shapes and other
  objects it does not support. After the save, `shared/xlsx_cache.restaurar_resultados` puts back the cached formula
  results that openpyxl drops. `shared/xlsx_rapido.LibroXlsx` edits the ZIP directly when a fast sheet replace is
  needed. Never call `wb.save()` on the user's file directly.
  - `escritura.inyectar_columnas` maps results to AUD-COMP rows **by position**. If the row count read by pandas
    differs from the rows in the sheet, it raises `ErrorUsuario` and nothing is saved. Never weaken this check: a
    mismatch would shift every alert onto another voucher. The user's own fills and fonts must survive
  (`token_service.COLORES_PROGRAMA` tells program colors apart from user colors).
- **Data locations** (`core/config.py`):
  - Installed mode: shared data lives on the network share `CARPETA_SERVIDOR`
    (`\\SRV-CONTAB\...\Documentos_auditor`). Local fallback is `~/ConciliadorDIAN/`. Factory defaults are in
    `config.py` and `assets/`.
  - The data repos read server → local copy → factory default. They save to **both** the server and the local copy,
    with a cross-user `.lock` file (`shared.archivos.bloqueo`).
  - The autorretenedores listing keeps `autorretenedores_copia.json` locally. If the server is unreachable, the
    reconciliation uses that copy and says so in the console. Without the copy, the listing counts as empty.
  - **Portable mode** (compiled exe with no `unins*.exe` beside it, or `datos\portable.txt` present) uses only
    `datos\` next to the exe, needs no server, and asks for a password (`ui/acceso.py`, SHA-256 in config).
  - Logs go to `<BASE_DIR>/logs/conciliador.log`.
- **Untracked required assets.** `.gitignore` excludes `*.xlsx` and `puc.json`. So `assets/TABLA_DE_RETENCIONES.xlsx`
  and `assets/puc.json` are **not in git**, but both the app and the tests need them. Do not delete them.
- `PERFIL_TRIBUTARIO_ACTIVO = False`: the company-tax-profile module (contributor type, IVA periodicity, reteIVA
  obligation) is switched off. With it off, the code assumes the company is a withholding agent. Keep the
  profile-dependent code paths behind this flag.
- Withholding logic (`services/conciliacion/alertas.py`):
  - Minimum base = UVT of the voucher's year × UVT count of its table row, adjusted to the vigencia in force on the
    voucher date (`parametros_repo.uvt_en_fecha`).
    - `TABLA_DE_RETENCIONES.xlsx` holds the bases of the norm in force **today**.
    - A row whose UVT count equals a concept in today's vigencia takes that concept's value on the voucher date.
      For example, compras is 10 UVT today and was 27 UVT before Dcto. 572/2025.
    - A year without a UVT uses the nearest earlier year. That case, and vouchers without a date, are reported in
      the console (`resultado.attrs['avisos']`).
  - The concept comes from the 2365xx account used, else from the third party's history, else from the expense
    account (longest prefix wins).
  - The rate is parsed from the withholding account name, e.g. "(2.5%)".
  - Comments in the autorretenedores listing map to treatments through `TRATAMIENTOS_LISTADO`; the first match wins.
- When you add or change an alert, also update `config.GUIA_ALERTAS`. It drives the in-app "?" guide and the manual.
  `alertas.tipo_alerta` must still recognize the alert text.
- Tax amounts are compared with tolerance: the larger of `UMBRAL_TOLERANCIA` ($50) and `TOLERANCIA_RELATIVA` × value.
- Sheet names are auto-resolved: configured name first, then by name, then by column signature
  (`shared/hojas.py`). Headers are found dynamically (`cargar_hoja_encabezado_variable`) and normalized with
  `limpiar_encabezados`. `buscar_columna` ignores case and surrounding whitespace, but not accents. For
  accent- and punctuation-insensitive matching, use `shared.texto.clave_columna` / `normalizar_ascii`.

## Tests

- Tests use `unittest` and inherit from `tests.base.PruebaBase`. It patches `parametros_repo` and
  `tabla_retenciones_repo` to factory values and the assets table, so tests never touch the network folder. It also
  points the workbook backups (`excel_io.CARPETA_RESPALDOS`) to a temp dir.
- `tests/test_revision_contable.py` and `tests/test_proteccion.py` hold the regressions from the December 2026 review
  (`docs/revision-contable-y-arquitectura.md`).
- End-to-end tests build a synthetic workbook with `tests/libro_prueba.crear_libro` in a temp dir, and mock
  `GestorAutorretenedores.como_dataframe`.
- Real client Excel files must never be committed (`*.xlsx` is ignored for this reason).
