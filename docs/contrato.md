# Contrato funcional v3.2

Juan Roco (JL) aprobó la v3.2 el 01-01-2027, después de una revisión externa. Queda congelada y reemplaza a la v3.1, aprobada el 31-12-2026.
La v3.2 incorpora tres mejoras: atributos por SKU (M-01), diferencias físicas y valorizadas (M-02) e inventaristas y equipos (M-03).
La aprobación es metodológica: no valida código ni resultados de la aplicación.
Cualquier cambio requiere aprobación de JL y una nueva versión.

Los códigos como AUD-01, BEN-01 o IAM-01 identifican observaciones de las revisiones. Cada una se explica donde se cita.

Orden de lectura si algo parece contradecirse: primero las precisiones de JL, después el contrato y al final las lecturas del benchmark.

## Cambios de la v3.2

IRA, ILA, cumplimiento, avance, exactitud por unidades y exactitud por valor conservan su definición. Con archivos que no traen columnas nuevas, los estados, los indicadores y la prioridad son idénticos a los de la v3.1.

| Mejora | Qué agrega | Sección |
| --- | --- | --- |
| M-01 | `requires_lot` y `requires_expiry`, opcionales en el inventario sistémico | Atributos exigidos por SKU |
| M-02 | Sobrantes, faltantes, neta y absoluta, en cantidad y en valor; `currency`, opcional en el plan | Diferencias físicas y valorizadas |
| M-03 | `counter_id` y `team_id`, opcionales en el conteo físico | Inventaristas y equipos |
| BEN-01 | El orden completo de desempate queda escrito; el motor ya lo cumple | Priorización |

## Cambios de la v3.1

IRA, ILA y cumplimiento conservan su definición.

| Hallazgo | Texto que cambia | Antes | Ahora |
| --- | --- | --- | --- |
| AUD-01 | Compensaciones | K = mín(P, F) | K descuenta lo que solo se compensa dentro de la misma posición o del mismo lote |
| AUD-02 | Indicadores y L2 | «aparece solo si hay costos» | Se define qué costo es válido, cuál usa un hallazgo y cuándo el valor es N/D |
| Segunda auditoría | L2 | Costo de cualquier fecha | Costo de un registro con la fecha de corte del plan |
| AUD-03 | Posición completa | Vencimiento no exigido si C = 0 | Exigido en ambos archivos solo si hay existencias que comparar; si falta, cuarentena |
| AUD-04 | Casos límite | El plan contradictorio no tenía tratamiento | Se rechaza completo |

## Precisiones de JL (31-12-2026)

- **P1. Saldo sistémico cero.** No debe distorsionar los denominadores. Un registro con S = 0 y sin existencias, contado en cero o sin línea, queda «vacío»: no entra en IRA ni en avance, y no exige línea para que la posición sea completa.
- **P2. Lote equivocado.** Nunca genera un conteo cero automático. Donde el contrato dice que el registro esperado «se cuenta en cero», vale solo si ese cero está escrito en el conteo. Sin él, el registro queda «no contado» y la posición pasa a parcial.

## Lecturas del benchmark

El contrato no fijaba estos detalles. Los casos usan esta lectura; JL puede cambiarla.

- **L1.** Un registro existente con S = 0 y C > 0 es «diferencia de cantidad»: entra en el IRA como incorrecto. Si no existe la fila sistémica, es «hallazgo no registrado» y no entra.
- **L2.** Un hallazgo no registrado usa el costo válido que el sistema da a ese SKU y unidad de medida en el mismo almacén y con la fecha de corte del plan, si es uno solo. Los costos de otra fecha se ignoran. El almacén representa el contexto de valoración, porque los archivos no traen otro dato. Sin esta lectura, un único hallazgo dejaría sin exactitud por valor a todo el plan.
- **L3.** Un registro sin línea de conteo es «no contado» aunque su posición tampoco tenga movimientos descartados.
- **L4.** Una compensación es provisional si queda algún registro «no contado» de ese SKU en el almacén.
- **L5.** Una excepción es de prioridad alta si lo acumulado antes de ella es menor que 80%, media si es menor que 95% y baja en otro caso. Los hallazgos participan en el orden.
- **L6.** Una clave duplicada cuenta como un registro planificado, y como contado si tiene alguna línea de conteo.
- **L7.** Valores admitidos: `completa`, `parcial`, `pendiente` en `inspection_status`; `si`, `no` en las opciones; fechas `AAAA-MM-DD`.

