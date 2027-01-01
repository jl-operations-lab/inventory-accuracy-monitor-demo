"""Operational view. Filters are scoped only to the reconciliation table."""
from __future__ import annotations

import streamlit as st

from ..export import invalid_costs_csv, inventaristas_csv, quarantine_csv, reconciliation_csv, summary_csv
from ..models import Analysis
from .ejecutiva import primary_metrics
from .formato import (ADVANCE, EMPTY, KEY_COLUMNS, PRIORITIES, REASONS, STATES, issue_table,
                      number, numeric, record_table, table, display_table, percentage, metric_fraction,
                      IDENTITY_COLUMNS, identity_columns, identity_label, identity_values)


def _multiselect(col, label, options, key, *, format_func=str):
    # When another dataset is loaded, do not keep filters for absent codes.
    previous = st.session_state.get(key, [])
    valid = [v for v in previous if v in options]
    if valid != previous:
        st.session_state[key] = valid
    return col.multiselect(label, options, key=key, format_func=format_func, placeholder="Todos")


def _downloads(result: Analysis) -> None:
    st.markdown("**Descargas completas**")
    st.caption("Incluyen todos los registros del plan, independientemente de los filtros de la tabla.")
    button_specs = (
        ("Descargar conciliación", reconciliation_csv, "conciliacion.csv"),
        ("Descargar resumen", summary_csv, "resumen.csv"),
        ("Descargar cuarentena", quarantine_csv, "cuarentena.csv"),
        ("Descargar costos inválidos", invalid_costs_csv, "costos_invalidos.csv"),
    )
    if identity_columns(result):
        button_specs += (("Descargar inventaristas", inventaristas_csv, "inventaristas.csv"),)
    for column, (label, exporter, filename) in zip(st.columns(len(button_specs)), button_specs):
        column.download_button(label, exporter(result), file_name=filename, mime="text/csv", on_click="ignore", width="stretch", key=filename)


def _position_panel(result: Analysis) -> None:
    display_table(table(((p.key[0], p.key[1], ADVANCE[p.avance], numeric(p.ila),
                         numeric(p.ila_estricto), "Sí" if p.vacia_confirmada else "No",
                         numeric(p.detected_errors), REASONS.get(p.exclusion, p.exclusion) if p.exclusion else EMPTY) for p in result.positions),
                       ["Almacén", "Posición", "Avance", "ILA", "ILA estricto", "Vacía confirmada", "Excepciones", "Exclusión"]),
                 key="positions", height=350)


def _compensation_panel(result: Analysis) -> None:
    st.caption("Posibles errores de ubicación o cruces de lotes. Son señales, no causas comprobadas; no se suman ambos tipos.")
    if not result.compensations:
        st.info("No se identificaron posibles compensaciones.")
        return
    rows = []
    for c in result.compensations:
        if c.tipo == "entre_posiciones":
            warehouse, sku, lot, uom = c.grupo
            location = EMPTY
            kind = "Posible error de ubicación"
        else:
            warehouse, location, sku, uom = c.grupo
            lot = EMPTY
            kind = "Posible cruce de lotes"
        rows.append([kind, warehouse, location, sku, lot, uom, numeric(c.k), "Sí" if c.provisional else "No"])
    display_table(table(rows, ["Señal", "Almacén", "Posición", "SKU", "Lote", "UOM", "Cantidad potencial", "Provisional"]),
                  key="compensations")


def _quality_panel(result: Analysis) -> None:
    st.markdown(f"**Cuarentena · {number(len(result.quarantine))} motivos**")
    display_table(issue_table(result.quarantine), key="quarantine")
    st.markdown(f"**Costos inválidos · {number(len(result.invalid_costs))} filas**")
    display_table(issue_table(result.invalid_costs), key="invalid_costs")
    if result.ignored_lots:
        st.markdown("**Lotes ignorados (no aplica)**")
        display_table(issue_table(result.ignored_lots), key="ignored_lots")


def _outside_panel(result: Analysis) -> None:
    st.markdown("**Conteos fuera del plan**")
    keys = result.plan.key_fields
    identities = identity_columns(result)
    display_table(table(((*r.key(result.plan), numeric(r.line), numeric(r.quantity), r.uom, r.fields.get("count_date", ""),
                          *identity_values((r,), identities)) for r in result.outside_plan),
                       [*[KEY_COLUMNS[k] for k in keys], "Fila", "Cantidad", "UOM", "Fecha de conteo",
                        *[IDENTITY_COLUMNS[c] for c in identities]]),
                 key="outside_plan")
    st.markdown(f"**Avisos · {number(len(result.warnings))}**")
    # Data/code is escaped in the table, never interpolated into Markdown.
    display_table(table(((warning,) for warning in result.warnings), ["Aviso"]), key="warnings")


