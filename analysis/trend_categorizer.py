"""
Trend Categorizer
=================
Maps extracted keywords to fashion aesthetic categories.
Uses keyword rule lists — fast, deterministic, no ML required.

Categories (aesthetic-first):
  Luxury & Elegant | Minimal & Clean | Street & Urban | Edgy & Alternative
  Vintage & Retro | Cultural & Global | Gender Fluid & Modern
  Seasonal / Current | Colors | Fabrics | Patterns | Brands | Accessories
  Silhouettes | Uncategorized
"""
from __future__ import annotations

import logging
import re
from enum import Enum

logger = logging.getLogger(__name__)


class TrendCategory(str, Enum):
    LUXURY_ELEGANT = "Luxury & Elegant"
    MINIMAL_CLEAN = "Minimal & Clean"
    STREET_URBAN = "Street & Urban"
    EDGY_ALTERNATIVE = "Edgy & Alternative"
    VINTAGE_RETRO = "Vintage & Retro"
    CULTURAL_GLOBAL = "Cultural & Global"
    GENDER_FLUID_MODERN = "Gender Fluid & Modern"
    SEASONAL_CURRENT = "Seasonal / Current"
    COLORS = "Colors"
    FABRICS = "Fabrics"
    PATTERNS = "Patterns"
    BRANDS = "Brands"
    ACCESSORIES = "Accessories"
    SILHOUETTES = "Silhouettes"
    UNCATEGORIZED = "Uncategorized"


# ---------------------------------------------------------------------------
# Category keyword rule lists
# ---------------------------------------------------------------------------

_LUXURY_ELEGANT_TERMS: set[str] = {
    "quiet luxury", "loud luxury", "old money", "new money",
    "coastal grandmother", "mob wife", "mob wife aesthetic",
    "coquette", "balletcore", "ballet core", "royalcore",
    "effortless chic", "luxury streetwear", "high fashion", "couture",
    "high-low dressing", "quiet luxury aesthetic",
    "elegant", "opulent", "refined", "sophisticated",
}

_MINIMAL_CLEAN_TERMS: set[str] = {
    "minimalist", "clean girl", "clean girl aesthetic",
    "scandinavian minimal", "normcore", "capsule wardrobe",
    "monochrome", "tonal dressing", "quiet minimalism",
    "basics", "essentials", "understated", "pared-back",
    "slow fashion", "conscious fashion",
}

_STREET_URBAN_TERMS: set[str] = {
    "streetwear", "gorpcore", "techwear", "blokette",
    "athleisure", "sporty", "y2k", "y2k revival",
    "hypebeast", "skater style", "skate",
    "sneaker culture", "cargo", "utility",
    "hip hop fashion", "urban style",
}

_EDGY_ALTERNATIVE_TERMS: set[str] = {
    "dark academia", "light academia", "grunge", "grunge revival",
    "punk", "post-punk", "goth", "gothic romantic",
    "cyberpunk", "edgy", "avant garde", "avant-garde",
    "deconstructed", "experimental", "underground",
    "industrial", "anti-fashion",
}

_VINTAGE_RETRO_TERMS: set[str] = {
    "70s bohemian", "70s", "80s", "90s", "90s revival",
    "retro", "retro futurism", "vintage", "cottagecore",
    "regencycore", "boho", "bohemian", "nostalgic",
    "thrift", "secondhand", "pre-loved",
    "mid-century", "art deco fashion",
}

_CULTURAL_GLOBAL_TERMS: set[str] = {
    "japandi", "k-fashion", "korean fashion",
    "parisian style", "parisian chic", "french girl", "italian style",
    "italian riviera", "afrofuturism", "scandinavian style",
    "british style", "tokyo street", "seoul fashion",
    "mediterranean", "coastal style",
}

_GENDER_FLUID_MODERN_TERMS: set[str] = {
    "genderless fashion", "gender neutral", "gender fluid",
    "oversized everything", "modern tailoring", "deconstructed fashion",
    "modern denim", "androgynous", "unisex",
    "power dressing", "new suiting", "fluid fashion",
    "non-binary fashion",
}

