"""Inventory Accuracy Monitor — Streamlit presentation only."""
from decimal import Decimal
from pathlib import Path
import re

import streamlit as st

from inventory_accuracy import InputRejected, analyze
from inventory_accuracy.ui import ejecutiva, detalle

ROOT = Path(__file__).resolve().parent
MAX_UPLOAD_MB = 5  # igual que server.maxUploadSize
FILES = (("Plan de inventario", "plan.csv", "upload_plan"),
         ("Inventario sistémico", "sistema.csv", "upload_system"),
         ("Conteo físico", "conteo.csv", "upload_count"))


def _tolerance(raw: str, *, percentage: bool = False) -> Decimal:
    normalized = raw.strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", normalized):
        raise ValueError("Las tolerancias deben ser números decimales no negativos, sin separadores de miles.")
    number = Decimal(normalized)
    if percentage:
        # Shift the exponent exactly, without dividing via a float or rounding.
        sign, digits, exponent = number.as_tuple()
        return Decimal((sign, digits, exponent - 2))
    return number


def main() -> None:
    st.set_page_config(page_title="Inventory Accuracy Monitor", page_icon="📦", layout="wide", initial_sidebar_state="auto")
    st.sidebar.header("Inventory Accuracy Monitor")
    view = st.sidebar.radio("Vista", ["Ejecutiva", "Detalle operacional"],
                            index=1 if st.query_params.get("vista") == "detalle" else 0, key="view")
    st.sidebar.divider()
    source = st.sidebar.radio("Origen de los datos", ["Demostración", "Archivos propios"], key="source")
    is_demo = source == "Demostración"
    uploads = []
    if is_demo:
        st.sidebar.caption("Plan, inventario y conteo simulados de la demostración.")
    else:
        st.sidebar.warning("**No subas información confidencial.** En la demo web, tus archivos viajan a servidores de Streamlit en Estados Unidos.")
        for label, _, key in FILES:
            uploads.append(st.sidebar.file_uploader(label, type=["csv"], accept_multiple_files=False, key=key))
        st.sidebar.caption("La aplicación no escribe los archivos en disco. Se procesan en la memoria del equipo o servidor donde corre, mientras dura la sesión y un tiempo más después de cerrarla.")
    st.sidebar.divider()
    st.sidebar.markdown("**Tolerancias de cantidad**")
    units = st.sidebar.text_input("Unidades", value="0", key="tolerance_units")
    pct = st.sidebar.text_input("Porcentaje (%)", value="0", key="tolerance_percentage", help="Escribe 2 para una tolerancia de 2%.")
    st.sidebar.caption("Se usa el mayor umbral; solo aplica cuando el sistema y el conteo tienen existencias positivas.")

    st.title("Inventory Accuracy Monitor")
    if is_demo:
        st.warning("**Demostración simulada.** Inventarios, conteos, costos y diferencias son simulados; no representan pérdidas reales.")
        st.caption("Códigos y descripciones de productos: [UCI Online Retail II](https://doi.org/10.24432/C5CG6D), Daqing Chen, CC BY 4.0.")
    else:
        st.caption("Plan de inventario propio")
        missing = [label for (label, _, _), file in zip(FILES, uploads) if file is None]
        if missing:
            st.info("Carga los tres archivos CSV para comenzar; faltan: " + ", ".join(missing) + ".")
            return
        if any(file.size > MAX_UPLOAD_MB * 1024 * 1024 for file in uploads):
            st.error(f"Carga rechazada: cada archivo debe tener un tamaño máximo de {MAX_UPLOAD_MB} MB.")
            return
    try:
        tu, tp = _tolerance(units), _tolerance(pct, percentage=True)
    except ValueError as error:
        st.error("Tolerancias inválidas.")
        st.text(str(error))
        return
    sources = tuple(ROOT / "benchmark" / "demo-v3.2" / filename for _, filename, _ in FILES) if is_demo else tuple(f.getvalue() for f in uploads)
    try:
        result = analyze(*sources, tolerance_units=tu, tolerance_percentage=tp)
    except InputRejected as error:
        st.error("Archivo rechazado. Corrige el archivo y vuelve a cargarlo.")
        st.text(f"Archivo: {error.archivo}\nColumna: {error.columna}\nMotivo: {error}")
        return
    except (ValueError, ArithmeticError):
        st.error("No fue posible analizar la carga. Revisa que los datos y parámetros respeten el formato especificado.")
        return
    # Plan IDs are input text, not Markdown.
    st.text(f"Plan: {result.plan.plan_id} · Fecha de corte: {result.plan.cutoff.isoformat()}")
    show_strict = tu != 0 or tp != 0
    if view == "Ejecutiva":
        ejecutiva.render(result, show_strict)
    else:
        detalle.render(result, show_strict)


main()
