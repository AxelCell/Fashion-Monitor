"""Tests for email system — no actual sends."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from unittest.mock import patch, MagicMock
from email_system.subscriber_manager import (
    add_subscriber, unsubscribe_by_email, list_subscribers,
)


class MockSubscriber:
    def __init__(self, email, name="", skin_type="", gender_pref="unisex"):
        self.id = 1
        self.email = email
        self.name = name
        self.skin_type = skin_type
        self.gender_pref = gender_pref
        self.is_active = True
        self.unsubscribe_token = "test-token-123"
        import datetime
        self.subscribed_at = datetime.datetime.now()


class TestSubscriberManager:
    def _make_session(self, existing=None):
        session = MagicMock()
        query = MagicMock()
        session.query.return_value = query
        query.filter_by.return_value = query
        query.filter.return_value = query
        query.order_by.return_value = query
        query.desc.return_value = query
        query.first.return_value = existing
        query.all.return_value = [existing] if existing else []
        query.count.return_value = 1 if existing else 0
        return session

    def test_add_new_subscriber(self):
        session = self._make_session(existing=None)
        # Make flush() set sub.id on the added object
        def fake_flush():
            for call in session.add.call_args_list:
                obj = call[0][0]
                if hasattr(obj, 'id') and obj.id is None:
                    obj.id = 1
        session.flush = fake_flush
        with patch("email_system.subscriber_manager._trigger_welcome"):
            result = add_subscriber("test@example.com", session=session, send_welcome=False)
        assert result is not None

    def test_invalid_email_rejected(self):
        session = self._make_session()
        result = add_subscriber("not-an-email", session=session, send_welcome=False)
        assert result is None

    def test_empty_email_rejected(self):
        session = self._make_session()
        result = add_subscriber("", session=session, send_welcome=False)
        assert result is None

    def test_unsubscribe_by_email(self):
        sub = MockSubscriber("sub@example.com")
        session = self._make_session(existing=sub)
        ok = unsubscribe_by_email("sub@example.com", session)
        assert ok is True
        assert sub.is_active is False

    def test_unsubscribe_nonexistent(self):
        session = self._make_session(existing=None)
        ok = unsubscribe_by_email("nobody@example.com", session)
        assert ok is False


class TestEmailSender:
    def test_send_skipped_when_not_configured(self):
        from email_system.email_sender import send_single
        from unittest.mock import patch
        with patch("email_system.email_sender.config") as mock_config:
            mock_config.GMAIL_APP_PASSWORD = ""
            mock_config.GMAIL_FROM_ADDRESS = ""
            mock_config.GMAIL_FROM_NAME = "Test"
            result = send_single("test@test.com", "Subject", "<p>Body</p>")
            assert result is False
