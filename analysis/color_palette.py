"""
Color Palette Builder
=====================
Builds the seasonal color palette for the report by aggregating
dominant colors from all trend images, weighted by their trend score.

Algorithm:
  1. Collect all hex colors extracted from images of top-20 trends
  2. Weight each color by the trend score of its source trend
  3. Cluster the weighted colors in RGB space (k-means, k=10)
  4. Rank clusters by total weighted frequency
  5. Name each cluster color and write to color_palettes DB table

Output: 8-10 hex codes that represent the season's dominant colors,
each linked to the trends that drove it.
"""
from __future__ import annotations

import json
import logging
from collections import defaultdict
from pathlib import Path

logger = logging.getLogger(__name__)

PALETTE_SIZE = 10        # target number of colors in the palette
MIN_PALETTE = 6          # minimum acceptable palette size
CLUSTER_K = 12           # k-means clusters before pruning to PALETTE_SIZE
TOP_TRENDS = 20          # pull colors from top N trends only
MIN_COLOR_DISTANCE = 25  # minimum RGB distance between palette colors (dedup)


def build_palette(
    trend_scores: list[dict],
    session,
    report_id: int | None = None,
) -> list[dict]:
    """
    Build the seasonal color palette.

    Args:
        trend_scores — list of {trend_id, slug, final_score, ...} from scoring
        session      — SQLAlchemy session
        report_id    — if set, writes results to color_palettes table

    Returns list of palette color dicts:
        {hex_code, color_name, palette_rank, trend_score, trend_ids, trend_keywords}
    """
    from database.models import Image as ImageModel, ColorPalette

    # Step 1: Collect all hex colors from top trends, weighted by score
    weighted_colors: list[tuple[str, float]] = []   # (hex, weight)
    trend_color_map: dict[str, list[int]] = defaultdict(list)  # hex -> [trend_ids]
    trend_keyword_map: dict[str, list[str]] = defaultdict(list)  # hex -> [keywords]

    top_trends = sorted(trend_scores, key=lambda t: t.get("final_score", 0), reverse=True)[:TOP_TRENDS]

    for trend in top_trends:
        trend_id = trend.get("trend_id") or trend.get("id")
        keyword = trend.get("keyword", trend.get("slug", ""))
        score = float(trend.get("final_score", 1.0))

        if not trend_id:
            continue

        # Get images for this trend
        images = (
            session.query(ImageModel)
            .filter_by(trend_id=trend_id)
            .limit(9)
            .all()
        )

        for img in images:
            if not img.dominant_colors:
                continue
            try:
                colors = json.loads(img.dominant_colors) if isinstance(img.dominant_colors, str) else img.dominant_colors
            except Exception:
                continue

            for hex_color in colors[:3]:  # top 3 dominant colors per image
                if not hex_color or not hex_color.startswith("#"):
                    continue
                weighted_colors.append((hex_color, score))
                trend_color_map[hex_color].append(trend_id)
                trend_keyword_map[hex_color].append(keyword)

    if not weighted_colors:
        logger.warning("[palette] No colors found from trend images.")
        return []

    logger.info("[palette] Collected %d weighted color samples from %d trends",
                len(weighted_colors), len(top_trends))

    # Step 2: Cluster in RGB space
    palette_colors = _cluster_colors(weighted_colors)

    if not palette_colors:
        return []

    # Step 3: Build result dicts with trend links
    from analysis.color_extractor import name_hex_color

    results = []
    for rank, (hex_color, total_weight) in enumerate(palette_colors[:PALETTE_SIZE], 1):
        # Find trends linked to this hex (or near neighbors)
        linked_trend_ids = list(set(trend_color_map.get(hex_color, [])))
        linked_keywords = list(set(trend_keyword_map.get(hex_color, [])))

        color_name = name_hex_color(hex_color)

        results.append({
            "hex_code": hex_color,
            "color_name": color_name,
            "palette_rank": rank,
            "trend_score": round(total_weight, 1),
            "trend_ids": linked_trend_ids[:5],
            "trend_keywords": linked_keywords[:5],
        })

    # Step 4: Write to DB
    if report_id and session:
        _write_to_db(results, report_id, session)

    logger.info("[palette] Built palette with %d colors. Top: %s (%s)",
                len(results),
                results[0]["hex_code"] if results else "none",
                results[0]["color_name"] if results else "—")
    return results


