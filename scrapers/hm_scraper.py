"""
H&M Scraper
===========
Scrapes H&M's trending and new arrivals sections.
Authority weight: 0.55
"""
from __future__ import annotations

import logging
from scrapers.base_scraper import BaseScraper

logger = logging.getLogger(__name__)

_SECTIONS = [
    ("https://www2.hm.com/en_us/women/new-arrivals/view-all.html", "women-new"),
    ("https://www2.hm.com/en_us/men/new-arrivals/view-all.html", "men-new"),
    ("https://www2.hm.com/en_us/women/trending-now.html", "women-trending"),
]

_AUTHORITY = 0.55


class HMScraper(BaseScraper):
    source_name = "hm"

    def scrape(self) -> list[dict]:
        items: list[dict] = []

        for url, section in _SECTIONS:
            try:
                soup = self._get_soup(url)
                if soup is None:
                    continue

                products = (
                    soup.select(".hm-product-item")
                    or soup.select("[class*='product-item']")
                    or soup.select("article")
                    or soup.select("li[class*='product']")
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
                            engagement_value=25,
                            image_url=img_url,
                        ))

                logger.info("[hm] %s: %d items so far", section, len(items))
                self.delay(1.5, 3.0)

            except Exception as exc:
                logger.warning("[hm] %s failed: %s", url, exc)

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
        for sel in ["h2", "h3", ".item-heading", "[class*='name']", "[class*='title']"]:
            el = product.select_one(sel)
            if el and el.get_text(strip=True):
                return el.get_text(strip=True)
        return ""

    def _extract_image(self, product) -> str:
        img = product.select_one("img")
        if img:
            for attr in ["src", "data-src", "srcset"]:
                val = img.get(attr, "")
                if val:
                    # Take first URL from srcset
                    return val.split(",")[0].split()[0]
        return ""

    def _extract_href(self, product, base_url: str) -> str:
        a = product.select_one("a[href]")
        if a:
            href = a["href"]
            if href.startswith("http"):
                return href
            return "https://www2.hm.com" + href
        return base_url

    def _name_to_keywords(self, name: str) -> list[str]:
        from analysis.nlp_extractor import extract_keywords
        return extract_keywords(name) or [name[:100]]
