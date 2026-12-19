"""Collapse matched prediction arrays to pairwise counts without sample identifiers."""
import argparse
import csv
import json
from itertools import combinations
from pathlib import Path

import numpy as np

MODELS = {
    "lgb": ("LightGBM", "lightgbm"),
    "vote": ("RF + MLP", "random_forest_mlp"),
    "rf": ("Random Forest", "random_forest"),
    "mlp": ("MLP", "mlp"),
    "extra": ("Extra Trees", "extra_trees"),
    "gb_rf": ("LightGBM + RF", "lightgbm_random_forest"),
}
CLASSES = ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"]


def check_prediction(p, y, title):
    if p.shape != (len(y), 7) or not np.isfinite(p).all() or (p < 0).any():
        raise ValueError(f"{title}: expected finite, nonnegative N x 7 predictions")
    if not np.allclose(p.sum(axis=1), 1, atol=1e-5):
        raise ValueError(f"{title}: probabilities must sum to one")
    return p.argmax(axis=1)


def aggregate(labels, results, torch_result, failed):
    if failed < 0:
        raise ValueError("failed must be nonnegative")
    with np.load(labels, allow_pickle=False) as cache:
        y = cache["y"]
    if y.ndim != 1 or y.dtype.kind not in "iu" or set(y) != set(range(7)):
        raise ValueError("Expected seven labels encoded as integers 0..6")
    y = y.astype(np.int64)
    pred = {}
    names = {key: row[0] for key, row in MODELS.items()}
    for key, (name, file) in MODELS.items():
        probs = np.load(results / (file + "_probabilities.npy"), allow_pickle=False)
        pred[key] = check_prediction(probs, y, name)
        matrix = np.bincount(7 * y + pred[key], minlength=49).reshape(7, 7)
        with (results / (file + "_confusion_matrix.csv")).open(encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        if rows[0][1:] != CLASSES or [r[0] for r in rows[1:]] != CLASSES:
            raise ValueError(f"{key}: inconsistent class order")
        if not np.array_equal(matrix, np.asarray([r[1:] for r in rows[1:]], dtype=int)):
            raise ValueError(f"{key}: confusion matrix mismatch; check row alignment")
    if torch_result:
        names["pytorch"] = "PyTorch MLP × 3"
        pred["pytorch"] = check_prediction(np.load(torch_result, allow_pickle=False), y, "pytorch")
    pairs = {}
    for a, b in combinations(pred, 2):
        # Index ((label * 7) + A) * 7 + B retains exactly the counts needed for pairing.
        pairs[a + ":" + b] = np.bincount(49 * y + 7 * pred[a] + pred[b], minlength=343).tolist()
    return {"format": 1, "labels": CLASSES, "valid": len(y), "failed": failed,
            "models": names, "pairs": pairs}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--labels", required=True, type=Path, help="Test NPZ containing integer y")
    ap.add_argument("--results", required=True, type=Path, help="Aligned NPY files and CSV matrices")
    ap.add_argument("--torch-result", type=Path)
    ap.add_argument("--failed", type=int, required=True)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    data = aggregate(args.labels, args.results, args.torch_result, args.failed)
    args.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{len(data['models'])} models, {len(data['pairs'])} comparisons, {data['valid']} rows")
