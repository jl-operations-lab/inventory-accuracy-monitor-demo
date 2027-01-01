"""Cases independent of the frozen benchmark; each assertion targets a contract boundary."""
from __future__ import annotations

import csv
import io
import unittest
from decimal import Decimal, localcontext

from inventory_accuracy import InputRejected, analyze
from inventory_accuracy.export import csv_bytes, quarantine_csv, reconciliation_csv, summary_csv
from inventory_accuracy.ingest import read_csv

D = Decimal
BASE_PLAN = "plan_id,cutoff_date,warehouse,location,inspection_status,no_movements_confirmed"
BASE_SYSTEM = "warehouse,location,sku,lot,uom,system_qty,snapshot_date"
BASE_COUNT = "warehouse,location,sku,lot,uom,counted_qty,count_date"
DATE = "2026-12-30"


def inputs(p=(f"P,{DATE},W,A,completa,si",), s=(), c=(), p_extra="", s_extra="", c_extra=""):
    return tuple((head + extra + "\n" + "\n".join(rows) + "\n").encode("utf-8")
                 for head, extra, rows in ((BASE_PLAN, p_extra, p), (BASE_SYSTEM, s_extra, s), (BASE_COUNT, c_extra, c)))


def srow(sku, q, *, pos="A", lot="L", uom="UN", date=DATE, extra="", wh="W"):
    return f"{wh},{pos},{sku},{lot},{uom},{q},{date}{extra}"


