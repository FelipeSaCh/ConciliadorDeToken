# Auditor — Conciliador DIAN vs Contabilidad

Aplicación de escritorio para Windows (Tkinter) que concilia las facturas electrónicas de la DIAN (hoja **Token**)
contra la auditoría de comprobantes contables (hoja **AUD-COMP**) de un mismo libro de Excel, y escribe en ese libro
los resultados, los resaltados y las alertas tributarias (retención en la fuente, reteIVA, IVA y soporte de factura,
según el Estatuto Tributario).

El motor de conciliación es la librería **[motor-auditor](https://github.com/FelipeSaCh/motor_auditor)**, en su
propio repositorio. Esta app es la interfaz, el manejo de los datos compartidos de la firma (servidor de red, copia
local, modo portable) y el empaquetado.

## Cómo funciona

```text
ui (Tkinter)  →  data (repositorios de datos compartidos)  →  core (configuración, registro)  →  motor_auditor
```

| Carpeta | Qué hace |
|---|---|
| `ui/` | Ventana principal (`app.py`, menú lateral `NAVEGACION`), páginas en `ui/pages/`, editores de parámetros (`dialogs.py`). Los procesos corren en segundo plano (`worker.py`) para no congelar la ventana. |
| `data/` | Lee y guarda los datos editables compartidos: parámetros tributarios, categorías de cuentas, conceptos de retención, `TABLA_DE_RETENCIONES.xlsx` y el listado de autorretenedores. `data/auditoria.py` arma el `DatosAuditoria` que recibe el motor. |
| `core/` | `config.py`: rutas, servidor, modo portable, textos; reexporta las constantes de la librería. `errors.py`: errores y archivo de registro. |
| `tests/` | Pruebas de la capa de la app. Las del motor están en el repositorio de la librería. |

### Flujo en la interfaz

1. **Formatear token**: recalcula las columnas de la hoja Token (`CONCEPTO`, `TERCERO`, `TIPO`, `BASE`, `Num.Ext`…).
2. **Movimientos**: pivota los movimientos contables a `MOVS_AUD` (una columna por cuenta).
3. **Configurar auditoría**: elige las hojas y asigna las columnas de cuentas de AUD-COMP a las categorías IVA, base,
   base 2, retefuente y reteIVA (preseleccionadas por el PUC).
4. **Conciliar**: ejecuta el motor y escribe `DIAN VS CONT`, las columnas inyectadas en AUD-COMP y las alertas.

Además están el **Informe de IVA** (hoja y PDF), la **Vista previa** de hojas y la consulta del listado de
**Autorretenedores**.

Al abrir un libro, las hojas se reconocen por puntaje (CONFIABLE / AMBIGUA / DÉBIL / AUSENTE). Solo se preseleccionan
las confiables; las dudosas se marcan para que el usuario las elija.

### Seguridad del libro

- Volver a conciliar el mismo libro reemplaza las columnas inyectadas; nunca las duplica.
- Todo guardado pasa por la librería: copia temporal, respaldo del original en `<BASE_DIR>\respaldos`, reemplazo
  atómico, macros conservadas. Si Excel tiene el archivo abierto, se avisa y no se guarda nada.

### Dónde viven los datos

| Modo | Datos compartidos | Registro |
|---|---|---|
| Instalado | Carpeta de red `CARPETA_SERVIDOR` (`\\SRV-CONTAB\...\Documentos_auditor`), con copia local en `%USERPROFILE%\ConciliadorDIAN` | `ConciliadorDIAN\logs\conciliador.log` |
| Portable | Solo `datos\` junto al ejecutable; no usa servidor y pide contraseña | `datos\logs\conciliador.log` |

Se lee del servidor, luego de la copia local y, si no hay ninguna, de los valores de fábrica que trae la librería. Al
guardar se escribe en los dos lugares, con un bloqueo para que dos usuarios no guarden a la vez. Si el servidor no
responde, la conciliación usa la copia local del listado de autorretenedores y lo dice en la consola.

El modo portable se activa en el ejecutable compilado sin desinstalador al lado, o si existe `datos\portable.txt`.

## Desarrollo

Requiere Python 3.11 o superior. Con los dos repositorios lado a lado:

```text
Conciliacion/
├── Conciliador de token/   ← este repositorio
└── motor-auditor/          ← la librería
```

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt                 # instala la librería desde GitHub, en la versión fijada
pip install -e ..\motor-auditor[pdf,rapido]     # opcional: usar la copia local de la librería para desarrollarla
python main.py                                  # abrir la app
python run_tests.py                             # pruebas de la app
```

`requirements.txt` fija la versión de la librería por etiqueta (`motor_auditor.git@vX.Y.Z`). Los cambios de reglas de
negocio (alertas, emparejamiento, escritura, reconocimiento de hojas, datos de fábrica) se hacen en la librería: se
publica una etiqueta nueva y se actualiza esa línea.

## Publicar una versión

1. Subir la versión en `version.py`.
2. `build.bat`: compila con Nuitka (`dist\main.dist\Auditor.exe`) y genera el instalador
   (`instaladores\Auditor_Setup_<ver>.exe`, Inno Setup) y/o el portable (`Auditor_Portable_<ver>.zip`).
3. `publicar.bat`: copia el instalador al servidor y escribe `version.json`. Los equipos con la app instalada ven la
   actualización al abrirla (`actualizador.py`).

## Licencia

Uso privado e interno. Todos los derechos reservados.
