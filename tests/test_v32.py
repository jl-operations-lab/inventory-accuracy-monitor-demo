"""Independent checks of v3.2 exports, validation and invariants."""
from __future__ import annotations

import csv
import io
from decimal import Decimal, localcontext
from pathlib import Path

from inventory_accuracy import analyze
from inventory_accuracy.export import (
    inventaristas_csv, reconciliation_csv, summary_csv, quarantine_csv,
)

D = Decimal
DATE = "2026-12-30"
P = "plan_id,cutoff_date,warehouse,location,inspection_status,no_movements_confirmed"
S = "warehouse,location,sku,lot,uom,system_qty,snapshot_date"
C = "warehouse,location,sku,lot,uom,counted_qty,count_date"
ROOT = Path(__file__).resolve().parents[1] / "benchmark" / "casos-v3.2"
OLD_RECON = ("warehouse,location,sku,lot,estado,correcto_estricto,uom,system_qty,counted_qty,"
             "diferencia_comparable,unit_cost,motivo,filas_sistema,filas_conteo,snapshot_date,"
             "count_date,expiry_system,expiry_count,uom_system,uom_count").split(",")
OLD_SUMMARY = "indicador,uom,numerador,denominador,estado,exclusiones".split(",")


def csv_data(header, rows):
    f = io.StringIO(newline="")
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(header.split(","))
    writer.writerows(rows)
    return f.getvalue().encode("utf-8")


def read(data, delimiter=","):
    assert data.startswith(b"\xef\xbb\xbf")
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), delimiter=delimiter)
    return reader.fieldnames, list(reader)


def inputs(system, count, sh="", ch="", *, currency="USD"):
    return (
        csv_data(P + ",currency", [("P", DATE, "W", "A", "completa", "si", currency)]),
        csv_data(S + sh, system),
        csv_data(C + ch, count),
    )


def from_case(name):
    p = ROOT / name
    return analyze(*(p / n for n in ("plan.csv", "sistema.csv", "conteo.csv")))


def test_export_reconciliation_preserves_schema_original_lots_and_exact_values():
    data = inputs(
        [("W", "A", "00001", "-01", "UN", "5", DATE, "no", "1.23456789")],
        [("W", "A", "00001", "@x", "UN", "4.875", DATE, "=1+1", "-01")],
        ",requires_lot,unit_cost", ",counter_id,team_id",
    )
    result = analyze(*data)
    record = result.records[0]
    assert record.key == ("W", "A", "00001", "")
    assert record.system_rows[0].fields["lot"] == "-01"
    assert record.count_rows[0].fields["counter_id"] == "=1+1"
    headers, [row] = read(reconciliation_csv(result))
    assert headers[:len(OLD_RECON)] == OLD_RECON
    assert headers[len(OLD_RECON):] == ["lote_exigido", "vencimiento_exigido", "atributos_no_determinados",
                                      "lot_system", "lot_count", "diferencia_valorizada", "counter_id", "team_id"]
    assert row["lot"] == "" and row["lote_exigido"] == "no"
    assert row["sku"] == "00001"
    assert row["lot_system"] == "'-01" and row["lot_count"] == "'@x"
    assert row["counter_id"] == "'=1+1" and row["team_id"] == "'-01"
    assert row["diferencia_comparable"] == "-0.125"
    assert row["diferencia_valorizada"] == "-0.15432098625"


def test_export_duplicate_combined_codes_and_lots_are_protected():
    data = inputs(
        [("W", "A", "S", "=1+1", "UN", 5, DATE, "no"),
         ("W", "A", "S", "@s", "UN", 4, DATE, "no")],
        [("W", "A", "S", "-01", "UN", 4, DATE, "=1+1", "@x"),
         ("W", "A", "S", "L02", "UN", 5, DATE, "-01", "TX")],
        ",requires_lot", ",counter_id,team_id",
    )
    result = analyze(*data)
    _, [row] = read(reconciliation_csv(result))
    assert row["estado"] == "en_cuarentena" and row["system_qty"] == row["counted_qty"] == ""
    assert row["lot_system"] == "'=1+1|@s"
    assert row["lot_count"] == "'-01|L02"
    assert row["counter_id"] == "'=1+1|-01"
    assert row["team_id"] == "'@x|TX"
    assert row["diferencia_valorizada"] == ""
    assert row["filas_conteo"] == row["filas_sistema"] == "2|3"


