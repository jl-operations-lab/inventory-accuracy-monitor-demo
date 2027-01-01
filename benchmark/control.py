"""Cálculo de control del benchmark. Deriva cada resultado desde docs/contrato.md.

Solo biblioteca estándar, con fracciones exactas. La aplicación no debe importarlo ni copiarlo.
Uso: python benchmark/control.py    compara el cálculo con cada esperado.json
"""
import csv
import io
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from fractions import Fraction as Fr
from pathlib import Path

AQUI = Path(__file__).parent
BASE = {
    "plan": ["plan_id", "cutoff_date", "warehouse", "location", "inspection_status", "no_movements_confirmed"],
    "sistema": ["warehouse", "location", "sku", "lot", "uom", "system_qty", "snapshot_date"],
    "conteo": ["warehouse", "location", "sku", "lot", "uom", "counted_qty", "count_date"],
}
ATRIBUTOS = ("lot", "expiry")
EVALUADOS = {"correcto", "diferencia_de_cantidad", "atributo_incorrecto", "saldo_negativo"}


class Rechazo(Exception):
    pass


def leer(ruta):
    crudo = ruta.read_bytes()
    try:
        texto = crudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = crudo.decode("cp1252")
    sep = ";" if texto.split("\n", 1)[0].count(";") else ","
    filas = list(csv.reader(io.StringIO(texto), delimiter=sep))
    enc = filas[0]
    return enc, [dict(zip(enc, (c.strip() for c in f)), fila=i) for i, f in enumerate(filas[1:], 2) if any(c.strip() for c in f)], sep


def cantidad(texto, sep, conteo):
    if not texto:
        return None, "cantidad_nula"
    if sep == ";":
        texto = texto.replace(",", ".")
    if not re.fullmatch(r"-?\d+(\.\d+)?", texto):
        return None, "cantidad_no_numerica"
    if len(texto.partition(".")[2]) > 3:
        return None, "mas_de_tres_decimales"
    v = Fr(texto)
    return (None, "conteo_negativo") if conteo and v < 0 else (v, None)


def costo(texto, sep):
    """Devuelve (valor, es_inválido). Vacío es ausente, no inválido."""
    if not texto:
        return None, False
    if sep == ";":
        texto = texto.replace(",", ".")
    return (Fr(texto), False) if re.fullmatch(r"\d+(\.\d+)?", texto) else (None, True)


def compensable(xs):
    """Mayor cantidad que puede pasar de un sobrante a un faltante de otro nodo. xs: (nodo, diferencia)."""
    mas, menos = Counter(), Counter()
    for nodo, d in xs:
        (mas if d > 0 else menos)[nodo] += abs(d)
    P, F = sum(mas.values()), sum(menos.values())
    return min([P, F] + [P + F - mas[n] - menos[n] for n in {*mas, *menos}])


