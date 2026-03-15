"""
Shein Scraper
=============
Scrapes Shein trending items. Lower authority due to fast-fashion signal quality.
Authority weight: 0.30
"""
from __future__ import annotations

import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

_SECTIONS = [
    ("https://us.shein.com/New-in-sc-00268034.html", "new-in"),
    ("https://us.shein.com/Trending-sc-00289901.html", "trending"),
]

_AUTHORITY = 0.30


class SheinScraper(BaseScraper):
    source_name = "shein"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url, section in _SECTIONS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                products = (
                    soup.select(".S-product-item")
                    or soup.select("[class*='product-item']")
                    or soup.select("[class*='goods-item']")
                    or soup.select("section[class*='item']")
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
                            engagement_value=20,
                            image_url=img_url,
                        ))

                logger.info("[shein] %s: %d items so far", section, len(items))
                self.delay(2.0, 5.0)

            except Exception as exc:
                logger.warning("[shein] %s failed: %s", url, exc)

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
        for sel in ["a[title]", "p[class*='name']", "[class*='title']", "h2", "h3"]:
            el = product.select_one(sel)
            if el:
                name = el.get("title") or el.get_text(strip=True)
                if name:
                    return name
        return ""

    def _extract_image(self, product) -> str:
        img = product.select_one("img")
        if img:
            for attr in ["src", "data-src", "data-original"]:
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
            return "https://us.shein.com" + href
        return base_url

    def _name_to_keywords(self, name: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(name) or [name[:100]]
