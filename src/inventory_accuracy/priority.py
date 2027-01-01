"""Pareto priority by value, or within each individual UOM if value is unknown."""
from collections import defaultdict
from decimal import Decimal

from .models import Priority, Record, ZERO


def prioritize(records: tuple[Record, ...], value_known: bool) -> tuple[tuple[Priority, ...], tuple[Record, ...]]:
    groups: dict[str, list[tuple[Decimal, Record]]] = defaultdict(list)
    unmeasured = []
    for r in records:
        if r.state in ("saldo_negativo", "atributo_incorrecto"):
            unmeasured.append(r)
        elif r.state in ("diferencia_de_cantidad", "hallazgo_no_registrado"):
            delta = r.difference
            if delta is None or r.uom is None:
                continue
            if value_known:
                assert r.cost is not None
                groups[""].append((abs(delta) * r.cost, r))
            else:
                groups[r.uom].append((abs(delta), r))
    items = []
    for uom, rows in sorted(groups.items()):
        total = sum((m for m, _ in rows), ZERO)
        before = ZERO
        for amount, record in sorted(rows, key=lambda x: (-x[0], x[1].key[1:4], x[1].key[0], x[1].key[4:])):
            level = "alta" if before < total * Decimal("0.8") else "media" if before < total * Decimal("0.95") else "baja"
            items.append(Priority(record.key, level, amount, "valor" if value_known else "cantidad", None if value_known else uom))
            before += amount
    return tuple(items), tuple(unmeasured)
