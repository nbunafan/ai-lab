"""Build the portable, single-file portfolio using the standard library and Vite output."""
from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict
from hashlib import sha256
from math import sin, cos
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "showcase"
TRAVEL = ROOT / "projects" / "travel"
sys.path.insert(0, str(ROOT))

from studio.waypoint.catalog import INDEX, GATE, at
from studio.waypoint.solver import Limits, solve


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def inline_json(obj) -> str:
    # JSON is inert data inside a script element. Never close that element from the data.
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")


def travel_page() -> str:
    dist = TRAVEL / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Run npm ci and npm run build in projects/travel first.")
    shell = read(dist / "index.html")
    js, = (dist / "assets").glob("*.js")
    css, = (dist / "assets").glob("*.css")
    script, styles = read(js), read(css)
    assert "</script" not in script.lower() and "</style" not in styles.lower()
    shell, count = re.subn(r'<script type="module"[^<]+</script>', "", shell)
    assert count == 1
    shell, count = re.subn(r'<link rel="stylesheet"[^>]*>', lambda _: "<style>"+styles+"</style>", shell)
    assert count == 1
    names = ("vue", "three", "@vue/reactivity", "@vue/shared", "@vue/runtime-dom", "@vue/runtime-core")
    licenses = [name+"\n"+read(TRAVEL / "node_modules" / name / "LICENSE") for name in names]
    body = '<script type="module">'+script+'</script>\n<!--\n'
    body += "\n".join(licenses).replace("--", "- -")+"\n-->\n</body>"
    return shell.replace("</body>", body)


def variations(scenario: dict) -> dict:
    """Replay one captured request, varying only the ticket budget."""
    p = scenario["limits"]
    scores = scenario["scores"]
    assert p["start"] == "09:30" and p["minutes"] == 270
    assert set(scores) == set(INDEX)
    routes, thresholds, entries = [], [], []
    floor = sum(INDEX[k].price for k in p["required"])
    for budget in range(181):
        bounds = Limits(at(p["start"]), p["minutes"], budget, p["pace"], p["indoor"],
                        tuple(p["required"]), tuple(p["excluded"]))
        plan = solve(bounds, scores)
        if budget == p["budget"]:
            assert plan == scenario["expected"], "The default route differs from the recorded response."
        # The required sites are mutually reachable within all three time windows.
        assert plan["ok"] == (budget >= floor)
        if not plan["ok"]:
            result = {"ok": False}
            assert str(floor - budget)+"元" in plan["reason"]
        else:
            result = {k: v for k, v in plan.items() if k != "states"}
            assert result["price"] <= budget and result["total"] <= p["minutes"]
            assert set(p["required"]) <= {s["id"] for s in result["stops"]}
        if not routes or routes[-1] != result:
            thresholds.append(budget)
            routes.append(result)
        entries.append(len(routes)-1)
    return dict(query=scenario["query"], budget=p["budget"], indoor=p["indoor"], required=p["required"],
                indexes=entries, routes=routes, floor=floor, scores=scores, thresholds=thresholds)


def district() -> str:
    """Resolve the Vue base map's two loops without shipping another Vue runtime."""
    source = read(ROOT / "studio/ui/src/DistrictMap.vue")
    blocks = json.loads(source.split("const blocks=")[1].split("</script>")[0].strip())
    tiles = "".join(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="1.8"/>' for x,y,w,h in blocks)
    trees = []
    for i in range(1,55):
        x = 119+i*.77 if i%2 else 2+i*.42
        y = 92+sin(i*5.3)*7 if i%2 else 70+cos(i*3.5)*7
        trees.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{.5+i%4*.25:.2f}"/>')
    start = '<rect x="-3"'
    svg = start + source.split(start)[1].split('    <template v-if="path.length">')[0]
    svg = re.sub('<rect v-for=.*?/>', tiles, svg)
    svg = re.sub('<circle v-for=.*?/>', "".join(trees), svg)
    assert "v-for" not in svg and "<template" not in svg
    return svg


def build() -> str:
    scenarios = json.loads(read(SOURCE / "scenarios.json"))
    assert [row["limits"]["budget"] for row in scenarios] == [120, 50, 30]
    cases = [variations(s) for s in scenarios]
    sites = {x.id: asdict(x) for x in [*INDEX.values(), GATE]}
    pages = dict(desk=read(ROOT / "ticketdesk.html"), vision=read(ROOT / "demo.html"), campus=travel_page())
    assets = {"CSS": read(SOURCE / "styles.css"), "JS": read(SOURCE / "view.js"), "MAP": district(),
              "PAYLOAD": inline_json(dict(cases=cases, sites=sites)), "PAGES": inline_json(pages)}
    output = read(SOURCE / "index.template.html")
    for key, content in assets.items():
        marker = "@@"+key+"@@"
        assert output.count(marker) == 1, marker
        output = output.replace(marker, content)
    return output


def main():
    if not __debug__:
        raise SystemExit("Run with Python assertions enabled.")
    dest = ROOT / "dist"
    dest.mkdir(exist_ok=True)
    page = dest / "AI-Lab.html"
    bundle = dest / "AI-Lab-Showcase.zip"
    payload = build().encode()
    page.write_bytes(payload)
    info = ZipInfo(page.name, (2026, 12, 19, 0, 0, 0))
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    with ZipFile(bundle, "w") as output:
        output.writestr(info, payload, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(bundle) as archive:
        assert archive.namelist() == [page.name]
        assert archive.read(page.name) == payload
    for path in (page, bundle):
        print(path.name, path.stat().st_size, sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    main()
