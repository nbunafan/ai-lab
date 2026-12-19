from __future__ import annotations

"""Run the deployed 478-point Random Forest + MLP expression recognizer.

Pipeline: Face Mesh converts a frame into 478 three-dimensional keypoints; normalization
creates 1,434 features; Random Forest and MLP produce seven-class probabilities; equal soft
voting combines them; and a six-frame probability mean reduces label flicker. Source-image
pixels never enter either classifier, satisfying the Expert Level keypoint requirement.
"""

import argparse
import warnings
from collections import deque
from pathlib import Path

import cv2
import joblib
import numpy as np

from high_density_face_mesh import HighDensityFaceMesh, draw_mesh, mesh_features


BASE_DIR = Path(__file__).resolve().parent
ENSEMBLE_PATH = BASE_DIR / "six_classifier_suite" / "models" / "random_forest_mlp_478.joblib"
EMOTIONS = ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"]


def load_ensemble():
    """Load the accuracy-selected RF+MLP soft-voting deployment model."""
    if not ENSEMBLE_PATH.exists():
        raise RuntimeError("Missing RF+MLP model. Run: python train_six_478_classifiers.py")
    bundle = joblib.load(ENSEMBLE_PATH)
    if bundle.get("landmark_count") != 478 or bundle.get("components") != ["random_forest", "mlp"]:
        raise RuntimeError(f"Unexpected ensemble metadata in {ENSEMBLE_PATH}")
    model_dir = ENSEMBLE_PATH.parent
    models = [joblib.load(model_dir / f"{name}_478.joblib") for name in bundle["components"]]
    # A single webcam frame is a batch of one. Parallel tree prediction spends more time
    # scheduling workers than traversing trees, so one inference thread is both faster and
    # more consistent while the model itself and its probabilities remain unchanged.
    if hasattr(models[0], "n_jobs"):
        models[0].n_jobs = 1
    weights = np.asarray(bundle.get("weights", [0.5, 0.5]), dtype=np.float64)
    weights /= weights.sum()
    return models, weights


def ensemble_predict_proba(models, weights, features):
    """Average class probabilities so both independently trained classifiers contribute."""
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="X does not have valid feature names")
        probabilities = [model.predict_proba(features) for model in models]
    return np.average(np.stack(probabilities), axis=0, weights=weights)


def open_webcam(index, width, height, fps):
    """Open a camera and request HD MJPG capture.

    DirectShow generally applies Windows camera properties more reliably. MJPG reduces USB
    bandwidth; unsupported properties are harmless because OpenCV ignores them.
    """
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open webcam {index}")
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_FPS, fps)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    if hasattr(cv2, "CAP_PROP_AUTOFOCUS"):
        cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
    print(f"Webcam capture: {int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}")
    return cap


def sharpen_for_display(frame):
    """Apply mild unsharp masking to the displayed copy, not classifier features."""
    softened = cv2.GaussianBlur(frame, (0, 0), sigmaX=0.9)
    return cv2.addWeighted(frame, 1.22, softened, -0.22, 0)


def draw_expression_label(frame, emotion):
    """Draw a high-contrast expression label at a stable top-left position."""
    text = f"Expression: {emotion.upper()}"
    (width, height), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.85, 2)
    cv2.rectangle(frame, (12, 12), (32 + width, 32 + height), (20, 20, 20), -1)
    cv2.putText(frame, text, (22, 24 + height), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (255, 255, 255), 2, cv2.LINE_AA)


def main():
    """Run capture, Face Mesh, RF+MLP classification, smoothing, and display."""
    parser = argparse.ArgumentParser(description="Real-time 478-keypoint expression recognition.")
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--no-sharpen", action="store_true")
    args = parser.parse_args()
    models, weights = load_ensemble()
    print("Deployed classifier: Random Forest + MLP (equal soft voting)")
    # Video mode tracks the preceding mesh instead of detecting from scratch every frame,
    # improving speed and continuity when the user turns their head.
    extractor = HighDensityFaceMesh(static_image_mode=False, min_confidence=0.30)
    history = deque(maxlen=6)
    cap = open_webcam(args.camera, args.width, args.height, args.fps)
    cv2.namedWindow("Expression Recognition", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Expression Recognition", args.width, args.height)
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            display = frame.copy() if args.no_sharpen else sharpen_for_display(frame)
            result = extractor.extract(frame)
            if result is None:
                history.clear()
                draw_expression_label(display, "no face")
            else:
                features = mesh_features(result.normalized).reshape(1, -1)
                probabilities = ensemble_predict_proba(models, weights, features)[0]
                # Averaging probabilities preserves confidence and prevents one uncertain
                # frame from immediately changing the displayed expression.
                history.append(probabilities)
                emotion = EMOTIONS[int(np.argmax(np.mean(history, axis=0)))]
                draw_mesh(display, result)
                draw_expression_label(display, emotion)
            cv2.putText(display, "q: quit", (20, display.shape[0] - 18), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
            cv2.imshow("Expression Recognition", display)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        extractor.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
