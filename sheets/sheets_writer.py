"""
Google Sheets Writer
====================
Writes trend analysis output to a Google Spreadsheet via the Sheets API v4.
Uses OAuth2 credentials from credentials.json / token.json.

Tabs written:
  - Current Trends    — top scored trends this week
  - Color Trends      — trending colors with hex codes
  - Historical        — all scored trends by date
  - Subscribers       — subscriber list (read/write)

Requires:
  - credentials.json in project root (OAuth2 Desktop client)
  - GOOGLE_SHEET_ID in .env
  - google-api-python-client, google-auth installed
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime
from pathlib import Path

logger = logging.getLogger(__name__)

_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
]

_TAB_CURRENT = "Current Trends"
_TAB_COLORS = "Color Trends"
_TAB_HISTORICAL = "Historical"
_TAB_SUBSCRIBERS = "Subscribers"


class SheetsWriter:
    """Handles all Google Sheets write operations."""

    def __init__(self) -> None:
        self._service = None
        self._spreadsheet_id = os.getenv("GOOGLE_SHEET_ID", "")
        if not self._spreadsheet_id:
            raise ValueError("GOOGLE_SHEET_ID not set in .env")

    def _get_service(self):
        """Lazy-load authenticated Sheets service."""
        if self._service:
            return self._service

        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        from config.settings import config as _cfg
        creds_path = _cfg.CREDENTIALS_PATH
        token_path = _cfg.TOKEN_PATH

        creds = None
        if token_path.exists():
            creds = Credentials.from_authorized_user_file(str(token_path), _SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not creds_path.exists():
                    raise FileNotFoundError(
                        "credentials.json not found. Download OAuth2 Desktop "
                        "client JSON from Google Cloud Console."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(creds_path), _SCOPES
                )
                creds = flow.run_local_server(port=0)
            token_path.write_text(creds.to_json())

        self._service = build("sheets", "v4", credentials=creds)
        return self._service

    def _ensure_tab(self, sheet_name: str) -> None:
        """Create a tab if it doesn't exist."""
        service = self._get_service()
        meta = service.spreadsheets().get(
            spreadsheetId=self._spreadsheet_id
        ).execute()
        existing = [s["properties"]["title"] for s in meta.get("sheets", [])]
        if sheet_name not in existing:
            body = {
                "requests": [{
                    "addSheet": {
                        "properties": {"title": sheet_name}
                    }
                }]
            }
            service.spreadsheets().batchUpdate(
                spreadsheetId=self._spreadsheet_id, body=body
            ).execute()
            logger.info("Created tab: %s", sheet_name)

    def _write_tab(self, sheet_name: str, rows: list[list]) -> None:
        """Overwrite an entire tab with given rows (list of lists)."""
        self._ensure_tab(sheet_name)
        service = self._get_service()
        range_name = f"'{sheet_name}'!A1"
        service.spreadsheets().values().clear(
            spreadsheetId=self._spreadsheet_id,
            range=f"'{sheet_name}'",
        ).execute()
        service.spreadsheets().values().update(
            spreadsheetId=self._spreadsheet_id,
            range=range_name,
            valueInputOption="RAW",
            body={"values": rows},
        ).execute()
        logger.info("Written %d rows to tab '%s'", len(rows), sheet_name)

    # -----------------------------------------------------------------------
    # Public write methods
    # -----------------------------------------------------------------------

    def write_current_trends(self, trends: list[dict]) -> None:
        """
        Write current week's top trends to 'Current Trends' tab.
        Each trend dict must have: keyword, category, gender_segment,
        lifecycle_stage, final_score, velocity, mention_count.
        """
        today = date.today().isoformat()
        header = [
            "Rank", "Keyword", "Category", "Gender",
            "Lifecycle", "Score", "Velocity", "Mentions", "As Of",
        ]
        rows = [header]
        for i, t in enumerate(trends, 1):
            rows.append([
                i,
                t.get("keyword", ""),
                t.get("category", ""),
                t.get("gender_segment", ""),
                t.get("lifecycle_stage", ""),
                round(t.get("final_score", 0), 1),
                round(t.get("velocity", 0), 3),
                t.get("mention_count", 0),
                today,
            ])
        self._write_tab(_TAB_CURRENT, rows)

    def write_color_trends(self, color_data: list[dict]) -> None:
        """
        Write color trend data to 'Color Trends' tab.
        Each dict: {hex_code, color_name, palette_rank, trend_score, trend_keywords}
        """
        header = ["Rank", "Hex Code", "Color Name", "Trend Score", "Related Trends", "As Of"]
        today = date.today().isoformat()
        rows = [header]
        for c in color_data:
            rows.append([
                c.get("palette_rank", ""),
                c.get("hex_code", ""),
                c.get("color_name", ""),
                round(c.get("trend_score", 0), 1),
                ", ".join(c.get("trend_keywords", [])),
                today,
            ])
        self._write_tab(_TAB_COLORS, rows)

    def append_historical(self, trends: list[dict]) -> None:
        """
        Append today's scored trends to the 'Historical' tab (no overwrite).
        """
        self._ensure_tab(_TAB_HISTORICAL)
        service = self._get_service()
        today = date.today().isoformat()

        # Check if header exists
        result = service.spreadsheets().values().get(
            spreadsheetId=self._spreadsheet_id,
            range=f"'{_TAB_HISTORICAL}'!A1:A1",
        ).execute()
        has_header = bool(result.get("values"))

        rows = []
        if not has_header:
            rows.append([
                "Date", "Keyword", "Category", "Gender",
                "Lifecycle", "Score", "Velocity", "Mentions",
            ])

        for t in trends:
            rows.append([
                today,
                t.get("keyword", ""),
                t.get("category", ""),
                t.get("gender_segment", ""),
                t.get("lifecycle_stage", ""),
                round(t.get("final_score", 0), 1),
                round(t.get("velocity", 0), 3),
                t.get("mention_count", 0),
            ])

        service.spreadsheets().values().append(
            spreadsheetId=self._spreadsheet_id,
            range=f"'{_TAB_HISTORICAL}'!A1",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": rows},
        ).execute()
        logger.info("Appended %d historical rows", len(rows))

    def write_subscribers(self, subscribers: list[dict]) -> None:
        """
        Write subscriber list to 'Subscribers' tab.
        Each dict: {email, name, gender_pref, skin_type, is_active, joined_at}
        """
        header = ["Email", "Name", "Gender Pref", "Skin Type", "Active", "Joined"]
        rows = [header]
        for s in subscribers:
            rows.append([
                s.get("email", ""),
                s.get("name", ""),
                s.get("gender_pref", ""),
                s.get("skin_type", ""),
                "Yes" if s.get("is_active") else "No",
                str(s.get("joined_at", "")),
            ])
        self._write_tab(_TAB_SUBSCRIBERS, rows)

    def read_subscribers(self) -> list[dict]:
        """Read subscriber rows from the Subscribers tab."""
        self._ensure_tab(_TAB_SUBSCRIBERS)
        service = self._get_service()
        result = service.spreadsheets().values().get(
            spreadsheetId=self._spreadsheet_id,
            range=f"'{_TAB_SUBSCRIBERS}'",
        ).execute()
        rows = result.get("values", [])
        if len(rows) < 2:
            return []
        header = rows[0]
        return [
            dict(zip(header, row))
            for row in rows[1:]
            if row
        ]