def test_summary_legacy_columns_and_precise_magnitudes_by_uom_and_currency():
    result = from_case("75-dos-unidades-de-medida")
    header, rows = read(summary_csv(result, delimiter=";"), ";")
    assert header == OLD_SUMMARY + ["valor", "moneda", "cobertura_numerador", "cobertura_denominador"]
    rows = {(r["indicador"], r["uom"]): r for r in rows}
    assert rows["ira", ""]["numerador"] == "0"
    assert D(rows["exactitud_valor", ""]["denominador"]) == D("1533.75")
    assert rows["exactitud_valor", ""]["moneda"] == "CLP"
    assert rows["faltantes_cantidad", "UN"]["valor"] == "-3"
    assert rows["faltantes_cantidad", "KG"]["valor"] == "-0.375"
    assert rows["faltantes_cantidad", "KG"]["moneda"] == ""
    r = rows["faltantes_valor", ""]
    assert D(r["valor"]) == D("-90.1875") and not r["valor"].startswith("'")
    assert r["cobertura_numerador"] == r["cobertura_denominador"] == "2"
    assert r["moneda"] == "CLP"
    assert D(rows["absoluta_valor", ""]["valor"]) == D("292.6875")
    for uom, metric in result.unit_accuracy.items():
        d = result.differences.quantity[uom]
        assert d["absoluta"] == d["sobrantes"] - d["faltantes"] == metric.denominator - metric.numerator
        assert d["neta"] == d["sobrantes"] + d["faltantes"]


def test_summary_incomplete_coverage_and_zero_with_no_cost():
    result = from_case("77-costo-ausente-en-un-sobrante")
    _, rows = read(summary_csv(result))
    rows = {r["indicador"]: r for r in rows if not r["uom"]}
    assert rows["sobrantes_valor"]["estado"] == "N/D" and rows["sobrantes_valor"]["valor"] == ""
    assert rows["faltantes_valor"]["valor"] == "-12"
    assert rows["neta_valor"]["cobertura_numerador"] == "1"
    assert rows["neta_valor"]["cobertura_denominador"] == "2"
    result = from_case("78-costo-ausente-sin-diferencia")
    _, rows = read(summary_csv(result))
    rows = {r["indicador"]: r for r in rows if not r["uom"]}
    assert rows["exactitud_valor"]["estado"] == "N/D"
    assert rows["sobrantes_valor"]["valor"] == "0" and rows["sobrantes_valor"]["estado"] == "disponible"
    assert rows["sobrantes_valor"]["cobertura_denominador"] == "0"
    _, reconciliation = read(reconciliation_csv(result))
    assert next(r for r in reconciliation if r["sku"] == "P001")["diferencia_valorizada"] == "0"
    empty = from_case("88-fecha-de-corte-invalida")
    assert empty.differences.quantity == {}
    assert all(v is None for v in empty.differences.value.values())


def test_counter_export_absent_identity_duplicate_and_escaping():
    code = 'A,"B"\nC'
    data = inputs(
        [("W", "A", "P1", "L1", "UN", 5, DATE),
         ("W", "A", "P2", "L2", "UN", 3, DATE)],
        [("W", "A", "P1", "L1", "UN", 5, DATE, code, "@x"),
         ("W", "A", "P2", "L2", "UN", 2, DATE, "=1+1", ""),
         ("W", "A", "P2", "L2", "UN", 1, DATE, "-01", ""),
         ("W", "B", "P1", "L1", "UN", 1, DATE, "OUT", "ZZ")],
        "", ",counter_id,team_id",
    )
    result = analyze(*data)
    _, rows = read(inventaristas_csv(result))
    groups = {(r["agrupacion"], r["codigo"]): r for r in rows}
    assert groups["counter_id", code]["ira_numerador"] == "1"
    assert groups["counter_id", "'=1+1"]["registros_contados"] == "1"
    assert groups["counter_id", "'-01"]["ira_estado"] == "N/D"
    assert groups["team_id", "'@x"]["correctos"] == "1"
    assert groups["team_id", "Sin identificar"]["registros_contados"] == "1"
    assert ("counter_id", "OUT") not in groups
    assert result.outside_plan[0].fields["counter_id"] == "OUT"
    for items in result.counter_stats.values():
        assert sum(g.evaluated for g in items) == result.metrics["ira"].denominator
        assert sum(g.correct for g in items) == result.metrics["ira"].numerator
    _, rows = read(inventaristas_csv(from_case("75-dos-unidades-de-medida")))
    assert not rows


