"""Generate a frozen-policy experiment. Use --freeze before --evaluate."""
from dataclasses import asdict, replace
from pathlib import Path
from collections import Counter
import argparse
import csv
import hashlib
import json
import re

from .desk.engine import Desk, Gate, cases, redact
from .desk.knowledge import BY_ID, VERSION
from .models_engine import LocalModels
from .review_policy import (SCORES, GAPS, GROUPS, METHODS, choose, decide, summarize,
                            validate_settings, acceptance)

ROOT = Path(__file__).resolve().parent
LABELS = ROOT / "desk" / "review60.tsv"
FROZEN = ROOT / "reports" / "review-policy.json"
REPORT = ROOT / "reports" / "review60.json"
PIN = "0245506d5ba3fe58fdc197f53ef1ba88028fb6fe173316ed29e70f014e777ca8"


def save(path, value):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", "utf8", newline="\n")


def digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def snapshot(desk, ident, kind, text, expected):
    result = desk.search(redact(text))
    guards = Desk.check(result, Gate(-1., -1., -1.))
    manual = expected == "OUT" or BY_ID[expected].manual
    return {
        "id": ident, "kind": kind, "text": text, "expected": expected, "manual": manual,
        "team": result["group"], "top": result["top"], "gap": result["gap"], "guards": guards,
        "original": Desk.check(result, desk.gate),
        "no_gap": Desk.check(result, replace(desk.gate, gap=0.)),
    }


def freeze(desk):
    rows = [snapshot(desk, f"V{i:02}", "validation", text, card)
            for i, (text, card) in enumerate(cases("validation"), 1)]
    inputs = ["desk/train.tsv", "desk/validation.tsv", "desk/engine.py",
              "desk/knowledge.py", "review_policy.py"]
    return dict(version=VERSION, signatures={name: digest(ROOT/name) for name in inputs},
                labels_sha256=PIN, original=asdict(desk.gate), single=choose(rows, False),
                dual=choose(rows, True), scores=SCORES, gaps=GAPS, penalty=5)


def holdout():
    if digest(LABELS) != PIN:
        raise ValueError("Label file has changed. Start a new study rather than overwriting this one.")

    def normalized(text):
        return re.sub(r"[\W_]+", "", text.casefold())

    seen = {normalized(t) for split in ("train", "validation", "test") for t, _ in cases(split)}
    with LABELS.open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    assert Counter(r["kind"] for r in rows) == {k: 20 for k in GROUPS}
    assert len({r["id"] for r in rows}) == 60
    for r in rows:
        key = normalized(r["text"])
        assert key and key not in seen
        seen.add(key)
        assert (r["kind"] == "outside") == (r["card"] == "OUT")
        manual = r["card"] == "OUT" or BY_ID[r["card"]].manual
        assert r["manual"] == str(int(manual))
    return rows


def evaluate(desk, spec):
    # The policy file and all score thresholds are fixed before reading the new labels.
    rows = []
    for label in holdout():
        row = snapshot(desk, label["id"], label["kind"], label["text"], label["card"])
        for key in ("single", "dual"):
            limits = spec[key]
            row[key] = decide(row, limits["minimum"], limits["gap"])
        rows.append(row)
    methods = {}
    for name in METHODS:
        total = summarize(rows, [row[name] for row in rows])
        groups = {}
        for kind in GROUPS:
            sub = [r for r in rows if r["kind"] == kind]
            groups[kind] = summarize(sub, [r[name] for r in sub])
        methods[name] = dict(total=total, by_kind=groups)
    for result in methods.values():
        result["goals"] = acceptance(result["total"], methods["original"]["total"])
    val = [snapshot(desk, f"V{i:02}", "validation", text, card)
           for i, (text, card) in enumerate(cases("validation"), 1)]
    grid = [validate_settings(val, s, g) for s in SCORES for g in GAPS]
    known = [r for r in rows if r["expected"] != "OUT"]
    counts = dict(known=len(known), top1=sum(r["expected"] == r["top"][0]["id"] for r in known),
                  top3=sum(r["expected"] in {hit["id"] for hit in r["top"]} for r in known))
    return dict(spec=spec, retrieval=counts, methods=methods, rows=rows, validation=val, grid=grid,
                titles={k: v.title for k,v in BY_ID.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    models = LocalModels(use_llm=False)
    if models.encoder is None:
        raise RuntimeError("This experiment requires the pinned local BGE encoder.")
    try:
        desk = Desk(models)
        spec = freeze(desk)
        if args.freeze:
            save(FROZEN, spec)
            print("Validation-only thresholds written")
            for method in ("original", "single", "dual"):
                print(method, spec[method])
        else:
            stored = json.loads(FROZEN.read_text("utf8"))
            if json.loads(json.dumps(spec)) != stored:
                raise ValueError("Inputs or validation thresholds differ from the frozen configuration.")
            result = evaluate(desk, stored)
            save(REPORT, result)
            print("Frozen retrieval", result["retrieval"])
            for method, record in result["methods"].items():
                print(method, record["total"])
    finally:
        models.close()


if __name__ == "__main__":
    main()
