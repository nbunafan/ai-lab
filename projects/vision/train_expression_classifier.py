from __future__ import annotations

"""Train and evaluate the single LightGBM 478-point baseline.

FER-2013 pixels are used only to estimate keypoints. LightGBM receives normalized 478 x 3
coordinates augmented with synthetic head rotations. The independent test split is never
used for fitting. The script exports the model, metrics, class report, and confusion matrix.
"""

import argparse
import csv
import json
import random
import time
from pathlib import Path

import cv2
import joblib
import matplotlib.pyplot as plt
import numpy as np
from lightgbm import LGBMClassifier
from sklearn.metrics import ConfusionMatrixDisplay, accuracy_score, classification_report, confusion_matrix, f1_score

from high_density_face_mesh import HighDensityFaceMesh, augment_pose, mesh_features


BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent
DATASET_DIR = PROJECT_DIR / "facial_expression_dataset" / "facial_expression_dataset"
OUTPUT_DIR = BASE_DIR / "outputs"
CACHE_DIR = BASE_DIR / "cache"
EMOTIONS = ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"]
SEED = 42


def image_paths(split: str, per_class: int | None, seed: int):
    """Return shuffled ``(path, label)`` rows with optional per-class limits."""
    rng = random.Random(seed)
    rows = []
    for label, emotion in enumerate(EMOTIONS):
        files = sorted((DATASET_DIR / split / emotion).glob("*.jpg"))
        if per_class and len(files) > per_class:
            files = rng.sample(files, per_class)
        rows.extend((path, label) for path in files)
    rng.shuffle(rows)
    return rows


def load_fer_image(path: Path) -> np.ndarray | None:
    """Decode, locally enhance, and upscale a 48x48 FER crop for Face Mesh."""
    image = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None
    image = cv2.createCLAHE(2.0, (4, 4)).apply(image)
    # Face Mesh was trained on substantially larger faces than FER's 48x48 crops.
    image = cv2.resize(image, (256, 256), interpolation=cv2.INTER_CUBIC)
    return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)


def extract_split(split: str, per_class: int | None, seed: int, refresh: bool):
    """Extract or load cached 478-point features for one dataset split."""
    CACHE_DIR.mkdir(exist_ok=True)
    cache = CACHE_DIR / f"{split}_mesh478_{per_class or 'all'}_{seed}.npz"
    # Cache extraction because Face Mesh is much slower than most classifier experiments.
    if cache.exists() and not refresh:
        data = np.load(cache, allow_pickle=False)
        return data["X"], data["y"], data["paths"].tolist(), int(data["failed"])

    rows = image_paths(split, per_class, seed)
    extractor = HighDensityFaceMesh(static_image_mode=True, min_confidence=0.25)
    X, y, paths = [], [], []
    failed = 0
    started = time.time()
    try:
        for index, (path, label) in enumerate(rows, 1):
            image = load_fer_image(path)
            result = extractor.extract(image) if image is not None else None
            if result is None:
                failed += 1
            else:
                X.append(mesh_features(result.normalized))
                y.append(label)
                paths.append(str(path))
            if index % 500 == 0:
                print(f"{split}: {index}/{len(rows)}, usable={len(X)}, failed={failed}, elapsed={time.time()-started:.1f}s", flush=True)
    finally:
        extractor.close()

    arrays = np.asarray(X, np.float32), np.asarray(y, np.int64), np.asarray(paths)
    np.savez_compressed(cache, X=arrays[0], y=arrays[1], paths=arrays[2], failed=failed)
    return arrays[0], arrays[1], arrays[2].tolist(), failed


def write_confusion_csv(path: Path, matrix: np.ndarray):
    """Write a labelled confusion matrix that is readable without plotting software."""
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["true\\pred", *EMOTIONS])
        for emotion, row in zip(EMOTIONS, matrix):
            writer.writerow([emotion, *row.tolist()])


