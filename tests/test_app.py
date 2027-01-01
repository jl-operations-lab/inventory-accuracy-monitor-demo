"""End-to-end Streamlit component tests. No network, no saved uploads."""
from __future__ import annotations

import csv
import io
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from streamlit.testing.v1 import AppTest

from inventory_accuracy import analyze
from inventory_accuracy.export import invalid_costs_csv, reconciliation_csv

APP = Path(__file__).resolve().parents[1] / "app.py"
DATE = "2026-12-30"
PLAN = f"plan_id,cutoff_date,warehouse,location,inspection_status,no_movements_confirmed\nP,{DATE},W,A,completa,si\n".encode()
SYSTEM = f"warehouse,location,sku,lot,uom,system_qty,snapshot_date,unit_cost\nW,A,0007,L,UN,100,{DATE},2\n".encode()
COUNT = f"warehouse,location,sku,lot,uom,counted_qty,count_date\nW,A,0007,L,UN,102,{DATE}\n".encode()
KEYS = ("upload_plan", "upload_system", "upload_count")


def start():
    at = AppTest.from_file(APP, default_timeout=20).run()
    assert not at.exception
    return at


def own(at, plan=PLAN, system=SYSTEM, physical=COUNT):
    at.radio(key="source").set_value("Archivos propios").run()
    for key, value in zip(KEYS, (plan, system, physical)):
        if value is not None:
            at.file_uploader(key=key).set_value((key+".csv", value, "text/csv"))
    at.run()
    assert not at.exception
    return at


def metric_values(at):
    return {m.label: m.value for m in at.metric}


class TableParser(HTMLParser):
    """Read actual escaped HTML cells, not mock rendering or the underlying engine."""
    def __init__(self):
        super().__init__()
        self.heads, self.rows = [], []
        self.row, self.cell, self.tag = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag in ("th", "td"):
            self.cell, self.tag = "", tag

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag == self.tag and self.cell is not None:
            if tag == "th":
                self.heads.append(self.cell)
            else:
                self.row.append(self.cell)
            self.cell, self.tag = None, None
        elif tag == "tr" and len(self.row) == len(self.heads) and self.row != ["Sin registros"]:
            self.rows.append(self.row)


def displayed_tables(at):
    for e in at.get("html"):
        parser = TableParser()
        parser.feed(e.proto.body)
        if parser.heads:
            yield pd.DataFrame(parser.rows, columns=parser.heads)


def dataframe(at, *columns):
    return next(df for df in displayed_tables(at) if set(columns).issubset(df.columns))


def test_demo_executive_and_counts():
    at = start()
    vals = metric_values(at)
    assert vals["IRA · registros"] == "84,8%"
    assert vals["ILA · posiciones"] == "71,0%"
    assert vals["Cumplimiento del plan"] == "85,8%"
    assert vals["Avance por registros"] == "86,6%"
    assert vals["Exactitud por unidades"] == "94,5%"
    assert vals["Exactitud por valor"] == "93,7%"
    assert vals["Registros evaluados"] == "171"
    assert vals["Excepciones"] == "33"
    assert vals["Posibles compensaciones"] == "8"
    captions = "\n".join(c.value for c in at.caption)
    for substring in ("145 de 171", "71 de 100", "103 de 120", "174 de 201", "10.133 de 10.723", "3 provisionales", "Alta: 6", "Media: 8", "Baja: 15", "Avisos: 3", "UCI Online Retail II", "CC BY 4.0"):
        assert substring in captions
    assert any("simulados" in x.value for x in at.warning)
    assert dataframe(at, "Estado del registro", "Registros").set_index("Estado del registro")["Registros"].to_dict()["Diferencia de cantidad"] == "22"
    ranks = dataframe(at, "SKU", "Excepciones")
    assert list(ranks["SKU"][:3]) == ["22086", "82486", "84946"]
    pos = dataframe(at, "Almacén", "Posición", "Excepciones")
    assert list(pos["Posición"][:3]) == ["A-23", "B-16", "C-20"]


