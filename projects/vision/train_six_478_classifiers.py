from __future__ import annotations

"""Train six principal methods on identical cached 478-point features.

LightGBM, Random Forest, ExtraTrees, and MLP are fitted independently. Two soft-voting
ensembles reuse their probabilities. Every stage is checkpointed, so interrupted runs resume
without retraining completed models or changing the held-out test set.
"""

import argparse
import csv
import json
import time
import warnings
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from lightgbm import LGBMClassifier
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from high_density_face_mesh import augment_pose


BASE_DIR = Path(__file__).resolve().parent
CACHE_DIR = BASE_DIR / "cache"
SUITE_DIR = BASE_DIR / "six_classifier_suite"
MODEL_DIR = SUITE_DIR / "models"
RESULT_DIR = SUITE_DIR / "results"
EMOTIONS = ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"]
SEED = 42
SINGLE_MODELS = ("lightgbm", "random_forest", "extra_trees", "mlp")
ENSEMBLES = ("lightgbm_random_forest", "random_forest_mlp")
ALL_MODELS = SINGLE_MODELS + ENSEMBLES


def load_data(pose_copies: int):
    """Load fixed caches and augment only the training keypoint clouds."""
    train = np.load(CACHE_DIR / "train_mesh478_all_42.npz", allow_pickle=False)
    test = np.load(CACHE_DIR / "test_mesh478_all_42.npz", allow_pickle=False)
    X_train = np.asarray(train["X"], dtype=np.float32)
    y_train = np.asarray(train["y"], dtype=np.int64)
    X_augmented, owners = augment_pose(X_train, pose_copies, SEED)
    return X_augmented, y_train[owners], np.asarray(test["X"], dtype=np.float32), np.asarray(test["y"], dtype=np.int64)


def build_model(name: str):
    """Construct one classifier configuration by stable command-line name."""
    if name == "lightgbm":
        return LGBMClassifier(
            objective="multiclass", n_estimators=360, learning_rate=0.04,
            num_leaves=31, min_child_samples=25, colsample_bytree=0.65,
            subsample=0.90, reg_lambda=1.0, n_jobs=-1, random_state=SEED,
            verbosity=-1,
        )
    if name == "random_forest":
        return RandomForestClassifier(
            n_estimators=360, max_features="sqrt", min_samples_leaf=2,
            class_weight="balanced_subsample", n_jobs=-1, random_state=SEED,
        )
    if name == "extra_trees":
        return ExtraTreesClassifier(
            n_estimators=420, max_features="sqrt", min_samples_leaf=2,
            class_weight="balanced", n_jobs=-1, random_state=SEED,
        )
    if name == "mlp":
        return make_pipeline(
            StandardScaler(),
            MLPClassifier(
                hidden_layer_sizes=(256, 128), activation="relu", alpha=0.001,
                batch_size=256, learning_rate_init=0.0007, max_iter=120,
                early_stopping=True, validation_fraction=0.12,
                n_iter_no_change=10, random_state=SEED, verbose=True,
            ),
        )
    raise ValueError(name)


def predict_proba_quiet(model, X):
    """Predict probabilities while hiding an irrelevant LightGBM warning."""
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="X does not have valid feature names")
        return model.predict_proba(X)


