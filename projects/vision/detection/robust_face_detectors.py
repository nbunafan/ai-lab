from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Protocol

import cv2
import numpy as np

from vc_face_utils import LandmarkResult


FaceArray = np.ndarray


def _empty_faces() -> FaceArray:
    return np.empty((0, 4), dtype=np.int32)


def _clip_face(face, frame_shape, padding: float = 0.0) -> tuple[int, int, int, int]:
    """Convert a detector box to a valid OpenCV (x, y, width, height) rectangle."""
    frame_h, frame_w = frame_shape[:2]
    x, y, w, h = (float(value) for value in face)
    x -= w * padding
    y -= h * padding
    w *= 1.0 + 2.0 * padding
    h *= 1.0 + 2.0 * padding

    x1 = int(np.clip(round(x), 0, max(frame_w - 1, 0)))
    y1 = int(np.clip(round(y), 0, max(frame_h - 1, 0)))
    x2 = int(np.clip(round(x + w), x1 + 1, frame_w))
    y2 = int(np.clip(round(y + h), y1 + 1, frame_h))
    return x1, y1, x2 - x1, y2 - y1


def largest_face(faces: FaceArray) -> tuple[int, int, int, int] | None:
    if len(faces) == 0:
        return None
    index = int(np.argmax(faces[:, 2] * faces[:, 3]))
    return tuple(int(value) for value in faces[index])


class FaceDetector(Protocol):
    name: str

    def detect(self, frame: np.ndarray) -> FaceArray: ...

    def close(self) -> None: ...


class HaarFaceDetector:
    name = "Haar"

    def __init__(self, cascade):
        self.cascade = cascade
        # CLAHE improves local contrast without amplifying the entire image as strongly as
        # global histogram equalisation. This mainly helps Haar under uneven or dim lighting;
        # it cannot restore features that are physically hidden by a mask or hand.
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

    def detect(self, frame: np.ndarray) -> FaceArray:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        enhanced = self.clahe.apply(gray)
        faces = self.cascade.detectMultiScale(
            enhanced,
            scaleFactor=1.06,
            minNeighbors=4,
            minSize=(40, 40),
            flags=cv2.CASCADE_SCALE_IMAGE,
        )
        return np.asarray(faces, dtype=np.int32).reshape(-1, 4) if len(faces) else _empty_faces()

    def close(self) -> None:
        pass


class MediaPipeFaceDetector:
    name = "MediaPipe"

    def __init__(self, min_confidence: float = 0.45):
        try:
            import mediapipe as mp
        except ImportError as exc:
            raise RuntimeError("MediaPipe is not installed. Run: python -m pip install mediapipe") from exc

        if not hasattr(mp, "solutions"):
            raise RuntimeError(
                "This code needs the MediaPipe Solutions API. Install mediapipe==0.10.21."
            )
        # BlazeFace is a learned detector trained on much more appearance variation than a
        # Haar cascade. It uses several facial cues jointly, so losing the mouth to a mask or
        # one eye to a hand is less likely to remove every cue needed for a detection.
        self.model = mp.solutions.face_detection.FaceDetection(
            model_selection=0,
            min_detection_confidence=min_confidence,
        )

    def detect(self, frame: np.ndarray) -> FaceArray:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.model.process(rgb)
        if not results.detections:
            return _empty_faces()

        frame_h, frame_w = frame.shape[:2]
        faces = []
        for detection in results.detections:
            box = detection.location_data.relative_bounding_box
            raw_face = (box.xmin * frame_w, box.ymin * frame_h, box.width * frame_w, box.height * frame_h)
            # A small margin gives LBF the jaw and forehead context that a tight neural box
            # may omit. The padding is clipped so it can never leave the image boundary.
            faces.append(_clip_face(raw_face, frame.shape, padding=0.08))
        return np.asarray(faces, dtype=np.int32).reshape(-1, 4)

    def close(self) -> None:
        self.model.close()


class DlibHogFaceDetector:
    name = "Dlib HOG"

    def __init__(self, upsample: int = 0):
        try:
            import dlib
        except ImportError as exc:
            raise RuntimeError("Dlib is not installed. Run: python -m pip install dlib") from exc
        # Dlib's HOG detector is still a hand-crafted method, but its gradient template and
        # linear classifier differ substantially from Haar's rectangular intensity tests.
        # It is therefore a useful independent fallback: the two methods do not always fail
        # on the same pose, lighting condition, or partial occlusion.
        self.detector = dlib.get_frontal_face_detector()
        self.upsample = upsample

    def detect(self, frame: np.ndarray) -> FaceArray:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rectangles = self.detector(rgb, self.upsample)
        faces = [
            _clip_face(
                (rect.left(), rect.top(), rect.right() - rect.left(), rect.bottom() - rect.top()),
                frame.shape,
                padding=0.06,
            )
            for rect in rectangles
        ]
        return np.asarray(faces, dtype=np.int32).reshape(-1, 4) if faces else _empty_faces()

    def close(self) -> None:
        pass


