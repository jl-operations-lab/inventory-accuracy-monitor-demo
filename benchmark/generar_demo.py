"""Genera el dataset de demostración con semilla fija.

Reales: código y descripción de catalogo_uci.csv. Simulado: todo lo demás.
Cada anomalía sembrada queda en demo/anomalias.csv, que la aplicación nunca lee.
Uso: python benchmark/generar_demo.py
"""
import csv
import json
import random
from fractions import Fraction
from pathlib import Path

import control

AQUI, SALIDA, CORTE = Path(__file__).parent, Path(__file__).parent / "demo", "2026-12-30"
r = random.Random(20261230)


def texto(f):
    return f"{float(f):.3f}".rstrip("0").rstrip(".")


def main():
    SALIDA.mkdir(exist_ok=True)
    with open(AQUI / "catalogo_uci.csv", encoding="utf-8", newline="") as a:
        cat = [(f["sku"], f["description"]) for f in csv.DictReader(a)]
    costo = {s: f"{r.randint(50, 2500) / 100:.2f}" for s, _ in cat}
    posiciones = [f"{p}-{n:02d}" for p in "ABCDE" for n in range(1, 25)]
    pendientes, vacias = set(posiciones[-14:]), set(r.sample(posiciones[:-14], 6))
    con_mov = set(r.sample([p for p in posiciones[:-14] if p not in vacias], 3))
    sistema, conteo, log = [], [], []
    for p in posiciones:
        if p in vacias:
            continue
        for s, d in r.sample(cat, r.choice([1, 1, 2, 2, 3])):
            fila = ["W1", p, s, f"L{r.randint(1, 3):02d}", "UN", r.randint(5, 120), CORTE, costo[s], d]
            sistema.append(fila)
            if p not in pendientes:
                conteo.append(fila[:6] + [CORTE])
    libres = [i for i, c in enumerate(conteo) if c[1] not in con_mov]
    r.shuffle(libres)
    ocupadas = {tuple(c[:4]) for c in conteo}

    def anota(tipo, c, detalle):
        log.append([tipo, *c[:4], detalle])

    for _ in range(9):
        c = conteo[libres.pop()]; n = r.randint(1, max(1, c[5] // 3)); c[5] -= n; anota("faltante", c, -n)
    for _ in range(6):
        c = conteo[libres.pop()]; n = r.randint(1, 12); c[5] += n; anota("sobrante", c, n)
    for _ in range(4):
        c = conteo[libres.pop()]; n = r.randint(1, 5); c[5] -= n; anota("traslado_origen", c, -n)
        destino = r.choice([p for p in posiciones[:-14] if p not in vacias | con_mov and ("W1", p, *c[2:4]) not in ocupadas])
        x = ["W1", destino, *c[2:5], n, CORTE]; ocupadas.add(tuple(x[:4])); conteo.append(x); anota("traslado_destino", x, n)
    for _ in range(3):
        c = conteo[libres.pop()]; x = c[:3] + ["L09"] + c[4:]; anota("lote_equivocado_esperado", c, -c[5]); c[5] = 0
        conteo.append(x); anota("lote_equivocado_hallado", x, x[5])
    for _ in range(2):
        c = conteo[libres.pop()]; c[4] = "CJ"; anota("unidad_de_medida", c, "CJ")
    for _ in range(2):
        c = conteo[libres.pop()]; s = next(f for f in sistema if f[:4] == c[:4]); s[5] = -r.randint(1, 9); c[5] = 0; anota("saldo_negativo", c, s[5])
    omitidas = sorted((libres.pop() for _ in range(3)), reverse=True)
    for i in omitidas:
        anota("linea_omitida", conteo[i], ""); del conteo[i]

    def escribir(nombre, enc, filas):
        with open(SALIDA / nombre, "w", encoding="utf-8", newline="") as a:
            csv.writer(a, lineterminator="\n").writerows([enc, *filas])

    escribir("plan.csv", control.BASE["plan"], [["DEMO", CORTE, "W1", p, "pendiente" if p in pendientes else "completa",
             "no" if p in con_mov else "si"] for p in posiciones])
    escribir("sistema.csv", control.BASE["sistema"] + ["unit_cost", "description"], sistema)
    escribir("conteo.csv", control.BASE["conteo"], conteo)
    escribir("anomalias.csv", ["tipo", "warehouse", "location", "sku", "lot", "detalle"], log)
    (SALIDA / "parametros.json").write_text('{\n  "tolerancia_unidades": "0",\n  "tolerancia_porcentaje": "0"\n}\n', encoding="utf-8", newline="\n")

    c = control.calcular(SALIDA)
    par = lambda x: x and {"numerador": texto(x[0]), "denominador": texto(x[1])}
    esperado = {
        "descripcion": "Demostración con datos simulados sobre un catálogo real. No representa un almacén real.", "rechazado": None,
        "indicadores": {n: {u: par(x) for u, x in v.items()} if n == "exactitud_unidades" else par(v) for n, v in c["indicadores"].items()},
        "registros": dict(sorted(c["registros"].items())), "posiciones": c["posiciones"],
        "compensaciones": [{"tipo": t, "grupo": g, "k": texto(k), "provisional": p} for t, g, k, p in c["compensaciones"]],
        "cuarentena": [], "costos_invalidos": [], "fuera_del_plan": [], "prioridad": [{"registro": k, "nivel": n} for k, n in c["prioridad"]],
    }
    (SALIDA / "esperado.json").write_text(json.dumps(esperado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    # Contraste con lo sembrado, sin usar el estado calculado para decidir lo esperado.
    debe = {"faltante": "diferencia_de_cantidad", "sobrante": "diferencia_de_cantidad", "traslado_origen": "diferencia_de_cantidad",
            "traslado_destino": "hallazgo_no_registrado", "lote_equivocado_esperado": "diferencia_de_cantidad",
            "lote_equivocado_hallado": "hallazgo_no_registrado", "unidad_de_medida": "atributo_incorrecto",
            "saldo_negativo": "saldo_negativo", "linea_omitida": "no_contado"}
    sembrado = {"|".join(x[1:5]): debe[x[0]] for x in log}
    assert len(sembrado) == len(log)
    for k, e in c["registros"].items():
        p = k.split("|")[1]
        assert e == sembrado.get(k, "no_contado" if p in pendientes else "no_conciliable" if p in con_mov else "correcto"), (k, e)
    print(len(sistema), "registros,", len(posiciones), "posiciones,", len(log), "anomalías")
    print({n: v for n, v in esperado["indicadores"].items()}, len(esperado["compensaciones"]), "compensaciones")


if __name__ == "__main__":
    main()