## Contrato

El plan de inventario define qué se cuenta y sobre qué se calcula. A partir de él hay tres indicadores: IRA para los registros, ILA para las posiciones y cumplimiento para el avance.

**Lectura aplicada:** la definición de IRA por registro e ILA por posición reemplaza al hallazgo IAM-01, que proponía IRA por SKU, LRA por SKU y bin, y Bin Accuracy. Los hallazgos IAM-02 a IAM-06 se mantienen, adaptados a este modelo.

### Plan de inventario

Una ejecución analiza un solo plan. El plan fija:

- **Universo:** las posiciones por inventariar. Sus registros planificados son los que el sistema tiene en ellas a la fecha de corte.
- **Atributos por verificar:** cantidad y unidad de medida siempre; vencimiento si el plan lo pide.
- **Fecha de corte:** una sola, común a todo el plan, con control de movimientos por posición.
- **Avance:** cada posición está pendiente, parcial o completa. «Completa» es una confirmación expresa de que se revisó toda la posición, incluso si estaba vacía.

Lo contado fuera del plan se informa aparte y no altera los indicadores.

### Fecha de corte y movimientos

Un registro es conciliable solo si cumple las dos condiciones:

1. La extracción del sistema y el conteo tienen la fecha de corte del plan.
2. El plan confirma que su posición no tuvo movimientos entre la extracción y el fin del conteo. Puede ser porque estuvo bloqueada o porque se revisó en el WMS.

La confirmación se da por posición. Si es negativa o falta, todos sus registros quedan como no conciliables: no entran en IRA ni en ILA. La posición sí suma al cumplimiento si se inspeccionó completa, y se informa aparte. El MVP no reconstruye saldos a partir de movimientos.

### Posición completa

Una posición es completa solo si está declarada como tal y cada registro sistémico con saldo distinto de cero tiene su línea de conteo. La herramienta comprueba lo segundo y no confía solo en la declaración.

| Declaración | Situación del conteo | Tratamiento |
| --- | --- | --- |
| Completa | todos los registros tienen línea, con cantidad o con cero | Completa |
| Completa | falta la línea de algún registro | Parcial: ese registro queda no contado y se emite un aviso |
| Completa | sin líneas, y el sistema tampoco tiene saldo | Vacía confirmada |
| Parcial | cualquiera | Parcial, aunque estén todas las líneas |
| Pendiente | hay líneas de conteo | Parcial, con aviso |
| Pendiente | sin líneas | Pendiente |

Una línea ausente nunca se convierte en cero ni en faltante. Para declarar que un producto no estaba, el conteo debe registrar cero. Una posición parcial no suma al cumplimiento ni entra en el ILA; sus registros contados y conciliables sí entran en el IRA.

Una línea en cuarentena cuenta como inspeccionada, pero impide evaluar la posición en el ILA. Cuando la cantidad contada es cero no se exigen vencimiento ni otros atributos verificados.

Si el vencimiento es exigible, el del sistema se exige cuando S > 0 y C > 0. Si falta, el registro va a cuarentena. Con S = 0 no se compara, y un registro sin línea de conteo sigue como «no contado».

### Registro de inventario

Un registro se identifica por almacén, posición, SKU y lote. El plan puede agregar a la clave la unidad de almacén (HU) y el estado de stock, según la configuración del WMS. Una posición admite varios SKU y lotes, y un SKU admite varias posiciones.

S es la cantidad del sistema, C la contada y d = C − S. Un registro es **correcto** cuando la unidad de medida y los demás atributos exigidos coinciden, y la cantidad es igual o cumple la tolerancia:

```latex
|d| \le \max(t_u,\; t_p \cdot S) \quad \text{con } S > 0 \text{ y } C > 0
```

La tolerancia es cero por defecto y solo se aplica a la cantidad. El valor estricto siempre queda a la vista.

### Clave y atributos verificados

Cada atributo cumple un solo papel. La clave dice de qué registro se trata; los atributos verificados dicen si ese registro es correcto.

| Atributo | Papel | Cuándo se usa |
| --- | --- | --- |
| Almacén, posición y SKU | Clave | Siempre |
| Lote | Clave | Siempre; vacío si el producto no maneja lotes. Ver «Atributos exigidos por SKU» |
| Unidad de almacén (HU) | Clave | Si el plan la activa |
| Estado de stock | Clave | Si el plan lo activa |
| Cantidad | Verificado | Siempre |
| Unidad de medida | Verificado | Siempre |
| Vencimiento | Verificado | Si es exigible para el SKU, por su configuración o por la del plan |

