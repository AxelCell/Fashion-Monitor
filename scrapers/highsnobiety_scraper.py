"""
Highsnobiety Scraper
====================
Scrapes Highsnobiety.com for luxury streetwear crossover trends.
Authority weight: 0.75
"""
from __future__ import annotations

import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

_SECTIONS = [
    ("https://www.highsnobiety.com/style/", "style"),
    ("https://www.highsnobiety.com/tag/fashion/", "fashion"),
    ("https://www.highsnobiety.com/tag/sneakers/", "sneakers"),
]

_AUTHORITY = 0.75


class HighsnobietyScraper(BaseScraper):
    source_name = "highsnobiety"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url, section in _SECTIONS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                articles = (
                    soup.select("article")
                    or soup.select(".post")
                    or soup.select("[class*='Card']")
                    or soup.select("[class*='card']")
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
                            engagement_value=50,
                            image_url=img_url,
                        ))

                logger.info("[highsnobiety] %s: %d items so far", section, len(items))
                self.delay()

            except Exception as exc:
                logger.warning("[highsnobiety] %s failed: %s", url, exc)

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
        for sel in ["h2", "h3", "h1", "[class*='title']", "[class*='Title']"]:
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
            return "https://www.highsnobiety.com" + href
        return base_url

    def _title_to_keywords(self, title: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(title) or [title[:100]]
