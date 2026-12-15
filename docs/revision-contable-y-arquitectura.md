# Revisión contable, de robustez y de arquitectura

Fecha: 2026-12-15 · Versión revisada: 2.4.8 (rama `main`)

**Cómo se hizo.** Se leyó todo el código. Los hallazgos marcados **✔ verificado** se comprobaron además ejecutando
código del proyecto. Los demás están confirmados por lectura del código, pero no se ejecutaron. Las **dudas**
dependen de datos reales o de una decisión del contador. Los 54 tests actuales pasan, pero ninguno cubre los
casos de abajo.

Severidad: **Alta** = puede producir un resultado tributario equivocado o dañar el libro del usuario sin que se
note. **Media** = resultado equivocado en casos frecuentes o fallo visible. **Baja** = caso raro, cosmético o de
rendimiento.

---

## 1. Lógica contable y tributaria

### 1.1 Errores confirmados

| # | Sev. | Dónde | Problema | Efecto en el resultado |
|---|---|---|---|---|
| C1 | **Alta** ✔ | `alertas.py:273-276`, `parametros_repo.py:112` | Las vigencias de bases mínimas (`BASES_MINIMAS_RETENCION_UVT`, editables en "UVT y bases mínimas") **nunca se usan** en el cálculo. La base mínima sale solo de la columna UVT de `TABLA_DE_RETENCIONES.xlsx`, que no tiene fechas. | Un comprobante de marzo de 2025 se evalúa con 10 UVT en lugar de 27. Eso produce "Sin retención" falsas. El caso inverso ocurre en la ventana de suspensión de 2026. Además, editar las vigencias en la app no cambia nada. |
| C2 | **Alta** ✔ | `texto.py:39` (`normalizar_num_ext`), `preparacion.py:156` | Si la columna Num.Ext de AUD-COMP es numérica, pandas la lee como `1234.0`. El código quita el punto pero no el `.0`, así que queda **`12340`**. El lado DIAN sí quita el `.0`. | La factura no cruza. Aparecen dos "Sin pareja" y una alerta art. 771-2 falsa, o un cruce con otra factura que sí se llame 12340. |
| C3 | Media ✔ | `dataframes.py:44` (`es_personal`) | "PERSONAL" se busca como subcadena. | "Servicios de personal temporal", "elementos de protección personal" o "dotación personal" quedan como gasto personal. Esas facturas salen del cruce y reciben la alerta "no deducible (art. 107/488)", que es falsa. |
| C4 | Media ✔ | `tabla_retenciones_repo.py:13-41` | Una celda vacía en la columna UVT de la tabla queda como NaN (porque `nan or 0` devuelve NaN). Además, "2,5" con coma decimal se descarta sin aviso. | La base mínima queda en NaN y la alerta de ese concepto **nunca** se dispara. |
| C5 | Media | `parametros_repo.py:112-113` | Si falta la UVT de un año, se usa la del **último** año disponible, sin aviso. La tabla de fábrica solo trae 2024-2026. | Un comprobante de 2023 se evalúa con la UVT de 2026 (un 23 % más alta). En enero de 2027 pasará lo mismo hasta que alguien cargue la UVT 2027. |
| C6 | Media | `alertas.py:238-239,274` | Si falta la fecha o no se puede leer (un serial de Excel, o un formato raro), se usa el año actual sin aviso. | Se aplican la UVT y la vigencia equivocadas a esas filas. |
| C7 | Media | `dataframes.py:12`, `alertas.py:202,209,226` | Los textos numéricos ("1.234.567,00", "$ 500.000") se convierten en **0** sin aviso. | Aparece "IVA sin base gravada" falsa y se pierden alertas de "Sin retención". |
| C8 | Media | `preparacion.py:43-51` | Los otros impuestos y las retenciones del Token se suman por Num.Ext **sin NIT** y antes de filtrar Emitidos y duplicados. | Dos proveedores con el mismo folio suman sus impuestos entre sí. |
| C9 | Media | `emparejamiento.py:80-112` | El cruce difuso empareja huérfanos del mismo NIT con una similitud de folio > 0,40 y **solo el IVA** igual. Además, `replace('0','')` hace equivalentes "101", "1001" y "11". | En arriendos o servicios mensuales del mismo valor, la factura no contabilizada y la que no tiene soporte se emparejan entre sí como "Dif. formato". Así se **ocultan dos faltantes y la alerta 771-2**. |
| C10 | Baja ✔ | `texto.py:39` | Num.Ext no se pasa a mayúsculas. | "fe12" y "FE12" no cruzan de forma exacta. |
| C11 | Baja | `config.py` (ZESE) | ZESE (tarifa 0 % posible) sigue tratándose como sujeto a retención. | Aparecen "Sin retención" falsas para proveedores ZESE. |
| C12 | Baja | `alertas.py:245,278` | Con un concepto de base 0 UVT (honorarios), un comprobante cuya base efectiva es $0 dispara la alerta. | Aparece "Sin retención … $0 ≥ $0". |

