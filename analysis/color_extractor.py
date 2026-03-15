"""
Color Extractor
===============
Extracts dominant colors from a single image using k-means clustering.

Method:
  1. Resize image to 150x150 (speed — color distribution, not detail)
  2. Flatten to pixel array
  3. Filter near-black and near-white pixels (background noise)
  4. Run k-means with k=5 clusters
  5. Return cluster centers sorted by cluster size (most dominant first)
  6. Convert RGB cluster centers to hex strings

Requires: scikit-learn, Pillow, numpy
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

K_COLORS = 5              # number of dominant colors to extract
RESIZE_FOR_KMEANS = 150   # px — resize before clustering for speed
MIN_BRIGHTNESS = 20       # filter near-black pixels (0-255 scale)
MAX_BRIGHTNESS = 235      # filter near-white pixels


def rgb_to_hex(r: float, g: float, b: float) -> str:
    """Convert RGB values (0-255) to hex string like #A3C4F1."""
    return "#{:02X}{:02X}{:02X}".format(int(r), int(g), int(b))


def extract_dominant_colors(
    image_path: Path,
    k: int = K_COLORS,
) -> list[str]:
    """
    Extract k dominant colors from an image file.

    Returns a list of hex color strings ordered by cluster size (most dominant first).
    Returns [] on error.
    """
    try:
        import numpy as np
        from PIL import Image as PILImage
        from sklearn.cluster import KMeans
    except ImportError as exc:
        logger.error("[color_extractor] Missing dependency: %s", exc)
        return []

    try:
        img = PILImage.open(image_path).convert("RGB")
        resample = getattr(PILImage, 'Resampling', PILImage).LANCZOS
        img = img.resize((RESIZE_FOR_KMEANS, RESIZE_FOR_KMEANS), resample)

        arr = np.array(img, dtype=np.float32)
        pixels = arr.reshape(-1, 3)

        # Filter near-black and near-white (background/noise)
        brightness = pixels.mean(axis=1)
        mask = (brightness > MIN_BRIGHTNESS) & (brightness < MAX_BRIGHTNESS)
        filtered = pixels[mask]

        if len(filtered) < max(k, 10):
            # Not enough non-background pixels — use all pixels
            filtered = pixels

        if len(filtered) == 0:
            logger.warning("[color_extractor] No valid pixels in %s", image_path.name)
            return []

        # k-means clustering
        kmeans = KMeans(n_clusters=min(k, len(filtered)), random_state=42, n_init=10)
        kmeans.fit(filtered)

        centers = kmeans.cluster_centers_
        labels = kmeans.labels_

        # Count pixels per cluster
        counts = [(sum(labels == i), centers[i]) for i in range(len(centers))]
        counts.sort(key=lambda x: x[0], reverse=True)

        return [rgb_to_hex(*center) for _, center in counts]

    except Exception as exc:
        logger.warning("[color_extractor] Failed on %s: %s", image_path.name, exc)
        return []


def extract_colors_batch(
    image_paths: list[Path],
    k: int = K_COLORS,
) -> dict[str, list[str]]:
    """
    Extract dominant colors from multiple images.
    Returns {image_path_str: [hex_colors]} dict.
    """
    results = {}
    for path in image_paths:
        colors = extract_dominant_colors(path, k)
        results[str(path)] = colors
    logger.info(
        "[color_extractor] Extracted colors from %d/%d images",
        sum(1 for v in results.values() if v),
        len(image_paths),
    )
    return results


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert #RRGGBB hex string to (R, G, B) tuple."""
    hex_color = hex_color.lstrip("#")
    return (
        int(hex_color[0:2], 16),
        int(hex_color[2:4], 16),
        int(hex_color[4:6], 16),
    )


def hex_to_hsl(hex_color: str) -> tuple[float, float, float]:
    """
    Convert hex color to HSL (hue 0-360, saturation 0-100, lightness 0-100).
    """
    import colorsys
    r, g, b = hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return (h * 360, s * 100, l * 100)


def color_name_from_hsl(h: float, s: float, l: float) -> str:
    """
    Map HSL values to a human-readable color name.
    Very approximate — for display in the palette section.
    """
    if l < 12:
        return "Black"
    if l > 88:
        return "White"
    if s < 10:
        if l < 35:
            return "Dark Gray"
        if l > 65:
            return "Light Gray"
        return "Gray"

    if h < 15 or h >= 345:
        return "Red" if s > 50 else "Dusty Rose"
    if h < 40:
        return "Orange" if s > 60 else ("Rust" if l < 45 else "Peach")
    if h < 65:
        return "Yellow" if s > 60 else ("Mustard" if l < 50 else "Butter")
    if h < 150:
        if l < 30:
            return "Forest Green"
        return "Green" if s > 50 else ("Sage" if l < 60 else "Mint")
    if h < 190:
        return "Teal" if s > 40 else "Slate"
    if h < 250:
        return "Blue" if s > 50 else ("Powder Blue" if l > 60 else "Navy")
    if h < 290:
        return "Purple" if s > 50 else "Lavender"
    if h < 330:
        return "Pink" if l > 60 else ("Mauve" if l > 40 else "Burgundy")
    return "Rose"


def name_hex_color(hex_color: str) -> str:
    """Get a human-readable name for a hex color."""
    h, s, l = hex_to_hsl(hex_color)
    return color_name_from_hsl(h, s, l)
