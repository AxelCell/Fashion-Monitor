"""
Gender Classifier
=================
Tags each trend as Womenswear / Menswear / Unisex based on:
  1. Source signals — some sources are gender-specific
  2. Keyword signals — gender-coded fashion terms

Output values: "womenswear" | "menswear" | "unisex"
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

GenderSegment = str  # "womenswear" | "menswear" | "unisex"

# Sources that lean strongly to one gender
_WOMENSWEAR_SOURCES: set[str] = {
    "vogue", "elle", "net-a-porter", "netaporter", "net_a_porter",
    "harpers_bazaar", "harpersbazaar", "who_what_wear", "whowhatwear",
    "refinery29", "popsugar", "cosmopolitan", "glamour", "allure",
    "marie_claire", "marieclaire", "instyle", "in_style",
    "zimmermann", "ganni", "jacquemus", "rotate",
}

_MENSWEAR_SOURCES: set[str] = {
    "gq", "gq_magazine", "esquire", "mr_porter", "mrporter",
    "hypebeast", "highsnobiety", "complex", "four_pins",
    "farfetch_men", "ssense_men",
}

_UNISEX_SOURCES: set[str] = {
    "google_trends", "youtube", "pinterest", "reddit", "instagram",
    "tiktok", "zara", "h&m", "hm", "asos", "shein", "uniqlo",
}

# Keywords that strongly signal womenswear
_WOMENSWEAR_KEYWORDS: set[str] = {
    "dress", "skirt", "blouse", "corset", "bodysuit", "midi dress",
    "maxi dress", "mini dress", "midi skirt", "maxi skirt", "mini skirt",
    "heels", "stiletto", "kitten heel", "mary jane", "pumps",
    "handbag", "clutch", "baguette", "tote bag", "shoulder bag",
    "lingerie", "bra", "bikini", "swimsuit", "one-piece",
    "feminine", "womenswear", "women", "she", "her",
    "floral dress", "wrap dress", "slip dress", "shirt dress",
    "ballet flat", "ballet core", "coquette", "coastal grandmother",
    "mob wife", "office siren", "clean girl", "that girl",
    "cottagecore", "regencycore",
}

# Keywords that strongly signal menswear
_MENSWEAR_KEYWORDS: set[str] = {
    "suit", "tie", "blazer suit", "double breasted", "single breasted",
    "oxford shirt", "dress shirt", "chinos", "khaki pants",
    "menswear", "men", "masculine", "gentlemen",
    "sneakers culture", "hypebeast", "streetwear",
    "tailored suit", "three-piece", "waistcoat",
    "chelsea boots men", "derby shoes", "brogues",
    "bomber jacket", "varsity jacket", "harrington",
    "gorpcore", "techwear",
}

# Keywords that are explicitly unisex
_UNISEX_KEYWORDS: set[str] = {
    "denim", "jeans", "oversized", "hoodie", "sweatshirt",
    "t-shirt", "sneakers", "loafers", "trench coat",
    "minimalist", "quiet luxury", "old money", "streetwear",
    "athleisure", "monochrome", "tonal dressing",
    "gender neutral", "unisex", "androgynous", "gender fluid",
    "leather jacket", "bomber", "parka", "cargo pants",
    "beige", "camel", "navy", "black outfit",
    "capsule wardrobe", "basics",
}


def _score_keyword(keyword: str) -> dict[str, float]:
    """Return {womenswear, menswear, unisex} score for a keyword."""
    kw = keyword.lower().strip()
    scores = {"womenswear": 0.0, "menswear": 0.0, "unisex": 0.0}

    if kw in _WOMENSWEAR_KEYWORDS:
        scores["womenswear"] += 2.0
    if kw in _MENSWEAR_KEYWORDS:
        scores["menswear"] += 2.0
    if kw in _UNISEX_KEYWORDS:
        scores["unisex"] += 2.0

    # Partial matches
    for term in _WOMENSWEAR_KEYWORDS:
        if len(term) > 5 and term in kw and scores["womenswear"] == 0:
            scores["womenswear"] += 1.0
    for term in _MENSWEAR_KEYWORDS:
        if len(term) > 5 and term in kw and scores["menswear"] == 0:
            scores["menswear"] += 1.0

    return scores


def _score_source(source_name: str) -> dict[str, float]:
    """Return {womenswear, menswear, unisex} score for a source."""
    src = (source_name or "").lower().strip()
    scores = {"womenswear": 0.0, "menswear": 0.0, "unisex": 0.0}

    if src in _WOMENSWEAR_SOURCES:
        scores["womenswear"] += 3.0
    elif src in _MENSWEAR_SOURCES:
        scores["menswear"] += 3.0
    elif src in _UNISEX_SOURCES:
        scores["unisex"] += 1.0

    return scores


def classify(
    keyword: str,
    sources: list[str] | None = None,
    context_text: str = "",
) -> GenderSegment:
    """
    Classify a keyword's gender segment.

    Args:
        keyword      — the trend keyword
        sources      — list of source_name strings that mentioned this keyword
        context_text — raw text from scrapes (used for additional signals)

    Returns "womenswear" | "menswear" | "unisex"
    """
    totals = {"womenswear": 0.0, "menswear": 0.0, "unisex": 0.5}  # unisex baseline

    # Keyword signals
    kw_scores = _score_keyword(keyword)
    for k, v in kw_scores.items():
        totals[k] += v

    # Source signals
    for src in (sources or []):
        src_scores = _score_source(src)
        for k, v in src_scores.items():
            totals[k] += v

    # Context text signals (light pass)
    ctx = context_text.lower()
    if any(w in ctx for w in ["women", "womenswear", "she ", "her ", "ladies"]):
        totals["womenswear"] += 1.0
    if any(w in ctx for w in ["men", "menswear", "he ", "his ", "gentleman"]):
        totals["menswear"] += 1.0

    # Decide
    winner = max(totals, key=lambda k: totals[k])

    # If womenswear and menswear are close (within 1pt), call it unisex
    w = totals["womenswear"]
    m = totals["menswear"]
    if abs(w - m) < 1.0 and totals["unisex"] >= max(w, m) - 1.0:
        return "unisex"

    return winner


def classify_many(
    trend_data: list[dict],
) -> dict[str, GenderSegment]:
    """
    Classify multiple trends.

    Each dict: {keyword, sources (list[str]), context_text (str)}
    Returns {keyword: gender_segment}.
    """
    result = {}
    for t in trend_data:
        kw = t.get("keyword", "")
        sources = t.get("sources", [])
        ctx = t.get("context_text", "")
        result[kw] = classify(kw, sources, ctx)
    return result