def test_demo_operational_filters_and_complete_download():
    at = start()
    at.radio(key="view").set_value("Detalle operacional").run()
    assert not at.exception
    before = metric_values(at)
    records = dataframe(at, "SKU", "Sistema", "Físico")
    assert len(records) == 208  # 201 system records + 7 unregistered findings
    assert len(dataframe(at, "Señal", "Cantidad potencial", "Provisional")) == 8
    assert sum(dataframe(at, "Señal", "Cantidad potencial", "Provisional")["Provisional"] == "Sí") == 3
    assert len(dataframe(at, "Aviso")) == 3
    seen = []
    from inventory_accuracy.ui import detalle
    def spy(r):
        b = reconciliation_csv(r)
        seen.append(b)
        return b
    with patch.object(detalle, "reconciliation_csv", side_effect=spy):
        at.multiselect(key="filter_sku").set_value(["22086"]).run()
    assert not at.exception
    filtered = dataframe(at, "SKU", "Sistema", "Físico")
    assert set(filtered["SKU"]) == {"22086"}
    assert len(filtered) < len(records)
    assert metric_values(at) == before
    assert seen and len(list(csv.DictReader(io.StringIO(seen[-1].decode("utf-8-sig"))))) == len(records)
    assert any("simulados" in a.value for a in at.warning)


def test_incomplete_upload_has_no_prior_results():
    at = own(start(), system=None, physical=None)
    assert not at.metric
    assert any("Inventario sistémico" in i.value and "Conteo físico" in i.value for i in at.info)
    assert not at.main.warning  # the sidebar keeps the privacy notice


def test_rejected_upload_does_not_leave_stale_results():
    at = own(start())
    assert metric_values(at)["IRA · registros"] == "0,0%"
    at.file_uploader(key="upload_system").set_value(("bad.csv", b"warehouse,location\nW,A\n", "text/csv")).run()
    assert not at.exception and not at.metric
    assert any("Archivo rechazado" in e.value for e in at.error)
    assert any("Archivo: sistema" in t.value and "Columna: sku" in t.value and "Motivo:" in t.value for t in at.text)


def test_no_denominator_displays_nd():
    at = own(start(), system=SYSTEM.splitlines()[0] + b"\n", physical=COUNT.splitlines()[0] + b"\n")
    assert metric_values(at)["IRA · registros"] == "N/D"
    assert metric_values(at)["ILA · posiciones"] == "100,0%"
    assert metric_values(at)["Exactitud por valor"] == "N/D"


def test_codes_are_plain_text_including_html_and_leading_zeros():
    at = own(start(), system=SYSTEM.replace(b"0007", b"<b>0007</b>"), physical=COUNT.replace(b"0007", b"<b>0007</b>"))
    at.radio(key="view").set_value("Detalle operacional").run()
    assert not at.exception
    assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == ["<b>0007</b>"]
    assert all("<b>0007</b>" not in m.value for m in at.markdown)
    at = own(start())
    at.radio(key="view").set_value("Detalle operacional").run()
    assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == ["0007"]


def test_cost_invalid_is_downloadable_and_complete():
    system = SYSTEM.replace(f"{DATE},2".encode(), f"{DATE},abc".encode())
    at = own(start(), system=system)
    at.radio(key="view").set_value("Detalle operacional").run()
    assert not at.exception
    assert any(b.label == "Descargar costos inválidos" for b in at.download_button)
    assert any("Costo inválido" in df["Motivo"].tolist() for df in displayed_tables(at) if "Motivo" in df)
    captured = []
    from inventory_accuracy.ui import detalle
    def spy(r):
        b = invalid_costs_csv(r)
        captured.append(b)
        return b
    with patch.object(detalle, "invalid_costs_csv", side_effect=spy):
        at.multiselect(key="filter_state").set_value(["correcto"]).run()
    assert captured
    expected = list(csv.DictReader(io.StringIO(captured[-1].decode("utf-8-sig"))))
    assert expected == [{"archivo": "sistema", "fila": "2", "motivo": "costo_invalido", "columna": "unit_cost"}]


def test_tolerance_percent_means_fraction_and_strict_is_visible():
    at = own(start())
    at.text_input(key="tolerance_percentage").set_value("2").run()
    assert not at.exception
    assert metric_values(at)["IRA · registros"] == "100,0%"
    assert any("Estricto: 0,0%" in c.value for c in at.caption)
    at.text_input(key="tolerance_percentage").set_value("abc").run()
    assert not at.metric and at.error and not at.exception


