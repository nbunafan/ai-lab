"""Produce the standalone HTML snapshot with no remote scripts or image requests."""
from base64 import b64encode
from itertools import permutations
import json
from pathlib import Path
from reviewlab.metrics import Benchmark, ROOT


def build():
    data = Benchmark()
    web = ROOT / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    icon = "data:image/svg+xml;base64," + b64encode((web / "favicon.svg").read_bytes()).decode()
    html = html.replace("favicon.svg", icon)
    html = html.replace('<link rel="stylesheet" href="style.css">',
                        "<style>" + (web / "style.css").read_text(encoding="utf-8") + "</style>")
    pairs = {f"{a}:{b}": data.compare(a, b) for a, b in permutations(data.models, 2)}
    payload = json.dumps({"info": data.info, "comparisons": pairs}, ensure_ascii=False, separators=(",", ":"))
    payload = payload.replace("<", r"\u003c")
    js = (web / "app.js").read_text(encoding="utf-8")
    return html.replace('<script src="app.js"></script>',
                        '<script type="application/json" id="snapshots">' + payload + "</script>\n<script>" + js + "</script>")


if __name__ == "__main__":
    (ROOT / "demo.html").write_text(build(), encoding="utf-8", newline="\n")
