"""
Net-a-Porter Scraper
====================
Scrapes Net-a-Porter editor picks and new arrivals.
Authority weight: 0.65
"""
from __future__ import annotations

import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

_SECTIONS = [
    ("https://www.net-a-porter.com/en-us/shop/new-in", "new-in"),
    ("https://www.net-a-porter.com/en-us/editorial", "editorial"),
    ("https://www.net-a-porter.com/en-us/shop/clothing", "clothing"),
]

_AUTHORITY = 0.65


class NetAPorterScraper(BaseScraper):
    source_name = "net-a-porter"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url, section in _SECTIONS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                products = (
                    soup.select("[data-testid='product-card']")
                    or soup.select(".product-card")
                    or soup.select("article")
                    or soup.select("[class*='ProductCard']")
                )

                for product in products[:8]:
                    name = self._extract_name(product)
                    if not name:
                        continue

                    img_url = self._extract_image(product)
                    product_url = self._extract_href(product, url)

                    for keyword in self._name_to_keywords(name):
                        items.append(self.make_item(
                            keyword=keyword,
                            source_url=product_url or url,
                            context_text=name,
                            engagement_value=50,
                            image_url=img_url,
                        ))

                logger.info("[net-a-porter] %s: %d items so far", section, len(items))
                self.delay(2.0, 4.0)

            except Exception as exc:
                logger.warning("[net-a-porter] %s failed: %s", url, exc)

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

    def _extract_name(self, product) -> str:
        for sel in ["h2", "h3", "[class*='name']", "[class*='title']", "[data-testid='product-name']"]:
            el = product.select_one(sel)
            if el and el.get_text(strip=True):
                return el.get_text(strip=True)
        return ""

    def _extract_image(self, product) -> str:
        img = product.select_one("img")
        if img:
            for attr in ["src", "data-src"]:
                val = img.get(attr, "")
                if val and val.startswith("http"):
                    return val
        return ""

    def _extract_href(self, product, base_url: str) -> str:
        a = product.select_one("a[href]")
        if a:
            href = a["href"]
            if href.startswith("http"):
                return href
            return "https://www.net-a-porter.com" + href
        return base_url

    def _name_to_keywords(self, name: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(name) or [name[:100]]
