# CLAUDE.md

Guidance for working in this repository.

## What this is

**Auditor** ("Conciliador DIAN vs Contabilidad"): a Windows desktop app (Tkinter + pandas + openpyxl) for a
Colombian accounting firm. It reconciles DIAN electronic invoices (the "Token" sheet) against the company's
accounting ledger (AUD-COMP sheet) inside one Excel workbook, and writes results, highlighting and tax alerts
(withholding/retefuente, reteIVA, IVA, invoice support per the Estatuto Tributario) back **into the same workbook**.

- All code, identifiers, UI text, logs and commit messages are in **Spanish**. Keep it that way.
- `README.md` (Spanish) describes the current layout and workflow. `CHANGELOG.md` is **out of date**: it stops at
  v1.x. Trust the code. The version lives in `version.py` (currently 2.4.x).

## Commands

```powershell
venv\Scripts\activate
pip install -e ..\motor-auditor[pdf,rapido]     # development: the engine library, from its repo next to this one
pip install -r requirements.txt                  # (requirements pins the library from GitHub by tag)
python main.py                                   # run the GUI
python run_tests.py                              # app tests (unittest discovery over tests/)
python -m unittest tests.test_integracion_app    # one module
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

The engine is the library **`motor_auditor`**, in its own repo (`../motor-auditor`,
`https://github.com/FelipeSaCh/motor_auditor`). It has its own README, CLAUDE.md and tests. Engine and business-rule
changes (alerts, matching, writing, sheet recognition, factory data) belong **there**: release a new tag and bump the
pin in `requirements.txt`. This repo is the desktop app on top of it. The library never imports the app.

Imports go downward only: `ui` → `data` → `core` → `motor_auditor`.

| Package | Role |
|---|---|
| `motor_auditor` (library) | `conciliacion/` (`ConciliadorAuditoria` on the workbook, `conciliar_dataframes` in memory, `ColumnasAuditoria`, `ResultadoAuditoria`), `token.py` (`FormateadorToken`), `movimientos.py` (`TransformadorMovimientos`), `reconocimiento.py` (sheet recognition by score), `reportes/`, `excel/io_excel.py` (safe saves), `datos/` (`DatosAuditoria`, `cargar_datos`, factory data), `constantes.py` (business constants), `errores.py`. |
| `core/config.py` | Re-exports `motor_auditor.constantes` and adds the app's own settings: paths, server, portable mode, sheet labels, UI text. It also points the library's workbook backups to `<BASE_DIR>/respaldos` (`configurar_respaldos`). |
| `core/errors.py` | Re-exports the library errors and attaches the file log to the `conciliador` and `motor_auditor` loggers. |
| `data/` | Repositories for the shared editable data (server → local copy → factory, saving to both with a cross-user lock): `parametros_repo`, `tabla_retenciones_repo`, `autorretenedores_repo`. `data/auditoria.datos_auditoria()` builds the `DatosAuditoria` the engine receives. |
| `ui/` | Tkinter app. `app.py` holds the sidebar `NAVEGACION` (pages in `ui/pages/`). On file open it runs `reconocer_hojas` once (`app.reconocimiento`): pages preselect only CONFIABLE sheets and mark doubtful ones (`ui/pages/base.aplicar_reconocimiento`). `worker.EjecutorSegundoPlano` runs services in a thread and sends callbacks to the UI thread through a queue. `dialogs.py` holds the parameter editors. |
| `consola.py`, `actualizador.py`, `publicar.py`, `empaquetar_portable.py` | Console helpers, auto-update check (installed mode only), publishing and the portable package. |

The workflow in the UI: **1 Formatear token → 2 Movimientos → 3 Configurar auditoría** (pick sheets and assign
AUD-COMP account columns to categories iva/base/base2/autorretenedor(retefuente)/reteiva, pre-selected by PUC prefix
rules) **→ 4 Conciliar**.

## Key invariants and gotchas

- **Re-processing must be idempotent.** Users run the reconciliation again and again on the same workbook. Injected
  columns must be removed or replaced, never duplicated (library: `escritura.COLUMNAS_INYECTADAS`,
  `constantes.COLUMNAS_EXCLUIDAS_AUD_COMP`; guarded by the library's `tests/test_reproceso.py`, and here by
  `tests/test_integracion_app.py`).
- **Preserve the user's workbook.** All saves go through the library's `motor_auditor.excel.io_excel` (temp copy,
  backup, `os.replace`, cached formula results restored, macros kept, file locked by Excel → `ErrorUsuario`). Never
  call `wb.save()` on the user's file directly. `inyectar_columnas` maps results to AUD-COMP rows **by position** and
  refuses to save on a row-count mismatch; never weaken that check.
- **Data locations** (`core/config.py`):
  - Installed mode: shared data lives on the network share `CARPETA_SERVIDOR`
    (`\\SRV-CONTAB\...\Documentos_auditor`). Local fallback is `~/ConciliadorDIAN/`. Factory defaults (including
    `TABLA_DE_RETENCIONES.xlsx` and `puc.json`) ship inside the library (`motor_auditor/datos/fabrica`).
  - The data repos read server → local copy → factory default. They save to **both** the server and the local copy,
    with a cross-user `.lock` file (`motor_auditor.comun.archivos.bloqueo`). Reading never writes.
  - The autorretenedores listing keeps `autorretenedores_copia.json` locally. If the server is unreachable, the
    reconciliation uses that copy and says so in the console. Without the copy, the listing counts as empty.
  - **Portable mode** (compiled exe with no `unins*.exe` beside it, or `datos\portable.txt` present) uses only
    `datos\` next to the exe, needs no server, and asks for a password (`ui/acceso.py`, SHA-256 in config).
  - Logs go to `<BASE_DIR>/logs/conciliador.log`.
- The Nuitka build must include the library and its data (`--include-package=motor_auditor
  --include-package-data=motor_auditor` in `build.bat`).
- The company-tax-profile module (contributor type, IVA periodicity) was removed in December 2026. The engine
  assumes the company is a withholding agent; it is in git history if it is ever needed again.
- Tax rules (withholding base in UVT per vigencia, concept and rate resolution, listing treatments, amount
  tolerance, alert texts) live in the library: see its CLAUDE.md, section *Withholding and tax rules*. When an alert
  changes, the library's `constantes.GUIA_ALERTAS` feeds the in-app "?" guide and the manual.
- Sheets are recognized by score (`motor_auditor.reconocimiento`): CONFIABLE / AMBIGUA / DEBIL / AUSENTE. The engine
  uses a configured sheet if it fits its signature, otherwise a CONFIABLE one, and stops on AMBIGUA instead of
  guessing. For accent- and punctuation-insensitive matching, use `motor_auditor.comun.texto.clave_columna`.

## Tests

- This repo tests the app layer only (data repos, portable mode, app integration). Engine tests live in the library
  repo (`python -m unittest discover -s tests -t .` there).
- Tests use `unittest` and inherit from `tests.base.PruebaBase`. It patches `parametros_repo` and
  `tabla_retenciones_repo` to factory values, so tests never touch the network folder, and points the workbook
  backups to a temp dir.
- End-to-end tests build a synthetic workbook with `tests/libro_prueba.crear_libro` in a temp dir, and mock
  `GestorAutorretenedores.como_dataframe`.
- Real client Excel files must never be committed (`*.xlsx` is ignored for this reason).
