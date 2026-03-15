"""
Welcome Email
=============
Sends a welcome email to new subscribers with a sample trend card attachment.
"""
from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_TEMPLATE_PATH = Path(__file__).parent / "templates" / "welcome.html"


def send_welcome_email(subscriber) -> bool:
    """Send welcome email to a new subscriber. Returns True on success."""
    from email_system.email_sender import send_single
    from config.settings import config

    html = _build_welcome_html(subscriber)
    subject = "Welcome to Fashion Report"

    # Attach latest trend card if available
    card_dir = config.BASE_DIR / ".tmp" / "trend_cards"
    attachment = None
    if card_dir.exists():
        cards = sorted(card_dir.glob("*.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
        if cards:
            attachment = cards[0]

    ok = send_single(
        to_email=subscriber.email,
        subject=subject,
        html_body=html,
        to_name=subscriber.name or "",
        pdf_attachment=attachment,
    )
    if ok:
        logger.info("[welcome] Sent to %s", subscriber.email)
    return ok


def _build_welcome_html(subscriber) -> str:
    """Build welcome email HTML."""
    if _TEMPLATE_PATH.exists():
        from jinja2 import Template
        tmpl = Template(_TEMPLATE_PATH.read_text(encoding="utf-8"))
        return tmpl.render(
            name=subscriber.name or "there",
            email=subscriber.email,
            unsubscribe_token=subscriber.unsubscribe_token,
        )

    # Fallback inline template
    name = subscriber.name or "there"
    token = subscriber.unsubscribe_token
    return f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"></head>
<body style="font-family: Georgia, serif; max-width: 600px; margin: 0 auto; padding: 40px 20px; color: #1a1a1a;">
  <h1 style="font-size: 2rem; font-weight: 400; margin-bottom: 8px;">Fashion Report</h1>
  <p style="color: #737373; font-size: 0.85rem; letter-spacing: 0.1em; text-transform: uppercase; margin-bottom: 32px;">Your monthly trend digest</p>

  <p>Hi {name},</p>
  <p style="margin-top: 16px; line-height: 1.8;">
    Welcome! You're now subscribed to Fashion Report — a monthly deep-dive into
    the trends shaping fashion right now. Every issue includes trend breakdowns,
    seasonal color palettes, and personalized color guides matched to your skin tone.
  </p>

  <p style="margin-top: 24px; line-height: 1.8;">
    Your first issue will arrive on the 1st of next month. Until then, enjoy the
    sample trend card attached.
  </p>

  <hr style="border: none; border-top: 1px solid #e5e5e5; margin: 32px 0;">

  <p style="font-size: 0.75rem; color: #9ca3af;">
    Don't want these emails? <a href="https://fashionreport.local/unsubscribe?token={token}" style="color: #9ca3af;">Unsubscribe</a>
  </p>
</body>
</html>
"""