def main():
    """Run extraction, pose augmentation, fitting, and held-out evaluation."""
    parser = argparse.ArgumentParser(description="Train the 478-keypoint Expert expression classifier.")
    parser.add_argument("--train-per-class", type=int, default=0)
    parser.add_argument("--test-per-class", type=int, default=0)
    parser.add_argument("--pose-copies", type=int, default=1)
    parser.add_argument("--refresh-cache", action="store_true")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    train_limit = None if args.train_per_class == 0 else args.train_per_class
    test_limit = None if args.test_per_class == 0 else args.test_per_class
    OUTPUT_DIR.mkdir(exist_ok=True)

    X_train, y_train, _train_paths, train_failed = extract_split("train", train_limit, args.seed, args.refresh_cache)
    X_test, y_test, _test_paths, test_failed = extract_split("test", test_limit, args.seed, args.refresh_cache)
    if not len(X_train) or not len(X_test):
        raise RuntimeError("No usable 478-point Face Mesh samples were extracted.")
    # Owners map synthetic poses to original labels. Test data is never augmented.
    augmented, owners = augment_pose(X_train, args.pose_copies, args.seed)
    augmented_y = y_train[owners]

    model = LGBMClassifier(
        objective="multiclass", n_estimators=360, learning_rate=0.04, num_leaves=31,
        min_child_samples=25, colsample_bytree=0.65, subsample=0.9, reg_lambda=1.0,
        n_jobs=-1, random_state=args.seed, verbosity=-1,
    )
    print(f"Training LightGBM on {len(augmented)} dense-keypoint samples ...", flush=True)
    started = time.perf_counter()
    model.fit(augmented, augmented_y)
    training_seconds = time.perf_counter() - started
    # Batch-of-one inference is faster with one thread because scheduling overhead dominates.
    model.n_jobs = 1
    started = time.perf_counter()
    probabilities = model.predict_proba(X_test)
    prediction_seconds = time.perf_counter() - started
    prediction = np.argmax(probabilities, axis=1)
    accuracy = float(accuracy_score(y_test, prediction))
    macro_f1 = float(f1_score(y_test, prediction, average="macro"))
    matrix = confusion_matrix(y_test, prediction, labels=range(len(EMOTIONS)))
    report = classification_report(y_test, prediction, target_names=EMOTIONS, digits=4, zero_division=0)

    model_path = OUTPUT_DIR / "expression_landmark_classifier.joblib"
    joblib.dump({"model": model, "emotions": EMOTIONS, "features": "MediaPipe Face Mesh 478 x 3 normalized keypoint coordinates", "landmark_count": 478}, model_path, compress=3)
    metrics = {
        "accuracy": accuracy, "macro_f1": macro_f1, "train_samples": int(len(X_train)),
        "augmented_train_samples": int(len(augmented)), "test_samples": int(len(X_test)),
        "train_failed": train_failed, "test_failed": test_failed,
        "train_extraction_rate": len(X_train) / (len(X_train) + train_failed),
        "test_extraction_rate": len(X_test) / (len(X_test) + test_failed),
        "training_seconds": training_seconds,
        "prediction_ms": prediction_seconds * 1000.0 / len(X_test),
        "meets_30ms_requirement": prediction_seconds * 1000.0 / len(X_test) < 30.0,
        "model": str(model_path), "landmark_count": 478, "pose_augmentation_copies": args.pose_copies,
    }
    (OUTPUT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (OUTPUT_DIR / "classification_report.txt").write_text(report, encoding="utf-8")
    write_confusion_csv(OUTPUT_DIR / "confusion_matrix.csv", matrix)
    display = ConfusionMatrixDisplay(matrix, display_labels=EMOTIONS)
    fig, ax = plt.subplots(figsize=(8, 7))
    display.plot(ax=ax, cmap="Blues", xticks_rotation=35, colorbar=False)
    ax.set_title(f"478-point Face Mesh, accuracy={accuracy:.4f}")
    fig.tight_layout()
    fig.savefig(OUTPUT_DIR / "confusion_matrix.png", dpi=170)
    plt.close(fig)
    print(report)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
