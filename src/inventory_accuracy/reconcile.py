"""Reconcile on the plan's full business key, never on SKU or location alone."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from .ingest import CsvTable
from .models import Compensation, InventoryRow, Issue, Key, Plan, Record, ZERO
from .validation import validate_row

IRA_EVALUATED = frozenset({"correcto", "diferencia_de_cantidad", "atributo_incorrecto", "saldo_negativo"})
ERROR_STATES = frozenset({"diferencia_de_cantidad", "atributo_incorrecto", "saldo_negativo", "hallazgo_no_registrado"})
GROUPS = ("entre_posiciones", "entre_lotes")


@dataclass(frozen=True)
class Reconciliation:
    records: tuple[Record, ...]
    quarantine: tuple[Issue, ...]
    invalid_costs: tuple[Issue, ...]
    outside: tuple[InventoryRow, ...]
    ignored_lots: tuple[Issue, ...]


def _classify(plan: Plan, key: Key, system: tuple[InventoryRow, ...], physical: tuple[InventoryRow, ...],
              bad: bool, available_costs: dict[tuple[str, str, str], set[Decimal]], tu: Decimal, tp: Decimal) -> Record:
    def outcome(state: str, *, strict: bool = False, uom=None, s=None, c=None, cost=None, reason=None):
        return Record(key, state, system, physical, strict, uom, s, c, cost, reason)

    if bad:
        return outcome("en_cuarentena")
    left = system[0] if system else None
    right = physical[0] if physical else None
    s = left.quantity if left else ZERO
    c = right.quantity if right else ZERO
    # Invalid quantities were quarantined before this point.
    assert s is not None and c is not None
    if s == 0 and c == 0:
        return outcome("vacio")
    if right is None:
        return outcome("no_contado", reason="sin_linea_conteo")
    position = plan.positions[(key[0], key[1])]
    if not position.no_movements or any(row.effective_date != plan.cutoff for row in (*system, *physical)):
        return outcome("no_conciliable", reason="movimientos_no_confirmados" if not position.no_movements else "fecha_fuera_corte")
    if left is None:
        pool = available_costs.get((key[0], key[2], right.uom), set())
        cost = next(iter(pool)) if len(pool) == 1 else None
        return outcome("hallazgo_no_registrado", uom=right.uom, s=ZERO, c=c, cost=cost,
                       reason="sin_registro_sistema")
    if s < 0:
        return outcome("saldo_negativo", reason="saldo_sistemico_negativo")
    if c > 0 and left.uom != right.uom:
        return outcome("atributo_incorrecto", reason="uom_distinta")
    comparable = dict(uom=left.uom, s=s, c=c, cost=left.cost)
    if s > 0 and c > 0 and plan.attributes_for(key[2]).expiry == "si" and left.expiry != right.expiry:
        return outcome("atributo_incorrecto", reason="vencimiento_distinto", **comparable)
    if s == c:
        return outcome("correcto", strict=True, **comparable)
    if s > 0 and c > 0 and abs(c - s) <= max(tu, tp * s):
        return outcome("correcto", reason="dentro_tolerancia", **comparable)
    return outcome("diferencia_de_cantidad", **comparable)


def reconcile(plan: Plan, system_table: CsvTable, count_table: CsvTable, tu: Decimal, tp: Decimal) -> Reconciliation:
    """Validate lines, retain both sides of each key, classify and preserve audit data."""
    systems: dict[Key, list[InventoryRow]] = defaultdict(list)
    counts: dict[Key, list[InventoryRow]] = defaultdict(list)
    quarantine: list[Issue] = []
    cost_errors: list[Issue] = []
    outside: list[InventoryRow] = []
    bad: set[Key] = set()
    available_costs: dict[tuple[str, str, str], set[Decimal]] = defaultdict(set)
    lots: dict[tuple[str, ...], set[str]] = defaultdict(set)
    ignored_lots: list[Issue] = []

    def warn_ignored_lot(row: InventoryRow):
        if row.fields["lot"] and plan.attributes_for(row.fields["sku"]).lot == "no":
            ignored_lots.append(Issue(row.source, row.line, "lote_ignorado", "lot"))

    def flag(row: InventoryRow, issues: list[Issue]):
        if issues:
            quarantine.extend(issues)
            bad.add(row.key(plan))

    for raw in system_table.rows:
        row, issues, cost_error = validate_row(system_table, raw, plan, False)
        if cost_error:
            cost_errors.append(cost_error)
        # MOT-01: without a warehouse/location, a system row cannot be assigned
        # to the plan; keep its issues for audit but never create a key or cost.
        if not all(row.position):
            quarantine.extend(issues)
            continue
        # L2: a valid location outside the plan may supply a cost in the same
        # warehouse, SKU, UOM and cutoff. An unidentified location never can.
        if row.cost is not None and row.effective_date == plan.cutoff and row.fields["sku"] and row.uom:
            available_costs[(row.fields["warehouse"], row.fields["sku"], row.uom)].add(row.cost)
        if row.position not in plan.positions:
            continue
        key = row.key(plan)
        systems[key].append(row)
        warn_ignored_lot(row)
        lots[key[:3]].add(key[3])
        flag(row, issues)

    for raw in count_table.rows:
        row, issues, _ = validate_row(count_table, raw, plan, True)
        if row.position not in plan.positions:
            outside.append(row)
            continue
        key = row.key(plan)
        counts[key].append(row)
        warn_ignored_lot(row)
        # MOT-02: a missing lot is independently detectable even when another
        # field (e.g. quantity or required expiry) already contains an error.
        if not key[3] and lots[key[:3]] and "" not in lots[key[:3]]:
            issues.append(Issue(row.source, row.line, "lote_omitido", "lot"))
        elif not row.fields["lot"] and plan.attributes_for(key[2]).lot == "si" and row.quantity is not None and row.quantity > 0:
            issues.append(Issue(row.source, row.line, "atributo_ausente", "lot"))
        flag(row, issues)

    # If stock has an unknown required lot, an otherwise matching new lot is
    # not a reliable surplus. Match every other activated key component.
    missing_lot = {(k[:3], k[4:]) for k, rows in systems.items()
                   if not k[3] and plan.attributes_for(k[2]).lot == "si"
                   and any(r.quantity != 0 for r in rows)}
    for key, rows in counts.items():
        if key not in systems and key[3] and (key[:3], key[4:]) in missing_lot:
            for row in rows:
                if row.quantity is not None and row.quantity > 0:
                    flag(row, [Issue(row.source, row.line, "lote_ausente_en_sistema", "lot")])

    for side in (systems, counts):
        for key, rows in side.items():
            if len(rows) > 1:
                bad.add(key)
                quarantine.extend(Issue(row.source, row.line, "clave_duplicada") for row in rows)

    results = []
    for key in sorted(systems.keys() | counts.keys()):
        left = tuple(systems.get(key, ()))
        right = tuple(counts.get(key, ()))
        policy = plan.attributes_for(key[2])
        # A zero balance with no counted stock remains empty. Otherwise report
        # all policy errors on both sides (one per reason and column).
        if policy.issues and any(r.quantity != 0 for r in (*left, *right)):
            for r in (*left, *right):
                flag(r, [Issue(r.source, r.line, why, col) for why, col in policy.issues])
        # AUD-03: only compare expiry when there are positive units on both sides.
        if policy.expiry == "si" and any(b.quantity is not None and b.quantity > 0 for b in right):
            for a in left:
                if a.quantity is not None and a.quantity > 0 and a.expiry is None:
                    reason = "atributo_ausente" if not a.fields.get("expiry_date") else "fecha_invalida"
                    flag(a, [Issue(a.source, a.line, reason, "expiry_date")])
        results.append(_classify(plan, key, left, right, key in bad, available_costs, tu, tp))
    return Reconciliation(tuple(results), tuple(sorted(quarantine, key=lambda q: (q.archivo, q.fila, q.motivo, q.columna or ""))),
                          tuple(cost_errors), tuple(outside),
                          tuple(sorted(ignored_lots, key=lambda q: (q.archivo, q.fila))))


def compensation(records: tuple[Record, ...]) -> tuple[Compensation, ...]:
    """Maximum cross-location / cross-lot matching, not netting within a node."""
    groups: dict[tuple[str, tuple[str, ...]], dict[str, list[Decimal]]] = defaultdict(lambda: defaultdict(lambda: [ZERO, ZERO]))
    pending = {(r.key[0], r.key[2]) for r in records if r.state == "no_contado"}
    for record in records:
        delta = record.difference
        if delta is None or delta == 0 or record.uom is None:
            continue
        warehouse, location, sku, lot = record.key[:4]
        dimensions = ((GROUPS[0], (warehouse, sku, lot, record.uom), location),
                      (GROUPS[1], (warehouse, location, sku, record.uom), lot))
        for kind, group, node in dimensions:
            quantities = groups[kind, group][node]
            quantities[0 if delta > 0 else 1] += abs(delta)
    signals = []
    for (kind, group), nodes in sorted(groups.items()):
        surplus = sum((p for p, _ in nodes.values()), ZERO)
        shortage = sum((f for _, f in nodes.values()), ZERO)
        # Contract v3.1: the same node cannot consume its own mismatch.
        largest_internal = max(p + f for p, f in nodes.values())
        possible = min(surplus, shortage, surplus + shortage - largest_internal)
        if possible > 0:
            sku = group[1] if kind == GROUPS[0] else group[2]
            signals.append(Compensation(kind, group, possible, (group[0], sku) in pending))
    return tuple(signals)
