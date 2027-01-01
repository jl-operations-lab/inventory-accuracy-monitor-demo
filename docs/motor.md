# Motor de cálculo

Implementación independiente del contrato v3.2, con las mejoras del motor y las exportaciones. No importa ni lee `benchmark/control.py` o `esperado.json`; esos archivos solo se ejecutan/leen en las verificaciones. No hace ajustes de inventario.

## Ejecución

```sh
python -m pip install -r requirements.txt -e ".[dev]"
python benchmark/control.py
python -m pytest -q
```

También se puede ejecutar la batería basada en `unittest` sin instalar `pytest`, configurando `PYTHONPATH=src`.

Ejemplo de uso desde Python, sin UI:

```python
from inventory_accuracy import analyze, InputRejected
from inventory_accuracy.export import reconciliation_csv, summary_csv, quarantine_csv, inventaristas_csv

try:
    result = analyze(
        "plan.csv", "sistema.csv", "conteo.csv",
        tolerance_units="0", tolerance_percentage="0.02",
    )
except InputRejected as error:
    print(error.archivo, error.columna, str(error))
else:
    ira = result.metrics["ira"]
    print(ira.numerator, ira.denominator, ira.exclusions)
    # Entregar los bytes al consumidor; no se modifican los originales.
    data = reconciliation_csv(result)
    summary = summary_csv(result)
    quarantine = quarantine_csv(result)
    people = inventaristas_csv(result)
```

`analyze` acepta rutas, bytes o streams de CSV. Los parámetros de tolerancia son texto decimal, `Decimal` o entero; se rechaza `float`. El resultado es un conjunto de dataclasses con cantidades `Decimal` y códigos de texto, no un DataFrame que infiera tipos. El consumidor puede convertirlo a pandas sin convertir cantidades a `float`.

## Resultados disponibles

| Campo | Contenido |
| --- | --- |
| `plan`, `records`, `positions` | Plan y detalle por clave y posición; se preservan todas las líneas de una clave duplicada. |
| `metrics` | IRA/ILA estricto y tolerado, cumplimiento y avance por registros. |
| `unit_accuracy`, `unit_exclusions` | Métricas de magnitud por UOM y exclusiones; no se suman UOM diferentes. |
| `value_accuracy` | Numerador, denominador y exclusiones; ambos `None` si falta costo determinable. `available` es falso también si el denominador es cero. |
| `compensations` | Cantidad potencial entre posiciones o lotes, con marca provisional; no ajusta resultados ni suma ambos tipos. |
| `priority`, `other_exceptions` | Pareto de diferencias/hallazgos y lista separada de saldos negativos y atributos incorrectos. |
| `quarantine`, `invalid_costs`, `outside_plan`, `warnings` | Filas, causas, columnas, hallazgos fuera del universo y avisos. |
| `plan.currency` | Moneda opcional de la ejecución; `None` si no se informa. |
| `plan.attributes_for(sku)` | Política efectiva por SKU: `lot`, `expiry` y motivos/columnas de configuración en conflicto. |
| `attributes_not_determined`, `ignored_lots` | Hallazgos sin política determinada (por clave) y avisos de lotes originales ignorados (archivo, fila, motivo, columna). |
| `differences` | `quantity` por UOM, `value` global por magnitud y `coverage` por magnitud como numerador/denominador. |
| `counter_stats` | Agrupación por `counter_id` y `team_id`, incluyendo conteos, posiciones intervenidas, evaluados, correctos e IRA observado y estricto. |

### Decisiones de implementación

