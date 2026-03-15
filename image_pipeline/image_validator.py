"""
Image Validator
===============
Rejects images that are unsuitable for the fashion report grid.

Hard rejects (image is discarded entirely):
  - Either dimension < 400px
  - File is not a valid image (corrupt, wrong format)
  - Detected as a flat-lay product shot on white background
  - Detected as a solid-color image (logo, placeholder, icon)
  - Detected as a very dark image (< 10% brightness average)

Returns a ValidationResult dataclass with pass/fail + reason.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

MIN_DIMENSION = 400       # px — both width and height must meet this
WHITE_BG_THRESHOLD = 0.85  # fraction of border pixels that are near-white
WHITE_BRIGHTNESS = 0.88    # brightness [0-1] considered "white"
SOLID_COLOR_STD_DEV = 8.0  # RGB std dev below this = solid color image
DARK_IMAGE_MAX_BRIGHTNESS = 25.0  # L-channel mean below this = too dark


@dataclass
class ValidationResult:
    valid: bool
    reason: str = ""
    width: int = 0
    height: int = 0


def validate(image_path: Path) -> ValidationResult:
    """
    Run all validation checks on a local image file.
    Returns ValidationResult with valid=True if image passes all checks.
    """
    try:
        from PIL import Image as PILImage
        import numpy as np
    except ImportError:
        logger.error("Pillow or numpy not installed — cannot validate images")
        return ValidationResult(valid=False, reason="Pillow/numpy not installed")

    # --- Basic open check ---
    try:
        img = PILImage.open(image_path)
        img.verify()  # check for corruption
        img = PILImage.open(image_path)  # re-open after verify
        img = img.convert("RGB")
    except Exception as exc:
        return ValidationResult(valid=False, reason=f"Cannot open image: {exc}")

    w, h = img.size

    # --- Minimum dimensions ---
    if w < MIN_DIMENSION or h < MIN_DIMENSION:
        return ValidationResult(
            valid=False,
            reason=f"Too small: {w}x{h} (min {MIN_DIMENSION}x{MIN_DIMENSION})",
            width=w, height=h,
        )

    arr = _to_array(img)

    # --- Solid color check (icon/logo/placeholder) ---
    std_dev = float(arr.std())
    if std_dev < SOLID_COLOR_STD_DEV:
        return ValidationResult(
            valid=False,
            reason=f"Solid color image (std_dev={std_dev:.1f})",
            width=w, height=h,
        )

    # --- Flat-lay white background check ---
    if _is_flat_lay(arr, w, h):
        return ValidationResult(
            valid=False,
            reason="Flat-lay / white background product shot",
            width=w, height=h,
        )

    # --- Very dark image check ---
    if _is_too_dark(img):
        return ValidationResult(
            valid=False,
            reason="Image too dark (likely silhouette or night shot)",
            width=w, height=h,
        )

    return ValidationResult(valid=True, width=w, height=h)


def _to_array(img):
    """Convert PIL image to numpy float array [0-255]."""
    import numpy as np
    return np.array(img, dtype=np.float32)


def _is_flat_lay(arr, w: int, h: int) -> bool:
    """
    Detect flat-lay product shots: outer 30% border has >85% near-white pixels.
    Near-white = all RGB channels > WHITE_BRIGHTNESS * 255.
    """
    import numpy as np
    threshold = WHITE_BRIGHTNESS * 255
    border_w = max(1, w // 3)
    border_h = max(1, h // 3)

    # Collect border pixels (top, bottom, left, right strips)
    top = arr[:border_h, :, :]
    bottom = arr[h - border_h:, :, :]
    left = arr[border_h:h - border_h, :border_w, :]
    right = arr[border_h:h - border_h, w - border_w:, :]
    border = np.concatenate([
        top.reshape(-1, 3),
        bottom.reshape(-1, 3),
        left.reshape(-1, 3),
        right.reshape(-1, 3),
    ], axis=0)

    if len(border) == 0:
        return False

    near_white = np.all(border > threshold, axis=1)
    white_fraction = near_white.sum() / len(border)
    return float(white_fraction) > WHITE_BG_THRESHOLD


def _is_too_dark(img) -> bool:
    """
    Check if image average L-channel brightness is below threshold.
    Converts to HSL and checks the L channel mean.
    """
    try:
        import numpy as np
        hsl = img.convert("HSV")  # PIL doesn't have HSL, HSV is close enough
        arr = np.array(hsl, dtype=np.float32)
        brightness_mean = arr[:, :, 2].mean()
        return brightness_mean < DARK_IMAGE_MAX_BRIGHTNESS
    except Exception:
        return False


def validate_batch(paths: list[Path]) -> list[tuple[Path, ValidationResult]]:
    """Validate a list of image paths. Returns [(path, result), ...]."""
    results = []
    for path in paths:
        result = validate(path)
        if not result.valid:
            logger.debug("[validator] REJECT %s — %s", path.name, result.reason)
        results.append((path, result))
    valid_count = sum(1 for _, r in results if r.valid)
    logger.info("[validator] %d/%d images passed validation", valid_count, len(paths))
    return results
