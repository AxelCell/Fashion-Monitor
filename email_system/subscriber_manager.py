"""
Subscriber Manager
==================
Add, unsubscribe, and list subscribers. Each subscriber gets a UUID4
unsubscribe token. Welcome email is triggered on add.

Table: subscribers (email, name, gender_pref, skin_type, unsubscribe_token, is_active, subscribed_at)
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

VALID_SKIN_TYPES = {
    "fair_cool", "fair_warm", "medium_cool", "medium_warm",
    "medium_olive", "deep_cool", "deep_warm", "deep_neutral", "",
}
VALID_GENDER_PREFS = {"womenswear", "menswear", "unisex", ""}


def add_subscriber(
    email: str,
    name: str = "",
    gender_pref: str = "unisex",
    skin_type: str = "",
    session=None,
    send_welcome: bool = True,
) -> "Subscriber | None":
    """
    Add a new subscriber. Returns the Subscriber ORM object, or None if already exists.

    FastAPI-handler-ready signature.
    """
    from database.models import Subscriber

    email = email.strip().lower()
    if not email or "@" not in email:
        logger.warning("[subscribers] Invalid email: %s", email)
        return None

    if gender_pref not in VALID_GENDER_PREFS:
        gender_pref = "unisex"
    if skin_type not in VALID_SKIN_TYPES:
        skin_type = ""

    existing = session.query(Subscriber).filter_by(email=email).first()
    if existing:
        if not existing.is_active:
            existing.is_active = True
            existing.name = name or existing.name
            logger.info("[subscribers] Re-activated: %s", email)
            return existing
        logger.info("[subscribers] Already subscribed: %s", email)
        return existing

    sub = Subscriber(
        email=email,
        name=name.strip(),
        gender_pref=gender_pref,
        skin_type=skin_type,
        unsubscribe_token=str(uuid.uuid4()),
        is_active=True,
    )
    session.add(sub)
    session.flush()
    logger.info("[subscribers] Added: %s (id=%d)", email, sub.id)

    if send_welcome:
        _trigger_welcome(sub)

    return sub


def unsubscribe(token: str, session) -> bool:
    """
    Unsubscribe via UUID4 token. Returns True if found and deactivated.
    FastAPI-handler-ready: GET /unsubscribe?token=<uuid>
    """
    from database.models import Subscriber

    sub = session.query(Subscriber).filter_by(unsubscribe_token=token).first()
    if not sub:
        logger.warning("[subscribers] Unsubscribe token not found: %s", token)
        return False

    sub.is_active = False
    logger.info("[subscribers] Unsubscribed: %s", sub.email)
    return True


def unsubscribe_by_email(email: str, session) -> bool:
    """Unsubscribe directly by email (admin use)."""
    from database.models import Subscriber

    sub = session.query(Subscriber).filter_by(email=email.strip().lower()).first()
    if not sub:
        return False
    sub.is_active = False
    logger.info("[subscribers] Unsubscribed by email: %s", email)
    return True


def list_subscribers(session, active_only: bool = True) -> list:
    """Return list of Subscriber ORM objects."""
    from database.models import Subscriber

    query = session.query(Subscriber)
    if active_only:
        query = query.filter_by(is_active=True)
    return query.order_by(Subscriber.subscribed_at.desc()).all()


def get_subscriber_count(session) -> dict:
    """Return {total, active} counts."""
    from database.models import Subscriber

    total = session.query(Subscriber).count()
    active = session.query(Subscriber).filter_by(is_active=True).count()
    return {"total": total, "active": active}


def _trigger_welcome(subscriber) -> None:
    """Fire welcome email asynchronously (best-effort)."""
    try:
        from email_system.welcome_email import send_welcome_email
        send_welcome_email(subscriber)
    except Exception as exc:
        logger.warning("[subscribers] Welcome email failed for %s: %s",
                       subscriber.email, exc)
