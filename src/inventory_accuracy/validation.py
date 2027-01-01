"""Compile a single plan and validate raw inputs before reconciliation."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import replace
from datetime import date
from decimal import Decimal

from .ingest import CsvTable, RawRow
from .models import InputRejected, InventoryRow, Issue, Plan, PlanPosition, SkuAttributes

PLAN_COLUMNS = ("plan_id", "cutoff_date", "warehouse", "location", "inspection_status", "no_movements_confirmed")
KEY_COLUMNS = ("warehouse", "location", "sku", "lot")
SYSTEM_COLUMNS = KEY_COLUMNS + ("uom", "system_qty", "snapshot_date")
COUNT_COLUMNS = KEY_COLUMNS + ("uom", "counted_qty", "count_date")
OPTIONS = {"verify_expiry": "expiry_date", "use_handling_unit": "handling_unit", "use_stock_status": "stock_status"}
NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?\Z")
MONEY = re.compile(r"[0-9]+(?:\.[0-9]+)?\Z")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")


def required(table: CsvTable, columns: tuple[str, ...]) -> None:
    for col in columns:
        if col not in table.columns:
            raise InputRejected(table.name, col, "columna obligatoria ausente")


def parse_date(raw: str) -> date | None:
    if ISO_DATE.fullmatch(raw):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    return None


def decimal_parameter(value: Decimal | str | int, label: str) -> Decimal:
    if isinstance(value, (float, bool)):
        raise ValueError(f"{label}: use Decimal, entero o texto decimal exacto")
    try:
        result = Decimal(value)
    except (ArithmeticError, TypeError, ValueError) as exc:
        raise ValueError(f"{label}: tolerancia inválida") from exc
    if not result.is_finite() or result < 0:
        raise ValueError(f"{label}: debe ser finita y no negativa")
    return result


def make_plan(table: CsvTable) -> Plan:
    required(table, PLAN_COLUMNS)
    if not table.rows:
        raise InputRejected(table.name, "location", "el plan no contiene posiciones")
    first = table.rows[0].fields
    for col in ("plan_id", "cutoff_date", *OPTIONS, "currency"):
        values = {row.fields.get(col, "") for row in table.rows}
        if len(values) != 1:
            raise InputRejected(table.name, col, "valor contradictorio entre posiciones")
    if not first["plan_id"]:
        raise InputRejected(table.name, "plan_id", "identificador vacío")
    cutoff = parse_date(first["cutoff_date"])
    if cutoff is None:
        raise InputRejected(table.name, "cutoff_date", "fecha inválida; use AAAA-MM-DD")
    flags = {}
    for flag in OPTIONS:
        v = first.get(flag, "")
        if v not in ("", "si", "no"):
            raise InputRejected(table.name, flag, "opción inválida; use si/no")
        flags[flag] = v == "si"
    currency = first.get("currency") or None
    if currency is not None and not re.fullmatch(r"[A-Z]{3}", currency):
        raise InputRejected(table.name, "currency", "debe contener tres letras mayúsculas")
    positions = {}
    for raw in table.rows:
        row = raw.fields
        for col in ("warehouse", "location"):
            if not row[col]:
                raise InputRejected(table.name, col, f"fila {raw.line}: código vacío")
        key = (row["warehouse"], row["location"])
        if key in positions:
            raise InputRejected(table.name, "location", f"fila {raw.line}: posición repetida {key}")
        status = row["inspection_status"]
        if status not in ("completa", "parcial", "pendiente"):
            raise InputRejected(table.name, "inspection_status", f"fila {raw.line}: estado inválido")
        motion = row["no_movements_confirmed"]
        if motion not in ("si", "no", ""):
            raise InputRejected(table.name, "no_movements_confirmed", f"fila {raw.line}: use si/no")
        positions[key] = PlanPosition(key, status, motion == "si")
    return Plan(first["plan_id"], cutoff, positions, **flags, currency=currency,
                expiry_default=first.get("verify_expiry") or "sin_declarar")


def configure_skus(plan: Plan, system: CsvTable, count: CsvTable) -> tuple[Plan, bool]:
    # Check the base schema before any access to source fields.
    required(system, SYSTEM_COLUMNS)
    required(count, COUNT_COLUMNS)
    seen: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    policy_columns = frozenset(x for x in ("requires_lot", "requires_expiry") if x in system.columns)
    for raw in system.rows:
        f = raw.fields
        if not all(f[k] for k in ("warehouse", "location", "sku")) or parse_date(f["snapshot_date"]) != plan.cutoff:
            continue
        for col in sorted(policy_columns):
            if f.get(col):
                seen[f["sku"]][col].add(f[col])
    policies = {}
    for sku, values in seen.items():
        attrs = {"lot": "sin_declarar", "expiry": plan.attributes_for(sku).expiry}
        issues = []
        for col, attribute in (("requires_lot", "lot"), ("requires_expiry", "expiry")):
            options = values.get(col, set())
            if options - {"si", "no"}:
                issues.append(("configuracion_invalida", col))
            if {"si", "no"} <= options:
                issues.append(("configuracion_contradictoria", col))
            if any(c == col for _, c in issues):
                attrs[attribute] = "en_conflicto"
            elif options:
                attrs[attribute] = next(iter(options))
        policies[sku] = SkuAttributes(**attrs, issues=tuple(issues))
    plan = replace(plan, sku_attributes=policies, policy_columns=policy_columns)
    in_plan = {raw.fields["sku"] for table in (system, count) for raw in table.rows
               if (raw.fields["warehouse"], raw.fields["location"]) in plan.positions}
    expiry_required = plan.verify_expiry or any(plan.attributes_for(sku).expiry == "si" for sku in in_plan)
    return plan, expiry_required


def inventory_columns(table: CsvTable, plan: Plan, physical: bool, expiry_required: bool | None = None) -> list[str]:
    required(table, COUNT_COLUMNS if physical else SYSTEM_COLUMNS)
    warnings = []
    for flag, col in OPTIONS.items():
        active = expiry_required if flag == "verify_expiry" and expiry_required is not None else getattr(plan, flag)
        if active:
            required(table, (col,))
        elif col in table.columns:
            warnings.append(f"{table.name}.{col}: columna ignorada (opción no activada)")
    return warnings


def parse_quantity(raw: str, delimiter: str, physical: bool) -> tuple[Decimal | None, str | None]:
    if not raw:
        return None, "cantidad_nula"
    normalized = raw.replace(",", ".") if delimiter == ";" else raw
    if not NUMBER.fullmatch(normalized):
        return None, "cantidad_no_numerica"
    if len(normalized.partition(".")[2]) > 3:
        return None, "mas_de_tres_decimales"
    value = Decimal(normalized)
    if physical and value < 0:
        return None, "conteo_negativo"
    return value, None


def parse_cost(raw: str, delimiter: str) -> tuple[Decimal | None, bool]:
    if not raw:
        return None, False
    normalized = raw.replace(",", ".") if delimiter == ";" else raw
    return (Decimal(normalized), False) if MONEY.fullmatch(normalized) else (None, True)


def validate_row(table: CsvTable, raw: RawRow, plan: Plan, physical: bool):
    """Row data and issues; inactive and C=0 expiry values are not verified."""
    f = raw.fields
    qty_col, date_col = ("counted_qty", "count_date") if physical else ("system_qty", "snapshot_date")
    q, reason = parse_quantity(f[qty_col], table.delimiter, physical)
    effective = parse_date(f[date_col])
    policy = plan.attributes_for(f["sku"])
    expiry = parse_date(f.get("expiry_date", "")) if policy.expiry == "si" else None
    cost, invalid_cost = parse_cost(f.get("unit_cost", ""), table.delimiter) if not physical else (None, False)
    row = InventoryRow(table.name, raw.line, f, q, effective, expiry, cost)
    issues = []
    def issue(why: str, col: str):
        issues.append(Issue(table.name, raw.line, why, col))
    for col in plan.key_fields:
        if col != "lot" and not f.get(col):
            issue("atributo_ausente", col)
    if reason:
        issue(reason, qty_col)
    if effective is None:
        issue("fecha_invalida", date_col)
    # Zero counts do not require the verified attributes, including UOM.
    if not f.get("uom") and (not physical or q is None or q > 0):
        issue("atributo_ausente", "uom")
    if not physical and policy.lot == "si" and not f["lot"] and q != 0:
        issue("atributo_ausente", "lot")
    if policy.expiry == "si" and physical and q is not None and q > 0 and expiry is None:
        issue("atributo_ausente" if not f.get("expiry_date") else "fecha_invalida", "expiry_date")
    return row, issues, Issue(table.name, raw.line, "costo_invalido", "unit_cost") if invalid_cost else None