- Los errores estructurales de CSV (fila partida, encabezado duplicado, número de campos incoherente) rechazan el archivo; las cantidades, fechas y atributos inválidos dentro de una fila estructuralmente válida en el plan se ponen en cuarentena. `InputRejected` conserva archivo y columna. Una opción global omitida se considera desactivada.
- Las filas sin ningún campo informado se ignoran en los tres CSV, conservando el número de línea física de las restantes. Las filas sistémicas sin almacén o ubicación generan cuarentena sin entrar en registros, indicadores ni fuentes de costos. Los motivos de error determinables se registran por campo, incluso cuando otra validación de la línea ya falló.
- Las fechas se validan como fechas de calendario ISO, no solo como cadenas. La diferencia de fecha válida mantiene `no_conciliable`. Se preservan cero explícito y ausencia de línea como conceptos distintos.
- Se aplican las exclusiones del contrato a cada indicador. Una posición parcial con errores conserva su número de excepciones detectadas. Una posición pendiente/parcial permanece dentro del denominador de cumplimiento.
- El costo de un hallazgo usa solo los candidatos numéricamente válidos y únicos para almacén, SKU, UOM y fecha de corte; puede provenir de otra posición de ese almacén si coincide la fecha. El plan puede indicar una moneda; se presupone que todos los costos de una ejecución están expresados en esa moneda/base de valoración. No se convierten monedas ni UOM.
- Los valores se mantienen exactos; solo los porcentajes se redondean a un decimal en la interfaz. Los CSV usan UTF-8 con BOM, conservan texto en el motor y protegen celdas de texto que Excel podría ejecutar como fórmula (incluidos códigos como `-01`). Los valores numéricos tipados no se alteran.
- El módulo usa biblioteca estándar para la lógica exacta. pandas no se utiliza para inferir cantidades o claves. El motor no importa Streamlit ni usa base de datos.


## Extensiones v3.2

- Los tres archivos de entrada y todas sus columnas obligatorias previas se conservan. Las filas sistémicas identificadas y vigentes a la fecha de corte definen las políticas de SKU mediante `requires_lot` y `requires_expiry`. Una configuración por SKU prevalece sobre el plan. Los valores contradictorios o inválidos se informan por columna, sin contaminar los demás SKU.
- La clave mantiene el campo de lote incluso cuando se normaliza a vacío. Los lotes originales, las líneas y todos los códigos de inventaristas permanecen en `system_rows` y `count_rows`. Los conteos fuera del plan no se normalizan; no intervienen en la agrupación. Un registro sin lote exigido no se da por contado por una línea de otro lote.
- Para los registros comparables, `Record.valued_difference` calcula la diferencia firmada por costo sin redondeo, devuelve cero cuando la diferencia es cero, y `None` si falta el costo necesario o la cantidad no es comparable.
- Las magnitudes tienen claves `sobrantes`, `faltantes`, `neta` y `absoluta`. En `differences.quantity` no se mezclan UOM. `differences.value` retorna `None` (N/D) si no hay comparables o falta un costo necesario para esa magnitud. Una cobertura 0/0 indica ausencia de diferencias de ese signo; no impide que la magnitud sea cero si existen comparables. `unit_exclusions` y las exclusiones por UOM permiten informar los registros no comparables.
- `counter_stats[column]` es `None` si la columna de identificación no existe; si existe, es una tupla de grupos ordenados por código, con `code=None` para «Sin identificar». `counted` cuenta claves distintas, no horas ni líneas repetidas. Las posiciones y los registros en disputa pueden figurar en varios grupos; solo los registros evaluados suman el IRA global. Los IRA de los grupos se exponen como fracciones exactas, sin ranking ni atribución de ILA individual.

## Exportaciones v3.2

Se mantienen el orden y nombre de todas las columnas anteriores. Las columnas nuevas quedan al final, con protección de fórmulas y codificación UTF-8 BOM.

- `conciliacion.csv`: políticas efectivas, atributos no determinados, lotes originales, diferencia valorizada, inventarista y equipo. Cuando hay varias filas, sus textos se conservan en orden de origen separados por `|`, sin elegir una de ellas.
- `resumen.csv`: conserva filas de indicadores y añade cuatro magnitudes por UOM (`*_cantidad`) y cuatro monetarias (`*_valor`), con `valor`, `moneda`, `cobertura_numerador` y `cobertura_denominador`. La exactitud por valor y las magnitudes tienen reglas de costos distintas.
- `inventaristas.csv`: una fila por agrupación y código; código vacío para «Sin identificar». Incluye registros contados/evaluados, posiciones intervenidas, correctos, incorrectos e IRA con numerador, denominador y estado, también estricto. Si no se informa ninguna identificación, solo se exportan los encabezados.
- `cuarentena.csv` y `costos_invalidos.csv` conservan su estructura. No se agregan archivos de entrada.

## Verificación y límites

La batería verifica los 88 casos y las dos demostraciones (90 referencias), incluidos los rechazos. La demostración anterior sigue siendo una prueba de compatibilidad. Los campos que el benchmark no fija (p. ej. exclusiones, filas duplicadas, validaciones adicionales y CSV) se prueban por separado.
