"""Typed, presentation-independent domain objects. All quantities are exact."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from typing import Mapping

Key = tuple[str, ...]
PositionKey = tuple[str, str]
ZERO = Decimal(0)


class InputRejected(ValueError):
    """Fatal structural/plan error: no partial result is returned."""

    def __init__(self, archivo: str, columna: str, message: str):
        self.archivo, self.columna = archivo, columna
        super().__init__(f"{archivo}.{columna}: {message}")


@dataclass(frozen=True)
class Issue:
    archivo: str
    fila: int
    motivo: str
    columna: str | None = None


@dataclass(frozen=True)
class PlanPosition:
    key: PositionKey
    inspection: str
    no_movements: bool


@dataclass(frozen=True)
class SkuAttributes:
    lot: str = "sin_declarar"
    expiry: str = "sin_declarar"
    issues: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Plan:
    plan_id: str
    cutoff: date
    positions: Mapping[PositionKey, PlanPosition]
    verify_expiry: bool
    use_handling_unit: bool
    use_stock_status: bool
    currency: str | None = None
    expiry_default: str | None = None
    sku_attributes: Mapping[str, SkuAttributes] = field(default_factory=dict)
    policy_columns: frozenset[str] = frozenset()

    def attributes_for(self, sku: str) -> SkuAttributes:
        return self.sku_attributes.get(
            sku, SkuAttributes(expiry=self.expiry_default or ("si" if self.verify_expiry else "sin_declarar"))
        )

    @property
    def key_fields(self) -> tuple[str, ...]:
        return ("warehouse", "location", "sku", "lot") + (
            ("handling_unit",) if self.use_handling_unit else ()
        ) + (("stock_status",) if self.use_stock_status else ())


@dataclass(frozen=True)
class InventoryRow:
    source: str
    line: int
    fields: Mapping[str, str]
    quantity: Decimal | None
    effective_date: date | None
    expiry: date | None
    cost: Decimal | None = None

    def key(self, plan: Plan) -> Key:
        key = tuple(self.fields.get(col, "") for col in plan.key_fields)
        if self.position in plan.positions and plan.attributes_for(key[2]).lot == "no":
            return (*key[:3], "", *key[4:])
        return key

    @property
    def position(self) -> PositionKey:
        return self.fields["warehouse"], self.fields["location"]

    @property
    def uom(self) -> str:
        return self.fields["uom"]


@dataclass(frozen=True)
class Record:
    key: Key
    state: str
    system_rows: tuple[InventoryRow, ...]
    count_rows: tuple[InventoryRow, ...]
    strict_correct: bool = False
    uom: str | None = None
    comparable_system: Decimal | None = None
    comparable_count: Decimal | None = None
    cost: Decimal | None = None
    reason: str | None = None

    @property
    def planned(self) -> bool:
        return bool(self.system_rows) and self.state != "vacio"

    @property
    def counted(self) -> bool:
        return bool(self.count_rows)

    @property
    def difference(self) -> Decimal | None:
        if self.comparable_system is None or self.comparable_count is None:
            return None
        # Also exact when consumed after analyze() outside its decimal context.
        s, c = self.comparable_system, self.comparable_count
        with localcontext() as ctx:
            ctx.prec = max(ctx.prec, max(s.adjusted(), c.adjusted(), 0) - min(s.as_tuple().exponent, c.as_tuple().exponent, 0) + 3)
            return c - s

    @property
    def valued_difference(self) -> Decimal | None:
        delta = self.difference
        if delta is None:
            return None
        if not delta:
            return ZERO
        if self.cost is None:
            return None
        with localcontext() as ctx:
            ctx.prec = max(ctx.prec, len(delta.as_tuple().digits) + len(self.cost.as_tuple().digits) + 2)
            return delta * self.cost


@dataclass(frozen=True)
class PositionResult:
    key: PositionKey
    avance: str
    ila: int | None
    ila_estricto: int | None
    vacia_confirmada: bool
    exclusion: str | None
    detected_errors: int


@dataclass(frozen=True)
class Metric:
    numerator: Decimal | int | None
    denominator: Decimal | int | None
    exclusions: Mapping[str, int] = field(default_factory=dict)

    @property
    def available(self) -> bool:
        return self.numerator is not None and self.denominator not in (None, 0)


@dataclass(frozen=True)
class Compensation:
    tipo: str
    grupo: tuple[str, ...]
    k: Decimal
    provisional: bool


@dataclass(frozen=True)
class Priority:
    key: Key
    nivel: str
    magnitude: Decimal
    basis: str
    uom: str | None


@dataclass(frozen=True)
class Differences:
    quantity: Mapping[str, Mapping[str, Decimal]]
    value: Mapping[str, Decimal | None]
    coverage: Mapping[str, Metric]


@dataclass(frozen=True)
class CounterStats:
    code: str | None
    counted: int
    positions: int
    evaluated: int
    correct: int
    correct_strict: int

    @property
    def ira(self) -> Metric:
        return Metric(self.correct, self.evaluated)

    @property
    def ira_strict(self) -> Metric:
        return Metric(self.correct_strict, self.evaluated)


@dataclass(frozen=True)
class Analysis:
    plan: Plan
    records: tuple[Record, ...]
    positions: tuple[PositionResult, ...]
    metrics: Mapping[str, Metric]
    unit_accuracy: Mapping[str, Metric]
    unit_exclusions: Mapping[str, int]
    value_accuracy: Metric
    compensations: tuple[Compensation, ...]
    priority: tuple[Priority, ...]
    other_exceptions: tuple[Record, ...]
    quarantine: tuple[Issue, ...]
    invalid_costs: tuple[Issue, ...]
    outside_plan: tuple[InventoryRow, ...]
    warnings: tuple[str, ...]
    differences: Differences
    counter_stats: Mapping[str, tuple[CounterStats, ...] | None]
    attributes_not_determined: Mapping[Key, tuple[str, ...]]
    ignored_lots: tuple[Issue, ...]