- **Error en un atributo verificado:** el mismo registro queda incorrecto.
- **Error en la clave, como un lote equivocado:** el registro esperado se cuenta en cero y queda incorrecto; lo encontrado es un hallazgo no registrado. Así, producto y lote también influyen en el IRA.
- **Atributo activado sin su columna en ambos archivos:** se rechaza la carga.
- **Columna presente pero no activada:** se ignora con aviso. `expiry_date` se considera activada si algún SKU del plan exige vencimiento.
- **Lote omitido en el conteo:** si el sistema tiene ese SKU en la posición solo con lote, la línea va a cuarentena; no se adivina a qué lote pertenece.

### Atributos exigidos por SKU

El inventario sistémico puede traer `requires_lot` y `requires_expiry`, con `si`, `no` o vacío. El valor pertenece al SKU, no a la fila. HU y estado de stock se configuran solo en el plan.

**Valor del SKU.** Es el único valor no vacío entre las filas sistémicas vigentes de ese SKU. Una fila es vigente si tiene almacén, posición y la fecha de corte del plan, aunque su posición esté fuera del plan. Los valores de otra fecha se ignoran, igual que los costos en L2: ni configuran el SKU ni lo vuelven contradictorio. El valor obtenido rige para todas las filas y líneas del SKU. Si ninguna fila vigente lo informa, o falta la columna, el SKU queda «no declarado».

**Precedencia.** La configuración del SKU prevalece en ambos sentidos. La del plan es el valor por defecto de los SKU no declarados.

| Vencimiento | SKU `si` | SKU `no` | SKU no declarado |
| --- | --- | --- | --- |
| Plan `verify_expiry = si` | Exigible | No aplica | Exigible |
| Plan `no`, vacío o sin columna | Exigible | No aplica | No se verifica, como en la v3.1 |

El lote no tiene opción en el plan: un SKU no declarado se trata como en la v3.1.

| Lote | Inventario sistémico | Conteo físico |
| --- | --- | --- |
| `si` | Con S ≠ 0, un lote vacío va a cuarentena | Con C > 0, un lote vacío va a cuarentena |
| `no` | El lote se normaliza a vacío en la clave. Si viene informado, se ignora con aviso | Igual |
| No declarado | Vacío significa «sin lote» | Igual, salvo el lote omitido |

**Clave uniforme.** Todos los registros de un plan tienen los mismos campos de clave, en el mismo orden. Cuando el lote no aplica, su campo sigue presente y queda vacío. El lote escrito en cada archivo se conserva para el detalle y la exportación. Los conteos fuera del plan se muestran como vienen.

**Ausente no es lo mismo que no aplicable.** El detalle y la exportación distinguen tres situaciones: «falta» si el atributo es exigible y no viene, «no aplica» si el SKU no lo exige, y «sin declarar» si no hay configuración.

- **Lote que falta en el sistema.** Las líneas con C > 0 cuya clave no existe en el sistema, pero coincide salvo en el lote con ese registro, también van a cuarentena (`lote_ausente_en_sistema`). De otro modo, existencias correctas aparecerían como sobrante. Una línea cuyo lote sí tiene registro se evalúa normalmente.
- **Inspección de un registro sin lote.** Se aplica P2: ninguna línea de otro lote lo da por contado, sea un lote conocido o uno nuevo. Solo cuenta una línea con su misma clave, es decir, con el lote vacío y una cantidad o un cero escritos. Sin ella, el registro queda sin contar en el avance y la posición pasa a parcial, con aviso. Con ella, el registro cuenta como inspeccionado, pero sigue en cuarentena y la posición no se evalúa en el ILA.
- **SKU con `requires_lot = no` y varios lotes informados.** Las filas de una misma posición comparten clave. Son duplicados y van a cuarentena; no se suman.
- **SKU con `requires_expiry = no`.** El vencimiento informado no se compara ni se exige.
- **Configuración contradictoria.** Si las filas vigentes de un SKU tienen `si` y `no` en la misma columna, o un valor distinto de `si`, `no` o vacío, sus registros y líneas del plan van a cuarentena, con el motivo y la columna. El resto del plan se analiza. Un registro con S = 0 y sin existencias contadas sigue «vacío».
- **Columnas obligatorias.** Con `verify_expiry = si`, `expiry_date` es obligatoria en ambos archivos, como en la v3.1: también si el plan no tiene registros ni conteos, o si todos sus SKU dicen `no`. Con cualquier otro valor del plan, es obligatoria en ambos solo si algún SKU con registros o conteos en posiciones del plan tiene `requires_expiry = si`. Si falta, se rechaza la carga. Un archivo que la v3.1 acepta o rechaza, y que no trae columnas nuevas, tiene el mismo resultado en la v3.2.

