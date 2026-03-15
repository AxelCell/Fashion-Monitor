"""
PDF Generator
=============
Renders the full report HTML → PDF using WeasyPrint.

Outputs to .tmp/reports/YYYY-MM/fashion-report-issue-N.pdf
Images are embedded as base64 data URIs (no file:// URI issues on Windows).
Logo is embedded the same way.
"""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

from config.settings import config

logger = logging.getLogger(__name__)


def generate_pdf(
    report_context: dict,
    output_path: Path | None = None,
    issue_number: int | None = None,
) -> Path | None:
    """
    Render the full fashion report as a PDF.

    Args:
        report_context — dict from report_builder.build_report_context()
        output_path    — where to save the PDF (auto-generated if None)
        issue_number   — overrides report_context value if given

    Returns Path to PDF file on success, None on error.
    """
    try:
        from weasyprint import HTML, CSS
    except ImportError:
        logger.error("WeasyPrint not installed. Run: pip install weasyprint")
        return None

    from report.html_report import render_full_html

    # Force print mode CSS
    ctx = {**report_context, "print_mode": True}

    html_str = render_full_html(ctx)

    if output_path is None:
        issue = issue_number or ctx.get("issue_number", 1)
        month_dir = config.REPORT_OUTPUT_DIR / date.today().strftime("%Y-%m")
        month_dir.mkdir(parents=True, exist_ok=True)
        output_path = month_dir / f"fashion-report-issue-{issue}.pdf"

    try:
        logger.info("[pdf] Rendering PDF → %s", output_path)
        html_obj = HTML(string=html_str, base_url=str(config.BASE_DIR))
        html_obj.write_pdf(str(output_path))
        size_kb = output_path.stat().st_size // 1024
        logger.info("[pdf] PDF saved: %s (%d KB)", output_path.name, size_kb)
        return output_path
    except Exception as exc:
        logger.error("[pdf] WeasyPrint render failed: %s", exc, exc_info=True)
        return None


def save_intermediate_html(html_str: str, issue_number: int) -> Path:
    """Save intermediate HTML for debugging before PDF conversion."""
    out_dir = config.BASE_DIR / ".tmp" / "rendered_html"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"fashion-report-issue-{issue_number}.html"
    path.write_text(html_str, encoding="utf-8")
    logger.info("[pdf] Intermediate HTML saved: %s", path)
    return path