def fecha_valida(texto):
    """AAAA-MM-DD y existente en el calendario: 2027-02-30 no lo es."""
    try:
        return bool(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", texto)) and bool(date.fromisoformat(texto))
    except ValueError:
        return False


def falla_vencimiento(r):
    """Motivo por el que no sirve un vencimiento exigible, o None."""
    return "atributo_ausente" if not r["expiry_date"] else None if fecha_valida(r["expiry_date"]) else "fecha_invalida"


def configuracion(filas, columna):
    """Por SKU: «si» o «no»; si hay conflicto, el conjunto de motivos. Sin valor, el SKU no aparece."""
    vistos = defaultdict(set)
    for r in filas:
        if r.get(columna):
            vistos[r["sku"]].add(r[columna])
    salida = {}
    for sku, v in vistos.items():
        motivos = {"configuracion_contradictoria"} if {"si", "no"} <= v else set()
        motivos |= {"configuracion_invalida"} if v - {"si", "no"} else set()
        salida[sku] = motivos or next(iter(v))
    return salida


def calcular(carpeta):
    datos = {n: leer(carpeta / f"{n}.csv") for n in BASE}
    par = json.loads((carpeta / "parametros.json").read_text(encoding="utf-8"))
    tu, tp = Fr(par["tolerancia_unidades"]), Fr(par["tolerancia_porcentaje"])
    for n, cols in BASE.items():
        for c in cols:
            if c not in datos[n][0]:
                raise Rechazo(n, c)
    plan = datos["plan"][1]
    for col in ("plan_id", "cutoff_date", "verify_expiry", "use_handling_unit", "use_stock_status", "currency"):
        if len({p.get(col) for p in plan}) > 1:
            raise Rechazo("plan", col)
    moneda = plan[0].get("currency") or None
    if moneda and not re.fullmatch("[A-Z]{3}", moneda):
        raise Rechazo("plan", "currency")
    if len({(p["warehouse"], p["location"]) for p in plan}) < len(plan):
        raise Rechazo("plan", "location")
    activa = {o: plan[0].get(o) == "si" for o in ("verify_expiry", "use_handling_unit", "use_stock_status")}
    for o, col in (("verify_expiry", "expiry_date"), ("use_handling_unit", "handling_unit"), ("use_stock_status", "stock_status")):
        for n in ("sistema", "conteo"):
            if activa[o] and col not in datos[n][0]:
                raise Rechazo(n, col)
    corte = plan[0]["cutoff_date"]
    pos = {(p["warehouse"], p["location"]): p for p in plan}
    campos = ["warehouse", "location", "sku", "lot"]
    campos += ["handling_unit"] * activa["use_handling_unit"] + ["stock_status"] * activa["use_stock_status"]
    vigentes = [r for r in datos["sistema"][1] if r["warehouse"] and r["location"] and r["snapshot_date"] == corte]
    conf = {a: configuracion(vigentes, f"requires_{a}") for a in ATRIBUTOS}
    en_plan = {r["sku"] for n in ("sistema", "conteo") for r in datos[n][1] if (r["warehouse"], r["location"]) in pos}
    if any(conf["expiry"].get(s) == "si" for s in en_plan):
        for n in ("sistema", "conteo"):
            if "expiry_date" not in datos[n][0]:
                raise Rechazo(n, "expiry_date")
    # Plan: «si» exige; «no» escrito determina que no; vacío deja el atributo sin declarar.
    general = {"lot": "sin_declarar", "expiry": plan[0].get("verify_expiry") or "sin_declarar"}

    def exige(sku, atributo):
        v = conf[atributo].get(sku)
        return general[atributo] if v is None else v if v in ("si", "no") else "en_conflicto"

    cruda = lambda r: tuple(r[c] for c in campos)

    def clave(r):
        k = cruda(r)
        return (*k[:3], "", *k[4:]) if exige(r["sku"], "lot") == "no" else k

    cuarentena, malas, fuera, lado = [], set(), [], {"sistema": defaultdict(list), "conteo": defaultdict(list)}
    lotes, ignorados = defaultdict(set), []
    for n, col in (("sistema", "system_qty"), ("conteo", "counted_qty")):
        for r in datos[n][1]:
            if n == "sistema" and not (r["warehouse"] and r["location"]):
                cuarentena += [(n, r["fila"], "atributo_ausente", c) for c in ("warehouse", "location") if not r[c]]
                continue
            if (r["warehouse"], r["location"]) not in pos:
                if n == "conteo":
                    fuera.append("|".join(cruda(r)))
                continue
            if r["lot"] and exige(r["sku"], "lot") == "no":
                ignorados.append((n, r["fila"]))
            r["q"], motivo = cantidad(r[col], datos[n][2], n == "conteo")
            motivos = [(motivo, col)] if motivo else []
            fecha = "snapshot_date" if n == "sistema" else "count_date"
            if not fecha_valida(r[fecha]):
                motivos.append(("fecha_invalida", fecha))
            if n == "sistema":
                lotes[clave(r)[:3]].add(clave(r)[3])
                if exige(r["sku"], "lot") == "si" and not r["lot"] and r["q"] != 0:
                    motivos.append(("atributo_ausente", "lot"))
            elif not motivo:
                conocidos = lotes[clave(r)[:3]]
                if not clave(r)[3] and conocidos and "" not in conocidos:
                    motivos.append(("lote_omitido", "lot"))
                elif not r["lot"] and r["q"] > 0 and exige(r["sku"], "lot") == "si":
                    motivos.append(("atributo_ausente", "lot"))
                if exige(r["sku"], "expiry") == "si" and r["q"] > 0 and falla_vencimiento(r):
                    motivos.append((falla_vencimiento(r), "expiry_date"))
            lado[n][clave(r)].append(r)
            if motivos:
                malas.add(clave(r))
                cuarentena += [(n, r["fila"], *m) for m in motivos]
        for k, rs in lado[n].items():
            if len(rs) > 1:
                malas.add(k)
                cuarentena += [(n, r["fila"], "clave_duplicada", "") for r in rs]

    sin_lote = {(k[:3], k[4:]) for k, rs in lado["sistema"].items() if not k[3] and exige(k[2], "lot") == "si" and any(r["q"] != 0 for r in rs)}
    for k, rs in lado["conteo"].items():
        if k not in lado["sistema"] and k[3] and (k[:3], k[4:]) in sin_lote:
            for r in rs:
                if r["q"]:
                    malas.add(k)
                    cuarentena.append(("conteo", r["fila"], "lote_ausente_en_sistema", "lot"))
    for k in {*lado["sistema"], *lado["conteo"]}:
        rs = [(n, r) for n in lado for r in lado[n].get(k, [])]
        problemas = [(m, f"requires_{a}") for a in ATRIBUTOS if exige(k[2], a) == "en_conflicto" for m in conf[a][k[2]]]
        if problemas and any(r["q"] != 0 for _, r in rs):
            malas.add(k)
            cuarentena += [(n, r["fila"], *m) for n, r in rs for m in problemas]

    for k, rs in lado["sistema"].items():
        if exige(k[2], "expiry") == "si" and any((c["q"] or 0) > 0 for c in lado["conteo"].get(k, [])):
            for r in rs:
                if (r["q"] or 0) > 0 and falla_vencimiento(r):
                    malas.add(k)
                    cuarentena.append(("sistema", r["fila"], falla_vencimiento(r), "expiry_date"))

    costos, costos_invalidos = defaultdict(set), []
    for r in datos["sistema"][1]:
        r["costo"], invalido = costo(r.get("unit_cost"), datos["sistema"][2])
        if invalido:
            costos_invalidos.append(r["fila"])
        elif r["costo"] is not None and r["snapshot_date"] == corte and r["location"]:
            costos[r["warehouse"], r["sku"], r["uom"]].add(r["costo"])

    estado, estricto, medibles = {}, {}, []
    for k in set(lado["sistema"]) | set(lado["conteo"]):
        s, c = (lado[n].get(k, [None])[0] for n in ("sistema", "conteo"))
        S, C = s["q"] if s else None, c["q"] if c else None
        fechas = {x[f] for x, f in ((s, "snapshot_date"), (c, "count_date")) if x}
        conciliable = fechas == {corte} and pos[k[:2]]["no_movements_confirmed"] == "si"
        exacto = False
        if k in malas:
            e = "en_cuarentena"
        elif not S and not C:
            e = "vacio"
        elif c is None:
            e = "no_contado"
        elif not conciliable:
            e = "no_conciliable"
        elif s is None:
            e = "hallazgo_no_registrado"
            conocido = costos[c["warehouse"], c["sku"], c["uom"]]
            medibles.append((k, c["uom"], Fr(0), C, min(conocido) if len(conocido) == 1 else None))
        elif S < 0:
            e = "saldo_negativo"
        elif C > 0 and s["uom"] != c["uom"]:
            e = "atributo_incorrecto"
        else:
            medibles.append((k, s["uom"], S, C, s["costo"]))
            d = abs(C - S)
            if S > 0 and C > 0 and exige(k[2], "expiry") == "si" and s["expiry_date"] != c["expiry_date"]:
                e = "atributo_incorrecto"
            elif d == 0 or (S > 0 and C > 0 and d <= max(tu, tp * S)):
                e, exacto = "correcto", d == 0
            else:
                e = "diferencia_de_cantidad"
        estado[k], estricto[k] = e, exacto

    posiciones, ila = {}, {True: [], False: []}
    for p, fila in pos.items():
        ks = [k for k in estado if k[:2] == p]
        lineas = [k for k in ks if k in lado["conteo"]]
        falta = any(estado[k] != "vacio" and k not in lado["conteo"] for k in ks)
        a = fila["inspection_status"]
        if a == "completa" and falta or a == "pendiente" and lineas:
            a = "parcial"
        ev = a == "completa" and fila["no_movements_confirmed"] == "si" and not any(estado[k] in ("en_cuarentena", "no_conciliable") for k in ks)
        if ev:
            for modo in ila:
                ila[modo].append(all(estado[k] == "vacio" or (estricto[k] if modo else estado[k] == "correcto") for k in ks))
        posiciones["|".join(p)] = {"avance": a, "ila": int(ila[False][-1]) if ev else None,
                                   "vacia_confirmada": a == "completa" and all(estado[k] == "vacio" for k in ks)}

    ev = [k for k, e in estado.items() if e in EVALUADOS]
    planif = [k for k in lado["sistema"] if estado[k] != "vacio"]
    par_ = lambda n, d: (Fr(n), Fr(d))
    unidades = defaultdict(lambda: [Fr(0), Fr(0)])
    grupos = defaultdict(list)
    for k, u, S, C, _ in medibles:
        unidades[u][0] += min(S, C)
        unidades[u][1] += max(S, C)
        grupos["entre_posiciones", (k[0], k[2], k[3], u)].append((k[1], C - S))
        grupos["entre_lotes", (k[0], k[1], k[2], u)].append((k[3], C - S))
    comp = []
    for (tipo, g), xs in grupos.items():
        potencial = compensable([x for x in xs if x[1]])
        if potencial:
            sku = g[1] if tipo == "entre_posiciones" else g[2]
            prov = any(e == "no_contado" and k[0] == g[0] and k[2] == sku for k, e in estado.items())
            comp.append((tipo, "|".join(g), potencial, prov))
    con_costo = bool(medibles) and all(m[4] is not None for m in medibles)
    valor = par_(*(sum(f(m[2], m[3]) * m[4] for m in medibles) for f in (min, max))) if con_costo else None
    signos = {"sobrantes": lambda d: max(d, 0), "faltantes": lambda d: min(d, 0), "neta": lambda d: d, "absoluta": abs}
    fisicas = {u: {n: sum((f(C - S) for _, v, S, C, _ in medibles if v == u), Fr(0)) for n, f in signos.items()} for u in unidades}
    valores, cobertura = {}, {}
    for n, f in signos.items():
        xs = [(f(C - S), c) for _, _, S, C, c in medibles if f(C - S)]
        cobertura[n] = par_(sum(c is not None for _, c in xs), len(xs))
        valores[n] = sum((d * c for d, c in xs), Fr(0)) if medibles and all(c is not None for _, c in xs) else None
    grupos_conteo = {}
    for col in ("counter_id", "team_id"):
        if col not in datos["conteo"][0]:
            grupos_conteo[col] = None
            continue
        por = defaultdict(set)
        for k, rs in lado["conteo"].items():
            for r in rs:
                por[r[col]].add(k)
        grupos_conteo[col] = [(g or None, len(ks), len({k[:2] for k in ks}), sum(k in ev for k in ks),
                               sum(estado[k] == "correcto" for k in ks), sum(estricto[k] for k in ks))
                              for g, ks in sorted(por.items(), key=lambda x: (x[0] == "", x[0]))]
    sin_determinar = {}
    for k, e in estado.items():
        faltan = [a for a in ATRIBUTOS if f"requires_{a}" in datos["sistema"][0] and exige(k[2], a) == "sin_declarar"]
        if e == "hallazgo_no_registrado" and faltan:
            sin_determinar["|".join(k)] = faltan
    dif = []
    for k, u, S, C, unitario in medibles:
        if estado[k] in ("diferencia_de_cantidad", "hallazgo_no_registrado"):
            dif.append((abs(C - S) * (unitario if con_costo else 1), "" if con_costo else u, k))
    prioridad = []
    for u in sorted({x[1] for x in dif}):
        # Empates: posición, SKU, lote, almacén y demás atributos de la clave.
        g = sorted((x for x in dif if x[1] == u), key=lambda x: (-x[0], x[2][1:4], x[2][0], x[2][4:]))
        total, antes = sum(x[0] for x in g), Fr(0)
        for v, _, k in g:
            prioridad.append(("|".join(k), "alta" if antes < total * Fr(4, 5) else "media" if antes < total * Fr(19, 20) else "baja"))
            antes += v
    return {
        "indicadores": {
            "ira_estricto": par_(sum(estricto[k] for k in ev), len(ev)),
            "ira": par_(sum(estado[k] == "correcto" for k in ev), len(ev)),
            "ila_estricto": par_(sum(ila[True]), len(ila[True])), "ila": par_(sum(ila[False]), len(ila[False])),
            "cumplimiento": par_(sum(p["avance"] == "completa" for p in posiciones.values()), len(pos)),
            "avance_registros": par_(sum(k in lado["conteo"] for k in planif), len(planif)),
            "exactitud_unidades": {u: tuple(v) for u, v in unidades.items()}, "exactitud_valor": valor,
        },
        "registros": {"|".join(k): e for k, e in estado.items()}, "posiciones": posiciones,
        "compensaciones": sorted(comp), "cuarentena": sorted(x[:3] for x in cuarentena), "columnas_cuarentena": sorted(cuarentena),
        "costos_invalidos": costos_invalidos, "fuera_del_plan": sorted(fuera), "prioridad": prioridad,
        "diferencias": {"cantidad": fisicas, "valor": valores, "cobertura": cobertura, "moneda": moneda},
        "inventaristas": grupos_conteo,
        "atributos": {"|".join(k): {a: exige(k[2], a) for a in ATRIBUTOS} for k in estado},
        "atributos_no_determinados": sin_determinar, "lotes_ignorados": sorted(ignorados),
    }


def normalizar(e):
    """Lleva un esperado.json a la misma forma que devuelve calcular()."""
    p = lambda x: x and (Fr(x["numerador"]), Fr(x["denominador"]))
    i = e["indicadores"]
    return {
        "indicadores": {n: {u: p(x) for u, x in v.items()} if n == "exactitud_unidades" else p(v) for n, v in i.items()},
        "registros": e["registros"], "posiciones": e["posiciones"],
        "compensaciones": sorted((c["tipo"], c["grupo"], Fr(c["k"]), c["provisional"]) for c in e["compensaciones"]),
        "cuarentena": sorted((c["archivo"], c["fila"], c["motivo"]) for c in e["cuarentena"]),
        "costos_invalidos": e["costos_invalidos"], "fuera_del_plan": sorted(e["fuera_del_plan"]),
        "prioridad": [(x["registro"], x["nivel"]) for x in e["prioridad"]] if "prioridad" in e else None,
        **extension(e),
    }


def extension(e):
    """Secciones de la v3.2. Los casos 01 a 56 no las traen y no se comparan en ellos."""
    nombres = ("columnas_cuarentena", "diferencias", "inventaristas", "atributos", "atributos_no_determinados", "lotes_ignorados")
    if "diferencias" not in e:
        return dict.fromkeys(nombres)
    num = lambda x: None if x is None else Fr(x)
    d = e["diferencias"]
    campos = ("codigo", "contados", "posiciones", "evaluados", "correctos", "correctos_estricto")
    return {
        "columnas_cuarentena": sorted((c["archivo"], c["fila"], c["motivo"], c["columna"] or "") for c in e["cuarentena"]),
        "diferencias": {"cantidad": {u: {n: Fr(x) for n, x in v.items()} for u, v in d["cantidad"].items()},
                        "valor": {n: num(x) for n, x in d["valor"].items()},
                        "cobertura": {n: (Fr(x["numerador"]), Fr(x["denominador"])) for n, x in d["cobertura"].items()}, "moneda": d["moneda"]},
        "inventaristas": {c: g and [tuple(x[i] for i in campos) for x in g] for c, g in e["inventaristas"].items()},
        "atributos": e["atributos"], "atributos_no_determinados": e["atributos_no_determinados"],
        "lotes_ignorados": sorted((x["archivo"], x["fila"]) for x in e["lotes_ignorados"]),
    }


def comparar(carpeta):
    e = json.loads((carpeta / "esperado.json").read_text(encoding="utf-8"))
    try:
        r = calcular(carpeta)
    except Rechazo as x:
        return [] if e["rechazado"] == dict(zip(("archivo", "columna"), x.args)) else [f"rechazo inesperado {x.args}"]
    if e["rechazado"]:
        return ["debía rechazarse"]
    return [f"{n}: esperado {v} / control {r[n]}" for n, v in normalizar(e).items() if v is not None and v != r[n]]


def main():
    carpetas = [p for g in ("casos", "casos-v3.2") for p in sorted((AQUI / g).iterdir()) if p.is_dir()]
    carpetas += [AQUI / d for d in ("demo", "demo-v3.2")]
    malos = 0
    for c in carpetas:
        fallas = comparar(c)
        malos += bool(fallas)
        print(("FALLA " if fallas else "ok    ") + c.name)
        for f in fallas:
            print("   ", f)
    print(f"{len(carpetas) - malos} de {len(carpetas)} coinciden")
    return malos > 0


if __name__ == "__main__":
    sys.exit(main())
