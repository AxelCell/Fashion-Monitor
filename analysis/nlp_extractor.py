"""
NLP Extractor
=============
Uses spaCy to extract fashion-relevant keywords from raw scraped text.
Filters against a ~200-term fashion seed word list and uses NER + noun chunks
to surface new emerging terms not in the seed list.
"""
from __future__ import annotations

import logging
import re
from functools import lru_cache
from typing import Iterator

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Fashion seed word list (~200 terms across all categories)
# ---------------------------------------------------------------------------
FASHION_SEED_WORDS: set[str] = {
    # Silhouettes & cuts
    "oversized", "fitted", "tailored", "relaxed", "slim", "wide-leg", "flared",
    "cropped", "longline", "boxy", "draped", "asymmetric", "structured",
    "fluid", "cinched", "blouson", "trapeze", "column", "sheath", "wrap",
    "straight-leg", "barrel-leg", "balloon", "cocoon", "peplum",

    # Fabrics & materials
    "denim", "linen", "silk", "cashmere", "wool", "leather", "suede",
    "velvet", "satin", "cotton", "lace", "chiffon", "tweed", "knit",
    "jersey", "organza", "tulle", "mesh", "nylon", "polyester", "rayon",
    "corduroy", "sherpa", "fleece", "sequin", "brocade", "crepe", "georgette",
    "chambray", "poplin", "canvas", "denim", "vinyl", "patent",

    # Patterns
    "floral", "stripe", "stripes", "striped", "plaid", "check", "checked",
    "tartan", "houndstooth", "animal print", "leopard", "zebra", "snake",
    "paisley", "geometric", "abstract", "tie-dye", "camouflage", "camo",
    "polka dot", "gingham", "toile", "argyle", "ikat", "batik", "print",

    # Colors (trending / specific)
    "beige", "camel", "ecru", "cream", "ivory", "off-white", "white",
    "black", "navy", "cobalt", "burgundy", "wine", "rust", "terracotta",
    "sage", "olive", "forest green", "emerald", "mint", "teal", "lavender",
    "lilac", "mauve", "blush", "nude", "coral", "peach", "mustard",
    "ochre", "chartreuse", "electric blue", "cobalt", "cerulean",
    "chocolate brown", "taupe", "stone", "grey", "gray", "silver", "gold",
    "rose gold", "metallic", "neon", "pastels", "earth tones", "neutrals",
    "mocha mousse", "butter yellow", "powder blue", "dusty rose",

    # Aesthetics / styles — Luxury & Elegant
    "quiet luxury", "loud luxury", "old money", "new money",
    "coastal grandmother", "mob wife", "mob wife aesthetic",
    "coquette", "balletcore", "ballet core", "royalcore",
    "effortless chic", "parisian chic", "italian riviera",

    # Aesthetics — Minimal & Clean
    "minimalist", "clean girl", "clean girl aesthetic",
    "scandinavian minimal", "normcore", "capsule wardrobe",
    "monochrome", "tonal dressing", "quiet minimalism",

    # Aesthetics — Street & Urban
    "streetwear", "gorpcore", "techwear", "blokette",
    "athleisure", "sporty", "y2k", "y2k revival",
    "hypebeast", "skater style",

    # Aesthetics — Edgy & Alternative
    "dark academia", "light academia", "grunge", "grunge revival",
    "punk", "post-punk", "goth", "gothic romantic",
    "cyberpunk", "edgy", "avant garde", "avant-garde",

    # Aesthetics — Vintage & Retro
    "70s bohemian", "70s", "80s", "90s", "90s revival",
    "retro", "retro futurism", "vintage", "cottagecore",
    "regencycore", "boho", "bohemian",

    # Aesthetics — Cultural & Global
    "japandi", "k-fashion", "korean fashion",
    "parisian style", "french girl", "italian style",
    "afrofuturism", "scandinavian style",

    # Aesthetics — Gender Fluid & Modern
    "genderless fashion", "gender neutral", "gender fluid",
    "oversized everything", "modern tailoring", "deconstructed fashion",
    "modern denim", "androgynous",

    # Aesthetics — Seasonal / Current
    "butter yellow", "cherry red", "burgundy everything",
    "sheer layers", "linen everything", "wide leg everything",
    "transparent layers", "dopamine dressing",

    # Remaining aesthetics
    "maximalist", "barbiecore", "office siren",
    "western", "cowboy", "workwear", "preppy", "romantic",
    "business casual", "smart casual",
    "colour blocking", "color blocking",

    # Garment types
    "blazer", "trench coat", "trench", "coat", "jacket", "vest", "cardigan",
    "sweater", "jumper", "hoodie", "t-shirt", "shirt", "blouse", "top",
    "crop top", "corset", "bodysuit", "dress", "midi dress", "maxi dress",
    "mini dress", "skirt", "midi skirt", "maxi skirt", "mini skirt",
    "trousers", "pants", "jeans", "shorts", "leggings", "tights",
    "jumpsuit", "romper", "suit", "co-ord", "set", "twin set",

    # Accessories
    "bag", "handbag", "tote", "clutch", "crossbody", "bucket bag",
    "shoulder bag", "mini bag", "micro bag", "belt bag", "baguette",
    "shoes", "heels", "flats", "boots", "sneakers", "loafers", "mules",
    "sandals", "platforms", "stiletto", "kitten heel", "mary jane",
    "belt", "scarf", "hat", "cap", "beret", "sunglasses", "glasses",
    "jewelry", "jewellery", "necklace", "earrings", "bracelet", "ring",
    "watch", "gloves", "socks", "tights",

    # Key brands (generic references)
    "zara", "h&m", "asos", "shein", "uniqlo", "mango", "cos",
    "arket", "massimo dutti", "loewe", "bottega veneta", "prada",
    "gucci", "chanel", "hermes", "louis vuitton", "saint laurent",
    "balenciaga", "valentino", "versace", "fendi", "burberry",
    "celine", "the row", "toteme", "jacquemus", "lemaire",
    "acne studios", "isabel marant", "zimmermann",
}