class MotorTests(unittest.TestCase):
    def test_invalid_calendar_plan(self):
        with self.assertRaises(InputRejected) as e:
            analyze(*inputs(p=("P,2026-02-30,W,A,completa,si",)))
        self.assertEqual(e.exception.columna, "cutoff_date")

    def test_empty_plan_fails(self):
        with self.assertRaises(InputRejected) as e:
            analyze(*inputs(p=()))
        self.assertEqual(e.exception.columna, "location")

    def test_invalid_status(self):
        with self.assertRaises(InputRejected) as e:
            analyze(*inputs(p=(f"P,{DATE},W,A,finalizado,si",)))
        self.assertEqual(e.exception.columna, "inspection_status")

    def test_invalid_option(self):
        with self.assertRaises(InputRejected) as e:
            analyze(*inputs(p=(f"P,{DATE},W,A,completa,si,yes",), p_extra=",verify_expiry"))
        self.assertEqual(e.exception.columna, "verify_expiry")

    def test_identical_duplicate_plan_rejected(self):
        with self.assertRaises(InputRejected) as e:
            analyze(*inputs(p=(f"P,{DATE},W,A,completa,si",) * 2))
        self.assertEqual(e.exception.columna, "location")

    def test_same_location_in_different_warehouses(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si", f"P,{DATE},V,A,completa,si")))
        self.assertEqual((out.metrics["ila"].numerator, out.metrics["ila"].denominator), (2, 2))
        self.assertFalse(out.metrics["ira"].available)

    def test_bad_calendar_row_quarantined(self):
        out = analyze(*inputs(s=(srow("P1", 10, date="2026-12-32"),), c=(srow("P1", 10),)))
        self.assertEqual(out.records[0].state, "en_cuarentena")
        self.assertEqual(out.quarantine[0].motivo, "fecha_invalida")
        self.assertEqual(out.metrics["ira"].denominator, 0)
        self.assertEqual(out.metrics["cumplimiento"].numerator, 1)

    def test_sap_format_quarantined(self):
        out = analyze(*inputs(s=(srow("P1", "5-"),), c=(srow("P1", 5),)))
        self.assertEqual(out.quarantine[0].motivo, "cantidad_no_numerica")

    def test_missing_movement_confirmation(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,",), s=(srow("P1", 5),), c=(srow("P1", 5),)))
        self.assertEqual(out.records[0].state, "no_conciliable")
        self.assertEqual(out.metrics["ila"].exclusions, {"movimientos_no_confirmados": 1})
        self.assertEqual(out.metrics["cumplimiento"].numerator, 1)

    def test_complete_empty_no_movement_not_evaluable(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,no",)))
        self.assertTrue(out.positions[0].vacia_confirmada)
        self.assertIsNone(out.positions[0].ila)

    def test_hu_and_stock_status_combined(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si,si,si",), p_extra=",use_handling_unit,use_stock_status",
                              s=(srow("P1", 4, extra=",HU1,LIBRE"), srow("P1", 7, extra=",HU1,BLOQ")),
                              c=(srow("P1", 4, extra=",HU1,LIBRE"), srow("P1", 7, extra=",HU1,BLOQ")),
                              s_extra=",handling_unit,stock_status", c_extra=",handling_unit,stock_status"))
        self.assertEqual(len(out.records), 2)
        self.assertEqual(out.metrics["ira"].numerator, 2)
        self.assertEqual(out.metrics["ila"].numerator, 1)

    def test_inactive_attributes_ignored_and_warned(self):
        out = analyze(*inputs(s=(srow("P1", 5, extra=",BAD_DATE"),), c=(srow("P1", 5, extra=",DIFFERENT"),),
                              s_extra=",expiry_date", c_extra=",expiry_date"))
        self.assertEqual(out.records[0].state, "correcto")
        self.assertEqual(len(out.warnings), 2)

    def test_positive_physical_at_zero_system_requires_physical_expiry(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si,si",), p_extra=",verify_expiry",
                              s=(srow("P1", 0, extra=","),), c=(srow("P1", 4, extra=","),),
                              s_extra=",expiry_date", c_extra=",expiry_date"))
        self.assertEqual(out.records[0].state, "en_cuarentena")
        self.assertEqual(out.quarantine[0].archivo, "conteo")

    def test_zero_physical_uom_blank_not_required(self):
        out = analyze(*inputs(s=(srow("P1", 5),), c=(srow("P1", 0, uom=""),)))
        self.assertEqual(out.records[0].state, "diferencia_de_cantidad")
        self.assertEqual(out.unit_accuracy["UN"].denominator, D(5))

    def test_zero_cost_is_known_but_denominator_zero_is_nd(self):
        out = analyze(*inputs(s=(srow("P1", 5, extra=",0"),), c=(srow("P1", 4),), s_extra=",unit_cost"))
        self.assertFalse(out.value_accuracy.available)
        self.assertEqual(out.value_accuracy.denominator, D(0))
        self.assertEqual(out.priority[0].basis, "valor")

    def test_ambiguous_valid_costs_ignore_invalid_cost(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si", f"P,{DATE},W,B,completa,si"),
                              s=(srow("P1", 3, extra=",5"), srow("P1", 2, lot="L2", pos="OUT", extra=",abc")),
                              c=(srow("P1", 3), srow("P1", 2, pos="B")), s_extra=",unit_cost"))
        self.assertEqual(out.value_accuracy.denominator, D(25))
        self.assertEqual(len(out.invalid_costs), 1)

    def test_cost_fallback_ignores_other_uom(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si", f"P,{DATE},W,B,completa,si"),
                              s=(srow("P1", 2, extra=",5", uom="KG"),), c=(srow("P1", 2, uom="KG"), srow("P1", 1, pos="B")),
                              s_extra=",unit_cost"))
        self.assertIsNone(out.value_accuracy.numerator)
        self.assertEqual(out.value_accuracy.exclusions["costo_no_determinado"], 1)

    def test_disjoint_units_no_magnitude(self):
        out = analyze(*inputs(s=(srow("P1", 5),), c=(srow("P1", 5, uom="KG"),)))
        self.assertEqual(out.records[0].state, "atributo_incorrecto")
        self.assertIsNone(out.records[0].difference)
        self.assertEqual(out.unit_accuracy, {})
        self.assertEqual(out.unit_exclusions, {"uom_distinta": 1})
        self.assertEqual(len(out.other_exceptions), 1)

    def test_all_operational_exclusions(self):
        out = analyze(*inputs(s=(srow("A", 0), srow("B", 7)), c=(srow("A", 0), srow("C", 1, pos="OUT"))))
        self.assertEqual(out.metrics["ira"].exclusions, {"vacio": 1, "no_contado": 1, "fuera_del_plan": 1})
        self.assertEqual(out.metrics["avance_registros"].denominator, 1)
        self.assertEqual(out.positions[0].avance, "parcial")
        self.assertTrue(out.warnings)

    def test_corrected_partial_with_detected_error(self):
        out = analyze(*inputs(s=(srow("A", 5), srow("B", 4)), c=(srow("A", 3),)))
        self.assertIsNone(out.positions[0].ila)
        self.assertEqual(out.positions[0].detected_errors, 1)
        self.assertEqual(out.metrics["ira"].denominator, 1)

    def test_tolerance_boundary_no_float(self):
        out = analyze(*inputs(s=(srow("P1", "0.100"),), c=(srow("P1", "0.101"),)), tolerance_percentage="0.01")
        self.assertEqual(out.records[0].state, "correcto")
        self.assertFalse(out.records[0].strict_correct)
        self.assertEqual(out.metrics["ila_estricto"].numerator, 0)
        with self.assertRaises(ValueError):
            analyze(*inputs(), tolerance_percentage=0.01)

    def test_large_decimals_remain_exact_after_return(self):
        s = "123456789012345678901234567890123456789.001"
        c = "123456789012345678901234567890123456789.002"
        out = analyze(*inputs(s=(srow("P1", s, extra=",0.0001"),), c=(srow("P1", c),), s_extra=",unit_cost"))
        self.assertEqual(out.records[0].difference, D("0.001"))
        self.assertEqual(out.unit_accuracy["UN"].numerator, D(s))
        with localcontext() as ctx:
            ctx.prec = 70
            self.assertEqual(out.value_accuracy.denominator, D(c) * D("0.0001"))

    def test_nonfinite_or_negative_tolerance_rejected(self):
        for value in ("NaN", "Infinity", "-1"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                analyze(*inputs(), tolerance_units=value)

    def test_no_cross_warehouse_compensation(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si", f"P,{DATE},V,A,completa,si"),
                              s=(srow("P1", 5), srow("P1", 5, wh="V")), c=(srow("P1", 3), srow("P1", 7, wh="V"))))
        self.assertEqual(out.compensations, ())

    def test_decimal_cost_and_quantity_with_excel_es(self):
        p, s, c = inputs(s=(srow("0007", "1.125", extra=",2.50"),), c=(srow("0007", "1.100"),), s_extra=",unit_cost")
        transform = lambda x: x.decode().replace(",", ";").replace("1.125", "1,125").replace("1.100", "1,100").replace("2.50", "2,50").encode()
        result = analyze(transform(p), transform(s), transform(c))
        self.assertEqual(result.records[0].key[2], "0007")
        self.assertEqual(result.value_accuracy.numerator, D("2.75"))

    def test_multiline_description_and_physical_row_number(self):
        table = read_csv(b'a,b\n"two\nlines",123\nnext,456\n', "sistema")
        self.assertEqual(table.rows[0].line, 2)
        self.assertEqual(table.rows[1].line, 4)
        self.assertEqual(table.rows[0].fields["a"], "two\nlines")

    def test_duplicate_headers_and_ragged_rows_rejected(self):
        for src in (b"a,a\n1,2\n", b"a,b\n1\n", b"a,b\n1,2,3\n", b'a,b\n"unclosed,2\n'):
            with self.subTest(src=src), self.assertRaises(InputRejected):
                read_csv(src, "sistema")

    def test_formula_safety_and_code_preservation(self):
        out = analyze(*inputs(s=(srow("-01", 3), srow("=SUM(1)", 1)), c=(srow("-01", 1), srow("=SUM(1)", 1))))
        original = {r.key[2] for r in out.records}
        self.assertEqual(original, {"-01", "=SUM(1)"})
        content = reconciliation_csv(out).decode("utf-8-sig")
        rows = list(csv.DictReader(io.StringIO(content)))
        self.assertEqual({r["sku"] for r in rows}, {"'-01", "'=SUM(1)"})
        self.assertEqual(next(r for r in rows if r["sku"] == "'-01")["diferencia_comparable"], "-2")
        self.assertEqual({r.key[2] for r in out.records}, original)

    def test_export_escaping_including_whitespace_and_quotes(self):
        output = csv_bytes(("x", "y", "z"), [(" =1+1", 'foo,"bar"', D("-0.125"))])
        line = next(csv.DictReader(io.StringIO(output.decode("utf-8-sig"))))
        self.assertEqual(line, {"x": "' =1+1", "y": 'foo,"bar"', "z": "-0.125"})

    def test_empty_summary_nd_and_quarantine_csv(self):
        out = analyze(*inputs(s=(srow("P1", "abc"),), c=(srow("P1", 1),)))
        summary = list(csv.DictReader(io.StringIO(summary_csv(out).decode("utf-8-sig"))))
        units = next(r for r in summary if r["indicador"] == "exactitud_unidades")
        self.assertEqual(units["estado"], "N/D")
        self.assertIn("en_cuarentena", units["exclusiones"])
        q = list(csv.DictReader(io.StringIO(quarantine_csv(out).decode("utf-8-sig"))))
        self.assertEqual(q[0]["motivo"], "cantidad_no_numerica")

    def test_csv_duplicate_keys_preserve_all_line_numbers(self):
        out = analyze(*inputs(s=(srow("P1", 3), srow("P1", 4)), c=(srow("P1", 7),)))
        self.assertEqual(len(out.records[0].system_rows), 2)
        row = next(csv.DictReader(io.StringIO(reconciliation_csv(out).decode("utf-8-sig"))))
        self.assertEqual(row["filas_sistema"], "2|3")
        self.assertEqual(row["system_qty"], "")
        self.assertEqual(out.metrics["avance_registros"].numerator, 1)
        self.assertEqual(out.metrics["ira"].denominator, 0)

    def test_mot01_invalid_system_location_quarantined_without_affecting_metrics_or_cost(self):
        # Both missing-location and missing-warehouse rows must be reported.
        # The blank-location row would otherwise make the hallazgo value available.
        good = (srow("P2", 10, extra=",2"),)
        physical = (srow("P2", 10), srow("P1", 3))
        baseline = analyze(*inputs(s=good, c=physical, s_extra=",unit_cost"))
        broken = good + (srow("P1", 4, pos="", extra=",5"), srow("P3", 7, wh="", extra=",8"))
        out = analyze(*inputs(s=broken, c=physical, s_extra=",unit_cost"))
        self.assertEqual([(q.archivo, q.fila, q.motivo, q.columna) for q in out.quarantine],
                         [("sistema", 3, "atributo_ausente", "location"), ("sistema", 4, "atributo_ausente", "warehouse")])
        self.assertEqual(out.metrics, baseline.metrics)
        self.assertEqual(out.unit_accuracy, baseline.unit_accuracy)
        self.assertEqual(out.unit_exclusions, baseline.unit_exclusions)
        self.assertEqual(out.value_accuracy, baseline.value_accuracy)
        self.assertEqual(out.priority, baseline.priority)
        self.assertEqual(out.compensations, baseline.compensations)
        self.assertEqual(out.records, baseline.records)
        self.assertIsNone(out.value_accuracy.numerator)

    def test_mot01_unlocated_price_does_not_conflict_with_valid_price(self):
        good = (srow("P1", 10, lot="L1", extra=",2"),)
        physical = (srow("P1", 10, lot="L1"), srow("P1", 3, lot="L2"))
        out = analyze(*inputs(s=good + (srow("P1", 1, pos="", extra=",8"),), c=physical, s_extra=",unit_cost"))
        hallazgo = next(r for r in out.records if r.state == "hallazgo_no_registrado")
        self.assertEqual(hallazgo.cost, D(2))
        self.assertEqual((out.value_accuracy.numerator, out.value_accuracy.denominator), (D(20), D(26)))

    def test_mot02_two_independent_errors_on_same_count_line(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si,si",), p_extra=",verify_expiry",
                              s=(srow("P1", 10, extra=",2027-06-30"),), c=(srow("P1", 10, lot="", extra=","),),
                              s_extra=",expiry_date", c_extra=",expiry_date"))
        self.assertEqual({(q.fila, q.motivo, q.columna) for q in out.quarantine},
                         {(2, "lote_omitido", "lot"), (2, "atributo_ausente", "expiry_date")})
        self.assertEqual(out.positions[0].avance, "parcial")
        self.assertEqual(out.metrics["ira"].denominator, 0)

    def test_mot02_lot_error_independent_of_invalid_quantity(self):
        out = analyze(*inputs(s=(srow("P1", 10),), c=(srow("P1", "abc", lot=""),)))
        self.assertEqual({(q.fila, q.motivo) for q in out.quarantine},
                         {(2, "cantidad_no_numerica"), (2, "lote_omitido")})

    def test_mot02_system_expiry_diagnosed_even_with_other_error(self):
        out = analyze(*inputs(p=(f"P,{DATE},W,A,completa,si,si",), p_extra=",verify_expiry",
                              s=(srow("P1", 5, uom="", extra=","),), c=(srow("P1", 5, extra=","),),
                              s_extra=",expiry_date", c_extra=",expiry_date"))
        self.assertEqual({(q.archivo, q.columna) for q in out.quarantine},
                         {("sistema", "uom"), ("sistema", "expiry_date"), ("conteo", "expiry_date")})

    def test_mot03_empty_rows_ignored_in_all_files_and_line_numbers_preserved(self):
        p, s, c = inputs(p=(f"P,{DATE},W,A,completa,si", ",,,,,", "  , , , , , ", f"P,{DATE},W,B,completa,si", ",,,,,"),
                         s=(srow("P1", 10), ",,,,,,", "", srow("P2", 5, pos="B")),
                         c=(srow("P1", 10), ",,,,,,", "", srow("P2", "abc", pos="B"), ",,,,,,"))
        out = analyze(p, s, c)
        self.assertEqual(len(out.positions), 2)
        self.assertEqual((out.metrics["cumplimiento"].numerator, out.metrics["cumplimiento"].denominator), (2, 2))
        self.assertEqual([(q.archivo, q.fila, q.motivo) for q in out.quarantine], [("conteo", 5, "cantidad_no_numerica")])
        bad = next(r for r in out.records if r.key[2] == "P2")
        self.assertEqual(bad.system_rows[0].line, 5)
        self.assertEqual(bad.count_rows[0].line, 5)

    def test_1234_with_semicolon_is_decimal_not_thousands(self):
        p, s, c = inputs(s=(srow("P1", "1.234"),), c=(srow("P1", "1234"),))
        out = analyze(*(x.replace(b",", b";") for x in (p, s, c)))
        self.assertEqual(out.records[0].system_rows[0].quantity, D("1.234"))
        self.assertEqual(out.records[0].state, "diferencia_de_cantidad")
        self.assertEqual(out.unit_accuracy["UN"].numerator, D("1.234"))
        self.assertEqual(out.unit_accuracy["UN"].denominator, D(1234))
