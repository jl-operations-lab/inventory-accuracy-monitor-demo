"""Display-only formatting (Spanish labels, exact input, safe text tables)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from html import escape

import streamlit as st

from ..models import Analysis, Metric, Record

ND = "N/D"
EMPTY = "—"
STATES = {
    "correcto": "Correcto", "diferencia_de_cantidad": "Diferencia de cantidad",
    "atributo_incorrecto": "Atributo incorrecto", "saldo_negativo": "Saldo negativo",
    "hallazgo_no_registrado": "Hallazgo no registrado", "no_contado": "No contado",
    "no_conciliable": "No conciliable", "en_cuarentena": "En cuarentena", "vacio": "Vacío",
}
ADVANCE = {"completa": "Completa", "parcial": "Parcial", "pendiente": "Pendiente"}
PRIORITIES = {"alta": "Alta", "media": "Media", "baja": "Baja"}
PRIORITY_ORDER = {"alta": 0, "media": 1, "baja": 2}
REASONS = {
    **STATES, **ADVANCE, "fuera_del_plan": "Fuera del plan", "sin_registro_sistema": "Sin registro sistémico",
    "movimientos_no_confirmados": "Movimientos no confirmados", "fecha_fuera_corte": "Fecha fuera del corte",
    "sin_linea_conteo": "Sin línea de conteo", "saldo_sistemico_negativo": "Saldo sistémico negativo",
    "uom_distinta": "Unidad de medida distinta", "vencimiento_distinto": "Vencimiento distinto",
    "dentro_tolerancia": "Dentro de tolerancia", "otra_uom": "Otra unidad de medida",
    "costo_no_determinado": "Costo no determinado", "sin_registros_comparables": "Sin registros comparables",
    "atributo_ausente": "Atributo ausente", "lote_omitido": "Lote omitido", "cantidad_nula": "Cantidad nula",
    "cantidad_no_numerica": "Cantidad no numérica", "conteo_negativo": "Conteo negativo",
    "mas_de_tres_decimales": "Más de tres decimales", "fecha_invalida": "Fecha inválida",
    "clave_duplicada": "Clave duplicada", "costo_invalido": "Costo inválido",
    "lote_ausente_en_sistema": "Lote ausente en el sistema",
    "configuracion_contradictoria": "Configuración contradictoria",
    "configuracion_invalida": "Configuración inválida",
    "lote_ignorado": "Lote ignorado",
}
IDENTITY_COLUMNS = {"counter_id": "Inventarista", "team_id": "Equipo"}
ATTRIBUTE_LABELS = {"si": "Sí", "no": "No aplica", "sin_declarar": "Sin declarar", "en_conflicto": "En conflicto"}
KEY_COLUMNS = {"warehouse": "Almacén", "location": "Posición", "sku": "SKU", "lot": "Lote", "handling_unit": "HU", "stock_status": "Estado de stock"}


def number(value: Decimal | int | None) -> str:
    """Display every decimal digit, including trailing zeros, without rounding."""
    if value is None:
        return ND
    return format(Decimal(value), ",f").translate(str.maketrans({",": ".", ".": ","}))


def percentage(metric: Metric) -> str:
    if not metric.available:
        return ND
    n, d = Decimal(metric.numerator), Decimal(metric.denominator)
    with localcontext() as ctx:
        ctx.prec = max(40, len(n.as_tuple().digits) + len(d.as_tuple().digits) + 12)
        value = n / d * 100
        rounded = value.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    # Boundary values must not imply perfect or zero accuracy when untrue.
    if n > 0 and rounded == 0:
        return "<0,1%"
    if n < d and rounded == 100:
        return ">99,9%"
    return f"{number(rounded)}%"


def metric_fraction(metric: Metric) -> str:
    return f"{number(metric.numerator)} de {number(metric.denominator)}"


def exclusions(metric: Metric) -> str:
    if not metric.exclusions:
        return "Excluidos: sin exclusiones"
    return "Excluidos: " + " · ".join(f"{REASONS.get(code, code)}: {number(count)}" for code, count in sorted(metric.exclusions.items()))


@dataclass(frozen=True)
class Cell:
    """Display text and exact numeric sort key; None means unavailable."""
    text: str
    order: Decimal | int | Fraction | tuple[int, ...] | None
    align_right: bool = True


def numeric(value: Decimal | int | None, *, missing: str = ND) -> Cell:
    return Cell(number(value) if value is not None else missing, value)


def priority_cell(level: str | None) -> Cell:
    """Operational order, independent of the translated label."""
    return Cell(PRIORITIES[level] if level is not None else EMPTY,
                PRIORITY_ORDER[level] if level is not None else None, align_right=False)


def percent_cell(metric: Metric) -> Cell:
    # Sort on the exact ratio, not the rounded string or a binary float.
    key = Fraction(metric.numerator) / Fraction(metric.denominator) if metric.available else None
    return Cell(percentage(metric), key)


def line_cell(rows) -> Cell:
    lines = tuple(sorted(r.line for r in rows))
    return Cell(", ".join(map(str, lines)) if lines else EMPTY, lines or None)


@dataclass(frozen=True)
class Table:
    columns: tuple[str, ...]
    rows: tuple[tuple, ...]


def table(rows, columns: list[str] | tuple[str, ...]) -> Table:
    return Table(tuple(columns), tuple(tuple(row) for row in rows))


def sort_rows(data: Table, column: str | None, descending: bool = False) -> tuple[tuple, ...]:
    if column is None:
        return data.rows
    idx = data.columns.index(column)
    valid, missing = [], []
    for row in data.rows:
        cell = row[idx]
        key = cell.order if isinstance(cell, Cell) else cell
        if key is None:
            missing.append(row)
        else:
            valid.append((key, row))
    # Stable sort; unavailable values remain at the end in either direction.
    return tuple(row for _, row in sorted(valid, key=lambda item: item[0], reverse=descending)) + tuple(missing)


def _cell_text(cell) -> str:
    return cell.text if isinstance(cell, Cell) else str(cell)


def _cell_class(cell) -> str:
    if isinstance(cell, Cell):
        return "num" if cell.align_right else "txt"
    return "num" if isinstance(cell, (int, Decimal)) else "txt"


def table_html(data: Table, rows, *, height: int | None = 360, key: str = "") -> str:
    """Read-only table: literal escaped data, no markdown or unprotected CSV toolbar."""
    # Inline max-height belongs to this wrapper, never to a shared CSS selector.
    max_height = "none" if height is None else f"{int(height)}px"
    heads = "".join(f'<th scope="col">{escape(c)}</th>' for c in data.columns)
    body = "".join("<tr>" + "".join(
        f'<td class="{_cell_class(c)}">{escape(_cell_text(c))}</td>'
        for c in row) + "</tr>" for row in rows)
    if not body:
        body = f'<tr><td colspan="{len(data.columns)}">Sin registros</td></tr>'
    return f"""<style>
      .iam-table {{overflow:auto; border:1px solid #d7e2df; border-radius:8px;}}
      .iam-table table {{border-collapse:collapse; width:100%; margin:0; font-size:0.82rem;}}
      .iam-table th, .iam-table td {{padding:0.45rem 0.6rem; text-align:left; white-space:nowrap; border-bottom:1px solid #e5ecea;}}
      .iam-table th {{position:sticky; top:0; background:#f0f5f4; z-index:1; color:#162c35;}}
      .iam-table td.num {{text-align:right; font-variant-numeric:tabular-nums;}}
      .iam-table tbody tr:nth-child(even) {{background:#f8faf9;}}
    </style><div class="iam-table" data-iam-table="{escape(key)}" style="max-height:{max_height}" role="region" aria-label="Tabla de resultados" tabindex="0"><table><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>"""


PAGE_SIZE = 250


def display_table(data: Table, *, key: str, height: int | None = 360, sortable: bool = True) -> None:
    """Keep a preset order or sort the whole table before pagination."""
    page_key = f"{key}_page"
    def first_page():
        st.session_state[page_key] = 1
    rows = data.rows
    if rows and sortable:
        left, right = st.columns([2, 1], gap="small")
        column = left.selectbox("Ordenar por", [None, *data.columns], format_func=lambda c: c or "Orden original",
                                key=f"{key}_sort", on_change=first_page)
        descending = right.checkbox("Descendente", key=f"{key}_desc", disabled=column is None, on_change=first_page)
        rows = sort_rows(data, column, descending)
    if rows:
        pages = (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE
        if pages > 1:
            if st.session_state.get(page_key, 1) > pages:
                st.session_state[page_key] = 1
            page = st.number_input("Página", min_value=1, max_value=pages, step=1, key=page_key)
            start = (page - 1) * PAGE_SIZE
            st.caption(f"Filas {number(start + 1)}–{number(min(start + PAGE_SIZE, len(rows)))} de {number(len(rows))}")
            rows = rows[start:start + PAGE_SIZE]
    st.html(table_html(data, rows, height=height, key=key))


def _raw_record_side(rows) -> Cell:
    if not rows:
        return numeric(None, missing="Sin línea")
    if len(rows) > 1:
        return numeric(None, missing="Clave duplicada")
    return numeric(rows[0].quantity, missing="Inválida")


def identity_columns(result: Analysis) -> tuple[str, ...]:
    return tuple(c for c in IDENTITY_COLUMNS if result.counter_stats[c] is not None)


def identity_label(code: str | None) -> str:
    if not code:
        return "Sin identificar"
    # Keep the missing-code label distinct even from an actual code identical
    # to it, or one beginning with the disambiguation prefix.
    return "Código: " + code if code == "Sin identificar" or code.startswith("Código: ") else code


def identity_values(rows, columns) -> list[str]:
    return [" | ".join(identity_label(r.fields.get(c)) for r in rows) if rows else "Sin línea"
            for c in columns]


def _original_lots(rows) -> str:
    values = [r.fields.get("lot", "") for r in rows]
    return " | ".join(values) if any(values) else ""


def record_table(records: tuple[Record, ...] | list[Record], result: Analysis, priority_by_key) -> Table:
    identities = identity_columns(result)
    heads = [KEY_COLUMNS[c] for c in result.plan.key_fields] + ["Estado", "Prioridad", "Sistema", "Físico", "Diferencia", "UOM sistema", "UOM físico", "Costo unitario", "Filas sistema", "Filas conteo", "Motivo", "Venc. sistema", "Venc. físico"]
    heads += ["Lote exigido", "Vencimiento exigido", "Lote sistema", "Lote físico", "Atributos no determinados"]
    heads += [IDENTITY_COLUMNS[c] for c in identities]
    def attribute_label(policy, column, source_rows):
        # Describe the record's own data, independently of quarantine reasons.
        # A valid nonzero quantity and a blank required field denote absence.
        if policy == "si" and any(r.quantity is not None and r.quantity != 0
                                  and not r.fields.get(column) for r in source_rows):
            return "Falta"
        return ATTRIBUTE_LABELS[policy]

    rows = []
    for r in records:
        system = r.system_rows[0] if len(r.system_rows) == 1 else None
        count = r.count_rows[0] if len(r.count_rows) == 1 else None
        priority = priority_by_key.get(r.key)
        policy = result.plan.attributes_for(r.key[2])
        source_rows = (*r.system_rows, *r.count_rows)
        unknown = {"lot": "Lote", "expiry": "Vencimiento"}
        rows.append([*r.key, STATES[r.state], priority_cell(priority.nivel if priority else None),
                     _raw_record_side(r.system_rows), _raw_record_side(r.count_rows), numeric(r.difference, missing=EMPTY),
                     system.uom if system else EMPTY, count.uom if count else EMPTY, numeric(r.cost),
                     line_cell(r.system_rows), line_cell(r.count_rows),
                     REASONS.get(r.reason, r.reason) if r.reason else EMPTY,
                     system.fields.get("expiry_date", "") if system else EMPTY, count.fields.get("expiry_date", "") if count else EMPTY,
                     attribute_label(policy.lot, "lot", source_rows), attribute_label(policy.expiry, "expiry_date", source_rows),
                     _original_lots(r.system_rows), _original_lots(r.count_rows),
                     " · ".join(unknown[a] for a in result.attributes_not_determined.get(r.key, ())),
                     *identity_values(r.count_rows, identities)])
    return table(rows, heads)


def issue_table(issues) -> Table:
    return table(((q.archivo, numeric(q.fila), REASONS.get(q.motivo, q.motivo), q.columna or EMPTY) for q in issues),
                 ["Archivo", "Fila", "Motivo", "Columna"])