### 1.2 Riesgos de diseño (pueden ser decisiones; hay que confirmarlas)

- **R1. Signos en la base de retención** (`alertas.py:226`). Se suma el valor absoluto de cada columna. Así, un
  ajuste o una nota crédito contable se evalúa como si fuera una compra.
- **R2. Concepto por la cuenta de mayor valor** (`alertas.py:232`). El mínimo se compara con la suma de todas las
  bases, no por concepto. Un comprobante mixto de compras y servicios usa un solo concepto.
- **R3. El historial del tercero manda sobre la cuenta de gasto** (`alertas.py:256`). Por ejemplo, un proveedor
  que casi siempre es "compras" tiene una factura de servicios sin retención. Esa factura se evalúa con el mínimo
  de compras, y se pierde la alerta.
- **R4. Tolerancia de tarifa del 15 % relativo.** Retener 10 % en lugar de 11 %, o 3,5 % en lugar de 4 %, no
  genera alerta.
- **R5. Tolerancia de reteIVA de máx($50, 1 %).** Es inconsistente con la de los demás montos (máx($50, 0,1 %)).
  Con el perfil desactivado, la ausencia de reteIVA nunca genera alerta.
- **R6. NIT con DV sin guion.** "9001112223" se toma como persona natural y no cruza con el listado de
  autorretenedores. En el Token se usa `limpiar_codigo`, no `normalizar_nit`. Por eso "800.111.222-3" no cruza
  con Contabilidad y queda como "NO CREADO".
- **R7. Fecha de resolución del autorretenedor.** No se compara con la fecha del comprobante.
- **R8. Comentarios del listado por subcadena.** "NO ES AUTORRETENEDOR" se toma como no sujeto, y un comentario
  libre no reconocido silencia "Sin retención".
- **R9. Cruce exacto solo por Num.Ext.** Si el folio 1001 del proveedor A está solo en la DIAN y el folio 1001 del
  proveedor B está solo en la contabilidad, se emparejan como "No coincide tercero" en lugar de quedar como dos
  faltantes.
- **R10. CONT duplicado (`keep=False`).** La causación y el egreso con el mismo Num.Ext sacan **ambas** filas del
  cruce.

### 1.3 Dudas para el contador

1. Los servicios públicos (5135xx) se tratan como "servicios" sujetos a retención.
2. Los arrendamientos sin pista toman la base mínima de inmuebles. Los muebles no tienen base mínima.
3. Toda cuenta de gasto no mapeada se trata como "compras" (comisiones, seguros, gastos legales, etc.).
4. La base mínima se evalúa por comprobante, no por pago acumulado.
5. Las fechas normativas de 2026 que trae `config.py` (suspensión y revocatoria): hay que confirmarlas.

### 1.4 Lo que está bien

- El redondeo de la base mínima al múltiplo de $1.000 (art. 868).
- La tolerancia de montos máx($50, 0,1 %).
- `normalizar_nit` con valores como "…0" o "…-3".
- La lectura de fechas ISO frente a dd/mm.
- La consistencia de signos DIAN/CONT en el cruce.
- No hay divisiones por cero.

---

## 2. Robustez del libro de Excel y de los datos compartidos

