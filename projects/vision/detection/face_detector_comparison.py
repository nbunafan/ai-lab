from __future__ import annotations

"""Benchmark Haar, MediaPipe, and Dlib on identical webcam frames."""

import argparse
import csv
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from robust_face_detectors import RunningStats, create_face_detectors, largest_face, run_detector
from vc_face_utils import choose_best_landmark_result, draw_landmarks, load_face_models


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_CSV = BASE_DIR / "outputs" / "face_detector_comparison.csv"
CONDITIONS = {
    ord("1"): "normal",
    ord("2"): "mask",
    ord("3"): "one_eye_covered",
    ord("n"): "normal",
    ord("m"): "mask",
    ord("e"): "one_eye_covered",
}


def normalise_key(key):
    if key < 0:
        return -1
    key &= 0xFF
    if ord("A") <= key <= ord("Z"):
        key += ord("a") - ord("A")
    return key


def draw_panel(frame, title, run, stats, unavailable_reason=None):
    panel = frame.copy()
    overlay = panel.copy()
    cv2.rectangle(overlay, (0, 0), (panel.shape[1], 94), (15, 15, 15), -1)
    cv2.addWeighted(overlay, 0.72, panel, 0.28, 0, dst=panel)

    if unavailable_reason:
        cv2.putText(panel, title, (14, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.72, (220, 220, 220), 2)
        cv2.putText(panel, "NOT INSTALLED", (14, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 80, 255), 2)
        return panel

    result = choose_best_landmark_result(run.landmarks)
    if result is not None:
        draw_landmarks(panel, result)
    else:
        face = largest_face(run.faces)
        if face is not None:
            x, y, w, h = face
            cv2.rectangle(panel, (x, y), (x + w, y + h), (0, 210, 255), 2)

    status_color = (60, 220, 80) if len(run.faces) else (0, 80, 255)
    status = "DETECTED" if len(run.faces) else "MISSED"
    cv2.putText(panel, f"{title}: {status}", (14, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.68, status_color, 2)
    cv2.putText(
        panel,
        f"rate {stats.detection_rate * 100:5.1f}% | detector {run.detector_ms:5.1f} ms",
        (14, 57),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.56,
        (240, 240, 240),
        1,
        cv2.LINE_AA,
    )
    cv2.putText(
        panel,
        f"landmarks {stats.landmark_rate * 100:5.1f}% | pipeline {run.pipeline_ms:5.1f} ms",
        (14, 82),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.54,
        (240, 240, 240),
        1,
        cv2.LINE_AA,
    )
    return panel


def resize_panel(frame, width=560):
    height = int(frame.shape[0] * width / frame.shape[1])
    return cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA)


def append_results(csv_path: Path, condition: str, stats: dict[str, RunningStats]):
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if write_header:
            writer.writerow(
                [
                    "timestamp",
                    "condition",
                    "detector",
                    "frames",
                    "detection_rate",
                    "landmark_rate",
                    "average_detector_ms",
                    "average_pipeline_ms",
                ]
            )
        timestamp = datetime.now().isoformat(timespec="seconds")
        for key, item in stats.items():
            writer.writerow(
                [
                    timestamp,
                    condition,
                    key,
                    item.frames,
                    f"{item.detection_rate:.6f}",
                    f"{item.landmark_rate:.6f}",
                    f"{item.average_detector_ms:.4f}",
                    f"{item.average_pipeline_ms:.4f}",
                ]
            )
    print(f"Saved comparison for '{condition}' to {csv_path}")


def main():
    parser = argparse.ArgumentParser(description="Compare Haar, MediaPipe and Dlib on identical webcam frames.")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--output", type=Path, default=DEFAULT_CSV)
    args = parser.parse_args()

    haar_cascade, facemark = load_face_models(BASE_DIR)
    detectors, errors = create_face_detectors(haar_cascade)
    stats = {key: RunningStats() for key in detectors}
    condition = "normal"

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open webcam {args.camera}")

    cv2.namedWindow("Face Detector Comparison", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Face Detector Comparison", 1200, 850)

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            # Sequential execution means every algorithm receives exactly the same captured
            # frame. Timing is measured inside each isolated pipeline, so the comparison is
            # reproducible even though the four panels are rendered together.
            runs = {}
            for key, detector in detectors.items():
                runs[key] = run_detector(detector, frame, facemark)
                stats[key].update(runs[key])

            blank_run = type("BlankRun", (), {"faces": np.empty((0, 4)), "landmarks": [], "detector_ms": 0.0, "pipeline_ms": 0.0})()
            panels = []
            for key, title in (("haar", "Haar + LBF"), ("mediapipe", "MediaPipe + LBF"), ("dlib", "Dlib HOG + LBF")):
                panels.append(
                    resize_panel(
                        draw_panel(
                            frame,
                            title,
                            runs.get(key, blank_run),
                            stats.get(key, RunningStats()),
                            errors.get(key),
                        )
                    )
                )

            explanation = np.zeros_like(panels[0])
            lines = [
                f"Condition: {condition}",
                "1: normal   2: mask   3: one eye covered",
                "(n / m / e also work)",
                "s: save current statistics",
                "r: reset current statistics   q: quit",
                "Compare detection rate first, then speed.",
                "LBF is shared so detector comparison is fair.",
            ]
            for index, line in enumerate(lines):
                cv2.putText(
                    explanation,
                    line,
                    (18, 42 + index * 38),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.62,
                    (235, 235, 235),
                    1,
                    cv2.LINE_AA,
                )
            panels.append(explanation)

            dashboard = cv2.vconcat([cv2.hconcat(panels[:2]), cv2.hconcat(panels[2:])])
            cv2.imshow("Face Detector Comparison", dashboard)

            key = normalise_key(cv2.waitKeyEx(1))
            if key == ord("q"):
                break
            if key in CONDITIONS:
                if any(item.frames for item in stats.values()):
                    append_results(args.output, condition, stats)
                condition = CONDITIONS[key]
                stats = {name: RunningStats() for name in detectors}
            elif key == ord("s"):
                append_results(args.output, condition, stats)
            elif key == ord("r"):
                stats = {name: RunningStats() for name in detectors}
    finally:
        if any(item.frames for item in stats.values()):
            append_results(args.output, condition, stats)
        cap.release()
        for detector in detectors.values():
            detector.close()
        cv2.destroyAllWindows()

    if errors:
        print("Optional detector load errors:")
        for name, error in errors.items():
            print(f"  {name}: {error}")


if __name__ == "__main__":
    main()
