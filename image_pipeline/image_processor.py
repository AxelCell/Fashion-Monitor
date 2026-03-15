"""
Image Processor
===============
Processes validated images using Pillow:
  - Smart-crops to square (center crop, keeping face region if detectable)
  - Resizes to 400x400 px
  - Converts to RGB JPEG at quality=85
  - Returns the processed local path (overwrites original)

Also provides a 3x3 grid composer for trend cards.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

TARGET_SIZE = (400, 400)
JPEG_QUALITY = 85


def process_image(image_path: Path) -> Path | None:
    """
    Load, smart-crop, resize and re-save an image as JPEG 400x400.
    Returns the output path (same as input but with .jpg extension), or None on error.
    """
    try:
        from PIL import Image as PILImage
    except ImportError:
        logger.error("Pillow not installed")
        return None

    try:
        img = PILImage.open(image_path).convert("RGB")
        cropped = _smart_crop_square(img)
        resized = cropped.resize(TARGET_SIZE, getattr(PILImage, 'Resampling', PILImage).LANCZOS)

        out_path = image_path.with_suffix(".jpg")
        resized.save(out_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)

        # Remove original if it was a different format
        if out_path != image_path and image_path.exists():
            image_path.unlink()

        logger.debug("[processor] Processed: %s → %s", image_path.name, out_path.name)
        return out_path

    except Exception as exc:
        logger.warning("[processor] Failed to process %s: %s", image_path.name, exc)
        return None


def _smart_crop_square(img):
    """
    Crop image to square, keeping the visually important region.

    Strategy:
    - If portrait (h > w): crop from top 1/3 down (keeps upper body/face)
    - If landscape (w > h): crop from horizontal center
    - If square: no crop needed
    """
    w, h = img.size
    if w == h:
        return img

    if h > w:
        # Portrait: take a square from the top third
        # Fashion shots — head/upper body usually in top 2/3
        top = int(h * 0.05)          # 5% padding from top
        bottom = top + w              # square of side = width
        if bottom > h:
            bottom = h
            top = max(0, bottom - w)
        return img.crop((0, top, w, bottom))

    else:
        # Landscape: center crop
        left = (w - h) // 2
        right = left + h
        return img.crop((left, 0, right, h))


def process_batch(paths: list[Path]) -> list[Path]:
    """
    Process a list of image paths.
    Returns list of successfully processed output paths.
    """
    results = []
    for path in paths:
        out = process_image(path)
        if out:
            results.append(out)
    logger.info("[processor] %d/%d images processed successfully", len(results), len(paths))
    return results


def compose_3x3_grid(
    image_paths: list[Path],
    output_path: Path,
    cell_size: int = 360,
    gap: int = 4,
    background: tuple = (255, 255, 255),
) -> Path | None:
    """
    Compose up to 9 images into a 3x3 grid image.
    Used for trend cards and report sections.

    Args:
        image_paths  — list of up to 9 processed image paths
        output_path  — where to save the grid JPEG
        cell_size    — each cell is cell_size x cell_size
        gap          — px gap between cells
        background   — RGB background color

    Returns output_path on success, None on error.
    """
    try:
        from PIL import Image as PILImage
    except ImportError:
        logger.error("Pillow not installed")
        return None

    if not image_paths:
        return None

    cols = 3
    rows = min(3, (len(image_paths) + cols - 1) // cols)
    canvas_w = cols * cell_size + (cols - 1) * gap
    canvas_h = rows * cell_size + (rows - 1) * gap

    canvas = PILImage.new("RGB", (canvas_w, canvas_h), color=background)

    for idx, img_path in enumerate(image_paths[:9]):
        col = idx % cols
        row = idx // cols
        x = col * (cell_size + gap)
        y = row * (cell_size + gap)

        try:
            cell_img = PILImage.open(img_path).convert("RGB")
            cell_img = cell_img.resize((cell_size, cell_size), getattr(PILImage, 'Resampling', PILImage).LANCZOS)
            canvas.paste(cell_img, (x, y))
        except Exception as exc:
            logger.warning("[processor] Grid: failed to load %s: %s", img_path.name, exc)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output_path, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    logger.info("[processor] Grid saved: %s (%dx%d)", output_path.name, canvas_w, canvas_h)
    return output_path