def test_sku_policy_ignores_unidentified_rows_and_collects_multiple_reasons():
    data = inputs(
        [("W", "A", "P1", "L1", "UN", 10, DATE, "si", "si", "2027-06-30"),
         ("W", "", "P1", "L1", "UN", 10, DATE, "no", "no", "")],
        [("W", "A", "P1", "", "UN", 10, DATE, "")],
        ",requires_lot,requires_expiry,expiry_date", ",expiry_date",
    )
    result = analyze(*data)
    assert result.plan.attributes_for("P1").lot == result.plan.attributes_for("P1").expiry == "si"
    assert {(q.motivo, q.columna) for q in result.quarantine if q.archivo == "conteo"} == {
        ("lote_omitido", "lot"), ("atributo_ausente", "expiry_date"),
    }
    assert result.positions[0].avance == "parcial"
    _, rows = read(quarantine_csv(result))
    assert {r["columna"] for r in rows if r["archivo"] == "conteo"} == {"lot", "expiry_date"}


def test_valued_difference_uses_exact_decimal_outside_engine_context():
    data = inputs(
        [("W", "A", "P1", "L1", "UN", "100000000000000000000000000000000", DATE, "12345678901234567890.123456789")],
        [("W", "A", "P1", "L1", "UN", "1.125", DATE)],
        ",unit_cost",
    )
    result = analyze(*data)
    r = result.records[0]
    with localcontext() as ctx:
        ctx.prec = 120
        expected = (D("1.125") - D("100000000000000000000000000000000")) * D("12345678901234567890.123456789")
    with localcontext() as ctx:
        ctx.prec = 10
        assert r.valued_difference == expected
        _, [row] = read(reconciliation_csv(result))
        assert D(row["diferencia_valorizada"]) == expected
        assert "E" not in row["diferencia_valorizada"]
    assert result.differences.value["faltantes"] == expected


def test_outside_plan_keeps_original_lot_and_hallazgo_unknown():
    data = inputs(
        [("W", "A", "P1", "L1", "UN", 5, DATE, "no", "no")],
        [("W", "A", "P1", "X", "UN", 5, DATE, "ID"),
         ("W", "A", "P9", "L9", "UN", 1, DATE, "ID"),
         ("W", "B", "P1", "ORIG", "UN", 1, DATE, "OTHER")],
        ",requires_lot,requires_expiry", ",counter_id",
    )
    result = analyze(*data)
    assert result.outside_plan[0].key(result.plan) == ("W", "B", "P1", "ORIG")
    assert result.attributes_not_determined == {("W", "A", "P9", "L9"): ("lot", "expiry")}
    _, rows = read(reconciliation_csv(result))
    hallazgo = next(r for r in rows if r["sku"] == "P9")
    assert hallazgo["atributos_no_determinados"] == "lot|expiry"
    assert result.counter_stats["counter_id"][0].counted == 2


def test_mot05_duplicate_empty_export_fields():
    data = inputs(
        [("W", "A", "P0", "", "UN", 5, DATE, "no"),
         ("W", "A", "P0", "", "UN", 4, DATE, "no"),
         ("W", "A", "P1", "", "UN", 5, DATE, "no"),
         ("W", "A", "P1", "L1", "UN", 4, DATE, "no")],
        [("W", "A", "P0", "", "UN", 4, DATE, "", ""),
         ("W", "A", "P0", "", "UN", 5, DATE, "", ""),
         ("W", "A", "P1", "", "UN", 4, DATE, "", ""),
         ("W", "A", "P1", "L2", "UN", 5, DATE, "C1", "T1")],
        ",requires_lot", ",counter_id,team_id",
    )
    _, rows = read(reconciliation_csv(analyze(*data)))
    empty, mixed = sorted(rows, key=lambda row: row["sku"])
    assert empty["estado"] == mixed["estado"] == "en_cuarentena"
    assert empty["filas_sistema"] == empty["filas_conteo"] == "2|3"
    for field in ("counter_id", "team_id", "lot_system", "lot_count"):
        assert empty[field] == "", field
    assert mixed["lot_system"] == "|L1"
    assert mixed["lot_count"] == "|L2"
    assert mixed["counter_id"] == "|C1"
    assert mixed["team_id"] == "|T1"


def test_mot06_unidentified_inventory_groups_csv_label():
    data = inputs(
        [("W", "A", "P1", "L1", "UN", 5, DATE),
         ("W", "A", "P2", "L2", "UN", 3, DATE)],
        [("W", "A", "P1", "L1", "UN", 5, DATE, "", ""),
         ("W", "A", "P2", "L2", "UN", 3, DATE, "0", "T1")],
        "", ",counter_id,team_id",
    )
    result = analyze(*data)
    _, rows = read(inventaristas_csv(result))
    assert [(row["agrupacion"], row["codigo"]) for row in rows] == [
        ("counter_id", "0"), ("counter_id", "Sin identificar"),
        ("team_id", "T1"), ("team_id", "Sin identificar"),
    ]
    for row in rows:
        assert row["registros_contados"] == row["correctos"] == "1"
    assert all(groups[-1].code is None for groups in result.counter_stats.values())
