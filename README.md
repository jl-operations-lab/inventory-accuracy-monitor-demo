# Inventory Accuracy Monitor

Aplicación para evaluar la confiabilidad del inventario a partir de tres archivos CSV: plan de conteo, inventario del sistema y conteo físico.

**[Abrir la demo](https://inventory-accuracy-monitor.streamlit.app/)**. Si está inactiva, puede tardar en despertar.

![Vista ejecutiva con los datos de demostración](docs/imagenes/vista-ejecutiva.png)

**Estado: MVP revisado.** El cálculo y la interfaz están implementados y probados con datos simulados.

Definición del problema, criterios operacionales y dirección del proyecto: Juan Roco. Desarrollo asistido por Claude y Codex, con auditoría cruzada mediante Claude y ChatGPT, cálculos de control y pruebas de regresión.

No quedan defectos funcionales abiertos identificados en la auditoría. El uso simultáneo en Streamlit se probó con tres cargas grandes a la vez, sin reinicios. El detalle está en el [reporte de validación](docs/validacion.md).

## Qué responde

| Indicador | Pregunta | En la demostración |
| --- | --- | --- |
| IRA | ¿Cuántos registros están correctos? | 84,8% (145 de 171) |
| ILA | ¿Cuántas posiciones no tienen ningún error? | 71,0% (71 de 100) |
| Cumplimiento | ¿Cuánto del plan se completó? | 85,8% (103 de 120) |

Los inventarios, conteos, posiciones y costos de la demostración son simulados. No representan pérdidas ni mejoras de un almacén real.

## Ejecutar la aplicación

Requiere Python 3.12 o superior. En Windows, abre PowerShell en la carpeta del repositorio:

```
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.\iniciar-local.cmd
```

No hace falta activar el entorno: los comandos usan directamente el Python de `.venv`. En Linux o macOS:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address localhost
```

Abre `http://localhost:8501`, con los datos de demostración cargados. Para cerrar la aplicación, pulsa Ctrl+C en la consola. `iniciar-local.cmd` usa la opción `--server.address localhost`, que evita que otros equipos de la red puedan abrirla.

- **Vista ejecutiva:** indicadores y sus exclusiones, sobrantes y faltantes en unidades y en valor, SKU y posiciones más afectados, y una lista priorizada para investigar.
- **Detalle operacional:** conciliación con filtros, avance por posición, posibles errores de ubicación o de lote, problemas de datos, actividad por inventarista y equipo, y descargas en CSV.

Para usar archivos propios, elige «Archivos propios» en la barra lateral y carga los tres CSV, de hasta 5 MB cada uno. Puedes tomar como ejemplo los de [`benchmark/demo-v3.2/`](benchmark/demo-v3.2). Los archivos se procesan donde corre la aplicación, que no los escribe en disco. Quedan en la memoria de la sesión mientras la página siga abierta y un tiempo más después de cerrarla. En una demo pública, no subas información confidencial.

![Detalle operacional](docs/imagenes/vista-detalle.png)

## Contenido

| Ruta | Qué es |
| --- | --- |
| [`docs/contrato.md`](docs/contrato.md) | Archivos de entrada, definiciones, fórmulas y casos límite |
| [`docs/validacion.md`](docs/validacion.md) | Pruebas, auditoría y límites |
| [`docs/motor.md`](docs/motor.md) | Resultados y decisiones del motor de cálculo |
| `app.py`, `src/inventory_accuracy/ui/` | Interfaz en Streamlit |
| `src/inventory_accuracy/` | Ingesta, validación, conciliación, indicadores y exportación |
| [`benchmark/`](benchmark/README.md) | Casos con resultados esperados, cálculo de control y datos de demostración |
| `tests/` | Pruebas del motor y de la interfaz |

## Ejecutar las pruebas

Con el entorno ya creado, en Windows:

```
.venv\Scripts\python -m pip install -r requirements.txt -e ".[dev]"
.venv\Scripts\python benchmark/control.py
.venv\Scripts\python -m pytest
```

## Usar el cálculo desde Python

```python
from inventory_accuracy import analyze

carpeta = "benchmark/demo-v3.2"
resultado = analyze(f"{carpeta}/plan.csv", f"{carpeta}/sistema.csv", f"{carpeta}/conteo.csv")
ira = resultado.metrics["ira"]
print(ira.numerator, ira.denominator, ira.exclusions)
```

## Reglas de desarrollo

- Solo la interfaz importa Streamlit; las fórmulas viven en `src/inventory_accuracy/`.
- La aplicación no importa el cálculo de control ni lee los resultados esperados de `benchmark/`. Si un caso esperado parece incorrecto, se discute antes de cambiarlo.

## Limitaciones

La aplicación analiza un plan y una fecha de corte por ejecución, sin tendencias. No convierte unidades de medida ni monedas, no se conecta con SAP y no propone ajustes. Las compensaciones son señales por verificar, no causas comprobadas. No se ha probado con el inventario de un almacén real. El detalle está en el [reporte de validación](docs/validacion.md).

## Licencia

Código bajo [MIT](LICENSE). Los códigos y descripciones de productos provienen de [Online Retail II](https://doi.org/10.24432/C5CG6D), de Daqing Chen, UCI Machine Learning Repository, bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Se tomaron 60 productos y se normalizaron los espacios.