def create_face_detectors(haar_cascade) -> tuple[dict[str, FaceDetector], dict[str, str]]:
    """Load every available detector while keeping optional dependency failures non-fatal."""
    detectors: dict[str, FaceDetector] = {"haar": HaarFaceDetector(haar_cascade)}
    errors: dict[str, str] = {}
    for key, factory in (
        ("mediapipe", MediaPipeFaceDetector),
        ("dlib", DlibHogFaceDetector),
    ):
        try:
            detectors[key] = factory()
        except RuntimeError as exc:
            errors[key] = str(exc)
    return detectors, errors


def fit_lbf_landmarks(frame: np.ndarray, faces: FaceArray, facemark) -> list[LandmarkResult]:
    """Fit the same 68-point LBF model to boxes from all detectors for a fair comparison."""
    if len(faces) == 0:
        return []
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    try:
        ok, landmarks = facemark.fit(gray, np.asarray(faces, dtype=np.int32))
    except cv2.error:
        return []
    if not ok:
        return []

    output = []
    for face, points in zip(faces, landmarks):
        output.append(
            LandmarkResult(
                tuple(int(value) for value in face),
                np.asarray(points, dtype=np.float32).reshape(-1, 2),
            )
        )
    return output


@dataclass
class DetectorRun:
    faces: FaceArray
    landmarks: list[LandmarkResult]
    detector_ms: float
    pipeline_ms: float


def run_detector(detector: FaceDetector, frame: np.ndarray, facemark) -> DetectorRun:
    started = perf_counter()
    faces = detector.detect(frame)
    detected = perf_counter()
    landmarks = fit_lbf_landmarks(frame, faces, facemark)
    finished = perf_counter()
    return DetectorRun(
        faces=faces,
        landmarks=landmarks,
        detector_ms=(detected - started) * 1000.0,
        pipeline_ms=(finished - started) * 1000.0,
    )


class HybridFaceSelector:
    """Choose a robust face box from several detectors and bridge very short dropouts."""

    def __init__(self, max_hold_frames: int = 6):
        self.max_hold_frames = max_hold_frames
        self.last_face: np.ndarray | None = None
        self.missed_frames = 0

    def reset(self) -> None:
        self.last_face = None
        self.missed_frames = 0

    def select(self, runs: dict[str, DetectorRun], frame_shape) -> tuple[FaceArray, str]:
        # MediaPipe is preferred because it is normally the most tolerant of appearance
        # changes. Dlib and Haar remain valuable fallbacks because independent detectors
        # often have different failure cases.
        for key in ("mediapipe", "dlib", "haar"):
            run = runs.get(key)
            if run is None:
                continue
            face = largest_face(run.faces)
            if face is None:
                continue

            current = np.asarray(face, dtype=np.float32)
            if self.last_face is not None:
                # Light temporal smoothing reduces box jitter, which also makes the LBF
                # landmark fit more stable from one video frame to the next.
                current = current * 0.75 + self.last_face * 0.25
            clipped = np.asarray(_clip_face(current, frame_shape), dtype=np.int32)
            self.last_face = clipped.astype(np.float32)
            self.missed_frames = 0
            return clipped.reshape(1, 4), key

        if self.last_face is not None and self.missed_frames < self.max_hold_frames:
            # A hand moving across the face can hide features for only a few frames. Keeping
            # the last reliable box briefly prevents visible flicker. The hold is deliberately
            # short so a stale box is not shown after the user leaves the camera.
            self.missed_frames += 1
            clipped = np.asarray(_clip_face(self.last_face, frame_shape), dtype=np.int32)
            return clipped.reshape(1, 4), "temporal hold"

        self.reset()
        return _empty_faces(), "none"


@dataclass
class RunningStats:
    frames: int = 0
    detected_frames: int = 0
    landmark_frames: int = 0
    detector_ms_total: float = 0.0
    pipeline_ms_total: float = 0.0

    def update(self, run: DetectorRun) -> None:
        self.frames += 1
        self.detected_frames += int(len(run.faces) > 0)
        self.landmark_frames += int(len(run.landmarks) > 0)
        self.detector_ms_total += run.detector_ms
        self.pipeline_ms_total += run.pipeline_ms

    @property
    def detection_rate(self) -> float:
        return self.detected_frames / self.frames if self.frames else 0.0

    @property
    def landmark_rate(self) -> float:
        return self.landmark_frames / self.frames if self.frames else 0.0

    @property
    def average_detector_ms(self) -> float:
        return self.detector_ms_total / self.frames if self.frames else 0.0

    @property
    def average_pipeline_ms(self) -> float:
        return self.pipeline_ms_total / self.frames if self.frames else 0.0