**Hallazgos no registrados.** Usan la configuración de su SKU si este tiene un valor vigente en el sistema, aunque sea en otra posición. Si el archivo trae una columna de configuración y el SKU no tiene un valor vigente en ella, se aplica la regla de «no declarado» y el hallazgo lleva la marca «atributos no determinados», con el atributo afectado. El vencimiento no se marca si el plan informa `verify_expiry`, porque esa opción lo determina. La marca informa: no cambia el estado ni los indicadores.

Ejemplo con el plan sin `verify_expiry`. Las cantidades contadas son iguales a las del sistema, salvo en el hallazgo y en el registro sin lote de P7, que no tiene línea:

| SKU | Exige lote | Exige vencimiento | Sistema | Conteo | Resultado |
| --- | --- | --- | --- | --- | --- |
| P1 | si | si | L01, 2027-06-30 | L01, 2027-06-30 | Correcto |
| P2 | si | si | L02, 2027-06-30 | L02, 2027-05-31 | Atributo incorrecto |
| P3 | no | no | sin lote | sin lote | Correcto; lote y vencimiento no aplican |
| P4 | no | no | sin lote | L77 | Correcto, con aviso de lote ignorado |
| P5 | si | no | sin lote | L05 | En cuarentena en ambos lados; el registro sistémico sigue sin contar |
| P7 | si | no | sin lote y L08 | solo L08 | L08 correcto; el registro sin lote va a cuarentena y sigue sin contar |
| P6 | si y no | no | L06 | L06 | En cuarentena por configuración contradictoria |
| P9 | sin fila | sin fila | sin registro | sin lote | Hallazgo no registrado; atributos no determinados |

### Indicadores

| Indicador | Fórmula | Responde a |
| --- | --- | --- |
| IRA | registros correctos ÷ registros evaluados | ¿Son confiables los registros? |
| ILA | posiciones sin ningún error ÷ posiciones evaluadas | ¿Son confiables las posiciones? |
| Cumplimiento del plan | posiciones inspeccionadas por completo ÷ posiciones planificadas | ¿Cuánto del plan se ejecutó? |
| Avance por registros | registros contados ÷ registros planificados | ¿Cuánto falta por contar? |
| Exactitud por unidades | Σ mín(S, C) ÷ Σ máx(S, C), por unidad de medida | ¿Qué tan grandes son los errores? |

- **Registro evaluado:** planificado, contado, con datos válidos y conciliable.
- **Posición evaluada:** inspeccionada por completo, con todos sus registros evaluados. Vale 1 si no tiene errores y 0 si tiene al menos uno.
- **Pendiente no es incorrecta:** una posición sin inventariar baja el cumplimiento, no el ILA.
- **Posición vacía confirmada:** vale 1 si el sistema también la tiene vacía. Se informa cuántas hay, porque pueden elevar el ILA.
- **Denominador cero:** se muestra «N/D».

Cada indicador se presenta con numerador, denominador y exclusiones. La exactitud por unidades incluye los hallazgos no registrados, con S = 0, y excluye saldos negativos y unidades de medida distintas. La exactitud por valor usa la misma fórmula multiplicada por costo.

**Costo válido:** número mayor o igual que cero. Se compara por su valor, así que 5 y 5.00 son iguales. Un costo ausente o inválido, o un hallazgo sin costo determinable, deja la exactitud por valor en N/D y la prioridad por cantidad. No afecta a los demás indicadores ni envía el registro a cuarentena. Los inválidos se informan con su fila.

### Diferencias físicas y valorizadas

Son magnitudes, no indicadores de exactitud: no reemplazan al IRA ni al ILA. Con d = C − S:

