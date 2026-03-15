"""
Elle Scraper
============
Scrapes Elle.com for fashion trend articles and images.
Authority weight: 0.85
"""
from __future__ import annotations

import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

_SECTIONS = [
    ("https://www.elle.com/fashion/trend-reports/", "trend-reports"),
    ("https://www.elle.com/fashion/", "fashion"),
    ("https://www.elle.com/fashion/shopping/", "shopping"),
    ("https://www.elle.com/beauty/", "beauty"),
]

_AUTHORITY = 0.85


class ElleScraper(BaseScraper):
    source_name = "elle"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url, section in _SECTIONS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                articles = (
                    soup.select("article")
                    or soup.select(".full-item")
                    or soup.select(".simple-item")
                    or soup.select("[data-testid='ContentCard']")
                )

                for article in articles[:8]:
                    title = self._extract_title(article)
                    if not title:
                        continue

                    img_url = self._extract_image(article)
                    article_url = self._extract_href(article, url)

                    for keyword in self._title_to_keywords(title):
                        items.append(self.make_item(
                            keyword=keyword,
                            source_url=article_url or url,
                            context_text=title,
                            engagement_value=60,
                            image_url=img_url,
                        ))

                logger.info("[elle] %s: %d items", section, len(items))
                self.delay()

            except Exception as exc:
                logger.warning("[elle] %s failed: %s", url, exc)

        return items

    def _get_soup(self, url: str):
        try:
            from bs4 import BeautifulSoup
            resp = self.get(url)
            if resp is None:
                return None
            return BeautifulSoup(resp.text, "html.parser")
        except Exception:
            return None

    def _extract_title(self, article) -> str:
        for sel in ["h2", "h3", ".article-title", ".hed", "[data-testid='Hed']"]:
            el = article.select_one(sel)
            if el and el.get_text(strip=True):
                return el.get_text(strip=True)
        return ""

    def _extract_image(self, article) -> str:
        img = article.select_one("img")
        if img:
            return img.get("src") or img.get("data-src") or ""
        return ""

    def _extract_href(self, article, base_url: str) -> str:
        a = article.select_one("a[href]")
        if a:
            href = a["href"]
            if href.startswith("http"):
                return href
            return "https://www.elle.com" + href
        return base_url

    def _title_to_keywords(self, title: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(title) or [title[:100]]
