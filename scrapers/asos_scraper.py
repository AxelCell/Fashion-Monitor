"""
ASOS Scraper
============
Scrapes ASOS new-in and trend edits.
Authority weight: 0.60
"""
from __future__ import annotations

import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

_SECTIONS = [
    ("https://www.asos.com/women/new-in/cat/?cid=27108", "women-new"),
    ("https://www.asos.com/men/new-in/cat/?cid=27109", "men-new"),
    ("https://www.asos.com/women/a-to-z-of-brands/cat/?cid=4172", "women-brands"),
]

_AUTHORITY = 0.60


class ASOSScraper(BaseScraper):
    source_name = "asos"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url, section in _SECTIONS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                products = (
                    soup.select("[data-auto-id='productTile']")
                    or soup.select(".product-list article")
                    or soup.select("article")
                    or soup.select("[class*='productTile']")
                )

                for product in products[:10]:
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
                            engagement_value=35,
                            image_url=img_url,
                        ))

                logger.info("[asos] %s: %d items so far", section, len(items))
                self.delay(2.0, 4.0)

            except Exception as exc:
                logger.warning("[asos] %s failed: %s", url, exc)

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
        for sel in ["h2", "h3", "[class*='productName']", "[data-auto-id='productTileDescription']"]:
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
            return "https://www.asos.com" + href
        return base_url

    def _name_to_keywords(self, name: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(name) or [name[:100]]
