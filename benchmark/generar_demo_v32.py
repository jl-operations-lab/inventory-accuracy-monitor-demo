"""Amplía la demostración con las columnas de la v3.2, sin cambiar sus cifras.

Parte de benchmark/demo, que se conserva como caso de compatibilidad. Todo lo agregado es simulado, con semilla fija.
Uso: python benchmark/generar_demo_v32.py
"""
import csv
import json
import random
import shutil
from fractions import Fraction
from pathlib import Path

import control

ORIGEN, SALIDA = Path(__file__).parent / "demo", Path(__file__).parent / "demo-v3.2"
CAMPOS = ("codigo", "contados", "posiciones", "evaluados", "correctos", "correctos_estricto")
# Calculado aparte, directamente desde los CSV de la demostración.
CANTIDAD = {"sobrantes": 263, "faltantes": -327, "neta": -64, "absoluta": 590}
VALOR = {"sobrantes": "4028.30", "faltantes": "-5069.04", "neta": "-1040.74", "absoluta": "9097.34"}


def texto(f):
    entero = abs(f) * 1000
    assert entero.denominator == 1
    t = f"{entero.numerator // 1000}.{entero.numerator % 1000:03d}".rstrip("0").rstrip(".")
    return ("-" if f < 0 else "") + t


def ampliar(nombre, nuevas, valores):
    with open(ORIGEN / nombre, encoding="utf-8", newline="") as a:
        enc, *filas = csv.reader(a)
    with open(SALIDA / nombre, "w", encoding="utf-8", newline="") as a:
        csv.writer(a, lineterminator="\n").writerows([enc + nuevas, *(f + valores(dict(zip(enc, f))) for f in filas)])


def main():
    SALIDA.mkdir(exist_ok=True)
    for n in ("parametros.json", "anomalias.csv"):
        shutil.copyfile(ORIGEN / n, SALIDA / n)
    r = random.Random(20270101)
    personas = [("INV-01", "EQ-A"), ("INV-02", "EQ-A"), ("INV-03", "EQ-B"), ("INV-04", "EQ-B"), ("", "EQ-B"), ("", "")]
    titular = {}

    def quien(f):
        # Cada posición tiene un titular; en algunas líneas interviene otra persona.
        base = titular.setdefault(f["location"], r.choices(personas, [6, 5, 6, 4, 1, 1])[0])
        return list(r.choice(personas[:4]) if r.random() < 0.1 else base)

    ampliar("plan.csv", ["currency"], lambda f: ["USD"])
    ampliar("sistema.csv", ["requires_lot", "requires_expiry"], lambda f: ["si", "no"])
    ampliar("conteo.csv", ["counter_id", "team_id"], quien)

    c, antes = control.calcular(SALIDA), control.calcular(ORIGEN)
    for s in ("indicadores", "registros", "posiciones", "compensaciones", "cuarentena", "costos_invalidos", "fuera_del_plan", "prioridad"):
        assert c[s] == antes[s], s
    d = c["diferencias"]
    assert d["cantidad"] == {"UN": CANTIDAD} and d["valor"] == {n: Fraction(v) for n, v in VALOR.items()}
    for grupos in c["inventaristas"].values():
        assert (sum(g[4] for g in grupos), sum(g[3] for g in grupos)) == c["indicadores"]["ira"]

    e = json.loads((ORIGEN / "esperado.json").read_text(encoding="utf-8"))
    e["diferencias"] = {
        "cantidad": {u: {n: texto(x) for n, x in v.items()} for u, v in d["cantidad"].items()},
        "valor": {n: texto(x) for n, x in d["valor"].items()},
        "cobertura": {n: {"numerador": texto(a), "denominador": texto(b)} for n, (a, b) in d["cobertura"].items()},
        "moneda": d["moneda"],
    }
    e["inventaristas"] = {col: [dict(zip(CAMPOS, g)) for g in grupos] for col, grupos in c["inventaristas"].items()}
    e["atributos"] = dict(sorted(c["atributos"].items()))
    e["atributos_no_determinados"] = c["atributos_no_determinados"]
    e["lotes_ignorados"] = []
    (SALIDA / "esperado.json").write_text(json.dumps(e, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(e["diferencias"]), *(f"\n{g}" for v in c["inventaristas"].values() for g in v))


if __name__ == "__main__":
    main()