# Normalize seed words to lowercase stripped
FASHION_SEED_WORDS = {w.lower().strip() for w in FASHION_SEED_WORDS}

# Stopwords to exclude even if spaCy surfaces them
_STOPWORDS: set[str] = {
    # Generic non-fashion words
    "fashion", "style", "trend", "trends", "look", "looks", "wear",
    "wearing", "outfit", "outfits", "collection", "collections",
    "season", "spring", "summer", "fall", "autumn", "winter",
    "week", "year", "day", "time", "new", "latest", "best",
    "top", "big", "great", "good", "perfect", "love", "loved",
    "want", "wanted", "need", "get", "got", "going", "come",
    "show", "shows", "edit", "brand", "brands", "shop", "shopping",
    "buy", "price", "sale", "sold",
    # Generic garment names — too broad to be a "trend" on their own
    "shirt", "shorts", "dress", "pants", "trousers", "jeans", "jacket",
    "coat", "blouse", "skirt", "sweater", "jumper", "hoodie", "t-shirt",
    "suit", "vest", "cardigan", "bodysuit", "romper", "jumpsuit",
    "leggings", "tights", "top", "crop top", "set",
    "bag", "shoes", "heels", "flats", "boots", "belt", "hat", "cap",
    "ring", "watch", "gloves", "socks", "glasses", "sunglasses",
    # Common English filler words that slip through
    "with", "your", "these", "this", "that", "from", "just", "like",
    "more", "most", "every", "will", "can", "all", "also", "been",
    "make", "made", "have", "has", "had", "ready", "here", "about",
    "into", "back", "way", "right", "than", "how", "what", "when",
    "one", "two", "three", "first", "last", "next", "take", "check",
    "out", "aesthetic", "guide", "video", "review", "haul", "try",
    "must", "ever", "really", "very", "thing", "things",
}