def test_das_01_and_02_exact_quantities_costs_and_numeric_sort():
    system = SYSTEM.splitlines()[0] + b"\n" + b"\n".join([
        f"W,A,0001,L,UN,2.123,{DATE},1.234567".encode(),
        f"W,A,0002,L,UN,10.012,{DATE},20.000001".encode(),
        f"W,A,0003,L,UN,1000.001,{DATE},2.000001".encode(),
        f"W,A,0005,L,UN,1.001,{DATE},5".encode(),
    ]) + b"\n"
    count = COUNT.splitlines()[0] + b"\n" + b"\n".join([
        f"W,A,0001,L,UN,1.001,{DATE}".encode(),
        f"W,A,0002,L,UN,12.345,{DATE}".encode(),
        f"W,A,0003,L,UN,1000.002,{DATE}".encode(),
        f"W,A,0004,L,UN,3.456,{DATE}".encode(),
    ]) + b"\n"
    at = own(start(), system=system, physical=count)
    at.radio(key="view").set_value("Detalle operacional").run()
    assert not at.exception
    records = dataframe(at, "SKU", "Sistema", "Físico").set_index("SKU")
    assert records.loc["0001", "Sistema"] == "2,123"
    assert records.loc["0001", "Diferencia"] == "-1,122"
    assert records.loc["0001", "Costo unitario"] == "1,234567"
    assert records.loc["0003", "Sistema"] == "1.000,001"
    assert records.loc["0003", "Diferencia"] == "0,001"
    assert records.loc["0004", "Sistema"] == "Sin línea"
    assert records.loc["0004", "Costo unitario"] == "N/D"
    assert records.loc["0005", "Físico"] == "Sin línea"
    at.selectbox(key="reconciliation_sort").set_value("Sistema").run()
    assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == ["0005", "0001", "0002", "0003", "0004"]
    at.checkbox(key="reconciliation_desc").set_value(True).run()
    assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == ["0003", "0002", "0001", "0005", "0004"]
    at.selectbox(key="reconciliation_sort").set_value("Costo unitario").run()
    # Both the finding and the uncounted record have no comparable cost.
    assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == ["0002", "0003", "0001", "0004", "0005"]
    at.selectbox(key="reconciliation_sort").set_value("Diferencia").run()
    assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == ["0004", "0002", "0003", "0001", "0005"]
    assert not at.exception


def test_das_03_no_native_download_and_protected_complete_csv():
    at = own(start(), system=SYSTEM.replace(b"0007", b"=1+1"), physical=COUNT.replace(b"0007", b"=1+1"))
    at.radio(key="view").set_value("Detalle operacional").run()
    assert not at.dataframe  # no native grid toolbar/CSV path
    assert len(at.download_button) == 4
    from inventory_accuracy.ui import detalle
    captured = []
    def spy(r):
        value = reconciliation_csv(r)
        captured.append(value)
        return value
    with patch.object(detalle, "reconciliation_csv", side_effect=spy):
        at.multiselect(key="filter_state").set_value(["correcto"]).run()
    assert captured and list(csv.DictReader(io.StringIO(captured[-1].decode("utf-8-sig"))))[0]["sku"] == "'=1+1"


