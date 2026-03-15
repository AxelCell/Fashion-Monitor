"""
HTML Report
===========
Renders the full report as a single HTML string using Jinja2 templates.
Used by both the PDF generator (WeasyPrint) and for email delivery.
Images are base64-encoded in report_context so the HTML is self-contained.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = Path(__file__).parent / "templates"


def _get_env():
    """Return a Jinja2 Environment configured for our templates directory."""
    try:
        from jinja2 import Environment, FileSystemLoader, select_autoescape
        return Environment(
            loader=FileSystemLoader(str(_TEMPLATE_DIR)),
            autoescape=select_autoescape(["html"]),
        )
    except ImportError:
        raise ImportError("Jinja2 not installed. Run: pip install Jinja2")


def render_full_html(report_context: dict) -> str:
    """
    Render the complete fashion report as a single HTML string.
    All sections are concatenated into one document.
    """
    env = _get_env()

    sections = []

    # 1. Cover
    cover_tmpl = env.get_template("cover.html")
    sections.append(cover_tmpl.render(**report_context))

    # 2. Womenswear trends
    if report_context.get("womenswear_trends"):
        trend_tmpl = env.get_template("trend_section.html")
        sections.append(trend_tmpl.render(
            trends=report_context["womenswear_trends"],
            **{k: v for k, v in report_context.items() if k != "trends"}
        ))

    # 3. Menswear trends
    if report_context.get("menswear_trends"):
        trend_tmpl = env.get_template("trend_section.html")
        sections.append(trend_tmpl.render(
            trends=report_context["menswear_trends"],
            **{k: v for k, v in report_context.items() if k != "trends"}
        ))

    # 4. Unisex trends
    if report_context.get("unisex_trends"):
        trend_tmpl = env.get_template("trend_section.html")
        sections.append(trend_tmpl.render(
            trends=report_context["unisex_trends"],
            **{k: v for k, v in report_context.items() if k != "trends"}
        ))

    # 5. Accessory trends
    if report_context.get("accessory_trends"):
        trend_tmpl = env.get_template("trend_section.html")
        sections.append(trend_tmpl.render(
            trends=report_context["accessory_trends"],
            **{k: v for k, v in report_context.items() if k != "trends"}
        ))

    # 6. What's Fading
    if report_context.get("fading_trends"):
        fading_tmpl = env.get_template("whats_fading.html")
        sections.append(fading_tmpl.render(**report_context))

    # 7. Seasonal Color Palette
    if report_context.get("palette_colors"):
        palette_tmpl = env.get_template("color_palette.html")
        sections.append(palette_tmpl.render(**report_context))

    # 8. Skin Type Guide
    if report_context.get("skin_guide"):
        skin_tmpl = env.get_template("skin_type_guide.html")
        sections.append(skin_tmpl.render(**report_context))

    # 9. Predictions
    if report_context.get("predictions"):
        pred_tmpl = env.get_template("predictions.html")
        sections.append(pred_tmpl.render(**report_context))

    # 10. Back cover
    back_tmpl = env.get_template("back_cover.html")
    sections.append(back_tmpl.render(**report_context))

    # Build the full HTML document directly
    css = report_context.get("css", "")
    print_css = report_context.get("print_css", "") if report_context.get("print_mode") else ""
    issue = report_context.get("issue_number", 1)

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Fashion Report — Issue #{issue}</title>
  <style>{css}</style>
  {'<style>' + print_css + '</style>' if print_css else ''}
</head>
<body>
{"".join(sections)}
</body>
</html>"""

    return full_html


def _strip_images_from_trends(trends: list[dict], max_trends: int = 10) -> list[dict]:
    """Strip base64 images from trends to keep emails lightweight."""
    stripped = []
    for t in trends[:max_trends]:
        clean = {**t, "image_srcs": []}
        stripped.append(clean)
    return stripped


def render_email_html(report_context: dict, subscriber: dict) -> str:
    """
    Render a personalized email-safe HTML version of the report.
    Strips base64 images to keep email size under limits.
    """
    skin_type = subscriber.get("skin_type", "")
    gender_pref = subscriber.get("gender_pref", "unisex")

    ctx = dict(report_context)

    # Strip heavy base64 images — emails must be lightweight
    ctx["cover_images"] = []
    ctx["womenswear_trends"] = _strip_images_from_trends(ctx.get("womenswear_trends", []))
    ctx["menswear_trends"] = _strip_images_from_trends(ctx.get("menswear_trends", []))
    ctx["unisex_trends"] = _strip_images_from_trends(ctx.get("unisex_trends", []))
    ctx["accessory_trends"] = _strip_images_from_trends(ctx.get("accessory_trends", []))

    # Filter trends by gender pref
    if gender_pref == "womenswear":
        ctx["menswear_trends"] = []
    elif gender_pref == "menswear":
        ctx["womenswear_trends"] = []

    # Move subscriber's skin type to top of skin_guide
    skin_guide = ctx.get("skin_guide", {})
    if skin_type and skin_type in skin_guide:
        ordered = {skin_type: skin_guide[skin_type]}
        ordered.update({k: v for k, v in skin_guide.items() if k != skin_type})
        ctx["skin_guide"] = ordered

    return render_full_html(ctx)