@lru_cache(maxsize=1)
def _load_nlp():
    """Lazy-load spaCy model (cached after first call)."""
    try:
        import spacy
        nlp = spacy.load("en_core_web_sm", disable=["ner", "parser"])
        nlp.max_length = 2_000_000
        logger.info("spaCy model loaded: en_core_web_sm")
        return nlp
    except (OSError, ModuleNotFoundError, ImportError):
        logger.warning(
            "spaCy not available. Install with: pip install spacy && "
            "python -m spacy download en_core_web_sm. Falling back to seed-word extraction."
        )
        return None


def _normalize(text: str) -> str:
    """Lowercase, strip punctuation tails, collapse whitespace."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s\-&']", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


@lru_cache(maxsize=1)
def _load_nlp_full():
    """Load spaCy with parser enabled for noun chunks."""
    try:
        import spacy
        nlp = spacy.load("en_core_web_sm")
        nlp.max_length = 2_000_000
        return nlp
    except (OSError, ModuleNotFoundError, ImportError):
        return _load_nlp()


def _ngram_scan(text: str, n: int = 2) -> Iterator[str]:
    """Yield n-grams from whitespace-tokenized text."""
    tokens = text.split()
    for i in range(len(tokens) - n + 1):
        yield " ".join(tokens[i : i + n])


def extract_keywords(text: str, min_length: int = 3) -> list[str]:
    """
    Extract fashion-relevant keywords from raw text.

    Strategy (layered):
    1. Direct seed-word match (unigrams + bigrams)
    2. spaCy noun chunks that overlap with seed words or pass a length heuristic
    3. De-duplicate, filter stopwords, return sorted list

    Returns a list of unique lowercase keyword strings.
    """
    if not text or not text.strip():
        return []

    normalized = _normalize(text)
    found: set[str] = set()

    # --- Layer 1: direct seed match (unigrams) ---
    for word in normalized.split():
        if word in FASHION_SEED_WORDS and word not in _STOPWORDS:
            found.add(word)

    # --- Layer 2: bigram seed match ---
    for bigram in _ngram_scan(normalized, 2):
        if bigram in FASHION_SEED_WORDS and bigram not in _STOPWORDS:
            found.add(bigram)

    # --- Layer 3: spaCy noun chunks ---
    nlp = _load_nlp()
    if nlp is not None:
        try:
            # Re-enable parser just for noun chunks
            if "parser" not in nlp.pipe_names:
                nlp_with_parser = _load_nlp_full()
            else:
                nlp_with_parser = nlp
            doc = nlp_with_parser(normalized[:50_000])  # cap for speed
            for chunk in doc.noun_chunks:
                chunk_text = _normalize(chunk.text)
                if len(chunk_text) < min_length:
                    continue
                if chunk_text in _STOPWORDS:
                    continue
                # Accept if: matches seed word OR is 2+ tokens with fashion root
                if chunk_text in FASHION_SEED_WORDS:
                    found.add(chunk_text)
                elif len(chunk_text.split()) >= 2:
                    words = chunk_text.split()
                    if any(w in FASHION_SEED_WORDS for w in words):
                        found.add(chunk_text)
        except Exception as exc:
            logger.debug("spaCy chunk extraction failed: %s", exc)

    # Final filter: min length, not stopword
    result = [
        kw for kw in found
        if len(kw) >= min_length and kw not in _STOPWORDS
    ]
    return sorted(result)


def extract_keywords_batch(texts: list[str]) -> list[list[str]]:
    """Extract keywords from multiple texts. Returns list of keyword lists."""
    return [extract_keywords(t) for t in texts]


def is_fashion_term(word: str) -> bool:
    """Quick check: is this word in the fashion seed list?"""
    return _normalize(word) in FASHION_SEED_WORDS