_SEASONAL_CURRENT_TERMS: set[str] = {
    "butter yellow", "cherry red", "burgundy everything",
    "sheer layers", "linen everything", "wide leg everything",
    "transparent layers", "dopamine dressing",
    "colour blocking", "color blocking",
    "barbiecore", "office siren", "western", "cowboy",
    "mocha mousse", "powder blue", "dusty rose",
    "sheer", "transparent", "see-through",
    "wide leg", "wide-leg",
}

_COLOR_TERMS: set[str] = {
    "beige", "camel", "ecru", "cream", "ivory", "off-white", "white", "black",
    "navy", "cobalt", "burgundy", "wine", "rust", "terracotta", "sage", "olive",
    "forest green", "emerald", "mint", "teal", "lavender", "lilac", "mauve",
    "blush", "nude", "coral", "peach", "mustard", "ochre", "chartreuse",
    "electric blue", "cerulean", "chocolate brown", "taupe", "stone", "grey",
    "gray", "silver", "gold", "rose gold", "metallic", "neon", "pastels",
    "earth tones", "neutrals", "mocha mousse", "butter yellow", "powder blue",
    "dusty rose", "red", "blue", "green", "yellow", "pink", "purple",
    "orange", "brown", "tan", "khaki", "indigo", "violet", "magenta",
    "cyan", "turquoise", "fuchsia", "crimson", "scarlet", "charcoal",
    "cherry red",
}

_FABRIC_TERMS: set[str] = {
    "denim", "linen", "silk", "cashmere", "wool", "leather", "suede",
    "velvet", "satin", "cotton", "lace", "chiffon", "tweed", "knit",
    "jersey", "organza", "tulle", "mesh", "nylon", "polyester", "rayon",
    "corduroy", "sherpa", "fleece", "sequin", "brocade", "crepe", "georgette",
    "chambray", "poplin", "canvas", "vinyl", "patent", "faux leather",
    "faux fur", "fur", "shearling", "crochet", "embroidered",
}

_PATTERN_TERMS: set[str] = {
    "floral", "stripe", "stripes", "striped", "plaid", "check", "checked",
    "tartan", "houndstooth", "animal print", "leopard", "zebra", "snake",
    "paisley", "geometric", "abstract", "tie-dye", "camouflage", "camo",
    "polka dot", "gingham", "toile", "argyle", "ikat", "batik", "print",
    "monogram", "logo print", "patchwork", "quilted", "jacquard", "ombre",
}

_BRAND_TERMS: set[str] = {
    "zara", "h&m", "asos", "shein", "uniqlo", "mango", "cos",
    "arket", "massimo dutti", "loewe", "bottega veneta", "prada",
    "gucci", "chanel", "hermes", "louis vuitton", "saint laurent",
    "balenciaga", "valentino", "versace", "fendi", "burberry",
    "celine", "the row", "toteme", "jacquemus", "lemaire",
    "acne studios", "isabel marant", "zimmermann", "reformation",
    "skims", "fenty", "off-white", "fear of god", "amiri",
    "rick owens", "maison margiela", "comme des garcons",
    "jil sander", "khaite", "ganni", "staud", "rotate", "nanushka",
    "sandro", "maje", "michael kors", "coach", "kate spade",
    "marc jacobs", "tory burch", "ralph lauren", "tommy hilfiger",
    "calvin klein", "gap", "banana republic", "j.crew",
    "nike", "adidas", "new balance", "converse", "vans",
    "lululemon", "alo yoga", "vuori", "gymshark",
    "dior", "givenchy", "alexander mcqueen", "mcqueen",
    "stella mccartney", "vivienne westwood", "moschino",
}

