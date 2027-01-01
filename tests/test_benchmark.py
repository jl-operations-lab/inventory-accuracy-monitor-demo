"""Every published expected section is asserted; test code never imports control.py."""
from __future__ import annotations

import json
import unittest
from decimal import Decimal
from pathlib import Path

from inventory_accuracy import InputRejected, analyze

ROOT = Path(__file__).resolve().parents[1] / "benchmark"
CASES = (sorted((ROOT / "casos").iterdir()) + [ROOT / "demo"]
         + sorted((ROOT / "casos-v3.2").iterdir()) + [ROOT / "demo-v3.2"])


def pair(metric):
    if metric.numerator is None:
        assert metric.denominator is None
        return None
    return Decimal(metric.numerator), Decimal(metric.denominator)


def expected_pair(x):
    return None if x is None else (Decimal(x["numerador"]), Decimal(x["denominador"]))


def compare_case(test: unittest.TestCase, folder: Path):
    expected = json.loads((folder / "esperado.json").read_text(encoding="utf-8"))
    params = json.loads((folder / "parametros.json").read_text(encoding="utf-8"))
    kwargs = dict(tolerance_units=params["tolerancia_unidades"], tolerance_percentage=params["tolerancia_porcentaje"])
    args = (folder / "plan.csv", folder / "sistema.csv", folder / "conteo.csv")
    if expected["rechazado"] is not None:
        with test.assertRaises(InputRejected) as raised:
            analyze(*args, **kwargs)
        test.assertEqual({"archivo": raised.exception.archivo, "columna": raised.exception.columna}, expected["rechazado"])
        test.assertEqual(set(expected), {"descripcion", "rechazado"})
        return
    result = analyze(*args, **kwargs)
    actual_metrics = dict((k, pair(m)) for k, m in result.metrics.items())
    actual_metrics["exactitud_unidades"] = {u: pair(m) for u, m in result.unit_accuracy.items()}
    actual_metrics["exactitud_valor"] = pair(result.value_accuracy)
    expected_metrics = {k: {u: expected_pair(v) for u, v in m.items()} if k == "exactitud_unidades" else expected_pair(m)
                        for k, m in expected["indicadores"].items()}
    test.assertEqual(actual_metrics, expected_metrics, "indicadores")
    test.assertEqual({"|".join(r.key): r.state for r in result.records}, expected["registros"], "registros")
    test.assertEqual({"|".join(p.key): {"avance": p.avance, "ila": p.ila, "vacia_confirmada": p.vacia_confirmada}
                      for p in result.positions}, expected["posiciones"], "posiciones")
    test.assertEqual(sorted((c.tipo, "|".join(c.grupo), c.k, c.provisional) for c in result.compensations),
                     sorted((c["tipo"], c["grupo"], Decimal(c["k"]), c["provisional"]) for c in expected["compensaciones"]), "compensaciones")
    test.assertEqual(sorted((q.archivo, q.fila, q.motivo) for q in result.quarantine),
                     sorted((q["archivo"], q["fila"], q["motivo"]) for q in expected["cuarentena"]), "cuarentena")
    test.assertEqual([x.fila for x in result.invalid_costs], expected["costos_invalidos"], "costos_invalidos")
    test.assertEqual(sorted("|".join(r.key(result.plan)) for r in result.outside_plan), sorted(expected["fuera_del_plan"]), "fuera_del_plan")
    if "prioridad" in expected:
        test.assertEqual([{"registro": "|".join(p.key), "nivel": p.nivel} for p in result.priority], expected["prioridad"], "prioridad")
    if "diferencias" in expected:
        test.assertEqual(sorted((q.archivo, q.fila, q.motivo, q.columna or "") for q in result.quarantine),
                         sorted((q["archivo"], q["fila"], q["motivo"], q["columna"] or "")
                                for q in expected["cuarentena"]), "columnas de cuarentena")
        d = expected["diferencias"]
        test.assertEqual(result.differences.quantity,
                         {u: {k: Decimal(v) for k, v in m.items()} for u, m in d["cantidad"].items()}, "diferencias cantidad")
        test.assertEqual(result.differences.value,
                         {k: None if v is None else Decimal(v) for k, v in d["valor"].items()}, "diferencias valor")
        test.assertEqual({k: pair(m) for k, m in result.differences.coverage.items()},
                         {k: expected_pair(m) for k, m in d["cobertura"].items()}, "cobertura")
        test.assertEqual(result.plan.currency, d["moneda"])
        people = {column: None if groups is None else [
            dict(codigo=g.code, contados=g.counted, posiciones=g.positions, evaluados=g.evaluated,
                 correctos=g.correct, correctos_estricto=g.correct_strict) for g in groups
        ] for column, groups in result.counter_stats.items()}
        test.assertEqual(people, expected["inventaristas"], "inventaristas")
        test.assertEqual({"|".join(r.key): {"lot": result.plan.attributes_for(r.key[2]).lot,
                                          "expiry": result.plan.attributes_for(r.key[2]).expiry}
                          for r in result.records}, expected["atributos"], "atributos")
        test.assertEqual({"|".join(k): list(attrs) for k, attrs in result.attributes_not_determined.items()},
                         expected["atributos_no_determinados"], "atributos_no_determinados")
        test.assertEqual(sorted((q.archivo, q.fila) for q in result.ignored_lots),
                         sorted((q["archivo"], q["fila"]) for q in expected["lotes_ignorados"]), "lotes_ignorados")
    # Fail closed if new expected result fields are added and not explicitly tested.
    test.assertFalse(set(expected) - {"descripcion", "rechazado", "indicadores", "registros", "posiciones", "compensaciones",
                                      "cuarentena", "costos_invalidos", "fuera_del_plan", "prioridad", "diferencias",
                                      "inventaristas", "atributos", "atributos_no_determinados", "lotes_ignorados"})
    for metric in (*result.metrics.values(), *result.unit_accuracy.values(), result.value_accuracy):
        test.assertIsNotNone(metric.exclusions)


class BenchmarkTests(unittest.TestCase):
    def test_fixture_inventory(self):
        self.assertEqual(len(CASES), 90)


def _case_test(folder):
    def test(self):
        compare_case(self, folder)
    return test


for case in CASES:
    setattr(BenchmarkTests, "test_" + case.name.replace("-", "_"), _case_test(case))
