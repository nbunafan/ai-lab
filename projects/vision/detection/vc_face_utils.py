from __future__ import annotations

"""Shared OpenCV LBF 68-point data structures and geometry helpers."""

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np


EMOTIONS = ["angry", "disgust", "fear", "happy", "neutral", "sad", "surprise"]


@dataclass
class LandmarkResult:
    face: tuple[int, int, int, int]
    landmarks: np.ndarray


def load_face_models(base_dir: Path):
    cascade_path = base_dir / "haarcascade_frontalface_default.xml"
    lbf_path = base_dir / "lbfmodel.yaml"
    cascade_arg = cascade_path.name if (Path.cwd() / cascade_path.name).exists() else str(cascade_path)
    lbf_arg = lbf_path.name if (Path.cwd() / lbf_path.name).exists() else str(lbf_path)

    face_detector = cv2.CascadeClassifier(cascade_arg)
    if face_detector.empty():
        raise RuntimeError(f"Could not load Haar cascade: {cascade_path}")

    facemark = cv2.face.createFacemarkLBF()
    facemark.loadModel(lbf_arg)
    return face_detector, facemark


def detect_faces(gray: np.ndarray, face_detector, fallback_full_face: bool = False):
    faces = face_detector.detectMultiScale(
        gray,
        scaleFactor=1.08,
        minNeighbors=4,
        minSize=(24, 24),
        flags=cv2.CASCADE_SCALE_IMAGE,
    )
    if len(faces) == 0 and fallback_full_face:
        h, w = gray.shape[:2]
        pad_x = max(1, int(w * 0.04))
        pad_y = max(1, int(h * 0.04))
        faces = np.array([[pad_x, pad_y, w - 2 * pad_x, h - 2 * pad_y]], dtype=np.int32)
    return np.asarray(faces, dtype=np.int32)


def find_landmarks(
    image: np.ndarray,
    face_detector,
    facemark,
    fallback_full_face: bool = False,
) -> list[LandmarkResult]:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    faces = detect_faces(gray, face_detector, fallback_full_face=fallback_full_face)
    if len(faces) == 0:
        return []

    ok, landmarks = facemark.fit(gray, faces)
    if not ok:
        return []

    results: list[LandmarkResult] = []
    for face, points in zip(faces, landmarks):
        pts = np.asarray(points, dtype=np.float32).reshape(-1, 2)
        results.append(LandmarkResult(tuple(int(v) for v in face), pts))
    return results


def choose_largest_face(results: Iterable[LandmarkResult]) -> LandmarkResult | None:
    best = None
    best_area = -1
    for item in results:
        _, _, w, h = item.face
        area = w * h
        if area > best_area:
            best = item
            best_area = area
    return best


def choose_best_landmark_result(results: Iterable[LandmarkResult]) -> LandmarkResult | None:
    best = None
    best_score = -1e9
    for item in results:
        x, y, w, h = item.face
        if w <= 0 or h <= 0:
            continue

        pts = np.asarray(item.landmarks, dtype=np.float32).reshape(-1, 2)
        inside = (
            (pts[:, 0] >= x)
            & (pts[:, 0] <= x + w)
            & (pts[:, 1] >= y)
            & (pts[:, 1] <= y + h)
        )
        inside_ratio = float(inside.mean())

        landmark_min = pts.min(axis=0)
        landmark_max = pts.max(axis=0)
        landmark_center = (landmark_min + landmark_max) * 0.5
        face_center = np.array([x + w * 0.5, y + h * 0.5], dtype=np.float32)
        center_error = np.linalg.norm((landmark_center - face_center) / np.array([w, h], dtype=np.float32))

        landmark_w = max(float(landmark_max[0] - landmark_min[0]), 1.0)
        landmark_h = max(float(landmark_max[1] - landmark_min[1]), 1.0)
        fill_ratio = min(landmark_w / w, landmark_h / h)

        area = w * h
        score = inside_ratio * 4.0 + fill_ratio * 1.5 - center_error * 2.0 + np.log(area + 1.0) * 0.02
        if score > best_score:
            best = item
            best_score = score
    return best


def normalize_landmarks(points: np.ndarray) -> np.ndarray:
    pts = np.asarray(points, dtype=np.float32).reshape(-1, 2)
    center = pts.mean(axis=0)
    shifted = pts - center
    scale = np.linalg.norm(shifted, axis=1).mean()
    if scale < 1e-6:
        scale = 1.0
    return shifted / scale


def landmark_features(points: np.ndarray) -> np.ndarray:
    norm = normalize_landmarks(points)
    left_eye = norm[36:42].mean(axis=0)
    right_eye = norm[42:48].mean(axis=0)
    nose = norm[27:36].mean(axis=0)
    mouth = norm[48:68].mean(axis=0)
    brow_left = norm[17:22].mean(axis=0)
    brow_right = norm[22:27].mean(axis=0)

    distances = np.array(
        [
            np.linalg.norm(left_eye - right_eye),
            np.linalg.norm(mouth - nose),
            np.linalg.norm(brow_left - left_eye),
            np.linalg.norm(brow_right - right_eye),
            np.linalg.norm(norm[48] - norm[54]),
            np.linalg.norm(norm[51] - norm[57]),
            np.linalg.norm(norm[39] - norm[42]),
            np.linalg.norm(norm[21] - norm[22]),
        ],
        dtype=np.float32,
    )
    return np.concatenate([norm.reshape(-1), distances]).astype(np.float32)


def draw_landmarks(frame: np.ndarray, result: LandmarkResult, label: str | None = None):
    x, y, w, h = result.face
    cv2.rectangle(frame, (x, y), (x + w, y + h), (40, 220, 80), 2)
    for px, py in result.landmarks.astype(int):
        cv2.circle(frame, (px, py), 2, (0, 0, 255), -1)
    if label:
        cv2.putText(
            frame,
            label,
            (x, max(24, y - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 255),
            3,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame,
            label,
            (x, max(24, y - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (40, 220, 80),
            2,
            cv2.LINE_AA,
        )
