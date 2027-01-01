"""Export audit tables as CSV bytes with spreadsheet formula protection."""
from __future__ import annotations

import csv
import io
import json
from decimal import Decimal
from typing import Iterable, Sequence

from .models import Analysis, Metric


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (int, bool)):
        return str(int(value))
    text = str(value)
    # Sanitize only the exported string, never the domain key or source row.
    # A leading whitespace character may hide a formula from a naive check.
    if text.lstrip().startswith(("=", "+", "-", "@")) or text.startswith(("\t", "\r", "\n")):
        return "'" + text
    return text


def csv_bytes(headers: Sequence[str], rows: Iterable[Sequence], *, delimiter: str = ",") -> bytes:
    if delimiter not in (",", ";"):
        raise ValueError("Separador CSV inválido")
    text = io.StringIO(newline="")
    writer = csv.writer(text, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow([_cell(c) for c in headers])
    for row in rows:
        writer.writerow([_cell(c) for c in row])
    return text.getvalue().encode("utf-8-sig")


def reconciliation_csv(result: Analysis, *, delimiter: str = ",") -> bytes:
    headers = (*result.plan.key_fields, "estado", "correcto_estricto", "uom", "system_qty", "counted_qty",
               "diferencia_comparable", "unit_cost", "motivo", "filas_sistema", "filas_conteo",
               "snapshot_date", "count_date", "expiry_system", "expiry_count", "uom_system", "uom_count",
               "lote_exigido", "vencimiento_exigido", "atributos_no_determinados", "lot_system", "lot_count",
               "diferencia_valorizada", "counter_id", "team_id")
    rows = []
    for r in result.records:
        # Duplicate keys are retained but never select an arbitrary source row.
        s = r.system_rows[0] if len(r.system_rows) == 1 else None
        c = r.count_rows[0] if len(r.count_rows) == 1 else None
        policy = result.plan.attributes_for(r.key[2])
        def field_values(source, field):
            # Preserve source order, including distinct original lots and
            # identifiers on duplicate keys, without choosing a winner.
            values = [row.fields.get(field, "") for row in source]
            return "|".join(values) if any(values) else ""
        rows.append((*r.key, r.state, r.strict_correct, r.uom, s.quantity if s else None,
                     c.quantity if c else None, r.difference, r.cost, r.reason,
                     "|".join(str(x.line) for x in r.system_rows), "|".join(str(x.line) for x in r.count_rows),
                     s.fields.get("snapshot_date") if s else None, c.fields.get("count_date") if c else None,
                     s.fields.get("expiry_date") if s else None, c.fields.get("expiry_date") if c else None,
                     s.uom if s else None, c.uom if c else None,
                     policy.lot, policy.expiry, "|".join(result.attributes_not_determined.get(r.key, ())),
                     field_values(r.system_rows, "lot"), field_values(r.count_rows, "lot"),
                     r.valued_difference, field_values(r.count_rows, "counter_id"),
                     field_values(r.count_rows, "team_id")))
    return csv_bytes(headers, rows, delimiter=delimiter)


def _metric_row(name: str, uom: str | None, metric: Metric):
    return (name, uom, metric.numerator, metric.denominator, "disponible" if metric.available else "N/D",
            json.dumps(metric.exclusions, ensure_ascii=False, sort_keys=True))


def summary_csv(result: Analysis, *, delimiter: str = ",") -> bytes:
    rows = [_metric_row(k, None, m) for k, m in result.metrics.items()]
    rows.extend(_metric_row("exactitud_unidades", uom, m) for uom, m in result.unit_accuracy.items())
    if not result.unit_accuracy:
        rows.append(_metric_row("exactitud_unidades", None, Metric(None, None, {**result.unit_exclusions, "sin_registros_comparables": 1})))
    rows.append(_metric_row("exactitud_valor", None, result.value_accuracy))
    # Existing rows retain their schema and order; new result columns are
    # blank for the ratio metrics, except currency on monetary accuracy.
    rows = [(*row, None, result.plan.currency if row[0] == "exactitud_valor" else None, None, None) for row in rows]
    def magnitude_row(name, uom, value, exclusions, currency=None, coverage=None):
        return (name, uom, None, None, "disponible" if value is not None else "N/D",
                json.dumps(exclusions, ensure_ascii=False, sort_keys=True), value, currency,
                coverage.numerator if coverage else None, coverage.denominator if coverage else None)
    for uom, magnitudes in result.differences.quantity.items():
        for name, value in magnitudes.items():
            rows.append(magnitude_row(f"{name}_cantidad", uom, value, result.unit_accuracy[uom].exclusions))
    for name, value in result.differences.value.items():
        coverage = result.differences.coverage[name]
        exclusions = dict(result.unit_exclusions)
        if coverage.numerator != coverage.denominator:
            exclusions["costo_no_determinado"] = coverage.denominator - coverage.numerator
        if not result.differences.quantity:
            exclusions["sin_registros_comparables"] = 1
        rows.append(magnitude_row(f"{name}_valor", None, value, exclusions, result.plan.currency, coverage))
    return csv_bytes(("indicador", "uom", "numerador", "denominador", "estado", "exclusiones",
                      "valor", "moneda", "cobertura_numerador", "cobertura_denominador"), rows, delimiter=delimiter)


def inventaristas_csv(result: Analysis, *, delimiter: str = ",") -> bytes:
    """One row per identity group; no attribution of position-level ILA."""
    headers = ("agrupacion", "codigo", "registros_contados", "posiciones_intervenidas",
               "registros_evaluados", "correctos", "incorrectos", "ira_numerador", "ira_denominador",
               "ira_estado", "correctos_estricto", "ira_estricto_numerador", "ira_estricto_denominador",
               "ira_estricto_estado")
    return csv_bytes(headers, (
        (column, group.code if group.code is not None else "Sin identificar", group.counted, group.positions, group.evaluated, group.correct,
         group.evaluated - group.correct, group.ira.numerator, group.ira.denominator,
         "disponible" if group.ira.available else "N/D", group.correct_strict,
         group.ira_strict.numerator, group.ira_strict.denominator,
         "disponible" if group.ira_strict.available else "N/D")
        for column, groups in result.counter_stats.items() for group in (groups or ())
    ), delimiter=delimiter)


def quarantine_csv(result: Analysis, *, delimiter: str = ",") -> bytes:
    return csv_bytes(("archivo", "fila", "motivo", "columna"),
                     ((q.archivo, q.fila, q.motivo, q.columna) for q in result.quarantine), delimiter=delimiter)


def invalid_costs_csv(result: Analysis, *, delimiter: str = ",") -> bytes:
    """MOT-04: export the engine's complete invalid-cost log, not filtered rows."""
    return csv_bytes(("archivo", "fila", "motivo", "columna"),
                     ((q.archivo, q.fila, q.motivo, q.columna) for q in result.invalid_costs), delimiter=delimiter)