| Magnitud | Cantidad, por unidad de medida | Valor |
| --- | --- | --- |
| Sobrantes | Σ d, con d > 0 | Σ d · costo, con d > 0 |
| Faltantes | Σ d, con d < 0; se muestra con signo negativo | Σ d · costo, con d < 0 |
| Diferencia neta | Σ d | Σ d · costo |
| Diferencia absoluta | Σ abs(d), registro por registro | Σ abs(d) · costo |

- **Registros que entran:** los mismos de la exactitud por unidades. Son los evaluados con cantidad comparable, incluidos los de vencimiento distinto, y los hallazgos no registrados, con S = 0.
- **Registros que no entran:** no contados, no conciliables, en cuarentena, saldos negativos, unidades de medida distintas y conteos fuera del plan. Se informan junto a las cifras.
- **Tolerancia:** no reduce las diferencias. Un registro correcto por tolerancia aporta su d real.
- **Compensaciones:** no se descuentan. Una unidad cambiada de posición o de lote suma como faltante y como sobrante, así que pesa dos veces en la absoluta y cero en la neta física. En valor, la neta puede no ser cero si los costos difieren.
- **Unidades de medida:** las cantidades nunca se suman entre unidades distintas. Los valores sí, porque cada costo corresponde a la unidad de su registro.
- **Costo:** el del registro sistémico o, en un hallazgo, el que define L2. Un costo cero es válido.

**Cobertura de valorización.** El costo es necesario solo donde d ≠ 0.

| Magnitud en valor | Cobertura: registros con costo ÷ registros con |
| --- | --- |
| Sobrantes | d > 0 |
| Faltantes | d < 0 |
| Neta y absoluta | d ≠ 0 |

Cada magnitud se muestra solo si su cobertura es completa. Si no, dice N/D junto a su cobertura, por ejemplo «12 de 13 registros con costo». Nunca se presenta una suma parcial. Si hay registros comparables y ninguno tiene esa diferencia, la magnitud es 0. Sin registros comparables es N/D.

La exactitud por valor sigue exigiendo el costo de todos los registros comparables. Por eso puede ser N/D mientras las diferencias valorizadas sí se muestran. La prioridad mantiene su regla de la v3.1.

**Moneda.** `currency` es opcional en el plan: tres letras mayúsculas, como `CLP` o `USD`, iguales en todas las filas. Un valor contradictorio o con otro formato rechaza el plan. Si falta, los valores se muestran con «moneda no informada». No hay conversiones: se supone que todos los costos están en esa moneda.

**Comprobación cruzada**, por unidad de medida y, si la exactitud por valor está disponible, también en valor:

- absoluta = sobrantes − faltantes = denominador − numerador de la exactitud;
- neta = sobrantes + faltantes.

Resultado de la demostración, calculado desde los CSV sin usar el motor ni el control:

| Magnitud | Cantidad UN | Valor | Registros |
| --- | --- | --- | --- |
| Sobrantes | 263 | 4.028,30 | 13 |
| Faltantes | −327 | −5.069,04 | 16 |
| Diferencia neta | −64 | −1.040,74 | 29 |
| Diferencia absoluta | 590 | 9.097,34 | 29 |

Coincide con la exactitud por unidades: 10.723 − 10.133 = 590.

### Inventaristas y equipos

El conteo puede traer `counter_id`, `team_id`, ambos o ninguno. Son datos de la línea de conteo: no forman parte de la clave, no se verifican y no cambian estados, indicadores globales ni prioridad.

Cada columna produce su propia agrupación. Un inventarista puede aparecer en varios equipos. Los códigos se comparan como texto exacto, sin espacios al inicio ni al final.

| Medida por grupo | Definición |
| --- | --- |
| Registros contados | claves del plan con al menos una línea del grupo, en cualquier estado |
| Posiciones intervenidas | posiciones del plan distintas con al menos una línea del grupo |
| Registros evaluados | registros contados por el grupo que entran en el IRA |
| Correctos e incorrectos | división de los evaluados, según el estado de cada registro |
| IRA observado | correctos ÷ evaluados, con numerador y denominador; N/D si no hay evaluados |

