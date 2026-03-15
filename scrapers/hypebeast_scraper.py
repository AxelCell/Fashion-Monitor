"""
Hypebeast Scraper
=================
Scrapes Hypebeast.com for streetwear and hype fashion trends.
Authority weight: 0.70
"""
from __future__ import annotations

import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

_SECTIONS = [
    ("https://hypebeast.com/fashion", "fashion"),
    ("https://hypebeast.com/footwear", "footwear"),
    ("https://hypebeast.com/accessories", "accessories"),
]

_AUTHORITY = 0.70


class HypebeastScraper(BaseScraper):
    source_name = "hypebeast"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url, section in _SECTIONS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                articles = (
                    soup.select("article")
                    or soup.select(".post-content")
                    or soup.select(".archive-post")
                    or soup.select("[class*='post']")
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
                            engagement_value=45,
                            image_url=img_url,
                        ))

                logger.info("[hypebeast] %s: %d items so far", section, len(items))
                self.delay()

            except Exception as exc:
                logger.warning("[hypebeast] %s failed: %s", url, exc)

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
        for sel in ["h1", "h2", "h3", ".post-title", ".entry-title"]:
            el = article.select_one(sel)
            if el and el.get_text(strip=True):
                return el.get_text(strip=True)
        return ""

    def _extract_image(self, article) -> str:
        img = article.select_one("img")
        if img:
            for attr in ["src", "data-src", "data-lazy-src"]:
                val = img.get(attr, "")
                if val and val.startswith("http"):
                    return val
        return ""

    def _extract_href(self, article, base_url: str) -> str:
        a = article.select_one("a[href]")
        if a:
            href = a["href"]
            if href.startswith("http"):
                return href
            return "https://hypebeast.com" + href
        return base_url

    def _title_to_keywords(self, title: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(title) or [title[:100]]
