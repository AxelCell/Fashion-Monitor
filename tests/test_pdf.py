"""Smoke tests for report HTML rendering (no PDF generation required)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest


def _minimal_context() -> dict:
    return {
        "report_title": "Fashion Report",
        "issue_number": 1,
        "season_label": "Spring 2026",
        "report_date": "March 2026",
        "trend_count": 3,
        "source_count": 5,
        "logo_src": "",
        "cover_images": [],
        "womenswear_trends": [
            {
                "keyword": "quiet luxury",
                "display_name": "Quiet Luxury",
                "category": "Aesthetics",
                "gender_segment": "womenswear",
                "lifecycle_stage": "Peak",
                "final_score": 85.0,
                "score": 85.0,
                "velocity": 0.2,
                "image_srcs": [],
                "description": "Understated elegance defines this season.",
            }
        ],
        "menswear_trends": [],
        "unisex_trends": [],
        "accessory_trends": [],
        "fading_trends": [],
        "palette_colors": [
            {"hex_code": "#B0C8E8", "color_name": "Powder Blue", "palette_rank": 1,
             "trend_ids": [], "ai_pairing_note": "Pair with cream trousers."}
        ],
        "skin_guide": {},
        "predictions": [],
        "css": "",
        "print_css": "",
        "print_mode": False,
    }


class TestHTMLReport:
    def test_render_returns_string(self):
        from report.html_report import render_full_html
        ctx = _minimal_context()
        html = render_full_html(ctx)
        assert isinstance(html, str)
        assert len(html) > 100

    def test_html_contains_trend_name(self):
        from report.html_report import render_full_html
        ctx = _minimal_context()
        html = render_full_html(ctx)
        assert "Quiet Luxury" in html

    def test_html_contains_palette_color(self):
        from report.html_report import render_full_html
        ctx = _minimal_context()
        html = render_full_html(ctx)
        assert "#B0C8E8" in html

    def test_html_is_valid_document(self):
        from report.html_report import render_full_html
        ctx = _minimal_context()
        html = render_full_html(ctx)
        assert "<!DOCTYPE html>" in html
        assert "<html" in html
        assert "</html>" in html

    def test_empty_sections_handled(self):
        from report.html_report import render_full_html
        ctx = _minimal_context()
        ctx["womenswear_trends"] = []
        ctx["palette_colors"] = []
        html = render_full_html(ctx)
        assert isinstance(html, str)

    def test_email_personalisation(self):
        from report.html_report import render_email_html
        ctx = _minimal_context()
        ctx["menswear_trends"] = [
            {"keyword": "tailored suit", "display_name": "Tailored Suit",
             "category": "Silhouettes", "gender_segment": "menswear",
             "lifecycle_stage": "Rising", "final_score": 70.0, "score": 70.0,
             "velocity": 0.3, "image_srcs": [], "description": ""}
        ]
        sub = {"email": "test@test.com", "name": "Jane",
               "skin_type": "fair_cool", "gender_pref": "womenswear"}
        html = render_email_html(ctx, sub)
        # Menswear should be filtered out for womenswear subscriber
        assert "Tailored Suit" not in html
