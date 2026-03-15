"""
Zara Scraper
============
Scrapes Zara.com new arrivals. Zara is JS-heavy — uses requests with
a mobile API endpoint when available, falls back to BeautifulSoup on
the editorial pages.
Authority weight: 0.60
"""
from __future__ import annotations

import json
import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

# Zara editorial pages (lighter than product pages)
_EDITORIAL_URLS = [
    "https://www.zara.com/us/en/woman-new-in-l1180.html",
    "https://www.zara.com/us/en/man-new-in-l737.html",
]

_AUTHORITY = 0.60


class ZaraScraper(BaseScraper):
    source_name = "zara"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url in _EDITORIAL_URLS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                # Extract product names from JSON-LD or text
                json_items = self._extract_json_ld(soup)
                if json_items:
                    items.extend(json_items)
                else:
                    items.extend(self._extract_html(soup, url))

                logger.info("[zara] %s: %d items so far", url, len(items))
                self.delay(2.0, 4.0)

            except Exception as exc:
                logger.warning("[zara] %s failed: %s", url, exc)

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

    def _extract_json_ld(self, soup) -> list[dict]:
        items = []
        for script in soup.select("script[type='application/ld+json']"):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    products = data
                elif data.get("@type") == "ItemList":
                    products = data.get("itemListElement", [])
                else:
                    products = [data]

                for product in products[:10]:
                    name = product.get("name", "")
                    if not name:
                        continue
                    img = ""
                    if isinstance(product.get("image"), list):
                        img = product["image"][0] if product["image"] else ""
                    elif isinstance(product.get("image"), str):
                        img = product["image"]

                    for keyword in self._name_to_keywords(name):
                        items.append(self.make_item(
                            keyword=keyword,
                            source_url=product.get("url", "https://www.zara.com"),
                            context_text=name,
                            engagement_value=30,
                            image_url=img,
                        ))
            except Exception:
                continue
        return items

    def _extract_html(self, soup, base_url: str) -> list[dict]:
        items = []
        products = (
            soup.select(".product-grid-product")
            or soup.select("[class*='product']")
            or soup.select("li[class*='item']")
        )
        for product in products[:10]:
            name_el = product.select_one("h2, h3, .product-name, [class*='name']")
            if not name_el:
                continue
            name = name_el.get_text(strip=True)
            img = ""
            img_el = product.select_one("img")
            if img_el:
                img = img_el.get("src") or img_el.get("data-src") or ""

            for keyword in self._name_to_keywords(name):
                items.append(self.make_item(
                    keyword=keyword,
                    source_url=base_url,
                    context_text=name,
                    engagement_value=30,
                    image_url=img,
                ))
        return items

    def _name_to_keywords(self, name: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(name) or [name[:100]]
