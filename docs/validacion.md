# Validación y límites

**Conclusión:** no quedan defectos funcionales abiertos identificados en la auditoría, y la aplicación reproduce los resultados esperados del benchmark. El uso simultáneo en Streamlit se probó con tres cargas grandes a la vez, sin reinicios. Todo se probó con datos simulados: no demuestra resultados en un almacén real.

Definición del problema, criterios operacionales y dirección del proyecto: Juan Roco (JL). Desarrollo asistido por Claude y Codex, con auditoría cruzada mediante Claude y ChatGPT, cálculos de control y pruebas de regresión.

## Pruebas que puedes repetir

| Prueba | Resultado |
| --- | --- |
| Cálculo de control: 88 casos y dos demostraciones | 90 de 90 |
| Pruebas automatizadas del motor y del dashboard | 188 de 188, con 7 subpruebas |

GitHub Actions las ejecuta en Windows y Linux. Los comandos están en el [README](../README.md#ejecutar-las-pruebas).

## Prueba manual en Windows

JL usó la aplicación en su PC con Windows el 01-01-2027, antes de los ajustes para la demo web. ChatGPT revisó las capturas de las cinco verificaciones y las dio por aprobadas.

| Verificación | Resultado |
| --- | --- |
| Diferencias físicas y valorizadas de la demostración | Aprobada |
| Filtro por inventarista, sin alterar los indicadores | Aprobada |
| Estadísticas por inventarista y equipo | Aprobada |
| Exportación de `inventaristas.csv` y apertura en Excel | Aprobada |
| Archivos propios sin las columnas opcionales de la v3.2 | Aprobada, con una salvedad |

Salvedad: la captura de la última verificación no muestra la zona de filtros. Que los filtros de inventarista y equipo no aparezcan en ese caso lo comprueba `tests/test_app.py`.

## Auditoría cruzada

- Claude escribió el contrato, el benchmark y el cálculo de control, y auditó el motor y el dashboard, que programó Codex.
- ChatGPT revisó el contrato, el benchmark y los ajustes para la demo web, que hizo Claude.
- Los errores encontrados se corrigieron, la mayoría con pruebas de regresión. Por ejemplo, filas vacías tratadas como datos, decimales ocultos por el redondeo, números ordenados como texto y tablas recortadas.

**Independencia del control:** su implementación es independiente del motor, porque no comparten código y derivan los resultados por vías distintas. En cambio, comparte autoría con el benchmark. Un error de interpretación común a ambos podría no detectarse.

## Límites de la validación

- Inventarios, conteos, posiciones y costos son simulados. Solo los códigos y descripciones de productos son reales.
- No hubo pruebas con usuarios externos. La prueba manual de uso la hizo JL.
- No hubo una revisión de seguridad formal.
- Las pantallas se revisaron en Chrome, Chromium y Edge, no en todos los navegadores ni en teléfonos físicos.

## Límites de la herramienta

- Analiza un plan y una fecha de corte por ejecución, sin tendencias ni recurrencia.
- El plan debe confirmar, por posición, que no hubo movimientos. No se reconstruyen saldos.
- No convierte unidades de medida ni monedas.
- Una compensación es una señal por verificar, no una causa comprobada.
- El IRA por persona depende también de la confiabilidad del inventario sistémico. No demuestra por sí solo la calidad de un conteo.
- La exactitud por valor queda en N/D si falta el costo de un registro que debe valorizarse.
- Recibe solo CSV de hasta 5 MB, en el formato del [contrato](contrato.md). Con punto y coma como separador, `1.234` se lee como 1,234 y no como mil doscientos treinta y cuatro.
- Al exportar, los códigos que Excel podría leer como fórmula, como `-01`, llevan un apóstrofo inicial.
- No tiene usuarios ni conexión con SAP, y no propone ajustes de inventario.

## Uso simultáneo en Streamlit

El 1 de enero de 2027 se probó la [demo publicada](https://inventory-accuracy-monitor.streamlit.app/) con archivos simulados de 72.000 registros de inventario por sesión:

| Sesiones grandes simultáneas | Tiempo de cálculo por sesión | Reinicios |
| --- | --- | --- |
| 1 | 9 segundos | Ninguno |
| 3 | 26 a 27 segundos | Ninguno |

Al terminar cada prueba, otra sesión con la demostración seguía respondiendo en menos de un segundo. También se revisaron la vista ejecutiva y el detalle en tamaño de computador y de teléfono, con las cifras esperadas.

Streamlit no muestra la memoria usada. En una prueba local en Linux, tres sesiones iguales ocuparon 1.040 MB, y Streamlit Community Cloud documenta un mínimo de 690 MB por aplicación. Por eso no se descarta un reinicio con más cargas grandes a la vez. Es un riesgo de disponibilidad, no de cálculo.
