"""
Master configuration for the Fashion Report system.
This is the ONLY file that reads .env — all other modules import from here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# ── Paths ─────────────────────────────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

# ── Helper ────────────────────────────────────────────────────────────────────

def _env(key: str, default: str | None = None) -> str | None:
    val = os.getenv(key, default)
    return val if val and val.strip() else None


def _env_int(key: str, default: int) -> int:
    val = os.getenv(key)
    try:
        return int(val) if val else default
    except ValueError:
        return default


# ── Config dataclass ──────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Config:
    # Paths
    BASE_DIR: Path = BASE_DIR
    DB_PATH: Path = field(default_factory=lambda: BASE_DIR / (_env("DB_PATH") or "fashion_trends.db"))
    IMAGE_CACHE_DIR: Path = field(default_factory=lambda: BASE_DIR / (_env("IMAGE_CACHE_DIR") or ".tmp/images"))
    REPORT_OUTPUT_DIR: Path = field(default_factory=lambda: BASE_DIR / (_env("REPORT_OUTPUT_DIR") or ".tmp/reports"))
    RAW_SCRAPE_DIR: Path = field(default_factory=lambda: BASE_DIR / ".tmp/raw_scrapes")
    RENDERED_HTML_DIR: Path = field(default_factory=lambda: BASE_DIR / ".tmp/rendered_html")
    TREND_CARDS_DIR: Path = field(default_factory=lambda: BASE_DIR / ".tmp/trend_cards")
    BRAND_ASSETS_DIR: Path = field(default_factory=lambda: BASE_DIR / "brand_assets")

    # API keys (None = not configured)
    YOUTUBE_API_KEY: str | None = field(default_factory=lambda: _env("YOUTUBE_API_KEY"))
    GROQ_API_KEY: str | None = field(default_factory=lambda: _env("GROQ_API_KEY"))
    ANTHROPIC_API_KEY: str | None = field(default_factory=lambda: _env("ANTHROPIC_API_KEY"))
    PINTEREST_API_KEY: str | None = field(default_factory=lambda: _env("PINTEREST_API_KEY"))
    REDDIT_CLIENT_ID: str | None = field(default_factory=lambda: _env("REDDIT_CLIENT_ID"))
    REDDIT_CLIENT_SECRET: str | None = field(default_factory=lambda: _env("REDDIT_CLIENT_SECRET"))

    # Google
    GOOGLE_SHEET_ID: str | None = field(default_factory=lambda: _env("GOOGLE_SHEET_ID"))
    CREDENTIALS_PATH: Path = field(default_factory=lambda: BASE_DIR / "credentials.json")
    TOKEN_PATH: Path = field(default_factory=lambda: BASE_DIR / "token.json")

    # Gmail
    GMAIL_APP_PASSWORD: str | None = field(default_factory=lambda: _env("GMAIL_APP_PASSWORD"))
    GMAIL_FROM_ADDRESS: str | None = field(default_factory=lambda: _env("GMAIL_FROM_ADDRESS"))
    GMAIL_FROM_NAME: str = field(default_factory=lambda: _env("GMAIL_FROM_NAME") or "Fashion Report")

    # Report settings
    ISSUE_NUMBER: int = field(default_factory=lambda: _env_int("ISSUE_NUMBER", 1))
    REPORT_NAME: str = "Fashion Report"


# ── Feature flags ─────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class FeatureFlags:
    google_trends_enabled: bool   # always True — pytrends needs no key
    youtube_enabled: bool
    sheets_enabled: bool
    gmail_enabled: bool
    groq_enabled: bool
    anthropic_enabled: bool
    ai_available: bool
    pinterest_enabled: bool       # always False until API approved
    reddit_enabled: bool          # always False until API ready

    @classmethod
    def from_config(cls, cfg: Config) -> "FeatureFlags":
        groq = bool(cfg.GROQ_API_KEY)
        anthropic = bool(cfg.ANTHROPIC_API_KEY)
        return cls(
            google_trends_enabled=True,
            youtube_enabled=bool(cfg.YOUTUBE_API_KEY),
            sheets_enabled=cfg.CREDENTIALS_PATH.exists(),
            gmail_enabled=bool(cfg.GMAIL_APP_PASSWORD and cfg.GMAIL_FROM_ADDRESS),
            groq_enabled=groq,
            anthropic_enabled=anthropic,
            ai_available=groq or anthropic,
            pinterest_enabled=False,   # stub — flip when API is approved
            reddit_enabled=False,      # stub — flip when API is ready
        )


# ── Singletons (imported everywhere) ─────────────────────────────────────────

config = Config()
features = FeatureFlags.from_config(config)

# Ensure required temp directories exist at import time
for _dir in (
    config.IMAGE_CACHE_DIR,
    config.REPORT_OUTPUT_DIR,
    config.RAW_SCRAPE_DIR,
    config.RENDERED_HTML_DIR,
    config.TREND_CARDS_DIR,
):
    _dir.mkdir(parents=True, exist_ok=True)


def print_status() -> None:
    """Print a quick feature-availability summary."""
    sep = "-" * 45
    ok = "[OK]"
    no = "[--]"
    print(f"\n{sep}")
    print(f"  Fashion Report -- Config Status")
    print(sep)
    print(f"  Google Trends : {ok if features.google_trends_enabled else no}")
    print(f"  YouTube API   : {ok if features.youtube_enabled else no + '  (set YOUTUBE_API_KEY)'}")
    print(f"  Google Sheets : {ok if features.sheets_enabled else no + '  (credentials.json missing)'}")
    print(f"  Gmail         : {ok if features.gmail_enabled else no + '  (set GMAIL_APP_PASSWORD + GMAIL_FROM_ADDRESS)'}")
    print(f"  Groq AI       : {ok if features.groq_enabled else no + '  (set GROQ_API_KEY)'}")
    print(f"  Anthropic AI  : {ok if features.anthropic_enabled else no + '  (set ANTHROPIC_API_KEY)'}")
    print(f"  AI available  : {ok if features.ai_available else no + '  (set GROQ_API_KEY or ANTHROPIC_API_KEY)'}")
    print(f"  Pinterest     : stub (pending API approval)")
    print(f"  Reddit        : stub (pending API registration)")
    print(f"{sep}\n")
