"""Public pure engine entry point; no UI, persistence, or benchmark dependency."""
from decimal import Decimal, localcontext

from .ingest import CsvSource, read_csv
from .metrics import count_groups, difference_totals, indicators, positions_for
from .models import Analysis
from .priority import prioritize
from .reconcile import compensation, reconcile
from .validation import configure_skus, decimal_parameter, inventory_columns, make_plan


def analyze(plan_csv: CsvSource, system_csv: CsvSource, count_csv: CsvSource, *,
            tolerance_units: Decimal | str | int = 0, tolerance_percentage: Decimal | str | int = 0) -> Analysis:
    """Analyze a single plan. Raises InputRejected for a fatal file/plan error.

    Tolerances are exact, percentage is a fraction (0.02 = 2%). All calculations
    use Decimal; no rounding occurs in the engine. Result records retain input rows.
    """
    plan_table = read_csv(plan_csv, "plan")
    system_table = read_csv(system_csv, "sistema")
    count_table = read_csv(count_csv, "conteo")
    tu = decimal_parameter(tolerance_units, "tolerance_units")
    tp = decimal_parameter(tolerance_percentage, "tolerance_percentage")
    plan = make_plan(plan_table)
    plan, expiry_required = configure_skus(plan, system_table, count_table)
    warnings = inventory_columns(system_table, plan, False, expiry_required) + inventory_columns(count_table, plan, True, expiry_required)
    # Decimal context includes room for products, sums and exact tolerance comparison.
    nrows = len(system_table.rows) + len(count_table.rows)
    width = max((len(v) for table in (system_table, count_table) for raw in table.rows for v in raw.fields.values()), default=1)
    tol_width = max(len(t.as_tuple().digits) + abs(t.as_tuple().exponent) for t in (tu, tp))
    with localcontext() as ctx:
        ctx.prec = max(64, 2 * width + tol_width + len(str(nrows + 1)) + 16)
        joined = reconcile(plan, system_table, count_table, tu, tp)
        positions, advance_warnings = positions_for(plan, joined.records)
        metrics, units, unit_exclusions, value = indicators(joined.records, positions, len(joined.outside))
        priorities, others = prioritize(joined.records, value.numerator is not None)
        signals = compensation(joined.records)
        differences = difference_totals(joined.records)
        counter_stats = count_groups(joined.records, count_table.columns)
    unknown = {}
    for r in joined.records:
        if r.state == "hallazgo_no_registrado":
            policy = plan.attributes_for(r.key[2])
            attrs = tuple(a for a in ("lot", "expiry")
                          if f"requires_{a}" in plan.policy_columns and getattr(policy, a) == "sin_declarar")
            if attrs:
                unknown[r.key] = attrs
    warnings.extend(f"{q.archivo}, fila {q.fila}: lote ignorado (no aplica)" for q in joined.ignored_lots)
    return Analysis(plan, joined.records, positions, metrics, units, unit_exclusions, value, signals, priorities, others,
                    joined.quarantine, joined.invalid_costs, joined.outside, tuple(warnings) + advance_warnings,
                    differences, counter_stats, unknown, joined.ignored_lots)
