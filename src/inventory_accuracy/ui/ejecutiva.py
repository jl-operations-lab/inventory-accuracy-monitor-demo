"""Executive view: read audited metrics, show rankings and investigation queue."""
from collections import Counter

import streamlit as st

from ..models import Analysis, Metric
from ..ranking import exception_counts, most_affected
from .formato import (KEY_COLUMNS, PRIORITIES, STATES, EMPTY, ND, exclusions, metric_fraction,
                      number, numeric, percentage, percent_cell, record_table, table, display_table,
                      IDENTITY_COLUMNS, identity_columns, identity_values)


def primary_metrics(result: Analysis, show_strict: bool, *, compact: bool = False) -> None:
    labels = (("ira", "IRA · registros"), ("ila", "ILA · posiciones"), ("cumplimiento", "Cumplimiento del plan"))
    cols = st.columns(3, gap="medium")
    for col, (key, label) in zip(cols, labels):
        with col:
            with st.container(border=True):
                metric = result.metrics[key]
                st.metric(label, percentage(metric))
                st.caption(metric_fraction(metric))
                if not compact:
                    st.caption(exclusions(metric))
                if show_strict and key in ("ira", "ila"):
                    strict = result.metrics[key + "_estricto"]
                    st.caption(f"Estricto: {percentage(strict)} · {metric_fraction(strict)}")


def _secondary(result: Analysis) -> None:
    st.subheader("Avance y magnitud")
    a, b, c = st.columns([1, 1, 1.6], gap="medium")
    with a:
        with st.container(border=True):
            m = result.metrics["avance_registros"]
            st.metric("Avance por registros", percentage(m))
            st.caption(metric_fraction(m))
            st.caption(exclusions(m))
    with b:
        with st.container(border=True):
            st.metric("Exactitud por valor", percentage(result.value_accuracy))
            st.caption(metric_fraction(result.value_accuracy))
            st.caption(exclusions(result.value_accuracy))
    with c:
        with st.container(border=True):
            st.markdown("**Exactitud por unidades**")
            if not result.unit_accuracy:
                st.metric("Exactitud por unidades", ND, label_visibility="collapsed")
                st.caption("No hay unidades comparables.")
                st.caption(exclusions(Metric(None, None, result.unit_exclusions)))
            elif len(result.unit_accuracy) == 1:
                uom, metric = next(iter(result.unit_accuracy.items()))
                st.metric("Exactitud por unidades", percentage(metric), label_visibility="collapsed")
                # UOM is user data, deliberately rendered with st.text.
                st.text(uom)
                st.caption(metric_fraction(metric))
                st.caption(exclusions(metric))
            else:
                display_table(table(((u, percent_cell(m), numeric(m.numerator), numeric(m.denominator), exclusions(m)) for u, m in result.unit_accuracy.items()),
                                    ["UOM", "Exactitud", "Numerador", "Denominador", "Exclusiones"]), key="unit_accuracy", sortable=False)


def _differences(result: Analysis) -> None:
    st.subheader("Diferencias físicas y valorizadas")
    magnitudes = (("sobrantes", "Sobrantes"), ("faltantes", "Faltantes"),
                  ("neta", "Diferencia neta"), ("absoluta", "Diferencia absoluta"))
    st.markdown("**Cantidades por unidad de medida**")
    quantities = result.differences.quantity
    rows = [(uom, *(numeric(values[name]) for name, _ in magnitudes),
             exclusions(result.unit_accuracy[uom])) for uom, values in quantities.items()]
    if not rows:
        rows = [("Sin UOM comparable", *(numeric(None) for _ in magnitudes),
                 exclusions(Metric(None, None, result.unit_exclusions)))]
        st.caption("No hay registros comparables.")
    display_table(table(rows, ["UOM", *[label for _, label in magnitudes], "Exclusiones"]),
                  key="quantity_differences", height=None, sortable=False)
    st.markdown("**Valores y cobertura de valorización**")
    currency = result.plan.currency or "moneda no informada"
    display_table(table(((label, numeric(result.differences.value[name]), currency,
                          metric_fraction(result.differences.coverage[name]) + " registros con costo")
                         for name, label in magnitudes),
                        ["Magnitud", "Valor", "Moneda", "Cobertura"]),
                  key="value_differences", height=None, sortable=False)
    st.caption(exclusions(Metric(None, None, result.unit_exclusions)))
    st.caption("Una unidad cambiada de posición o de lote suma como faltante y como sobrante")


