"""Image post-processing filters, similar to the modes in scanning apps.

All filters operate on an OpenCV BGR array (the same format produced by
``detector.load_bgr``) and return a new BGR array. ``none`` returns the
original array unchanged so callers can always apply a filter uniformly.
"""

from __future__ import annotations

from typing import Literal

import cv2
import numpy as np

FilterMode = Literal["none", "gray_sharpen", "color_boost"]

FILTER_MODES = ("none", "gray_sharpen", "color_boost")


def apply_filter(bgr: np.ndarray, mode: str = "none") -> np.ndarray:
    """Apply a named post-processing filter to a BGR image."""
    if mode == "gray_sharpen":
        return _gray_sharpen(bgr)
    if mode == "color_boost":
        return _color_boost(bgr)
    return bgr.copy()


def _gray_sharpen(bgr: np.ndarray) -> np.ndarray:
    """Grayscale + mild unsharp mask, like a "text scan" preset."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (0, 0), sigmaX=1.4)
    sharpened = cv2.addWeighted(gray, 1.55, blurred, -0.55, 0)
    # Slight contrast stretch so text edges pop without crushing shadows.
    stretched = _stretch(sharpened)
    return cv2.cvtColor(stretched, cv2.COLOR_GRAY2BGR)


def _color_boost(bgr: np.ndarray) -> np.ndarray:
    """Keep colour, boost local contrast and saturation for photographic scans."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    luminance, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8))
    luminance = clahe.apply(luminance)
    lab = cv2.merge([luminance, a, b])
    boosted = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

    hsv = cv2.cvtColor(boosted, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.12, 0, 255)
    boosted = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    blurred = cv2.GaussianBlur(boosted, (0, 0), sigmaX=1.0)
    return cv2.addWeighted(boosted, 1.35, blurred, -0.35, 0)


def _stretch(gray: np.ndarray) -> np.ndarray:
    """Simple percentile stretch to improve tonal range."""
    low = float(np.percentile(gray, 2))
    high = float(np.percentile(gray, 98))
    if high - low < 8:
        return gray
    lut = np.clip((gray.astype(np.float32) - low) * 255.0 / (high - low), 0, 255).astype(np.uint8)
    return lut
