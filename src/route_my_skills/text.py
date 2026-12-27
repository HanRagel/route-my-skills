"""Tokeniser shared by indexing and routing. Language-neutral, so Turkish and English text both work.

Steps: Turkish-aware lower-casing (I -> ı, İ -> i), Unicode decomposition with combining marks removed
(ş -> s, ü -> u, é -> e), dotless ı -> i, then split into runs of letters and digits. Hyphens, underscores,
slashes and dots split words, so `pdf-tools` and `file.pdf` give `pdf`. A short English stop-word list is removed.
"""
import re
import unicodedata

WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
STOPWORDS = frozenset(
    "a an and are as at be by for from has have how i in is it its me my of on or our so that the this to "
    "use used using want we what when which with you your can do does should would will".split()
)


def normalise(text):
    text = text.replace("I", "ı").replace("İ", "i") if _looks_turkish(text) else text
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.replace("ı", "i")


def _looks_turkish(text):
    return any(c in text for c in "çğıöşüÇĞİÖŞÜ")


def tokens(text):
    return [t for t in WORD_RE.findall(normalise(text)) if t not in STOPWORDS]
