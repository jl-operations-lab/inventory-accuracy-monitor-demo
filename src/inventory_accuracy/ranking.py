"""Rank audited engine results for investigation; never recalculate KPIs."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, localcontext

from .models import Analysis
from .reconcile import ERROR_STATES


@dataclass(frozen=True)
class Affected:
    code: tuple[str, ...]
    exceptions: int
    value: Decimal | None


def exception_counts(result: Analysis) -> Counter[str]:
    return Counter(r.state for r in result.records if r.state in ERROR_STATES)


def _exact_sum(values: list[Decimal]) -> Decimal:
    if not values:
        return Decimal(0)
    width = max(v.adjusted() for v in values) - min(v.as_tuple().exponent for v in values)
    with localcontext() as ctx:
        ctx.prec = max(32, width + len(str(len(values))) + 4)
        return sum(values, Decimal(0))


def most_affected(result: Analysis, dimension: str, limit: int = 5) -> tuple[Affected, ...]:
    """Order by count, then known monetary priority magnitude, then code.

    The position key includes the warehouse. Quantities across UOM are not
    aggregated. Only magnitudes already computed by the engine are consumed.
    """
    if dimension not in ("sku", "position"):
        raise ValueError("dimension must be sku or position")
    if limit < 0:
        raise ValueError("limit must be non-negative")
    monetary = result.value_accuracy.available
    priority = {p.key: p.magnitude for p in result.priority if p.basis == "valor"} if monetary else {}
    counts: Counter[tuple[str, ...]] = Counter()
    values: dict[tuple[str, ...], list[Decimal]] = defaultdict(list)
    for record in result.records:
        if record.state not in ERROR_STATES:
            continue
        code = (record.key[2],) if dimension == "sku" else record.key[:2]
        counts[code] += 1
        if monetary and record.key in priority:
            values[code].append(priority[record.key])
    ranked = [Affected(code, count, _exact_sum(values[code]) if monetary else None) for code, count in counts.items()]
    return tuple(sorted(ranked, key=lambda x: (-x.exceptions, x.value.copy_negate() if x.value is not None else Decimal(0), x.code))[:limit])