| # | Sev. | Dónde | Problema |
|---|---|---|---|
| E1 | **Alta** | `escritura.py:162-237` | `inyectar_columnas` inserta y borra columnas y **reordena filas** reescribiendo solo `.value`. Los estilos, comentarios y formatos se quedan en su posición física. Las fórmulas conservan sus referencias viejas. Las referencias desde otras hojas apuntan a otras celdas. |
| E2 | **Alta** | `escritura.py:177-190` frente a `excel_io.py:31-40` | Las alertas se asignan a las filas **por posición**, sin validar el conteo. La lectura (pandas) y la escritura (openpyxl) usan reglas distintas para el encabezado y para las filas vacías. Si no coinciden, **todas las alertas se desplazan** sin que se note. |
| E3 | **Alta** | `token_service.py:116,298` | "Formatear token" reescribe la hoja Token con valores. Las fórmulas, los comentarios y el formato condicional del usuario se pierden. |
| E4 | **Alta** | `excel_io.py` | Cada guardado con openpyxl descarta lo que openpyxl no soporta: gráficos, formas, segmentaciones y partes de tablas dinámicas. **No se hace copia de respaldo** antes de reemplazar el archivo. |
| E5 | **Alta** | `ui/pages/*`, `app.py` | Cada página solo se bloquea a sí misma. Se pueden lanzar Movimientos o IVA mientras corre Conciliar sobre el mismo archivo, y el último que guarda gana. Tampoco se impide cambiar de archivo ni cerrar la app en plena ejecución. |
| E6 | **Alta** | `autorretenedores_repo.py`, `parametros_repo.py` | Los JSON compartidos se guardan sin bloqueo y con un `.tmp` de nombre fijo. Dos usuarios que guardan a la vez pierden cambios o corrompen el archivo. |
| E7 | Media | `autorretenedores_repo.py:262`, `motor.py:143` | Si el listado de autorretenedores no se puede leer (red o JSON corrupto), se toma como **vacío** y solo hay un aviso en la consola. Todos los proveedores pasan a ser sujetos y se generan alertas falsas. |
| E8 | Media | `parametros_repo.py:93-109` | La copia local no es un respaldo real: si se guardó bien en el servidor, la copia local no se actualiza. |
| E9 | Media ✔ | `movimientos_service.py:353` | El formato "estándar" se detecta sin tildes ni mayúsculas, pero no renombra las columnas. Un encabezado "Débito" provoca `KeyError: 'DEBITO'`. |
| E10 | Media | `movimientos_service.py:415,459` | "ANULADO" elimina líneas sueltas, no el documento completo. Además, la clave Tipo+Número+Num.Ext puede fundir en una sola fila documentos distintos. |
| E11 | Media | `token_service.py:84-90` | Si falla la lectura de Contabilidad o Terceros, el Token se reescribe como "NO CREADO" en todas las filas, y solo queda un aviso en el log. |
| E12 | Media | `informe_iva.py:15` | Los tipos de documento por defecto ("Nota credito") podrían no coincidir con el texto de la DIAN ("Nota de crédito electrónica", el que usa `escritura.py:311`). En ese caso las notas crédito no se restan del IVA. *Hay que confirmarlo con un Token real.* |
| E13 | Media | `acta_errores.py:215-274` | Las secciones 1 a 3 del acta PDF no escapan `<` ni `&`. Un nombre como "A&B <S.A.S>" aborta el acta. |
| E14 | Baja | `formato.py:32` | `nit_texto` convierte "900.050.123" en "90050.123". Solo afecta lo que se muestra en el PDF. |
| E15 | Baja | `ejecucion_page.py`, `iva_page.py` | El acta PDF, la lista de tipos de documento y la vista previa del PDF corren en el hilo de la interfaz y la congelan. |

Revisado y descartado: el informe IVA **no** escribe `nan` en Excel. openpyxl deja esas celdas vacías.

---

## 3. Arquitectura: duplicación, ciclos pesados y capas

### 3.1 Rendimiento (lo que más pesa en libros grandes)

- **El libro se abre unas 15 veces por conciliación.** El Token se lee tres veces con pandas y dos con openpyxl.
  `motor.py:79-85` lee el Token completo **solo para elegir un mensaje del log**.
  - `tabla_retenciones_repo.cargar()` se lee dos veces por ejecución.
  - `parametros_repo.cargar()` y `cargar_conceptos()` van a la red en cada llamada.
- **`escritura.py:381-390` usa `insert_rows` en un bucle, lo que es O(n²).** Cada inserción mueve todas las celdas
  de abajo.
