"""
Email Sender
============
Sends emails via Gmail SMTP_SSL using smtplib.
Rate limited to 1 email per 2 seconds.
Logs every send attempt to email_log table.

Requires: GMAIL_APP_PASSWORD and GMAIL_FROM_ADDRESS in .env
"""
from __future__ import annotations

import logging
import smtplib
import ssl
import time
from datetime import datetime, timezone
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

from config.settings import config

logger = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
SEND_RATE_SECS = 2.0


def _build_message(
    to_email: str,
    to_name: str,
    subject: str,
    html_body: str,
    pdf_attachment: Path | None = None,
) -> MIMEMultipart:
    """Build a multipart email message."""
    msg = MIMEMultipart("mixed")
    msg["Subject"] = subject
    msg["From"] = f"{config.GMAIL_FROM_NAME} <{config.GMAIL_FROM_ADDRESS}>"
    msg["To"] = f"{to_name} <{to_email}>" if to_name else to_email

    # HTML body
    alt = MIMEMultipart("alternative")
    alt.attach(MIMEText(html_body, "html", "utf-8"))
    msg.attach(alt)

    # PDF attachment
    if pdf_attachment and pdf_attachment.exists():
        with open(pdf_attachment, "rb") as f:
            pdf_data = f.read()
        attachment = MIMEApplication(pdf_data, _subtype="pdf")
        attachment.add_header(
            "Content-Disposition",
            "attachment",
            filename=pdf_attachment.name,
        )
        msg.attach(attachment)

    return msg


def _send_one(
    to_email: str,
    subject: str,
    html_body: str,
    to_name: str = "",
    pdf_attachment: Path | None = None,
) -> bool:
    """Send a single email. Returns True on success."""
    if not config.GMAIL_APP_PASSWORD or not config.GMAIL_FROM_ADDRESS:
        logger.warning("[email] Gmail not configured — skipping send to %s", to_email)
        return False

    msg = _build_message(to_email, to_name, subject, html_body, pdf_attachment)

    try:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx) as server:
            server.login(config.GMAIL_FROM_ADDRESS, config.GMAIL_APP_PASSWORD)
            server.sendmail(config.GMAIL_FROM_ADDRESS, to_email, msg.as_string())
        logger.info("[email] Sent to %s", to_email)
        return True
    except Exception as exc:
        logger.error("[email] Failed to send to %s: %s", to_email, exc)
        return False


def _log_email(
    subscriber_id: int,
    report_id: int | None,
    email_type: str,
    status: str,
    error_message: str,
    session,
) -> None:
    """Insert a row into email_log."""
    from database.models import EmailLog

    log = EmailLog(
        subscriber_id=subscriber_id,
        report_id=report_id,
        email_type=email_type,
        sent_at=datetime.now(timezone.utc),
        status=status,
        error_message=error_message or None,
    )
    session.add(log)


def send_monthly_report(
    report_context: dict,
    pdf_path: Path | None,
    report_id: int | None,
    session,
) -> int:
    """
    Send monthly report to all active subscribers.
    Personalizes each email (skin type section + gender pref).
    Returns count of successful sends.
    """
    from email_system.subscriber_manager import list_subscribers
    from report.html_report import render_email_html

    subscribers = list_subscribers(session, active_only=True)
    if not subscribers:
        logger.info("[email] No active subscribers")
        return 0

    issue = report_context.get("issue_number", 1)
    season = report_context.get("season_label", "")
    subject = f"Fashion Report #{issue} — {season}"

    sent = 0
    for sub in subscribers:
        sub_dict = {
            "email": sub.email,
            "name": sub.name,
            "skin_type": sub.skin_type or "",
            "gender_pref": sub.gender_pref or "unisex",
        }
        status = "failed"
        error_msg = ""
        try:
            html_body = render_email_html(report_context, sub_dict)
            ok = _send_one(
                to_email=sub.email,
                to_name=sub.name or "",
                subject=subject,
                html_body=html_body,
                pdf_attachment=pdf_path,
            )
            status = "sent" if ok else "failed"
            error_msg = "" if ok else "SMTP error"
            if ok:
                sent += 1
        except Exception as exc:
            status = "failed"
            error_msg = str(exc)
            logger.error("[email] Error for %s: %s", sub.email, exc)

        _log_email(sub.id, report_id, "monthly_report", status, error_msg, session)
        time.sleep(SEND_RATE_SECS)

    logger.info("[email] Monthly report: %d/%d sent", sent, len(subscribers))
    return sent


def send_single(
    to_email: str,
    subject: str,
    html_body: str,
    to_name: str = "",
    pdf_attachment: Path | None = None,
) -> bool:
    """Public convenience method for one-off sends (welcome, alerts)."""
    return _send_one(to_email, subject, html_body, to_name, pdf_attachment)
