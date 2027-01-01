"""Render the simulated demo in an isolated headless CI browser and save screenshots.

The Chrome executable comes from the runner image; no runtime package is added.
The application and debugger are bound to loopback only. No proprietary input
files are uploaded, logged, or read by this script.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]


def wait_http(url: str, proc: subprocess.Popen, timeout=30) -> bytes:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Process exited before {url} was ready (status {proc.returncode})")
        try:
            with urlopen(url, timeout=1) as response:
                return response.read()
        except OSError:
            time.sleep(0.25)
    raise RuntimeError(f"Timeout waiting for {url}")


def stop(proc: subprocess.Popen | None) -> None:
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def capture(output: Path) -> None:
    binary = os.environ.get("CHROME_BIN") or next((p for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser") if (p := shutil.which(n))), None)
    if not binary:
        raise RuntimeError("Chrome/Chromium is not available on the runner")
    output.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"), STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    server = browser = None
    with tempfile.TemporaryDirectory(prefix="iam-qa-") as directory:
        temp = Path(directory)
        with (temp / "streamlit.log").open("w", encoding="utf-8") as streamlit_log, (temp / "browser.log").open("w", encoding="utf-8") as browser_log:
            try:
                server = subprocess.Popen([sys.executable, "-m", "streamlit", "run", "app.py", "--server.port=8765", "--server.headless=true", "--server.address=127.0.0.1"], cwd=ROOT, env=env, stdout=streamlit_log, stderr=subprocess.STDOUT)
                wait_http("http://127.0.0.1:8765/_stcore/health", server)
                profile = temp / "chrome-profile"
                browser = subprocess.Popen([binary, "--headless=new", "--disable-gpu", "--disable-dev-shm-usage", "--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--hide-scrollbars", "--remote-debugging-address=127.0.0.1", "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank"], stdout=browser_log, stderr=subprocess.STDOUT)
                deadline = time.monotonic() + 25
                active = profile / "DevToolsActivePort"
                while not active.exists() and time.monotonic() < deadline and browser.poll() is None:
                    time.sleep(0.25)
                if not active.exists():
                    raise RuntimeError("Headless Chrome did not open its local debugger")
                port = active.read_text().splitlines()[0]
                tabs = json.loads(wait_http(f"http://127.0.0.1:{port}/json/list", browser))
                target = next(t for t in tabs if t["type"] == "page")
                with connect(target["webSocketDebuggerUrl"], max_size=16_000_000) as ws:
                    message_id = 0
                    def cdp(method, params=None):
                        nonlocal message_id
                        message_id += 1
                        ws.send(json.dumps({"id": message_id, "method": method, "params": params or {}}))
                        while True:
                            reply = json.loads(ws.recv(timeout=35))
                            if reply.get("id") == message_id:
                                if "error" in reply:
                                    raise RuntimeError(reply["error"])
                                return reply.get("result", {})
                    cdp("Page.enable")
                    cdp("Runtime.enable")
                    for name, query, marker, height in (("ejecutiva", "", "Dónde investigar primero", 2700),
                                                         ("detalle", "?vista=detalle", "Descargas completas", 1700)):
                        cdp("Emulation.setDeviceMetricsOverride", {"width": 1580, "height": height, "deviceScaleFactor": 1, "mobile": False})
                        cdp("Page.navigate", {"url": f"http://127.0.0.1:8765/{query}"})
                        deadline = time.monotonic() + 60
                        expression = f'document.body && document.body.innerText.includes({json.dumps(marker)}) && document.body.innerText.includes("84,8%")'
                        while time.monotonic() < deadline:
                            try:
                                ready = cdp("Runtime.evaluate", {"expression": expression, "returnByValue": True}).get("result", {}).get("value")
                            except RuntimeError:
                                # Chrome can replace its execution context during navigation.
                                ready = False
                            if ready:
                                break
                            time.sleep(0.3)
                        else:
                            raise RuntimeError(f"Real demo did not render for {name}")
                        time.sleep(1)
                        # DAS-03/04: validate browser DOM, not only Python config.
                        checks = cdp("Runtime.evaluate", {"expression": """({
                            tables: document.querySelectorAll('.iam-table table').length,
                            grids: document.querySelectorAll('[data-testid="stDataFrame"]').length,
                            deploy: [...document.querySelectorAll('button')].some(b =>
                                /^deploy$/i.test(b.textContent.trim()) ||
                                /^deploy$/i.test(b.getAttribute('aria-label') || '')) ||
                                !!document.querySelector('[data-testid="stAppDeployButton"]')
                        })""", "returnByValue": True}).get("result", {}).get("value", {})
                        if not checks.get("tables") or checks.get("grids") or checks.get("deploy"):
                            raise RuntimeError(f"Read-only tables / Deploy check failed: {checks}")
                        print(f"Browser checks {name}: {checks}", flush=True)
                        # DAS-06: measure the rendered wrappers and their last rows.
                        # A later table must never change an earlier table's max-height.
                        layout = cdp("Runtime.evaluate", {"expression": """({
                            tables: Object.fromEntries([...document.querySelectorAll('.iam-table[data-iam-table]')].map(wrapper => {
                                const rows = [...wrapper.querySelectorAll('tbody > tr')];
                                const last = rows.at(-1)?.getBoundingClientRect();
                                const outer = wrapper.getBoundingClientRect();
                                return [wrapper.dataset.iamTable, {
                                    rows: rows.length, maxHeight: getComputedStyle(wrapper).maxHeight,
                                    clientHeight: wrapper.clientHeight, scrollHeight: wrapper.scrollHeight,
                                    clientWidth: wrapper.clientWidth, scrollWidth: wrapper.scrollWidth,
                                    lastRowFits: !!last && last.bottom <= outer.bottom + 1 && last.height > 0
                                }];
                            })),
                            sort: document.body.innerText.includes('Ordenar por'),
                            descending: document.body.innerText.includes('Descendente')
                        })""", "returnByValue": True}).get("result", {}).get("value", {})
                        tables = layout.get("tables", {})
                        if name == "ejecutiva":
                            if layout.get("sort") or layout.get("descending"):
                                raise RuntimeError("Executive view must not contain sorting controls")
                            for key, expected_rows in (("state_counts", 7), ("rank_sku", 5),
                                                       ("rank_position", 5), ("priority_queue", 10)):
                                item = tables.get(key, {})
                                if (item.get("rows") != expected_rows or item.get("maxHeight") != "none"
                                        or item["scrollHeight"] > item["clientHeight"] + 1
                                        or item["scrollWidth"] > item["clientWidth"] + 1
                                        or not item["lastRowFits"]):
                                    raise RuntimeError(f"Executive table {key} is incomplete or scrolls: {item}")
                            if tables.get("other_exceptions", {}).get("maxHeight") != "190px":
                                raise RuntimeError(f"Other exceptions height changed: {tables}")
                        else:
                            if not layout.get("sort") or not layout.get("descending"):
                                raise RuntimeError("Operational view must contain sorting controls")
                            for key, expected_height in (("reconciliation", "390px"), ("positions", "350px"),
                                                         ("compensations", "360px"), ("quarantine", "360px"),
                                                         ("invalid_costs", "360px"), ("outside_plan", "360px"),
                                                         ("warnings", "360px")):
                                if tables.get(key, {}).get("maxHeight") != expected_height:
                                    raise RuntimeError(f"Operational table {key} height changed: {tables.get(key)}")
                            rec = tables["reconciliation"]
                            if rec["rows"] != 208 or rec["scrollHeight"] <= rec["clientHeight"]:
                                raise RuntimeError(f"Operational table lost its independent scroll: {rec}")
                        print(f"Browser layout {name}: {layout}", flush=True)
                        screenshot = cdp("Page.captureScreenshot", {"format": "png", "fromSurface": True})
                        destination = output / (name + ".png")
                        destination.write_bytes(base64.b64decode(screenshot["data"]))
                        print(f"Captured {name}: {destination.stat().st_size} bytes", flush=True)
                        if name == "ejecutiva":
                            amounts = cdp("Runtime.evaluate", {"expression": """({
                                quantity: document.querySelector('[data-iam-table="quantity_differences"]').innerText,
                                value: document.querySelector('[data-iam-table="value_differences"]').innerText
                            })""", "returnByValue": True}).get("result", {}).get("value", {})
                            if not all(x in amounts.get("quantity", "") for x in ("263", "-327", "-64", "590")):
                                raise RuntimeError(f"Physical magnitudes not visible: {amounts}")
                            if not all(x in amounts.get("value", "") for x in ("4.028,30", "-5.069,04", "-1.040,74", "9.097,34", "USD")):
                                raise RuntimeError(f"Monetary magnitudes not visible: {amounts}")
                        else:
                            # Activate the real tab, not a mock or hidden DOM.
                            clicked = cdp("Runtime.evaluate", {"expression": """(() => {
                                const tab = [...document.querySelectorAll('[role="tab"]')].find(t =>
                                    t.textContent.trim() === "Inventaristas y equipos");
                                if (!tab) return false;
                                tab.click();
                                return true;
                            })()""", "returnByValue": True}).get("result", {}).get("value")
                            if not clicked:
                                raise RuntimeError("Inventaristas y equipos tab not found")
                            deadline = time.monotonic() + 20
                            while time.monotonic() < deadline:
                                stats = cdp("Runtime.evaluate", {"expression": """(() => {
                                    const person = document.querySelector('[data-iam-table="stats_counter_id"]');
                                    const team = document.querySelector('[data-iam-table="stats_team_id"]');
                                    if (!person?.getBoundingClientRect().height || !team?.getBoundingClientRect().height)
                                        return null;
                                    return {
                                        people: person.querySelectorAll('tbody tr').length,
                                        teams: team.querySelectorAll('tbody tr').length,
                                        text: person.innerText + team.innerText,
                                        sort: person.closest('[role="tabpanel"]')?.innerText.includes("Ordenar por")
                                    };
                                })()""", "returnByValue": True}).get("result", {}).get("value")
                                if stats:
                                    break
                                time.sleep(0.25)
                            if (not stats or stats["people"] != 5 or stats["teams"] != 3 or stats.get("sort")
                                    or not all(x in stats["text"] for x in ("INV-01", "EQ-A", "71,1%", "83,3%", "Sin identificar"))):
                                raise RuntimeError(f"Inventaristas analysis not visible or reordered: {stats}")
                            cdp("Runtime.evaluate", {"expression": """[...document.querySelectorAll('h2,h3')].find(
                                h => h.textContent.includes("Seguimiento y calidad del conteo"))?.scrollIntoView({block:"start"})"""})
                            time.sleep(0.5)
                            screenshot = cdp("Page.captureScreenshot", {"format": "png", "fromSurface": True})
                            destination = output / "inventaristas.png"
                            destination.write_bytes(base64.b64decode(screenshot["data"]))
                            print(f"Captured inventaristas: {destination.stat().st_size} bytes", flush=True)
                    # WEB-04: on a phone the sidebar must start closed and leave the KPIs visible.
                    cdp("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 2, "mobile": True})
                    cdp("Page.navigate", {"url": "http://127.0.0.1:8765/"})
                    deadline = time.monotonic() + 30
                    phone = None
                    while time.monotonic() < deadline:
                        try:
                            phone = cdp("Runtime.evaluate", {"expression": """(() => {
                                const kpi = document.querySelector('[data-testid="stMetricValue"]');
                                if (innerWidth !== 390 || !kpi || !kpi.textContent.includes("84,8%")) return null;
                                kpi.scrollIntoView({block: "center"});
                                const box = kpi.getBoundingClientRect();
                                const top = document.elementFromPoint(box.left + 10, box.top + box.height / 2);
                                return {visible: !!top && (kpi.contains(top) || top.contains(kpi)),
                                        overflow: document.documentElement.scrollWidth > innerWidth};
                            })()""", "returnByValue": True}).get("result", {}).get("value")
                        except RuntimeError:
                            phone = None
                        if phone and phone["visible"]:
                            break
                        time.sleep(0.5)
                    if not phone or not phone["visible"] or phone["overflow"]:
                        raise RuntimeError(f"Sidebar covers the KPIs or the page overflows on a phone: {phone}")
                    print(f"Browser checks telefono: {phone}", flush=True)
                    screenshot = cdp("Page.captureScreenshot", {"format": "png", "fromSurface": True})
                    (output / "telefono.png").write_bytes(base64.b64decode(screenshot["data"]))
            except Exception:
                streamlit_log.flush()
                browser_log.flush()
                print((temp / "streamlit.log").read_text(errors="replace")[-3000:])
                print((temp / "browser.log").read_text(errors="replace")[-3000:])
                raise
            finally:
                stop(browser)
                stop(server)


if __name__ == "__main__":
    capture(Path(sys.argv[1] if len(sys.argv) > 1 else "capturas"))
