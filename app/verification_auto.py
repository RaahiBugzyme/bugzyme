"""Conservative automatic verification helpers.

This module never approves identity from file validity alone.  It can only
auto-approve a face selfie when OpenCV detects exactly one reasonably sized,
sharp, well-lit face.  ID evidence remains manual unless an OCR provider is
configured separately.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import numpy as np
from PIL import Image

from . import verification_storage

logger = logging.getLogger(__name__)

try:  # OpenCV is optional so the API still runs without the heavy dependency.
    import cv2
except Exception:  # pragma: no cover - import guard
    cv2 = None  # type: ignore[assignment]


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        return default


MIN_FACE_AREA_RATIO = _env_float("RAAHI_VERIFICATION_AUTO_MIN_FACE_AREA", 0.05)
MIN_BLUR_VARIANCE = _env_float("RAAHI_VERIFICATION_AUTO_MIN_BLUR", 40.0)
MIN_BRIGHTNESS = _env_float("RAAHI_VERIFICATION_AUTO_MIN_BRIGHTNESS", 40.0)
MAX_BRIGHTNESS = _env_float("RAAHI_VERIFICATION_AUTO_MAX_BRIGHTNESS", 230.0)
MIN_FACE_PIXELS = _env_int("RAAHI_VERIFICATION_AUTO_MIN_FACE_PIXELS", 60)


def auto_review_available() -> bool:
    return verification_storage.auto_review_enabled() and cv2 is not None


def _decode_image(content: bytes):
    if cv2 is None:
        return None
    try:
        encoded = np.frombuffer(content, dtype=np.uint8)
        return cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    except Exception:
        return None


def analyze_face_evidence(content: bytes) -> dict[str, Any]:
    """Return a conservative face-quality analysis.

    The function never raises for ordinary bad input; it returns
    ``approved=False`` with a machine-readable reason instead.
    """
    result: dict[str, Any] = {
        "approved": False,
        "decision": "manual",
        "reason": "Automatic face review is unavailable",
        "metrics": {},
    }
    if not verification_storage.auto_review_enabled():
        result["reason"] = "Automatic review is disabled"
        return result
    if cv2 is None:
        result["reason"] = "OpenCV is not installed"
        return result

    image = _decode_image(content)
    if image is None:
        result["reason"] = "Evidence is not a decodable image"
        return result

    height, width = image.shape[:2]
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(cascade_path)
    if cascade.empty():
        result["reason"] = "Face detection model is unavailable"
        return result

    faces = cascade.detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(MIN_FACE_PIXELS, MIN_FACE_PIXELS),
    )
    metrics = {
        "image_width": int(width),
        "image_height": int(height),
        "face_count": int(len(faces)),
    }
    result["metrics"] = metrics

    if len(faces) != 1:
        result["reason"] = "Expected exactly one face"
        return result

    x, y, w, h = [int(value) for value in faces[0]]
    area_ratio = (w * h) / float(width * height)
    face_roi = gray[y : y + h, x : x + w]
    blur_variance = float(cv2.Laplacian(face_roi, cv2.CV_64F).var())
    brightness = float(gray.mean())
    metrics.update(
        {
            "face_x": x,
            "face_y": y,
            "face_width": w,
            "face_height": h,
            "face_area_ratio": round(area_ratio, 4),
            "blur_variance": round(blur_variance, 2),
            "brightness": round(brightness, 2),
        }
    )

    if area_ratio < MIN_FACE_AREA_RATIO:
        result["reason"] = "Face is too small"
        return result
    if blur_variance < MIN_BLUR_VARIANCE:
        result["reason"] = "Image is too blurry"
        return result
    if brightness < MIN_BRIGHTNESS or brightness > MAX_BRIGHTNESS:
        result["reason"] = "Image lighting is unsuitable"
        return result

    result["approved"] = True
    result["decision"] = "approve"
    result["reason"] = "Automatic face checks passed"
    return result


def auto_face_decision(content: bytes) -> tuple[str, dict[str, Any]]:
    analysis = analyze_face_evidence(content)
    if analysis["approved"]:
        analysis["decision"] = "approve"
        return "approve", analysis
    if analysis["reason"] in {
        "Evidence is not a decodable image",
        "Expected exactly one face",
        "Face is too small",
        "Image is too blurry",
        "Image lighting is unsuitable",
    }:
        analysis["decision"] = "reject"
        return "reject", analysis
    analysis["decision"] = "manual"
    return "manual", analysis


def auto_id_decision(content: bytes) -> tuple[str, dict[str, Any]]:
    """ID review remains manual until an OCR provider is configured."""
    return "manual", {
        "approved": False,
        "decision": "manual",
        "reason": "Automatic ID review requires an OCR provider",
        "metrics": {},
    }
