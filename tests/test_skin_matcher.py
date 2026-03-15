"""Tests for skin type color matching."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from analysis.skin_type_matcher import (
    color_affinity_for_skin_type, match_colors_for_skin_type,
    SKIN_TYPES, SKIN_TYPE_DISPLAY,
)
from analysis.color_extractor import hex_to_hsl, name_hex_color, rgb_to_hex


class TestColorExtractor:
    def test_rgb_to_hex(self):
        assert rgb_to_hex(255, 0, 0) == "#FF0000"
        assert rgb_to_hex(0, 255, 0) == "#00FF00"
        assert rgb_to_hex(0, 0, 0)   == "#000000"

    def test_hex_to_hsl_black(self):
        h, s, l = hex_to_hsl("#000000")
        assert l < 5

    def test_hex_to_hsl_white(self):
        h, s, l = hex_to_hsl("#FFFFFF")
        assert l > 95

    def test_name_hex_black(self):    assert name_hex_color("#000000") == "Black"
    def test_name_hex_white(self):    assert name_hex_color("#FFFFFF") == "White"
    def test_name_hex_navy(self):     assert "Blue" in name_hex_color("#001F5B") or "Navy" in name_hex_color("#001F5B")


class TestSkinTypeMatcher:
    def test_all_skin_types_defined(self):
        assert len(SKIN_TYPES) == 8

    def test_all_skin_types_have_display_names(self):
        for st in SKIN_TYPES:
            assert st in SKIN_TYPE_DISPLAY

    def test_affinity_returns_float(self):
        affinity = color_affinity_for_skin_type("#A3C4F1", "fair_cool")
        assert isinstance(affinity, float)
        assert -1.0 <= affinity <= 1.0

    def test_flattering_color_has_positive_affinity(self):
        # Powder blue should flatter fair_cool skin
        affinity = color_affinity_for_skin_type("#B0C8E8", "fair_cool")
        assert affinity > 0

    def test_avoid_color_reduces_affinity(self):
        # Orange/mustard should score lower for fair_cool
        affinity_mustard = color_affinity_for_skin_type("#D4A017", "fair_cool")
        affinity_blue    = color_affinity_for_skin_type("#4A90D9", "fair_cool")
        assert affinity_blue >= affinity_mustard

    def test_match_returns_colors(self):
        palette = [
            {"hex_code": "#B0C8E8", "color_name": "Powder Blue", "trend_score": 80, "trend_keywords": ["denim"]},
            {"hex_code": "#D4A017", "color_name": "Mustard",     "trend_score": 60, "trend_keywords": ["oversized"]},
            {"hex_code": "#8B1A1A", "color_name": "Burgundy",    "trend_score": 70, "trend_keywords": ["velvet"]},
        ]
        matches = match_colors_for_skin_type("fair_cool", palette, count=3)
        assert len(matches) <= 3
        assert all(hasattr(m, "hex_color") for m in matches)

    def test_match_sorted_by_score(self):
        palette = [
            {"hex_code": "#B0C8E8", "color_name": "Blue",    "trend_score": 90, "trend_keywords": []},
            {"hex_code": "#888888", "color_name": "Gray",    "trend_score": 20, "trend_keywords": []},
        ]
        matches = match_colors_for_skin_type("fair_cool", palette, count=2)
        if len(matches) >= 2:
            assert matches[0].final_match_score >= matches[1].final_match_score
