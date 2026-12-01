"""Conservative automatic verification helpers.

This module never approves identity from file validity alone.  It can only
auto-approve a face selfie when OpenCV detects exactly one reasonably sized,
sharp, well-lit face.  ID evidence remains manual unless an OCR provider is
configured separately.
"""

from __future__ import annotations

import io
import logging
import os
from typing import Any

import httpx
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
        minNeighbors=8,
        minSize=(MIN_FACE_PIXELS, MIN_FACE_PIXELS),
    )
    # Ignore tiny false positives; only reasonably sized faces count.
    significant_faces = [
        face for face in faces
        if (int(face[2]) * int(face[3])) / float(width * height) >= 0.03
    ]
    metrics = {
        "image_width": int(width),
        "image_height": int(height),
        "face_count": int(len(faces)),
        "significant_face_count": int(len(significant_faces)),
    }
    result["metrics"] = metrics

    if len(significant_faces) != 1:
        result["reason"] = "Expected exactly one face"
        return result

    faces = significant_faces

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

def _ocr_space_api_key() -> str:
    return os.getenv("OCR_SPACE_API_KEY", "").strip()


def _normalize_text(value: str) -> str:
    return " ".join(value.lower().split())


def _extract_ocr_space_text(content: bytes, media_type: str) -> tuple[str, dict[str, Any]]:
    api_key = _ocr_space_api_key()
    if not api_key:
        return "", {"provider": "ocr.space", "reason": "OCR_SPACE_API_KEY is not configured"}

    extension_map = {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "application/pdf": "pdf",
    }
    extension = extension_map.get(media_type or "", "png")
    filetype = extension.upper()
    try:
        response = httpx.post(
            "https://api.ocr.space/parse/image",
            headers={"apikey": api_key},
            files={"file": (f"evidence.{extension}", content, media_type or "application/octet-stream")},
            data={"language": "eng", "isOverlayRequired": "false", "filetype": filetype},
            timeout=30.0,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        logger.warning("OCR.space request failed: %s", type(exc).__name__)
        return "", {"provider": "ocr.space", "reason": "OCR request failed"}

    if payload.get("IsErroredOnProcessing"):
        message = payload.get("ErrorMessage") or "OCR processing failed"
        return "", {"provider": "ocr.space", "reason": str(message)}

    parsed = payload.get("ParsedResults") or []
    text = "\n".join(str(item.get("ParsedText") or "") for item in parsed)
    return text, {"provider": "ocr.space", "text_length": len(text.strip())}


def _name_matches_ocr_text(profile_name: str | None, ocr_text: str) -> bool:
    if not profile_name or not ocr_text:
        return False
    normalized_text = _normalize_text(ocr_text)
    tokens = [token for token in _normalize_text(profile_name).split() if len(token) >= 2]
    if not tokens:
        return False
    return all(token in normalized_text for token in tokens)


def auto_id_decision(content: bytes, profile_name: str | None = None) -> tuple[str, dict[str, Any]]:
    """ID review uses OCR.space when configured and auto review is enabled."""
    analysis: dict[str, Any] = {
        "approved": False,
        "decision": "manual",
        "reason": "Automatic ID review requires OCR_SPACE_API_KEY",
        "metrics": {"provider": "ocr.space"},
    }
    if not verification_storage.auto_review_enabled():
        analysis["reason"] = "Automatic review is disabled"
        return "manual", analysis
    if not _ocr_space_api_key():
        return "manual", analysis

    try:
        media_type = verification_storage.identify_evidence(content, "id_govt")
    except ValueError:
        analysis["reason"] = "Evidence is not a supported ID file"
        analysis["decision"] = "reject"
        return "reject", analysis

    ocr_text, ocr_metrics = _extract_ocr_space_text(content, media_type)
    analysis["metrics"] = ocr_metrics
    if not ocr_text.strip():
        analysis["reason"] = ocr_metrics.get("reason", "OCR did not return text")
        return "manual", analysis

    if _name_matches_ocr_text(profile_name, ocr_text):
        analysis["approved"] = True
        analysis["decision"] = "approve"
        analysis["reason"] = "Automatic ID OCR checks passed"
        analysis["metrics"]["name_matched"] = True
        return "approve", analysis

    analysis["reason"] = "ID name did not match OCR text"
    analysis["metrics"]["name_matched"] = False
    return "manual", analysis