- **Hay bucles celda por celda en openpyxl.** Se encuentran en:
  - `_formatear_dian_vs_cont`, que relee las celdas que acaba de escribir.
  - `inyectar_columnas`, que ejecuta un `re.match` del encabezado **por cada celda numérica**.
  - `token_service._leer_hoja_existente`, que hace tres `copy()` por celda, aunque la celda no tenga estilo.
  - `totales.agregar_fila_totales_ws`.
- **Hay `apply(axis=1)` y listas fila a fila.** Se encuentran en:
  - `acta_errores.py:55`
  - `totales.quitar_fila_totales`, que llama a Python por cada celda en cada lectura.
  - `alertas.py:204,270-276`: la regla, la base mínima y el detalle de retención se calculan por fila, cuando
    hay solo decenas de combinaciones únicas.
  - `tipo_alerta`: hasta 20 regex por texto de alerta.
- **`emparejamiento.conciliar_con_devoluciones` es O(DIAN × devoluciones)** con `.at` y `normalizar_nit` dentro del
  bucle interno.

### 3.2 Código repetido

| Patrón | Copias | Propuesta |
|---|---|---|
| Escribir a un temporal y luego `os.replace` | 8 (`data/*`, `excel_io` ×2, `xlsx_cache`, `xlsx_rapido`, `publicar`) | `shared/archivos.py`: `escritura_atomica()` y `guardar_json_atomico()` |
| Servidor → copia local → fábrica | 5 o más (`parametros_repo` ×3 cargar y ×3 guardar, `tabla_retenciones_repo`, `empaquetar_portable`) | `data/almacen.py`: una clase `AlmacenJson` |
| `FORMATOS_FECHA` y el parseo de fechas | 2 constantes y 5 funciones | `shared/fechas.py` |
| Conversión a número | 4 variantes, inconsistentes con el formato local | `shared/numeros.py` |
| NIT, texto y valores nulos | `autorretenedores_repo._texto/_digitos/_clave_nit`, `acta._texto`, `formato.nit_texto`, `hojas.clave` (copia exacta de `texto.clave_columna`) | Consolidar en `shared/texto.py` |
| Relleno, borde, formato de monto y anchos de columna | 4 o 5 copias (`escritura`, `token_service`, `informe_iva`, `movimientos`) | `shared/estilos_excel.py` |
| `_attrs`, mapeo hoja → XML y regex de caracteres de control | 2 o 3 copias en `xlsx_cache` y `xlsx_rapido` | `shared/xlsx_paquete.py` |
| Nombre de cada alerta | 4 lugares: el texto en `alertas.py`, las regex de `_FIRMAS_ALERTA`, `GUIA_ALERTAS` en config y `acta_errores` | Un **catálogo de alertas** único |
| Diálogos editores (guardar, restaurar, botones, filtros) | 3 copias en `ui/dialogs.py` | Una clase base `DialogoEditor` |
| Páginas: ejecutar en segundo plano, mostrar error, selector de hoja, reinicio | 4 o 5 copias en `ui/pages/*` | `Pagina.ejecutar()`, `Pagina.mostrar_error()` y una clase `PaginaConHoja` |

### 3.3 Módulos y funciones demasiado grandes

- **`core/config.py` (412 líneas) mezcla siete temas:** rutas, clave del modo portable, esquema de hojas,
  colores, reglas tributarias, perfil y unas 150 líneas de texto de ayuda de la interfaz.
- **`alertas_retencion`** tiene 136 líneas y unas 30 variables locales.
- **`token_service._dar_formato`** tiene 111 líneas.
- **Los diálogos de `ui/dialogs.py`** tienen entre 100 y 120 líneas cada uno, y usan funciones anidadas que no se
  pueden probar.
- **`movimientos_service.py`** tiene 701 líneas: formatos, normalización, pivote y dos escritores.
- **`ResultadoConciliacion`** son 9 listas paralelas que se leen por posición.

### 3.4 Capas y estado oculto

- **`shared/cuentas.py` importa `data.parametros_repo`.** Eso crea un ciclo con `tabla_retenciones_repo`.
- **La interfaz llama directamente a `data/*`** sin pasar por `services`. Además, `ui/app.py` importa el script
  raíz `actualizador`.
