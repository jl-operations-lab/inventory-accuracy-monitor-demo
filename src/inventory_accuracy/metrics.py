"""Denominators and exclusions follow the declared inventory plan, not all CSV rows."""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal

from .models import CounterStats, Differences, Metric, Plan, PositionResult, Record, ZERO
from .reconcile import ERROR_STATES, IRA_EVALUATED


def positions_for(plan: Plan, records: tuple[Record, ...]) -> tuple[tuple[PositionResult, ...], tuple[str, ...]]:
    groups: dict[tuple[str, str], list[Record]] = defaultdict(list)
    for r in records:
        groups[(r.key[0], r.key[1])].append(r)
    positions, warnings = [], []
    for key, declared in sorted(plan.positions.items()):
        rows = groups[key]
        state = declared.inspection
        if state == "completa" and any(r.planned and not r.counted for r in rows):
            state = "parcial"
            warnings.append(f"{'|'.join(key)}: completa reclasificada a parcial; requiere líneas explícitas")
        if state == "pendiente" and any(r.counted for r in rows):
            state = "parcial"
            warnings.append(f"{'|'.join(key)}: pendiente con líneas de conteo; reclasificada a parcial")
        empty = state == "completa" and all(r.state == "vacio" for r in rows)
        exclusion = None
        if state != "completa":
            exclusion = state
        elif not declared.no_movements:
            exclusion = "movimientos_no_confirmados"
        elif any(r.state == "en_cuarentena" for r in rows):
            exclusion = "en_cuarentena"
        elif any(r.state == "no_conciliable" for r in rows):
            exclusion = "no_conciliable"
        elif any(r.state == "no_contado" for r in rows):
            exclusion = "no_contado"
        ila = int(all(r.state in ("correcto", "vacio") for r in rows)) if exclusion is None else None
        strict = int(all(r.strict_correct or r.state == "vacio" for r in rows)) if exclusion is None else None
        positions.append(PositionResult(key, state, ila, strict, empty, exclusion, sum(r.state in ERROR_STATES for r in rows)))
    return tuple(positions), tuple(warnings)


def indicators(records: tuple[Record, ...], positions: tuple[PositionResult, ...], outside_count: int):
    evaluated = [r for r in records if r.state in IRA_EVALUATED]
    ira_exclusions = Counter(r.state for r in records if r.state not in IRA_EVALUATED)
    if outside_count:
        ira_exclusions["fuera_del_plan"] = outside_count
    pos_eval = [p for p in positions if p.ila is not None]
    ila_exclusions = Counter(p.exclusion for p in positions if p.exclusion is not None)
    planned = [r for r in records if r.planned]
    advance_exclusions = Counter("vacio" if r.state == "vacio" else "sin_registro_sistema" for r in records if not r.planned)
    if outside_count:
        advance_exclusions["fuera_del_plan"] = outside_count
    metrics = {
        "ira": Metric(sum(r.state == "correcto" for r in evaluated), len(evaluated), dict(ira_exclusions)),
        "ira_estricto": Metric(sum(r.strict_correct for r in evaluated), len(evaluated), dict(ira_exclusions)),
        "ila": Metric(sum(p.ila for p in pos_eval), len(pos_eval), dict(ila_exclusions)),
        "ila_estricto": Metric(sum(p.ila_estricto for p in pos_eval), len(pos_eval), dict(ila_exclusions)),
        # Incomplete positions remain in the denominator; they are not exclusions.
        "cumplimiento": Metric(sum(p.avance == "completa" for p in positions), len(positions), {}),
        "avance_registros": Metric(sum(r.counted for r in planned), len(planned), dict(advance_exclusions)),
    }
    comparable = [r for r in records if r.difference is not None]
    magnitude_exclusions = Counter(r.reason or r.state for r in records if r.difference is None)
    if outside_count:
        magnitude_exclusions["fuera_del_plan"] = outside_count
    unit_totals: dict[str, list[Decimal]] = defaultdict(lambda: [ZERO, ZERO])
    for r in comparable:
        assert r.uom is not None and r.comparable_system is not None and r.comparable_count is not None
        unit_totals[r.uom][0] += min(r.comparable_system, r.comparable_count)
        unit_totals[r.uom][1] += max(r.comparable_system, r.comparable_count)
    unit_metrics = {}
    for uom, (num, den) in sorted(unit_totals.items()):
        reasons = dict(magnitude_exclusions)
        other = sum(r.uom != uom for r in comparable)
        if other:
            reasons["otra_uom"] = other
        unit_metrics[uom] = Metric(num, den, reasons)
    costs_missing = sum(r.cost is None for r in comparable)
    value_exclusions = dict(magnitude_exclusions)
    if costs_missing:
        value_exclusions["costo_no_determinado"] = costs_missing
    if not comparable or costs_missing:
        if not comparable:
            value_exclusions["sin_registros_comparables"] = 1
        value = Metric(None, None, value_exclusions)
    else:
        low, high = ZERO, ZERO
        for r in comparable:
            assert r.cost is not None and r.comparable_system is not None and r.comparable_count is not None
            low += r.cost * min(r.comparable_system, r.comparable_count)
            high += r.cost * max(r.comparable_system, r.comparable_count)
        value = Metric(low, high, value_exclusions)
    return metrics, unit_metrics, dict(magnitude_exclusions), value


MAGNITUDES = ("sobrantes", "faltantes", "neta", "absoluta")


def difference_totals(records: tuple[Record, ...]) -> Differences:
    """Raw comparable deltas, without tolerance or compensation adjustments."""
    quantity: dict[str, dict[str, Decimal]] = {}
    value = dict.fromkeys(MAGNITUDES, ZERO)
    total = Counter()
    known = Counter()
    comparable = False
    for record in records:
        d = record.difference
        if d is None:
            continue
        assert record.uom is not None
        comparable = True
        unit = quantity.setdefault(record.uom, dict.fromkeys(MAGNITUDES, ZERO))
        if not d:
            continue
        signed = {"sobrantes" if d > 0 else "faltantes": d, "neta": d, "absoluta": abs(d)}
        for name, amount in signed.items():
            unit[name] += amount
            total[name] += 1
            if record.cost is not None:
                known[name] += 1
                value[name] += amount * record.cost
    return Differences(
        dict(sorted(quantity.items())),
        {name: value[name] if comparable and total[name] == known[name] else None for name in MAGNITUDES},
        {name: Metric(known[name], total[name]) for name in MAGNITUDES},
    )


def count_groups(records: tuple[Record, ...], count_columns: tuple[str, ...]) -> dict[str, tuple[CounterStats, ...] | None]:
    """Count distinct plan keys per author, not physical rows or count hours."""
    result: dict[str, tuple[CounterStats, ...] | None] = {}
    for column in ("counter_id", "team_id"):
        if column not in count_columns:
            result[column] = None
            continue
        groups: dict[str, list[Record]] = defaultdict(list)
        for record in records:
            for code in {row.fields.get(column, "") for row in record.count_rows}:
                groups[code].append(record)
        result[column] = tuple(
            CounterStats(
                code or None, len(rows), len({r.key[:2] for r in rows}),
                sum(r.state in IRA_EVALUATED for r in rows),
                sum(r.state == "correcto" for r in rows),
                sum(r.strict_correct for r in rows),
            )
            for code, rows in sorted(groups.items(), key=lambda item: (not item[0], item[0]))
        )
    return result
