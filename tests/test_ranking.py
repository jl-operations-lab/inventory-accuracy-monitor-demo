"""Presentation rankings and boundary formatting, independent from engine KPIs."""
from decimal import Decimal as D
from pathlib import Path

import pytest

from inventory_accuracy import Metric, analyze
from inventory_accuracy.ranking import exception_counts, most_affected
from inventory_accuracy.ui.formato import number, percentage, numeric, percent_cell, sort_rows, table, exclusions, table_html

ROOT = Path(__file__).resolve().parents[1] / "benchmark" / "demo"
DATE = "2026-12-30"


def sample(system, count, positions=("W,A", "W,B"), *, cost=False):
    plan = "plan_id,cutoff_date,warehouse,location,inspection_status,no_movements_confirmed\n" + "\n".join(f"P,{DATE},{pos},completa,si" for pos in positions)
    s = "warehouse,location,sku,lot,uom,system_qty,snapshot_date" + (",unit_cost" if cost else "") + "\n" + "\n".join(system)
    c = "warehouse,location,sku,lot,uom,counted_qty,count_date\n" + "\n".join(count)
    return analyze(*(v.encode() for v in (plan, s, c)))


def test_demo_ranking_and_breakdown():
    result = analyze(*(ROOT / x for x in ("plan.csv", "sistema.csv", "conteo.csv")))
    assert [(x.code[0], x.exceptions) for x in most_affected(result, "sku")[:3]] == [("22086", 3), ("82486", 2), ("84946", 2)]
    assert [(x.code[1], x.exceptions) for x in most_affected(result, "position")[:3]] == [("A-23", 3), ("B-16", 2), ("C-20", 2)]
    assert dict(exception_counts(result)) == {"diferencia_de_cantidad": 22, "hallazgo_no_registrado": 7, "atributo_incorrecto": 2, "saldo_negativo": 2}


def test_ranking_count_precedes_value_then_code():
    result = sample([f"W,A,A,L,UN,10,{DATE},1", f"W,B,A,L,UN,10,{DATE},1", f"W,A,B,L,UN,100,{DATE},10", f"W,B,C,L,UN,100,{DATE},10"],
                    [f"W,A,A,L,UN,9,{DATE}", f"W,B,A,L,UN,9,{DATE}", f"W,A,B,L,UN,90,{DATE}", f"W,B,C,L,UN,80,{DATE}"], cost=True)
    assert [(x.code, x.exceptions, x.value) for x in most_affected(result, "sku")] == [(("A",), 2, D(2)), (("C",), 1, D(200)), (("B",), 1, D(100))]


def test_no_value_tie_goes_to_code_never_mixes_uom():
    result = sample([f"W,A,A,L,KG,2,{DATE}", f"W,B,B,L,UN,10000,{DATE}"],
                    [f"W,A,A,L,KG,1,{DATE}", f"W,B,B,L,UN,0,{DATE}"])
    assert [(x.code, x.value) for x in most_affected(result, "sku")] == [(("A",), None), (("B",), None)]


def test_positions_include_warehouse_and_all_exception_states():
    result = sample([f"W,A,P,L,UN,-2,{DATE}", f"V,A,P,L,KG,3,{DATE}"],
                    [f"W,A,P,L,UN,0,{DATE}", f"V,A,P,L,UN,3,{DATE}", f"V,A,Q,L,UN,1,{DATE}"], positions=("W,A", "V,A"))
    assert [(x.code, x.exceptions) for x in most_affected(result, "position")] == [(('V', 'A'), 2), (('W', 'A'), 1)]
    assert set(exception_counts(result)) == {"saldo_negativo", "atributo_incorrecto", "hallazgo_no_registrado"}


def test_empty_ranking_and_limit():
    result = sample([], [])
    assert most_affected(result, "sku") == ()
    assert most_affected(result, "position", 0) == ()
    with pytest.raises(ValueError):
        most_affected(result, "warehouse")


@pytest.mark.parametrize("num,den,expected", [(145,171,"84,8%"),(1,1,"100,0%"),(0,1,"0,0%"),
    (999999,1000000,">99,9%"),(1,1000000,"<0,1%"),(0,0,"N/D"),(None,None,"N/D"),(103,120,"85,8%")])
def test_percentage_boundaries(num, den, expected):
    assert percentage(Metric(num, den)) == expected


def test_number_es_cl():
    assert number(D("10133")) == "10.133"
    assert number(D("1234.56")) == "1.234,56"
    assert number(D("-0.125")) == "-0,125"
    assert number(D("0.0000000001234500")) == "0,0000000001234500"
    assert number(D("9999999999999999.123456789")) == "9.999.999.999.999.999,123456789"


def test_exact_sort_with_missing_and_values_beyond_binary_float_precision():
    data = table([(numeric(D(v)) if v is not None else numeric(None, missing="Sin línea"),)
                  for v in ("1000.01", "10", "2.2", "-0.125", None, "9007199254740992.0002", "9007199254740992.0001")], ["Cantidad"])
    expected = ["-0,125", "2,2", "10", "1.000,01", "9.007.199.254.740.992,0001", "9.007.199.254.740.992,0002"]
    assert [r[0].text for r in sort_rows(data, "Cantidad")] == expected + ["Sin línea"]
    assert [r[0].text for r in sort_rows(data, "Cantidad", True)] == expected[::-1] + ["Sin línea"]


def test_ratio_sort_distinguishes_equal_rounded_percentages():
    data = table([("B", percent_cell(Metric(5002, 10000))), ("A", percent_cell(Metric(5001, 10000))),
                  ("N", percent_cell(Metric(None, None)))], ["UOM", "Exactitud"])
    assert [row[1].text for row in data.rows] == ["50,0%", "50,0%", "N/D"]
    assert [row[0] for row in sort_rows(data, "Exactitud")] == ["A", "B", "N"]
    assert [row[0] for row in sort_rows(data, "Exactitud", True)] == ["B", "A", "N"]


def test_exclusions_prefix_and_literal_html():
    assert exclusions(Metric(1, 1)) == "Excluidos: sin exclusiones"
    assert exclusions(Metric(1, 1, {"atributo_ausente": 2})) == "Excluidos: Atributo ausente: 2"
    data = table([("<script>alert(1)</script>",)], ["SKU"])
    markup = table_html(data, data.rows)
    assert "<script>" not in markup and "&lt;script&gt;" in markup