- **Registros contados no es el numerador del avance.** Incluye hallazgos, vacíos, no conciliables y líneas en cuarentena. Los conteos fuera del plan no entran, pero muestran su identificación en su tabla.
- **Dos personas en el mismo registro.** Es una clave duplicada y va a cuarentena, como en la v3.1. Cuenta como registro contado para cada una y no entra en el IRA de ninguna.
- **Dos personas en la misma posición.** La posición cuenta una vez en cada grupo. Por eso la suma de los grupos puede superar el total de posiciones, y la tabla no muestra esa suma.
- **ILA:** no se calcula por persona ni por equipo, porque una posición puede tener varios inventaristas.
- **Comprobación cruzada:** en cada agrupación, los evaluados y los correctos suman los del IRA global.
- **Sin identificar:** agrupa las líneas con la columna presente y el valor vacío. Si falta la columna, esa agrupación no se muestra. Si faltan ambas, la sección indica que el conteo no trae identificación.
- **Orden:** por código, con «Sin identificar» al final. No se ordena por IRA, para no presentar una clasificación de personas.
- **Tolerancia:** si no es cero, se muestra también el IRA observado estricto.

La sección lleva siempre este aviso: «Los registros contados miden actividad, no productividad por hora. El IRA observado depende también de la confiabilidad del inventario sistémico y no demuestra por sí solo la calidad de un conteo».

Se recomiendan códigos en lugar de nombres, porque estos datos aparecen en las exportaciones.

### Estado de cada registro

| Estado | Condición | IRA | Efecto en su posición |
| --- | --- | --- | --- |
| Correcto | cumple todos los atributos exigidos | 1 | Ninguno |
| Diferencia de cantidad | faltante o sobrante fuera de tolerancia | 0 | ILA = 0 |
| Atributo incorrecto | difiere la unidad de medida o el vencimiento | 0 | ILA = 0 |
| Saldo negativo | S < 0 | 0 | ILA = 0 |
| Hallazgo no registrado | C > 0 sin registro sistémico | No entra | ILA = 0 |
| No contado | registro sistémico sin línea de conteo | No entra | Parcial, no evaluada |
| No conciliable | alguna fecha difiere del corte, o no se descartaron movimientos | No entra | No evaluada |
| En cuarentena | dato inválido, atributo exigido ausente o clave duplicada | No entra | No evaluada |
| Vacío | S = 0 o sin registro, y C = 0 | No entra | Ninguno |

ILA = 0 se aplica solo si la posición es evaluable. Las posiciones parciales con errores ya detectados se listan aparte, sin entrar en el ILA.

### Compensaciones

Se comparan los sobrantes P y los faltantes F de registros evaluados y hallazgos no registrados. Nunca corrigen un registro ni mejoran un indicador.

| Tipo | Mismo grupo | Señal |
| --- | --- | --- |
| Entre posiciones | almacén, SKU, lote y unidad de medida | Posible error de ubicación |
| Entre lotes | almacén, posición, SKU y unidad de medida | Posible cruce de lotes |

La cantidad potencial K es lo máximo que puede pasar de sobrantes a faltantes de **otra** posición, o de otro lote según el tipo. Con P y F como totales del grupo, y pᵢ y fᵢ como los de cada posición o lote i:

```latex
K = \min\left(P,\; F,\; \min_i\,(P + F - p_i - f_i)\right)
```

Si la clave no incluye HU ni estado de stock, equivale a mín(P, F). Una diferencia entre HU de una misma posición no es señal de ubicación. Los dos tipos no se suman, porque una misma unidad puede aparecer en ambos. Los saldos negativos y las unidades de medida distintas quedan fuera. Si quedan posiciones pendientes con ese SKU, la señal es provisional.

### Casos límite

- **Ausente del conteo no es cero.** El cero debe venir escrito, también cuando la posición se encontró vacía y el sistema tiene saldo en ella.
- **Lote equivocado:** produce un registro faltante y un hallazgo no registrado, unidos por la señal «entre lotes».
- **Lote vacío:** válido para productos sin gestión de lotes o no declarados; se compara como «sin lote». No es válido si el SKU exige lote y hay existencias.
- **Unidades de medida distintas:** el registro es incorrecto y no se calcula su diferencia. El MVP no convierte unidades.
- **Duplicados:** no se suman ni se elige uno. La clave completa queda en cuarentena.
- **Cantidad nula, no numérica, conteo negativo o más de tres decimales:** cuarentena, con archivo, fila y motivo.
- **Códigos:** se leen como texto y conservan ceros a la izquierda.
- **Formatos SAP como `1.234,000`, `5,000-` o `31.12.2026`:** se rechazan con un mensaje claro.
- **Archivo sin columnas obligatorias:** se rechaza completo.
- **Plan contradictorio:** se rechaza completo si repite una posición, aunque las filas sean idénticas, o si `plan_id`, `cutoff_date` o alguna opción no son iguales en todas las filas. Se informa la columna; para una posición repetida, `location`.

