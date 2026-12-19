"""Produce a read-only local copy with the same decision data and UI as the server."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
folder = root / "studio" / "study"
page = (folder / "index.html").read_text("utf8")
css = (folder / "study.css").read_text("utf8")
js = (folder / "study.js").read_text("utf8")
results = json.loads((root / "studio/reports/review60.json").read_text("utf8"))
data = json.dumps(results, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
assert "</script" not in js and "</style" not in css
page = (page.replace('<link rel="stylesheet" href="study.css">', "<style>" + css + "</style>")
        .replace("<!-- snapshot -->", '<script type="application/json" id="snapshot">' + data + '</script>')
        .replace('<script src="study.js"></script>', '<script>' + js + '</script>')
        .replace('<a id="back" href="/#/desk">回到工单台</a>', '<span id="back" hidden></span>'))
(root / "ticketdesk.html").write_text(page, encoding="utf8", newline="\n")