COUNTER_NOTICE = ("Los registros contados miden actividad, no productividad por hora. "
                  "El IRA observado depende también de la confiabilidad del inventario sistémico "
                  "y no demuestra por sí solo la calidad de un conteo")


def _counter_panel(result: Analysis, show_strict: bool) -> None:
    st.caption(COUNTER_NOTICE)
    if not identity_columns(result):
        st.info("El conteo no trae identificación.")
        return
    for field in identity_columns(result):
        st.markdown("**Por " + IDENTITY_COLUMNS[field].lower() + "**")
        heads = [IDENTITY_COLUMNS[field], "Registros contados", "Posiciones intervenidas",
                 "Evaluados", "Correctos", "Incorrectos", "IRA observado", "Numerador / denominador"]
        if show_strict:
            heads += ["IRA observado estricto", "Estricto · numerador / denominador"]
        rows = []
        for group in result.counter_stats[field]:
            row = [identity_label(group.code), numeric(group.counted), numeric(group.positions),
                   numeric(group.evaluated), numeric(group.correct), numeric(group.evaluated - group.correct),
                   percentage(group.ira), metric_fraction(group.ira)]
            if show_strict:
                row += [percentage(group.ira_strict), metric_fraction(group.ira_strict)]
            rows.append(row)
        display_table(table(rows, heads), key=f"stats_{field}", height=None, sortable=False)


def render(result: Analysis, show_strict: bool) -> None:
    st.subheader("Indicadores del plan · sin filtros")
    primary_metrics(result, show_strict, compact=True)
    st.subheader("Conciliación por registro")
    records = result.records
    by_key = {p.key: p for p in result.priority}
    cols = st.columns([1, 1, 1, 1.5, 1], gap="small")
    warehouses = _multiselect(cols[0], "Almacén", sorted({r.key[0] for r in records}), "filter_warehouse")
    locations = _multiselect(cols[1], "Posición", sorted({r.key[1] for r in records}), "filter_location")
    skus = _multiselect(cols[2], "SKU", sorted({r.key[2] for r in records}), "filter_sku")
    states = _multiselect(cols[3], "Estado", [k for k in STATES if any(r.state == k for r in records)], "filter_state", format_func=lambda s: STATES[s])
    levels = _multiselect(cols[4], "Prioridad", ["alta", "media", "baja", "sin_prioridad"], "filter_priority",
                          format_func=lambda k: PRIORITIES.get(k, "Sin prioridad"))
    identities = identity_columns(result)
    selections = {}
    if identities:
        for col, field in zip(st.columns(len(identities), gap="small"), identities):
            options = sorted({row.fields.get(field, "") for r in records for row in r.count_rows},
                             key=lambda code: (not code, code))
            selections[field] = _multiselect(col, IDENTITY_COLUMNS[field], options, f"filter_{field}",
                                             format_func=identity_label)
    filtered = [r for r in records if (not warehouses or r.key[0] in warehouses)
                and (not locations or r.key[1] in locations) and (not skus or r.key[2] in skus)
                and (not states or r.state in states)
                and (not levels or (by_key[r.key].nivel if r.key in by_key else "sin_prioridad") in levels)
                and all(not selected or any(row.fields.get(field, "") in selected for row in r.count_rows)
                        for field, selected in selections.items())]
    st.caption(f"{number(len(filtered))} de {number(len(records))} registros · los filtros solo afectan esta tabla.")
    display_table(record_table(filtered, result, by_key), height=390, key="reconciliation")
    _downloads(result)
    st.subheader("Seguimiento y calidad del conteo")
    panels = st.tabs(["Avance por posición", "Posibles compensaciones", "Cuarentena y costos", "Fuera del plan y avisos", "Inventaristas y equipos"])
    with panels[0]:
        _position_panel(result)
    with panels[1]:
        _compensation_panel(result)
    with panels[2]:
        _quality_panel(result)
    with panels[3]:
        _outside_panel(result)
    with panels[4]:
        _counter_panel(result, show_strict)
