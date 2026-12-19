"""The HTTP API, offline report and MCP tools all use this calculation."""
import json
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def scores(cm):
    size = len(cm)
    total = sum(map(sum, cm))
    hit = sum(cm[i][i] for i in range(size))
    f1 = [2 * cm[i][i] / max(sum(cm[i]) + sum(row[i] for row in cm), 1)
          for i in range(size)]
    return {"accuracy": hit / total, "macro_f1": sum(f1) / size, "correct": hit,
            "matrix": cm, "class_f1": f1}


class Benchmark:
    def __init__(self, source=ROOT / "data" / "benchmark.json"):
        data = json.loads(Path(source).read_text(encoding="utf-8"))
        self.info = {k: data[k] for k in ("labels", "models", "valid", "failed")}
        self.models = data["models"]
        self.labels = data["labels"]
        self.pairs = data["pairs"]
        n = len(self.labels)
        expected = {f"{a}:{b}" for a, b in combinations(self.models, 2)}
        if (data["format"] != 1 or set(self.pairs) != expected or data["valid"] <= 0
                or data["failed"] < 0 or n != 7 or len(set(self.labels)) != n):
            raise ValueError("Invalid model inventory or sample counts")
        for counts in self.pairs.values():
            if (len(counts) != n**3 or any(type(v) is not int or v < 0 for v in counts)
                    or sum(counts) != data["valid"]):
                raise ValueError("Invalid paired counts")
        # Cross-check that each model has the same marginals across all pairs.
        self.metrics = {}
        for a, b in combinations(self.models, 2):
            pair = self.compare(a, b)
            for model, key in [(a, "before"), (b, "after")]:
                matrix = pair[key]
                if self.metrics.setdefault(model, matrix) != matrix:
                    raise ValueError(f"{model}: inconsistent marginal counts")

    def compare(self, a, b):
        if a not in self.models or b not in self.models or a == b:
            raise ValueError("Choose two distinct model IDs")
        key = f"{a}:{b}"
        reverse = key not in self.pairs
        cells = self.pairs[f"{b}:{a}" if reverse else key]
        n = len(self.labels)
        cm_a, cm_b, lost, fixed = ([[0] * n for _ in range(n)] for _ in range(4))
        for i, count in enumerate(cells):
            y, offset = divmod(i, n * n)
            left, right = divmod(offset, n)
            if reverse:
                left, right = right, left
            cm_a[y][left] += count
            cm_b[y][right] += count
            if left == y and right != y:
                lost[y][right] += count
            elif left != y and right == y:
                fixed[y][left] += count
        before, after = scores(cm_a), scores(cm_b)
        corrected, regressed = sum(map(sum, fixed)), sum(map(sum, lost))
        if corrected - regressed != after["correct"] - before["correct"]:
            raise ValueError("Unbalanced transitions")
        return {"base": a, "candidate": b, "before": before, "after": after,
                "lost": lost, "fixed": fixed, "regressed": regressed, "corrected": corrected,
                "net": corrected - regressed,
                "pp": 100 * (after["accuracy"] - before["accuracy"]),
                "f1_pp": 100 * (after["macro_f1"] - before["macro_f1"])}

    def top_errors(self, model, limit=5):
        if model not in self.metrics or type(limit) is not int or not 1 <= limit <= 42:
            raise ValueError("Unknown model or limit outside 1..42")
        cm = self.metrics[model]["matrix"]
        rows = [{"actual": self.labels[i], "predicted": self.labels[j], "count": count,
                 "share_of_actual": count / max(1, sum(row))}
                for i, row in enumerate(cm) for j, count in enumerate(row) if i != j and count]
        return sorted(rows, key=lambda row: -row["count"])[:limit]