Los cálculos son exactos. Solo se redondean los porcentajes, al mostrarlos y a un decimal. Ningún resultado propone ajustes en SAP.

### Tus ejemplos

| Ejemplo | IRA | ILA |
| --- | --- | --- |
| Posiciones A-01 y A-02 | 4/5 = 80% | 1/2 = 50% |
| Posiciones A01 y B01 con lotes | 3/4 = 75% | 1/2 = 50% |

### Ejemplo completo

Plan de ocho posiciones, con todas las cantidades en UN, la misma fecha y movimientos descartados.

| Posición | Inspección | SKU | Lote | S | C | Resultado |
| --- | --- | --- | --- | --- | --- | --- |
| A01 | Completa | P001 | L01 | 20 | 20 | Correcto |
| A01 | Completa | P001 | L02 | 30 | 28 | Diferencia de cantidad |
| A01 | Completa | P002 | L03 | 15 | 15 | Correcto |
| A02 | Completa | vacía |  |  |  | Vacía confirmada |
| B01 | Completa | P001 | L01 | 10 | 10 | Correcto |
| B01 | Completa | P001 | L02 | sin registro | 2 | Hallazgo no registrado |
| B02 | Completa | P003 | L04 | −10 | 0 | Saldo negativo |
| C01 | Pendiente | P005 | L06 | 25 | sin conteo | No contado |
| C02 | Parcial | P002 | L07 | 12 | 12 | Correcto |
| C02 | Parcial | P006 | L08 | 8 | sin conteo | No contado |
| C03 | Pendiente | P007 | L09 | 5 | sin conteo | No contado |
| D01 | Completa | P004 | L05 | 40 | 40 | Correcto |

| Indicador | Resultado |
| --- | --- |
| IRA | 5/7 = 71,4% |
| ILA | 2/5 = 40% (A02 y D01) |
| Cumplimiento del plan | 5/8 = 62,5% |
| Avance por registros | 7/10 = 70% |
| Exactitud por unidades | 125/129 = 96,9% |

Hay 2 unidades de P001, lote L02, que faltan en A01 y aparecen en B01. El saldo negativo de B02 no genera compensación. Un 96,9% por unidades convive con un 40% por posiciones: por eso ningún indicador se muestra solo.

### Respuesta a los hallazgos

| Hallazgo | Respuesta | Aplicación o reparo |
| --- | --- | --- |
| IAM-01, tres niveles | Reemplazado | Un plan rara vez cubre todas las posiciones de un SKU, así que un IRA por SKU quedaría a menudo sin evaluar. Bin Accuracy equivale al ILA |
| IAM-02, cobertura | Aceptado | El ILA exige inspección completa confirmada. La exclusión de SKU parciales pasa a la señal provisional, porque ya no hay IRA por SKU |
| IAM-03, fecha de corte | Aceptado con reparo | Lo incompatible se excluye. Que la fecha coincida no prueba que no hubo movimientos ese día. Por eso el plan debe confirmarlo en cada posición |
| IAM-04, compensaciones falsas | Aceptado | La versión 1 tenía ese error. Además, ahora se exige el mismo lote entre posiciones |
| IAM-05, exactitud por unidades | Aceptado con reparo | Se calcula por unidad de medida. Es un índice de magnitud, no el porcentaje de unidades correctas |
| IAM-06, unidad de medida | Aceptado | `uom` es obligatoria en sistema y conteo |

## MVP y arquitectura

El MVP es una aplicación Streamlit que recibe tres CSV, aplica el contrato y entrega una lista priorizada para investigar.

### Entradas

| Archivo | Obligatorias | Opcionales |
| --- | --- | --- |
| Plan de inventario, una fila por posición | `plan_id`, `cutoff_date`, `warehouse`, `location`, `inspection_status`, `no_movements_confirmed` | `verify_expiry`, `use_handling_unit`, `use_stock_status`, `currency` |
| Inventario sistémico | `warehouse`, `location`, `sku`, `lot`, `uom`, `system_qty`, `snapshot_date` | `expiry_date`, `handling_unit`, `stock_status`, `unit_cost`, `description`, `requires_lot`, `requires_expiry` |
| Conteo físico | `warehouse`, `location`, `sku`, `lot`, `uom`, `counted_qty`, `count_date` | `expiry_date`, `handling_unit`, `stock_status`, `counter_id`, `team_id` |