def test_das_04_viewer_toolbar_config_and_das_05_exclusion_labels():
    import tomllib
    config = tomllib.loads((APP.parent / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["client"]["toolbarMode"] == "viewer"
    at = start()
    assert len([c for c in at.caption if c.value.startswith("Excluidos:")]) == 7
    assert any(c.value.startswith("Excluidos:") and c.value != "Excluidos: sin exclusiones" for c in at.caption)


def test_das_06_unit_ratios_and_magnitude_ranks_keep_predefined_order():
    system = SYSTEM.splitlines()[0] + b"\n" + b"\n".join([
        f"W,A,A,L,KG,10.123,{DATE},2.123456".encode(),
        f"W,A,B,L,UN,2.123,{DATE},4.123456".encode(),
    ]) + b"\n"
    count = COUNT.splitlines()[0] + b"\n" + b"\n".join([
        f"W,A,A,L,KG,9.123,{DATE}".encode(),
        f"W,A,B,L,UN,1.123,{DATE}".encode(),
    ]) + b"\n"
    at = own(start(), system=system, physical=count)
    units = dataframe(at, "UOM", "Exactitud", "Denominador")
    assert units.set_index("UOM")["Denominador"].to_dict() == {"KG": "10,123", "UN": "2,123"}
    assert list(dataframe(at, "SKU", "Magnitud por valor")["Magnitud por valor"]) == ["4,123456000", "2,123456000"]
    assert not any(w.label == "Ordenar por" for w in at.selectbox)
    assert not any(w.label == "Descendente" for w in at.checkbox)
    assert not at.exception


def test_das_02_pagination_sorts_entire_table_before_slicing():
    at = AppTest.from_string("""
from inventory_accuracy.ui.formato import table, numeric, display_table
display_table(table(((str(i), numeric(i)) for i in range(251, 0, -1)), ["SKU", "Cantidad"]), key="test")
""").run()
    assert not at.exception
    assert dataframe(at, "SKU", "Cantidad")["Cantidad"].iloc[0] == "251"
    at.selectbox(key="test_sort").set_value("Cantidad").run()
    assert list(dataframe(at, "SKU", "Cantidad")["Cantidad"]) == [str(i) for i in range(1, 251)]
    at.number_input(key="test_page").set_value(2).run()
    assert list(dataframe(at, "SKU", "Cantidad")["Cantidad"]) == ["251"]
    at.checkbox(key="test_desc").set_value(True).run()
    assert not at.exception
    assert at.number_input(key="test_page").value == 1
    assert dataframe(at, "SKU", "Cantidad")["Cantidad"].iloc[0] == "251"


def test_das_06_executive_tables_are_complete_with_independent_heights():
    at = start()
    assert not any(w.label == "Ordenar por" for w in at.selectbox)
    assert not any(w.label == "Descendente" for w in at.checkbox)
    assert len(dataframe(at, "Estado del registro", "Registros")) == 7
    assert len(dataframe(at, "SKU", "Excepciones")) == 5
    assert len(dataframe(at, "Almacén", "Posición", "Excepciones")) == 5
    assert len(dataframe(at, "Prioridad", "Magnitud", "Diferencia")) == 10
    html = "\n".join(e.proto.body for e in at.get("html"))
    for key in ("state_counts", "rank_sku", "rank_position", "priority_queue"):
        assert f'data-iam-table="{key}" style="max-height:none"' in html
    assert 'data-iam-table="other_exceptions" style="max-height:190px"' in html
    at.radio(key="view").set_value("Detalle operacional").run()
    assert any(w.label == "Ordenar por" for w in at.selectbox)
    assert any(w.label == "Descendente" for w in at.checkbox)
    html = "\n".join(e.proto.body for e in at.get("html"))
    assert 'data-iam-table="reconciliation" style="max-height:390px"' in html
    assert 'data-iam-table="positions" style="max-height:350px"' in html
    assert 'data-iam-table="compensations" style="max-height:360px"' in html


def test_detail_priority_sort_uses_operational_rank_and_keeps_unassigned_last():
    at = start()
    at.radio(key="view").set_value("Detalle operacional").run()
    at.selectbox(key="reconciliation_sort").set_value("Prioridad").run()
    levels = list(dataframe(at, "SKU", "Sistema", "Físico")["Prioridad"])
    assert levels == ["Alta"] * 6 + ["Media"] * 8 + ["Baja"] * 15 + ["—"] * 179
    at.checkbox(key="reconciliation_desc").set_value(True).run()
    levels = list(dataframe(at, "SKU", "Sistema", "Físico")["Prioridad"])
    assert levels == ["Baja"] * 15 + ["Media"] * 8 + ["Alta"] * 6 + ["—"] * 179
    assert not at.exception


# v3.2 acceptance tests: exercise the rendered app and upload path, not mock
# aggregates. Expected demo numbers are fixed by the dashboard contract.
BENCHMARK = APP.parent / "benchmark"
MAGNITUDE_COLS = ["Sobrantes", "Faltantes", "Diferencia neta", "Diferencia absoluta"]
NOTICE = ("Los registros contados miden actividad, no productividad por hora. "
          "El IRA observado depende también de la confiabilidad del inventario sistémico "
          "y no demuestra por sí solo la calidad de un conteo")


def load_folder(folder):
    return own(start(), *( (folder / name).read_bytes() for name in ("plan.csv", "sistema.csv", "conteo.csv") ))


def case(name):
    return load_folder(BENCHMARK / "casos-v3.2" / name)


def detail(at):
    at.radio(key="view").set_value("Detalle operacional").run()
    assert not at.exception
    return at


def with_identities(count, columns, values):
    head, *rows = count.decode().splitlines()
    assert len(rows) == len(values)
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(head.split(",") + columns)
    for row, ids in zip(rows, values):
        writer.writerow(row.split(",") + ids)
    return output.getvalue().encode()


def test_v32_demo_differences_and_counter_statistics():
    at = start()
    q = dataframe(at, "UOM", *MAGNITUDE_COLS)
    assert list(q["UOM"]) == ["UN"]
    assert list(q.loc[0, MAGNITUDE_COLS]) == ["263", "-327", "-64", "590"]
    values = dataframe(at, "Magnitud", "Moneda", "Cobertura")
    assert list(values["Magnitud"]) == MAGNITUDE_COLS
    assert list(values["Valor"]) == ["4.028,30", "-5.069,04", "-1.040,74", "9.097,34"]
    assert list(values["Moneda"]) == ["USD"] * 4
    assert list(values["Cobertura"]) == [f"{n} de {n} registros con costo" for n in (13, 16, 29, 29)]
    assert any(c.value == "Una unidad cambiada de posición o de lote suma como faltante y como sobrante" for c in at.caption)
    queue = dataframe(at, "Prioridad", "Magnitud", "Inventarista", "Equipo")
    assert len(queue) == 10
    assert {"Inventarista", "Equipo"} <= set(dataframe(at, "Sistema", "Físico").columns)
    detail(at)
    expected = {
        "Inventarista": [
            ["INV-01", "41", "26", "38", "27", "11", "71,1%", "27 de 38"],
            ["INV-02", "55", "30", "52", "48", "4", "92,3%", "48 de 52"],
            ["INV-03", "40", "23", "39", "35", "4", "89,7%", "35 de 39"],
            ["INV-04", "36", "22", "34", "30", "4", "88,2%", "30 de 34"],
            ["Sin identificar", "9", "7", "8", "5", "3", "62,5%", "5 de 8"],
        ],
        "Equipo": [
            ["EQ-A", "96", "55", "90", "75", "15", "83,3%", "75 de 90"],
            ["EQ-B", "82", "49", "78", "68", "10", "87,2%", "68 de 78"],
            ["Sin identificar", "3", "2", "3", "2", "1", "66,7%", "2 de 3"],
        ],
    }
    for label, rows in expected.items():
        stats = dataframe(at, label, "Registros contados", "IRA observado")
        assert stats.values.tolist() == rows
        assert "IRA observado estricto" not in stats
    assert any(c.value == NOTICE for c in at.caption)
    assert not any(w.key in ("stats_counter_id_sort", "stats_team_id_sort") for w in at.selectbox)
    assert len(at.download_button) == 5


def test_v32_old_demo_upload_compatibility():
    at = load_folder(BENCHMARK / "demo")
    assert metric_values(at)["IRA · registros"] == "84,8%"
    assert metric_values(at)["ILA · posiciones"] == "71,0%"
    assert metric_values(at)["Cumplimiento del plan"] == "85,8%"
    assert set(dataframe(at, "Magnitud", "Moneda", "Cobertura")["Moneda"]) == {"moneda no informada"}
    assert all("Inventarista" not in df and "Equipo" not in df for df in displayed_tables(at))
    detail(at)
    assert all("Inventarista" not in df and "Equipo" not in df for df in displayed_tables(at))
    assert not any(w.key in ("filter_counter_id", "filter_team_id") for w in at.multiselect)
    assert len(at.download_button) == 4
    assert any("no trae identificación" in i.value for i in at.info)
    assert any(c.value == NOTICE for c in at.caption)


def test_v32_incomplete_cost_coverage_independent_and_exact():
    at = case("77-costo-ausente-en-un-sobrante")
    rows = dataframe(at, "Magnitud", "Moneda", "Cobertura").set_index("Magnitud")
    assert rows["Valor"].tolist() == ["N/D", "-12", "N/D", "N/D"]
    assert rows["Cobertura"].tolist() == [
        "0 de 1 registros con costo", "1 de 1 registros con costo",
        "1 de 2 registros con costo", "1 de 2 registros con costo",
    ]
    assert metric_values(at)["Exactitud por valor"] == "N/D"


def test_v32_uom_and_full_decimals():
    at = case("75-dos-unidades-de-medida")
    q = dataframe(at, "UOM", *MAGNITUDE_COLS).set_index("UOM")
    assert q[MAGNITUDE_COLS].to_dict("index") == {
        "KG": dict(zip(MAGNITUDE_COLS, ["0,25", "-0,375", "-0,125", "0,625"])),
        "UN": dict(zip(MAGNITUDE_COLS, ["2", "-3", "-1", "5"])),
    }
    v = dataframe(at, "Magnitud", "Moneda", "Cobertura")
    assert list(v["Valor"]) == ["202,50", "-90,18750", "112,31250", "292,68750"]
    assert list(v["Moneda"]) == ["CLP"] * 4


def test_v32_no_comparables_vs_computed_zero():
    at = own(start(), system=SYSTEM.splitlines()[0] + b"\n", physical=COUNT.splitlines()[0] + b"\n")
    assert list(dataframe(at, "UOM", *MAGNITUDE_COLS).loc[0, MAGNITUDE_COLS]) == ["N/D"] * 4
    assert list(dataframe(at, "Magnitud", "Moneda", "Cobertura")["Valor"]) == ["N/D"] * 4
    at = own(at, system=SYSTEM, physical=COUNT.replace(b",102,", b",100,"))
    assert list(dataframe(at, "UOM", *MAGNITUDE_COLS).loc[0, MAGNITUDE_COLS]) == ["0"] * 4
    assert list(dataframe(at, "Magnitud", "Moneda", "Cobertura")["Valor"]) == ["0"] * 4


def test_v32_duplicate_codes_are_filterable_from_each_source_row():
    at = detail(case("84-dos-personas-en-un-registro"))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    duplicate = rec[rec["Estado"] == "En cuarentena"].iloc[0]
    codes = duplicate["Inventarista"].split(" | ")
    assert len(codes) == 2 and codes[0] != codes[1]
    for code in codes:
        at.multiselect(key="filter_counter_id").set_value([code]).run()
        assert not at.exception
        selected = dataframe(at, "SKU", "Sistema", "Físico")
        assert duplicate["SKU"] in list(selected["SKU"])
        assert duplicate["Inventarista"] in list(selected["Inventarista"])


def test_v32_identity_columns_are_independently_optional_and_strict_conditional():
    for fields, ids in ((["counter_id"], ["0007"]), (["team_id"], ["0008"]), ([], [])):
        physical = with_identities(COUNT, fields, [ids])
        at = detail(own(start(), physical=physical))
        rec = dataframe(at, "SKU", "Sistema", "Físico")
        for field, label in (("counter_id", "Inventarista"), ("team_id", "Equipo")):
            assert (label in rec) == (field in fields)
            assert any(w.key == f"filter_{field}" for w in at.multiselect) == (field in fields)
            assert any(label in df and "IRA observado" in df for df in displayed_tables(at)) == (field in fields)
        assert len(at.download_button) == (5 if fields else 4)
        assert any(c.value == NOTICE for c in at.caption)
        if fields:
            at.text_input(key="tolerance_percentage").set_value("2").run()
            stats = dataframe(at, "Registros contados", "IRA observado")
            assert list(stats["IRA observado"]) == ["100,0%"]
            assert list(stats["IRA observado estricto"]) == ["0,0%"]


def test_v32_literal_codes_reserved_label_and_blank_filter():
    system = SYSTEM.splitlines()[0] + b"\n" + b"\n".join(
        f"W,A,P{i},L,UN,10,{DATE},1".encode() for i in range(1, 6)) + b"\n"
    physical = COUNT.splitlines()[0] + b"\n" + b"\n".join(
        f"W,A,P{i},L,UN,10,{DATE}".encode() for i in range(1, 5)) + b"\n"
    physical = with_identities(physical, ["counter_id", "team_id"],
                              [["<b>001</b>", "0001"], ["0007", ""],
                               ["Sin identificar", "0001"], ["", "Sin identificar"]])
    at = detail(own(start(), system=system, physical=physical))
    rec = dataframe(at, "SKU", "Sistema", "Físico").set_index("SKU")
    assert rec.loc["P1", "Inventarista"] == "<b>001</b>"
    assert rec.loc["P1", "Equipo"] == "0001"
    assert rec.loc["P2", "Inventarista"] == "0007"
    assert rec.loc["P3", "Inventarista"] == "Código: Sin identificar"
    assert rec.loc["P4", "Inventarista"] == "Sin identificar"
    assert rec.loc["P5", "Inventarista"] == "Sin línea"
    assert "&lt;b&gt;001&lt;/b&gt;" in "\n".join(e.proto.body for e in at.get("html"))
    assert "<b>001</b>" not in "\n".join(e.proto.body for e in at.get("html"))
    stats = dataframe(at, "Inventarista", "Registros contados", "IRA observado")
    assert list(stats["Inventarista"]) == ["0007", "<b>001</b>", "Código: Sin identificar", "Sin identificar"]
    for code, sku in [("", "P4"), ("Sin identificar", "P3"), ("<b>001</b>", "P1"), ("0007", "P2")]:
        at.multiselect(key="filter_counter_id").set_value([code]).run()
        assert not at.exception
        assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == [sku]
    at.multiselect(key="filter_counter_id").set_value([]).run()
    at.multiselect(key="filter_team_id").set_value([""]).run()
    assert list(dataframe(at, "SKU", "Sistema", "Físico")["SKU"]) == ["P2"]


def test_v32_attributes_ignored_missing_conflict_and_unknown():
    at = detail(case("62-lote-ignorado"))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    assert "No aplica" in list(rec["Lote exigido"])
    assert rec.set_index("SKU")[["Lote", "Lote sistema", "Lote físico"]].to_dict("index") == {
        "P001": {"Lote": "", "Lote sistema": "", "Lote físico": "L01"},
        "P002": {"Lote": "", "Lote sistema": "L77", "Lote físico": ""},
    }
    assert any("Lote ignorado" in df["Motivo"].tolist() for df in displayed_tables(at) if "Motivo" in df)

    at = detail(case("60-lote-ausente-en-sistema"))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    assert "Falta" in list(rec["Lote exigido"])
    assert any("Lote ausente en el sistema" in df["Motivo"].tolist() for df in displayed_tables(at) if "Motivo" in df)

    at = detail(case("64-configuracion-contradictoria"))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    assert "En conflicto" in list(rec["Lote exigido"])
    assert any("Configuración contradictoria" in df["Motivo"].tolist() for df in displayed_tables(at) if "Motivo" in df)

    at = detail(case("65-configuracion-invalida"))
    assert any("Configuración inválida" in df["Motivo"].tolist() for df in displayed_tables(at) if "Motivo" in df)

    at = detail(case("66-hallazgo-sin-configuracion"))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    assert any("Lote" in x for x in rec["Atributos no determinados"])
    assert any("Vencimiento" in x for x in rec["Atributos no determinados"])

    system = SYSTEM.decode().replace("unit_cost\n", "unit_cost,requires_expiry,expiry_date\n").replace(f"{DATE},2\n", f"{DATE},2,si,2027-01-01\n").encode()
    physical = COUNT.decode().replace("count_date\n", "count_date,expiry_date\n").replace(f"{DATE}\n", f"{DATE},\n").encode()
    at = detail(own(start(), system=system, physical=physical))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    assert list(rec["Vencimiento exigido"]) == ["Falta"]


def test_v32_filters_leave_all_downloads_and_group_stats_unchanged():
    from inventory_accuracy.ui import detalle
    from inventory_accuracy import export
    at = detail(start())
    before = metric_values(at)
    stats = dataframe(at, "Inventarista", "Registros contados", "IRA observado").to_dict("records")
    result = analyze(*(BENCHMARK / "demo-v3.2" / name for name in ("plan.csv", "sistema.csv", "conteo.csv")))
    exporters = ["reconciliation_csv", "summary_csv", "quarantine_csv", "invalid_costs_csv", "inventaristas_csv"]
    from contextlib import ExitStack
    with ExitStack() as stack:
        seen = {name: stack.enter_context(patch.object(detalle, name, wraps=getattr(export, name))) for name in exporters}
        at.multiselect(key="filter_counter_id").set_value(["INV-01"]).run()
    assert not at.exception
    assert metric_values(at) == before
    assert dataframe(at, "Inventarista", "Registros contados", "IRA observado").to_dict("records") == stats
    assert len(dataframe(at, "SKU", "Sistema", "Físico")) < 208
    for name, spy in seen.items():
        assert spy.called
        assert getattr(export, name)(spy.call_args.args[0]) == getattr(export, name)(result)
    html = "\n".join(e.proto.body for e in at.get("html"))
    assert 'data-iam-table="stats_counter_id"' in html


def test_v32_outside_plan_identity_visible_not_in_group():
    physical = COUNT + f"W,B,0007,L,UN,1,{DATE}\n".encode()
    physical = with_identities(physical, ["counter_id", "team_id"], [["IN", "TEAM"], ["OUT", "OTHER"]])
    at = detail(own(start(), physical=physical))
    outside = dataframe(at, "Fecha de conteo", "Inventarista", "Equipo")
    assert list(outside["Inventarista"]) == ["OUT"]
    assert list(outside["Equipo"]) == ["OTHER"]
    assert list(dataframe(at, "Inventarista", "Registros contados", "IRA observado")["Inventarista"]) == ["IN"]
    assert list(dataframe(at, "Equipo", "Registros contados", "IRA observado")["Equipo"]) == ["TEAM"]


def test_das07_case60_known_count_lot_is_not_missing():
    at = detail(case("60-lote-ausente-en-sistema"))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    rows = rec[rec["SKU"] == "P001"].set_index("Lote")
    assert rows.loc["", "Lote exigido"] == "Falta"
    assert rows.loc["L01", "Lote exigido"] == "Sí"
    assert rows.loc["L01", "Estado"] == "En cuarentena"


def test_das07_case70_another_known_lot_is_not_missing():
    at = detail(case("70-registro-sin-lote-confirmado"))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    rows = rec[rec["SKU"] == "P001"].set_index("Lote")
    assert rows.loc["", "Lote exigido"] == "Falta"
    assert rows.loc["L08", "Lote exigido"] == "Sí"
    assert rows.loc["L05", "Lote exigido"] == "Sí"
    assert rows.loc["L05", "Estado"] == "En cuarentena"


def test_das08_both_required_attributes_missing_even_without_expiry_quarantine():
    system = (f"warehouse,location,sku,lot,uom,system_qty,snapshot_date,requires_lot,requires_expiry,expiry_date\n"
              f"W,A,P1,,UN,10,{DATE},si,si,\n").encode()
    physical = (f"warehouse,location,sku,lot,uom,counted_qty,count_date,expiry_date\n"
                f"W,A,P1,,UN,0,{DATE},\n").encode()
    result = analyze(PLAN, system, physical)
    # Expiry comparison is not required for a zero count, but the system's
    # nonzero row still lacks both required attributes in the display.
    assert not any(q.columna == "expiry_date" for q in result.quarantine)
    at = detail(own(start(), system=system, physical=physical))
    rec = dataframe(at, "SKU", "Sistema", "Físico")
    assert rec[["Lote exigido", "Vencimiento exigido"]].values.tolist() == [["Falta", "Falta"]]


def test_das08_missing_attribute_requires_owned_row_with_valid_nonzero_quantity():
    system = (f"warehouse,location,sku,lot,uom,system_qty,snapshot_date,requires_lot,requires_expiry,expiry_date\n"
              f"W,A,ZERO,,UN,0,{DATE},si,si,\n"
              f"W,A,INVALID,,UN,abc,{DATE},si,si,\n"
              f"W,A,NEGATIVE,,UN,-1,{DATE},si,si,\n"
              f"W,A,UNCOUNTED,L01,UN,10,{DATE},si,si,2027-01-01\n"
              f"W,A,INVALIDDATE,L02,UN,10,{DATE},si,si,2027-02-30\n"
              f"W,A,MIXED,,UN,0,{DATE},si,si,\n").encode()
    physical = (f"warehouse,location,sku,lot,uom,counted_qty,count_date,expiry_date\n"
                f"W,A,ZERO,,UN,0,{DATE},\n"
                f"W,A,INVALID,,UN,abc,{DATE},\n"
                f"W,A,NEGATIVE,,UN,0,{DATE},\n"
                f"W,A,INVALIDDATE,L02,UN,10,{DATE},2027-01-01\n"
                f"W,A,MIXED,,UN,3,{DATE},\n").encode()
    at = detail(own(start(), system=system, physical=physical))
    rec = dataframe(at, "SKU", "Sistema", "Físico").set_index("SKU")
    assert rec[["Lote exigido", "Vencimiento exigido"]].values.tolist() == [
        ["Sí", "Sí"],       # INVALID: invalid quantities are not evidence of a missing attribute
        ["Sí", "Sí"],       # INVALIDDATE: invalid is not empty
        ["Falta", "Falta"], # MIXED: the count's valid nonzero row lacks the attributes
        ["Falta", "Falta"], # NEGATIVE: a valid negative system balance is nonzero
        ["Sí", "Sí"],       # UNCOUNTED: absence of a count line is not an absent attribute
        ["Sí", "Sí"],       # ZERO: neither line has nonzero quantity
    ]


def test_web_demo_configuration_and_privacy_notice():
    import tomllib
    config = tomllib.loads((APP.parent / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    # A loopback address in the config could make the hosted demo unreachable.
    assert "address" not in config["server"]
    assert config["server"]["maxUploadSize"] == 5
    requirements = (APP.parent / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert "-e ." in requirements  # without the package, app.py cannot import the engine
    at = start()
    assert not any("confidencial" in w.value for w in at.sidebar.warning)
    at.radio(key="source").set_value("Archivos propios").run()
    assert any("No subas información confidencial" in w.value and "Estados Unidos" in w.value for w in at.sidebar.warning)
    assert not any("local" in c.value for c in at.caption)


def test_upload_over_5_mb_is_rejected():
    at = own(start(), physical=COUNT + b"\n" * (5 * 1024 * 1024))
    assert any("máximo de 5 MB" in e.value for e in at.error)
    assert not at.metric