def save_evaluation(name: str, probabilities: np.ndarray, y_test: np.ndarray, training_seconds: float, model_path: Path, details: dict):
    """Persist metrics, report, confusion matrix, and reusable probabilities."""
    prediction = np.argmax(probabilities, axis=1)
    matrix = confusion_matrix(y_test, prediction, labels=range(len(EMOTIONS)))
    metrics = {
        "model": name,
        "input": "478 MediaPipe Face Mesh landmarks x 3 normalized coordinates",
        "accuracy": float(accuracy_score(y_test, prediction)),
        "macro_f1": float(f1_score(y_test, prediction, average="macro")),
        "training_seconds": training_seconds,
        "test_samples": int(len(y_test)),
        "model_path": str(model_path),
        **details,
    }
    (RESULT_DIR / f"{name}_metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (RESULT_DIR / f"{name}_classification_report.txt").write_text(
        classification_report(y_test, prediction, target_names=EMOTIONS, digits=4, zero_division=0),
        encoding="utf-8",
    )
    with (RESULT_DIR / f"{name}_confusion_matrix.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["true\\pred", *EMOTIONS])
        for emotion, row in zip(EMOTIONS, matrix):
            writer.writerow([emotion, *row.tolist()])
    np.save(RESULT_DIR / f"{name}_probabilities.npy", probabilities.astype(np.float32))
    print(f"COMPLETED {name}: accuracy={metrics['accuracy']:.4f}, macro_f1={metrics['macro_f1']:.4f}, train={training_seconds:.1f}s", flush=True)
    return metrics


def train_single(name, X_train, y_train, X_test, y_test, force):
    """Train one model or load its completed checkpoint when resuming."""
    model_path = MODEL_DIR / f"{name}_478.joblib"
    metric_path = RESULT_DIR / f"{name}_metrics.json"
    probability_path = RESULT_DIR / f"{name}_probabilities.npy"
    if model_path.exists() and metric_path.exists() and probability_path.exists() and not force:
        print(f"SKIP {name}: completed output already exists", flush=True)
        return joblib.load(model_path), np.load(probability_path), json.loads(metric_path.read_text(encoding="utf-8"))
    model = build_model(name)
    print(f"TRAINING {name} on {len(X_train)} samples x {X_train.shape[1]} features", flush=True)
    started = time.perf_counter()
    model.fit(X_train, y_train)
    elapsed = time.perf_counter() - started
    probabilities = predict_proba_quiet(model, X_test)
    joblib.dump(model, model_path, compress=3)
    metrics = save_evaluation(name, probabilities, y_test, elapsed, model_path, {"type": "single"})
    return model, probabilities, metrics


def train_blend(name, components, probabilities, y_test, force):
    """Create an equal-weight soft-voting model without fitting on test labels."""
    model_path = MODEL_DIR / f"{name}_478.joblib"
    metric_path = RESULT_DIR / f"{name}_metrics.json"
    if metric_path.exists() and not force:
        print(f"SKIP {name}: completed output already exists", flush=True)
        return json.loads(metric_path.read_text(encoding="utf-8"))
    # Equal soft voting is selected without looking at the test labels, avoiding test leakage.
    blended = np.mean(np.stack(probabilities), axis=0)
    bundle = {
        "type": "soft_voting_ensemble", "components": components,
        "component_model_paths": [str(MODEL_DIR / f"{component}_478.joblib") for component in components],
        "weights": [1.0 / len(components)] * len(components), "landmark_count": 478,
    }
    joblib.dump(bundle, model_path, compress=3)
    return save_evaluation(
        name, blended, y_test, 0.0, model_path,
        {"type": "soft_voting_ensemble", "components": components, "weights": bundle["weights"]},
    )


def write_summary():
    """Regenerate ranked CSV, JSON, chart, and terminal output from saved metrics."""
    rows = []
    for name in ALL_MODELS:
        path = RESULT_DIR / f"{name}_metrics.json"
        if path.exists():
            rows.append(json.loads(path.read_text(encoding="utf-8")))
    rows.sort(key=lambda row: row["accuracy"], reverse=True)
    with (RESULT_DIR / "SIX_CLASSIFIER_COMPARISON.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["rank", "model", "accuracy", "macro_f1", "training_seconds"])
        for rank, row in enumerate(rows, 1):
            writer.writerow([rank, row["model"], row["accuracy"], row["macro_f1"], row["training_seconds"]])
    (RESULT_DIR / "SIX_CLASSIFIER_COMPARISON.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    if rows:
        fig, ax = plt.subplots(figsize=(10, 5.5))
        labels = [row["model"].replace("_", " ") for row in rows][::-1]
        values = [row["accuracy"] for row in rows][::-1]
        bars = ax.barh(labels, values, color="#287271")
        ax.set_xlim(max(0, min(values) - 0.04), min(1.0, max(values) + 0.04))
        ax.set_xlabel("FER-2013 test accuracy")
        ax.set_title("478-point classifier comparison")
        for bar, value in zip(bars, values):
            ax.text(value + 0.003, bar.get_y() + bar.get_height() / 2, f"{value:.4f}", va="center")
        fig.tight_layout()
        fig.savefig(RESULT_DIR / "SIX_CLASSIFIER_COMPARISON.png", dpi=180)
        plt.close(fig)
    print("Current ranking:", flush=True)
    for index, row in enumerate(rows, 1):
        print(f"  {index}. {row['model']}: {row['accuracy']:.4f}", flush=True)


def main():
    """Resolve model dependencies and run requested training in deterministic order."""
    parser = argparse.ArgumentParser(description="Train six principal classifiers on cached 478-point features.")
    parser.add_argument("--models", nargs="+", choices=ALL_MODELS, default=list(ALL_MODELS))
    parser.add_argument("--pose-copies", type=int, default=1)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    X_train, y_train, X_test, y_test = load_data(args.pose_copies)
    fitted, probabilities = {}, {}
    required = set(args.models)
    if "lightgbm_random_forest" in required:
        required.update(("lightgbm", "random_forest"))
    if "random_forest_mlp" in required:
        required.update(("random_forest", "mlp"))
    for name in SINGLE_MODELS:
        if name in required:
            fitted[name], probabilities[name], _ = train_single(name, X_train, y_train, X_test, y_test, args.force)
            write_summary()
    if "lightgbm_random_forest" in args.models:
        train_blend("lightgbm_random_forest", ["lightgbm", "random_forest"], [probabilities["lightgbm"], probabilities["random_forest"]], y_test, args.force)
        write_summary()
    if "random_forest_mlp" in args.models:
        train_blend("random_forest_mlp", ["random_forest", "mlp"], [probabilities["random_forest"], probabilities["mlp"]], y_test, args.force)
        write_summary()


if __name__ == "__main__":
    main()