_ACCESSORY_TERMS: set[str] = {
    "handbag", "tote", "clutch", "crossbody", "bucket bag",
    "shoulder bag", "mini bag", "micro bag", "belt bag", "baguette",
    "sneakers", "loafers", "mules", "sandals", "platforms",
    "stiletto", "kitten heel", "mary jane",
    "scarf", "beret", "jewelry", "jewellery", "necklace", "earrings",
    "bracelet", "ankle boots", "knee boots", "chelsea boots",
    "combat boots", "cowboy boots", "chunky sneakers",
    "gold jewelry", "silver jewelry", "layered necklace",
    "hoop earrings", "statement earrings",
    "silk scarf", "logo bag", "quilted bag", "woven bag", "raffia bag",
}

_SILHOUETTE_TERMS: set[str] = {
    "oversized", "fitted", "tailored", "relaxed", "slim", "wide-leg", "flared",
    "cropped", "longline", "boxy", "draped", "asymmetric", "structured",
    "fluid", "cinched", "blouson", "trapeze", "column", "peplum",
    "a-line", "empire waist", "high waist", "low waist",
    "bodycon", "body-con", "baggy",
    "midi", "maxi", "mini",
    "blazer", "trench coat", "trench",
    "midi dress", "maxi dress", "mini dress",
    "co-ord", "twin set", "corset", "crop top",
}


# Priority order — aesthetics first, then material categories
_CATEGORY_MAP: list[tuple[TrendCategory, set[str]]] = [
    (TrendCategory.LUXURY_ELEGANT, _LUXURY_ELEGANT_TERMS),
    (TrendCategory.MINIMAL_CLEAN, _MINIMAL_CLEAN_TERMS),
    (TrendCategory.STREET_URBAN, _STREET_URBAN_TERMS),
    (TrendCategory.EDGY_ALTERNATIVE, _EDGY_ALTERNATIVE_TERMS),
    (TrendCategory.VINTAGE_RETRO, _VINTAGE_RETRO_TERMS),
    (TrendCategory.CULTURAL_GLOBAL, _CULTURAL_GLOBAL_TERMS),
    (TrendCategory.GENDER_FLUID_MODERN, _GENDER_FLUID_MODERN_TERMS),
    (TrendCategory.SEASONAL_CURRENT, _SEASONAL_CURRENT_TERMS),
    (TrendCategory.BRANDS, _BRAND_TERMS),
    (TrendCategory.ACCESSORIES, _ACCESSORY_TERMS),
    (TrendCategory.COLORS, _COLOR_TERMS),
    (TrendCategory.PATTERNS, _PATTERN_TERMS),
    (TrendCategory.FABRICS, _FABRIC_TERMS),
    (TrendCategory.SILHOUETTES, _SILHOUETTE_TERMS),
]


def categorize(keyword: str) -> TrendCategory:
    """
    Return the TrendCategory for a keyword.
    Aesthetic categories checked first, then material/brand categories.
    """
    kw = keyword.lower().strip()
    for category, terms in _CATEGORY_MAP:
        if kw in terms:
            return category
        # Partial match: keyword contains a category term as a whole word
        for term in terms:
            if len(term) > 4 and term in kw:
                # Ensure it's a word boundary match, not a substring
                # e.g. "check" should not match "checkout"
                if re.search(r'\b' + re.escape(term) + r'\b', kw):
                    return category
    return TrendCategory.UNCATEGORIZED


def categorize_many(keywords: list[str]) -> dict[str, TrendCategory]:
    """Categorize a list of keywords. Returns {keyword: category} dict."""
    return {kw: categorize(kw) for kw in keywords}


def group_by_category(
    keywords: list[str],
) -> dict[TrendCategory, list[str]]:
    """Group keywords by category. Returns {category: [keywords]} dict."""
    groups: dict[TrendCategory, list[str]] = {cat: [] for cat in TrendCategory}
    for kw in keywords:
        cat = categorize(kw)
        groups[cat].append(kw)
    return groups


def get_display_name(keyword: str) -> str:
    """Convert a keyword slug to a display name (title case, hyphens → spaces)."""
    return keyword.replace("-", " ").replace("_", " ").title()
