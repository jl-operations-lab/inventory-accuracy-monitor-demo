# Benchmark

88 casos pequeños y una demostración de 201 registros en 120 posiciones, en dos versiones. El control los comprueba todos: 90 de 90. Verificación, sin instalar nada (Python 3.10 o superior):

```
python benchmark/control.py
```

| Carpeta | Contenido | Contrato |
| --- | --- | --- |
| `casos/` | Casos 01 a 56 | v3.1; deben dar lo mismo en la v3.2 |
| `casos-v3.2/` | Casos 57 a 88: M-01 (57 a 74), M-02 (75 a 80), M-03 (81 a 84) y revisión externa del benchmark, BEN-02 a BEN-04 (85 a 88) | v3.2 |
| `demo/` | Demostración original, sin columnas nuevas | v3.1; caso de compatibilidad |
| `demo-v3.2/` | La misma demostración con moneda, atributos por SKU, inventaristas y equipos simulados | v3.2 |

Los casos de la v3.2 están aparte porque usan columnas que la v3.1 no tenía.

## Archivos de cada caso

- `plan.csv`, `sistema.csv`, `conteo.csv`: entradas.
- `parametros.json`: tolerancias en unidades y como fracción (`0.02` es 2%).
- `esperado.json`: resultado. La aplicación nunca debe leerlo; solo las pruebas.

En `esperado.json`, los indicadores llevan numerador y denominador sin simplificar; denominador 0 significa N/D. `ira` e `ila` aplican la tolerancia y los `_estricto` no. La clave de un registro es `almacén|posición|sku|lote`, más `|hu` si está activada. La fila de cuarentena cuenta el encabezado como 1. `costos_invalidos` lista filas de `sistema.csv`, con la misma numeración. La prioridad se agrupa por unidad de medida, en orden alfabético, cuando falta algún costo.

### Secciones de la v3.2

| Sección | Contenido |
| --- | --- |
| `cuarentena` | Agrega `columna`. `null` significa que el motivo afecta a la clave completa, como en un duplicado |
| `diferencias` | `cantidad` por unidad de medida, `valor`, `cobertura` y `moneda`. Un valor `null` es N/D. Una cobertura `0/0` significa que no hay diferencias de ese tipo |
| `inventaristas` | Una lista por columna, ordenada por código. Código `null` es «Sin identificar»; una columna `null` no venía en el conteo |
| `atributos` | Para cada registro, si exige lote (`lot`) y vencimiento (`expiry`): `si`, `no`, `sin_declarar` o `en_conflicto` |
| `atributos_no_determinados` | Hallazgos marcados, con sus atributos |
| `lotes_ignorados` | Archivo y fila de cada lote informado en un SKU que no lo exige |

### Lecturas de formato de la v3.2

El contrato no fija estos detalles. No cambian ningún indicador.

- **Valor de `atributos`:** es el que rige después de la precedencia. Sin valor del SKU, un `verify_expiry` escrito da `si` o `no`; vacío o ausente da `sin_declarar`.
- **Configuración en conflicto:** `configuracion_contradictoria` si el SKU tiene `si` y `no`; `configuracion_invalida` si tiene otro valor. Se informa una vez por línea, motivo y columna: un SKU con errores en `requires_lot` y `requires_expiry` tiene dos entradas aunque el motivo sea el mismo. En las líneas del conteo se informa la misma columna, aunque esté en el archivo del sistema.
- **Fechas:** una fecha inexistente, como `2027-02-30`, va a cuarentena con `fecha_invalida`. El vencimiento solo se valida si es exigible y hay existencias que comparar.
- **Lote vacío en el conteo de un SKU que lo exige:** el motivo es `lote_omitido` si el sistema tiene ese SKU en la posición solo con lote, como en la v3.1, y `atributo_ausente` en los demás casos. Nunca ambos.

## Independencia

- **Casos:** los resultados están escritos a mano en `construir_casos.py`, que no calcula nada.
- **Control:** `control.py` es independiente del motor en su implementación: no comparte código con él. Deriva los resultados desde el contrato, por otra vía, con fracciones exactas. Se probó que falla si se introducen cinco errores típicos, entre ellos tratar lo no contado como faltante. Para la v3.2 se introdujeron otros diecisiete errores y todos se detectaron.
- **Demostración:** el esperado proviene del control. Cada anomalía sembrada en `anomalias.csv` se contrasta con el estado resultante.

Límite del control: no valida un SKU o una unidad de medida vacíos, y puede omitir un motivo cuando la cantidad de la misma línea es inválida. El motor sí informa esos motivos, con pruebas propias.

Límite de autoría: casos y control tienen el mismo autor, Claude. Comparten su lectura del contrato, por eso las lecturas están escritas en `docs/contrato.md`.

Los códigos como AUD-01, V32-01, MOT-01 o BEN-01 que aparecen en los casos identifican la observación de revisión que dio origen a cada uno.

## Procedencia

| Dato | Naturaleza |
| --- | --- |
| Código y descripción de 60 productos en `catalogo_uci.csv` | Real: [Online Retail II](https://doi.org/10.24432/C5CG6D), Daqing Chen, UCI Machine Learning Repository, CC BY 4.0. Se tomaron los más frecuentes de las primeras 100.000 filas y se normalizaron espacios |
| Posiciones, lotes, stock, costos, conteos y anomalías | Simulado, semilla 20261230 |
| Moneda, atributos por SKU, inventaristas y equipos de `demo-v3.2/` | Simulado, semilla 20270101 |