def _cluster_colors(
    weighted_colors: list[tuple[str, float]],
) -> list[tuple[str, float]]:
    """
    Cluster hex colors in RGB space using k-means.
    Returns list of (representative_hex, total_weight) sorted by weight desc.
    """
    try:
        import numpy as np
        from sklearn.cluster import KMeans
        from analysis.color_extractor import hex_to_rgb

        # Build weighted pixel array
        rgb_arr = []
        weights = []
        hexes = []

        for hex_color, weight in weighted_colors:
            try:
                r, g, b = hex_to_rgb(hex_color)
                rgb_arr.append([r, g, b])
                weights.append(weight)
                hexes.append(hex_color)
            except Exception:
                continue

        if not rgb_arr:
            return []

        X = np.array(rgb_arr, dtype=np.float32)
        w = np.array(weights, dtype=np.float32)

        k = min(CLUSTER_K, len(X))
        kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
        kmeans.fit(X, sample_weight=w)

        centers = kmeans.cluster_centers_
        labels = kmeans.labels_

        # Sum weights per cluster
        cluster_weights = []
        for i in range(k):
            mask = labels == i
            total_w = float(w[mask].sum())
            center_hex = "#{:02X}{:02X}{:02X}".format(
                int(centers[i][0]), int(centers[i][1]), int(centers[i][2])
            )
            cluster_weights.append((center_hex, total_w))

        # Sort by total weight desc
        cluster_weights.sort(key=lambda x: x[1], reverse=True)

        # Remove colors too similar to already-selected ones
        final = _deduplicate_by_distance(cluster_weights)
        return final

    except ImportError as exc:
        logger.error("[palette] Missing dependency for clustering: %s", exc)
        # Fallback: just return most frequent colors without clustering
        from collections import Counter
        freq = Counter(h for h, _ in weighted_colors)
        return [(hex_color, float(count)) for hex_color, count in freq.most_common(PALETTE_SIZE)]
    except Exception as exc:
        logger.error("[palette] Clustering failed: %s", exc)
        return []


def _deduplicate_by_distance(
    colors: list[tuple[str, float]],
) -> list[tuple[str, float]]:
    """
    Remove colors that are too similar (RGB distance < MIN_COLOR_DISTANCE)
    to a higher-ranked color already in the result.
    """
    from analysis.color_extractor import hex_to_rgb
    import math

    result = []
    for hex_color, weight in colors:
        try:
            r1, g1, b1 = hex_to_rgb(hex_color)
        except Exception:
            continue

        too_close = False
        for selected_hex, _ in result:
            try:
                r2, g2, b2 = hex_to_rgb(selected_hex)
                dist = math.sqrt((r1-r2)**2 + (g1-g2)**2 + (b1-b2)**2)
                if dist < MIN_COLOR_DISTANCE:
                    too_close = True
                    break
            except Exception:
                continue

        if not too_close:
            result.append((hex_color, weight))

    return result


def _write_to_db(
    palette: list[dict],
    report_id: int,
    session,
) -> None:
    """Write color palette to color_palettes table."""
    from database.models import ColorPalette

    for item in palette:
        row = ColorPalette(
            report_id=report_id,
            hex_code=item["hex_code"],
            color_name=item["color_name"],
            palette_rank=item["palette_rank"],
            trend_ids=json.dumps(item.get("trend_ids", [])),
            ai_pairing_note=None,  # filled by ai_writer in Phase 4
        )
        session.add(row)
    logger.info("[palette] Wrote %d palette colors to DB (report_id=%d)", len(palette), report_id)
