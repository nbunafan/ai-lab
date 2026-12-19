from __future__ import annotations

"""Shared Face Mesh extraction and pose augmentation for the 478-point pipeline.

Training and webcam inference import this module, preventing training-serving differences in
landmark order, normalization, or feature shape. Only keypoint coordinates leave this module.
"""

from dataclasses import dataclass

import cv2
import mediapipe as mp
import numpy as np


LANDMARK_COUNT = 478
LEFT_EYE_OUTER = 33
RIGHT_EYE_OUTER = 263
NOSE_TIP = 1


@dataclass
class MeshResult:
    """One face represented by a pixel box, pixel mesh, and normalized 3-D mesh."""
    face: tuple[int, int, int, int]
    landmarks: np.ndarray
    normalized: np.ndarray


class HighDensityFaceMesh:
    """Extract 478 MediaPipe landmarks for both FER images and webcam frames.

    LBF always requires a separate frontal face box before fitting its 68 points. MediaPipe
    Face Mesh jointly locates the face and estimates a dense 3-D mesh, so moderate yaw is
    much less likely to make the complete expression pipeline lose the face.
    """

    def __init__(self, static_image_mode: bool, min_confidence: float = 0.35):
        self.model = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=static_image_mode,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=min_confidence,
            min_tracking_confidence=0.35,
        )

    def close(self) -> None:
        self.model.close()

    def extract(self, image_bgr: np.ndarray) -> MeshResult | None:
        """Extract a 478-point mesh, returning ``None`` when no face is available."""
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        output = self.model.process(rgb)
        if not output.multi_face_landmarks:
            return None

        h, w = image_bgr.shape[:2]
        raw = output.multi_face_landmarks[0].landmark
        points = np.asarray([(p.x * w, p.y * h, p.z * w) for p in raw], dtype=np.float32)
        if len(points) != LANDMARK_COUNT:
            return None

        # Face Mesh returns points rather than a rectangle, so derive the display box from
        # landmark extrema and clip it to valid pixel coordinates.
        x1 = int(np.clip(np.floor(points[:, 0].min()), 0, w - 1))
        y1 = int(np.clip(np.floor(points[:, 1].min()), 0, h - 1))
        x2 = int(np.clip(np.ceil(points[:, 0].max()), x1 + 1, w))
        y2 = int(np.clip(np.ceil(points[:, 1].max()), y1 + 1, h))
        return MeshResult((x1, y1, x2 - x1, y2 - y1), points, normalize_mesh(points))


def normalize_mesh(points: np.ndarray) -> np.ndarray:
    """Remove translation, scale and roll while preserving expression and 3-D yaw cues."""
    points = np.asarray(points, dtype=np.float32).reshape(LANDMARK_COUNT, 3)
    center = points[NOSE_TIP].copy()
    shifted = points - center
    eye_vector = points[RIGHT_EYE_OUTER, :2] - points[LEFT_EYE_OUTER, :2]
    scale = max(float(np.linalg.norm(eye_vector)), 1e-5)
    angle = float(np.arctan2(eye_vector[1], eye_vector[0]))
    cosine, sine = np.cos(angle), np.sin(angle)
    x = shifted[:, 0] * cosine + shifted[:, 1] * sine
    y = -shifted[:, 0] * sine + shifted[:, 1] * cosine
    normalized = np.column_stack((x, y, shifted[:, 2])) / scale
    return normalized.astype(np.float32)


def mesh_features(normalized: np.ndarray) -> np.ndarray:
    """Flatten only keypoint coordinates; source pixels never reach the classifier."""
    return np.asarray(normalized, dtype=np.float32).reshape(-1)


def augment_pose(features: np.ndarray, copies: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """Generate synthetic yaw/pitch views from normalized 3-D keypoints.

    FER-2013 is dominated by frontal faces. Rotating its keypoint clouds teaches the model
    that the same expression should keep its label when the webcam user turns their head.
    """
    if copies <= 0:
        return np.asarray(features, dtype=np.float32), np.arange(len(features), dtype=np.int64)
    rng = np.random.default_rng(seed)
    clouds = np.asarray(features, dtype=np.float32).reshape(-1, LANDMARK_COUNT, 3)
    variants = [clouds]
    owners = [np.arange(len(clouds), dtype=np.int64)]
    for _ in range(copies):
        yaw = rng.uniform(-0.45, 0.45, size=len(clouds))
        pitch = rng.uniform(-0.18, 0.18, size=len(clouds))
        cy, sy = np.cos(yaw), np.sin(yaw)
        cp, sp = np.cos(pitch), np.sin(pitch)
        transformed = clouds.copy()
        x, y, z = clouds[:, :, 0], clouds[:, :, 1], clouds[:, :, 2]
        yaw_x = x * cy[:, None] + z * sy[:, None]
        yaw_z = -x * sy[:, None] + z * cy[:, None]
        transformed[:, :, 0] = yaw_x
        transformed[:, :, 1] = y * cp[:, None] - yaw_z * sp[:, None]
        transformed[:, :, 2] = y * sp[:, None] + yaw_z * cp[:, None]
        transformed += rng.normal(0.0, 0.004, size=transformed.shape).astype(np.float32)
        variants.append(transformed)
        owners.append(np.arange(len(clouds), dtype=np.int64))
    return np.concatenate(variants).reshape(-1, LANDMARK_COUNT * 3), np.concatenate(owners)


def draw_mesh(frame: np.ndarray, result: MeshResult) -> None:
    x, y, w, h = result.face
    cv2.rectangle(frame, (x, y), (x + w, y + h), (40, 220, 80), 2)
    # Drawing every dense point makes the face unreadable. This stride still communicates
    # that the classifier uses far more than 68 points while keeping the webcam view clear.
    for px, py in result.landmarks[::3, :2].astype(int):
        cv2.circle(frame, (px, py), 1, (0, 0, 255), -1)
