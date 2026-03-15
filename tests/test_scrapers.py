"""Tests for scrapers — mock HTTP with responses library."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from unittest.mock import patch, MagicMock
from scrapers.base_scraper import BaseScraper, make_item
from scrapers.pinterest_stub import PinterestScraper
from scrapers.reddit_stub import RedditScraper


class TestMakeItem:
    def test_basic(self):
        item = make_item("denim", source_name="vogue", engagement_value=100)
        assert item["keyword"] == "denim"
        assert item["source_name"] == "vogue"
        assert item["engagement_value"] == 100
        assert "scraped_at" in item

    def test_normalizes_keyword(self):
        item = make_item("  DENIM  ", source_name="test")
        assert item["keyword"] == "denim"

    def test_negative_engagement_clamped(self):
        item = make_item("silk", engagement_value=-50)
        assert item["engagement_value"] == 0

    def test_image_urls_default_empty(self):
        item = make_item("velvet")
        assert item["image_urls"] == []


class TestStubScrapers:
    def test_pinterest_returns_empty(self):
        scraper = PinterestScraper()
        result = scraper.run()
        assert result == []

    def test_reddit_returns_empty(self):
        scraper = RedditScraper()
        result = scraper.run()
        assert result == []

    def test_pinterest_source_name(self):
        assert PinterestScraper.source_name == "pinterest"

    def test_reddit_source_name(self):
        assert RedditScraper.source_name == "reddit"


class TestBaseScraper:
    def test_make_item_instance_method(self):
        scraper = PinterestScraper()
        item = scraper.make_item("cashmere", engagement_value=50)
        assert item["source_name"] == "pinterest"
        assert item["keyword"] == "cashmere"

    def test_make_item_single_image_url(self):
        scraper = RedditScraper()
        item = scraper.make_item("linen", image_url="http://example.com/img.jpg")
        assert item["image_urls"] == ["http://example.com/img.jpg"]

    def test_get_returns_none_on_failure(self):
        from unittest.mock import patch as mpatch
        import requests
        scraper = PinterestScraper()
        with mpatch.object(scraper._session, "get", side_effect=requests.RequestException("connection error")):
            result = scraper.get("http://example.com")
            assert result is None