def _ranking(result: Analysis) -> None:
    st.subheader("Dónde investigar primero")
    left, right = st.columns(2, gap="medium")
    for col, dimension, heading, key_cols in (
        (left, "sku", "SKU más afectados", ["SKU"]),
        (right, "position", "Posiciones más afectadas", ["Almacén", "Posición"]),
    ):
        with col:
            st.markdown(f"**{heading}**")
            items = most_affected(result, dimension)
            if not items:
                st.info("Sin excepciones detectadas.")
            else:
                columns = key_cols + ["Excepciones"]
                use_value = result.value_accuracy.available
                if use_value:
                    columns += ["Magnitud por valor"]
                rows = [(*i.code, numeric(i.exceptions), *([numeric(i.value)] if use_value else [])) for i in items]
                display_table(table(rows, columns), key=f"rank_{dimension}", height=None, sortable=False)
    st.caption("Orden: número de excepciones, magnitud por valor cuando está disponible y código. No se suman cantidades de UOM distintas.")


def _priority_table(result: Analysis) -> None:
    st.subheader("Cola de investigación")
    counts = Counter(p.nivel for p in result.priority)
    st.caption("Prioridad · " + " · ".join(f"{PRIORITIES[p]}: {number(counts[p])}" for p in ("alta", "media", "baja")))
    by_key = {p.key: p for p in result.priority}
    by_record = {r.key: r for r in result.records}
    identities = identity_columns(result)
    if not result.priority:
        st.info("No hay diferencias cuantificables para priorizar.")
    else:
        st.markdown("**Primeras 10 excepciones por investigar**")
        rows = []
        for p in result.priority[:10]:
            r = by_record[p.key]
            rows.append([PRIORITIES[p.nivel], *p.key, STATES[r.state], numeric(r.difference), r.uom or EMPTY,
                         numeric(p.magnitude), "Valor" if p.basis == "valor" else "Cantidad",
                         *identity_values(r.count_rows, identities)])
        display_table(table(rows, ["Prioridad", *[KEY_COLUMNS[k] for k in result.plan.key_fields], "Estado", "Diferencia", "UOM", "Magnitud", "Base", *[IDENTITY_COLUMNS[c] for c in identities]]),
                      key="priority_queue", height=None, sortable=False)
    st.markdown("**Otras excepciones: saldos negativos y atributos incorrectos**")
    if result.other_exceptions:
        display_table(record_table(result.other_exceptions, result, by_key), key="other_exceptions", height=190, sortable=False)
    else:
        st.info("No se detectaron estas excepciones.")


def render(result: Analysis, show_strict: bool) -> None:
    st.subheader("Confiabilidad del inventario")
    primary_metrics(result, show_strict)
    _secondary(result)
    _differences(result)
    st.subheader("Resultado de la conciliación")
    counts = exception_counts(result)
    total_states = Counter(r.state for r in result.records)
    a, b = st.columns([1, 2], gap="large")
    with a:
        x, y = st.columns(2)
        x.metric("Registros evaluados", number(result.metrics["ira"].denominator))
        y.metric("Excepciones", number(sum(counts.values())))
        st.metric("Posibles compensaciones", number(len(result.compensations)))
        st.caption(f"{number(sum(c.provisional for c in result.compensations))} provisionales. Son señales por verificar.")
        st.caption(f"{number(sum(p.vacia_confirmada for p in result.positions))} posiciones vacías confirmadas.")
        st.caption(f"Avisos: {number(len(result.warnings))}")
    with b:
        display_table(table(((STATES[k], numeric(total_states[k])) for k in STATES if total_states[k]), ["Estado del registro", "Registros"]),
                      key="state_counts", height=None, sortable=False)
    _ranking(result)
    _priority_table(result)
