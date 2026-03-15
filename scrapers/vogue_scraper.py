"""
Vogue.com scraper — highest authority source (weight 0.90).
Targets: fashion/style section article titles, first paragraphs, hero images.

Vogue blocks scrapers aggressively. Mitigations:
- 3-5 second random delay between requests
- User-agent rotation (handled by BaseScraper.get())
- Referer set to vogue.com homepage
- Graceful 403/429 handling — returns partial results
"""
from __future__ import annotations

import logging
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scrapers.base_scraper import BaseScraper, make_item

logger = logging.getLogger(__name__)

_BASE_URL = "https://www.vogue.com"
_SECTIONS = [
    "/fashion/trends",
    "/fashion",
    "/fashion/street-style",
    "/fashion/fashion-week",
    "/fashion/shows",
]
_MAX_ARTICLES_PER_SECTION = 8


class VogueScraper(BaseScraper):
    source_name = "vogue"
    _DELAY_LO = 3.0
    _DELAY_HI = 6.0

    def scrape(self) -> list[dict]:
        results: list[dict] = []

        for section in _SECTIONS:
            url = _BASE_URL + section
            resp = self.get(url, referer=_BASE_URL)
            if resp is None:
                logger.warning("[vogue] Skipping section %s — no response", section)
                continue

            soup = BeautifulSoup(resp.text, "lxml")
            article_urls = self._extract_article_urls(soup, url)

            for article_url in article_urls[:_MAX_ARTICLES_PER_SECTION]:
                self.delay()
                items = self._scrape_article(article_url)
                results.extend(items)

            self.delay(5, 10)  # longer pause between section requests

        return results

    def _extract_article_urls(self, soup: BeautifulSoup, base_url: str) -> list[str]:
        """Find article links on a section page."""
        urls = set()
        # Accept broader article path patterns including galleries, slideshows, articles
        article_segments = (
            "/fashion/", "/style/", "/trends/", "/article/",
            "/gallery/", "/galleries/", "/slideshow/", "/shopping/",
        )
        # Skip non-article pages
        skip_endings = (
            "/fashion", "/style", "/trends", "/shopping",
            "/newsletter", "/video", "/podcast",
        )
        for a in soup.find_all("a", href=True):
            href = a["href"]
            full = urljoin(_BASE_URL, href)
            if (
                full.startswith(_BASE_URL)
                and any(seg in full for seg in article_segments)
                and len(full) > len(_BASE_URL) + 15
                and not full.endswith(skip_endings)
            ):
                urls.add(full)
        return list(urls)[:25]

    def _scrape_article(self, url: str) -> list[dict]:
        """Scrape a single article page for keywords and images."""
        resp = self.get(url, referer=_BASE_URL + "/fashion/trends")
        if resp is None:
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        items: list[dict] = []

        # Extract headline
        headline = ""
        for tag in ("h1", "h2"):
            el = soup.find(tag)
            if el:
                headline = el.get_text(separator=" ", strip=True)
                break

        # Extract first 2-3 paragraphs as context
        paragraphs = soup.find_all("p")
        context_parts = []
        for p in paragraphs[:5]:
            text = p.get_text(strip=True)
            if len(text) > 40:
                context_parts.append(text)
            if len(context_parts) >= 3:
                break
        context = " ".join(context_parts)[:600]

        # Extract images (hero + article body images)
        image_urls = self._extract_images(soup)

        # Extract fashion keywords from headline + context
        keywords = _extract_fashion_keywords(headline + " " + context)

        if not keywords and headline:
            # Fall back: use 3-word chunks of the headline
            words = headline.lower().split()
            for i in range(len(words) - 1):
                keywords.append(" ".join(words[i:i+2]))
            keywords = keywords[:4]

        for kw in keywords[:6]:
            items.append(make_item(
                keyword=kw,
                context_text=f"{headline} — {context[:300]}",
                source_url=url,
                source_name=self.source_name,
                engagement_value=0,  # Vogue doesn't expose public engagement
                image_urls=image_urls,
            ))

        return items

    def _extract_images(self, soup: BeautifulSoup) -> list[str]:
        """Extract article images, preferring large high-res versions."""
        images = []

        # Look for srcset attributes (responsive images)
        for img in soup.find_all("img", srcset=True):
            srcset = img.get("srcset", "")
            # Pick the largest image from srcset
            largest = _largest_from_srcset(srcset)
            if largest and _is_content_image(largest):
                images.append(largest)

        # Fall back to plain src
        for img in soup.find_all("img", src=True):
            src = img.get("src", "")
            if src and _is_content_image(src) and src not in images:
                images.append(src)

        return images[:12]  # cap at 12 images per article


# ── Helpers ───────────────────────────────────────────────────────────────────

_FASHION_WORDS = re.compile(
    r"\b("
    r"denim|jeans|jacket|blazer|trench|coat|cardigan|hoodie|sweater|knit|"
    r"dress|gown|skirt|trousers|pants|shorts|leggings|suit|tailoring|"
    r"sneakers|loafers|boots|heels|sandals|mules|flats|platforms|"
    r"bag|tote|clutch|handbag|crossbody|purse|satchel|"
    r"old money|quiet luxury|coquette|y2k|coastal grandmother|coastal cowgirl|"
    r"gorpcore|dark academia|cottagecore|streetwear|preppy|boho|bohemian|"
    r"minimalist|maximalist|dopamine dressing|"
    r"linen|silk|velvet|leather|mesh|satin|cotton|cashmere|wool|tweed|"
    r"oversized|fitted|cropped|midi|maxi|mini|boxy|relaxed|slim|"
    r"monochrome|colour block|print|floral|plaid|stripes|leopard|"
    r"accessories|jewelry|earrings|necklace|bracelet|watch|belt|scarf|hat|cap|beret|"
    r"trench coat|bomber jacket|leather jacket|puffer|vest|waistcoat|"
    r"wide leg|straight leg|bootcut|flare|skinny"
    r")\b",
    re.IGNORECASE,
)


def _extract_fashion_keywords(text: str) -> list[str]:
    matches = list(set(m.lower() for m in _FASHION_WORDS.findall(text)))
    return matches[:8]


def _largest_from_srcset(srcset: str) -> str | None:
    """Parse srcset and return URL of largest image."""
    entries = []
    for part in srcset.split(","):
        part = part.strip()
        tokens = part.split()
        if not tokens:
            continue
        url = tokens[0]
        width = 0
        if len(tokens) > 1 and tokens[1].endswith("w"):
            try:
                width = int(tokens[1][:-1])
            except ValueError:
                pass
        entries.append((width, url))
    if not entries:
        return None
    return max(entries, key=lambda x: x[0])[1]


def _is_content_image(url: str) -> bool:
    """Reject tracking pixels, icons, logos, and ad images."""
    url_lower = url.lower()
    rejects = ("logo", "icon", "pixel", "tracking", "sprite", "avatar", "1x1")
    if any(r in url_lower for r in rejects):
        return False
    return url_lower.startswith("http") or url_lower.startswith("//")