La columna `lot` es obligatoria, pero puede venir vacía. `inspection_status` y `no_movements_confirmed` se completan por posición. Los demás datos del plan deben ser iguales en todas sus filas; una opción ausente se considera no activada.

Se aceptan coma o punto y coma como separador, y UTF-8 o Windows-1252. La coma decimal se admite solo con punto y coma, el formato habitual de Excel en español. No se aceptan separadores de miles.

### Pantallas

1. **Vista ejecutiva:** IRA, ILA y cumplimiento del plan, registros conciliados, diferencias físicas y valorizadas, exclusiones, SKU y posiciones más afectados, y primeras excepciones por investigar.
2. **Detalle operacional:** tabla de conciliación, filtros, avance por posición, compensaciones, cuarentena, análisis por inventarista y equipo, y descarga en CSV.

El inventarista y el equipo aparecen en la tabla de conciliación, en sus filtros y en la cola de investigación, solo si el conteo trae la columna. En una clave duplicada se muestran todos los códigos, y el filtro la encuentra por cualquiera de ellos.

Las cantidades y los valores se muestran con todos sus decimales. Solo los porcentajes se redondean, a un decimal.

### Exportaciones

Las columnas actuales conservan nombre y orden. Las nuevas van al final y quedan vacías si no hay dato.

| Archivo | Cambio |
| --- | --- |
| `conciliacion.csv` | Agrega `lote_exigido`, `vencimiento_exigido`, `atributos_no_determinados`, `lot_system`, `lot_count`, `diferencia_valorizada`, `counter_id` y `team_id` |
| `resumen.csv` | Agrega una fila por magnitud y unidad de medida, y una por magnitud en valor. Usan las columnas nuevas `valor`, `moneda`, `cobertura_numerador` y `cobertura_denominador` |
| `inventaristas.csv` | Archivo nuevo: una fila por inventarista y por equipo, con las medidas de su sección |
| `cuarentena.csv` | Mismas columnas, con los motivos nuevos |
| `costos_invalidos.csv` | Sin cambios |

Todo archivo y columna nuevos mantienen las protecciones actuales:

- Los textos que Excel podría leer como fórmula llevan un apóstrofo inicial. Incluye `counter_id`, `team_id`, los lotes originales y la moneda, también cuando una celda reúne varios códigos.
- Los números se exportan exactos, sin redondeo ni notación científica, y los negativos no llevan apóstrofo.
- Se mantienen UTF-8 con BOM, el escape de separadores, comillas y saltos de línea, y el contenido completo aunque haya filtros activos.

### Priorización

Las diferencias de cantidad se ordenan por valor absoluto. Si falta algún costo, se ordenan por cantidad dentro de cada unidad de medida, sin mezclarlas. Prioridad alta es el grupo que acumula el primer 80%, media hasta 95% y baja el resto.

Los saldos negativos y atributos incorrectos van en una lista propia, porque su gravedad no se mide en unidades. Los empates se resuelven por posición, SKU, lote, almacén y, si la clave los incluye, HU y estado de stock, en ese orden.

### Estructura

| Módulo | Responsabilidad |
| --- | --- |
| `ingest.py` | Leer los tres CSV, separador y codificación |
| `validation.py` | Columnas, tipos, fechas, duplicados y cuarentena |
| `reconcile.py` | Unir por clave de registro, clasificar y detectar compensaciones |
| `metrics.py` | Universo del plan, avance e indicadores con numerador y denominador |
| `priority.py` | Orden y nivel de prioridad |
| `export.py` | CSV de conciliación, resumen y cuarentena |
| `app.py` | Solo presentación; no calcula indicadores |

Dependencias: `pandas` y `streamlit`; `pytest` solo para desarrollo. Los gráficos nativos de Streamlit bastan. No hacen falta base de datos, Plotly, Pydantic ni Django. GitHub Actions ejecutará las pruebas en Windows y Linux.

### Fuera del MVP

Segundos y terceros conteos, productividad por hora, conversión de monedas, maestro de materiales, series históricas, recurrencia, causas probables, seguimiento de acciones, Excel, conversión de unidades, planes por SKU y corrección por movimientos. La primera ampliación recomendable es la recurrencia, porque requiere conteos de varias fechas que aún no existen.