- **`acta_errores` importa una función privada de `emparejamiento`** y reconstruye el resultado leyendo la hoja
  "DIAN VS CONT" ya escrita. Eso lo acopla al diseño exacto de esa hoja.
- **Hay estado oculto:**
  - `excel_io` le agrega a mano un atributo `_valores_formula` al `Workbook` de openpyxl.
  - `bind_all` de la rueda del mouse se registra una vez por página y nunca se quita.
  - `PORTABLE` y las rutas se calculan al importar, a partir de `sys.argv[0]`.
  - `construir_auditoria` modifica `df_token`, así que el orden de las llamadas cambia el resultado.
- **El indicador `PERFIL_TRIBUTARIO_ACTIVO` se revisa en 7 o más lugares.**
- **Código muerto:** `REQUIRED_SHEETS`, `CURRENCY_FORMAT`, `COMENTARIOS_NO_SUJETOS`, `TARIFA_MAXIMA_RETENCION`,
  `resumen_tratamientos`, `columnas_numericas` y `ScrollableTab`.

---

## 4. Plan sugerido (de menor a mayor riesgo)

1. **Errores contables con test de regresión:** C1, C2, C3, C4, C5, C6, C10, E9, E14, E13. Cada uno con un test
   que hoy falle.
2. **Protección del libro:** copia de respaldo antes de reemplazarlo, validar el conteo de filas en
   `inyectar_columnas` (E2), bloqueo global de ejecución en la app (E5) y guardado concurrente seguro de los JSON
   (E6).
3. **Rendimiento sin cambiar resultados:** quitar las lecturas sobrantes, cargar los parámetros una vez por
   ejecución, `has_style` en `_leer_hoja_existente`, quitar `insert_rows` del bucle, vectorizar totales y acta.
4. **Consolidación de duplicados:** `shared/archivos.py`, `data/almacen.py`, `shared/fechas.py`,
   `shared/numeros.py`, `shared/estilos_excel.py`.
5. **División de módulos grandes:** `core/config.py`, `alertas.py` (con el catálogo de alertas), `escritura.py`,
   `movimientos_service.py`, `ui/dialogs.py`. Los nombres públicos actuales se re-exportan para que no se rompan
   los imports.
6. **Decisiones de negocio pendientes:** R1 a R10 y las dudas de la sección 1.3. Se implementan solo con la
   confirmación del contador.

Cada fase termina con `python run_tests.py` en verde y un commit por separado.

## 5. Estado de implementación (diciembre 2026)

**Hecho** (con pruebas en `tests/test_revision_contable.py` y `tests/test_proteccion.py`):

- Contable: C1 (base mínima según la vigencia en la fecha del comprobante), C2/C10 (Num.Ext), C3 (gasto
  personal solo al inicio del texto), C4 (UVT y tarifas en blanco o con coma en la tabla), C5, C6, C12.
- Robustez: E2 (filas desalineadas → `ErrorUsuario`, no se guarda nada), E4 (respaldo del libro en
  `<BASE_DIR>/respaldos`), E5–E8 (escritura atómica, `.lock` entre usuarios, copia local de autorretenedores,
  bloqueo de la interfaz mientras corre un proceso), E9, E12, E13, E14.
- Rendimiento: inserción de separadores y totales (6.000 filas: de ~170 s a 0,2 s, mismo resultado en 300 casos
  aleatorios), devoluciones agrupadas por NIT, caché de reglas de retención, lecturas de totales vectorizadas,
  el Token ya no se lee dos veces.
- Consolidación: `shared/archivos.py`, `data/almacen.py`, `shared/fechas.py`, `shared/consola.py`; se quitaron
  funciones y constantes duplicadas o sin uso.

**Decisiones tomadas por defecto** (cámbielas si no corresponden): las bases mínimas siguen la vigencia de la fecha
del comprobante; "gasto personal" se reconoce solo si el texto empieza por esa palabra; los tipos de documento del
informe de IVA se reconocen sin importar tildes ni la forma exacta.

**Pendiente:** R1–R10 y las dudas de la sección 1.3 (requieren al contador); C7–C9, C11; E1, E3, E10, E11, E15;
dividir los módulos grandes (`config`, `alertas`, `escritura`, `movimientos_service`, `ui/dialogs`), un catálogo
único de alertas y un `DialogoEditor` común en `ui/dialogs`.
