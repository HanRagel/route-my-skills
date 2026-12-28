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


def one_line(text, limit):
    """Collapse whitespace, cut, and escape angle brackets so that a description cannot imitate a system tag."""
    text = " ".join(text.split())
    text = text if len(text) <= limit else text[: limit - 1].rstrip() + "…"
    return text.replace("<", "&lt;").replace(">", "&gt;")


# Words that count as Turkish even without a Turkish letter: the Turkish stop list of experiments/phase2/fields.py,
# less the words that are also English, plus "bir" and "cok", which are too common in Turkish to leave out. The list is
# fixed: it was chosen in experiments/phase2/followup.py, which now imports it from here.
TR_CHARS = frozenset("çğışöüÇĞİŞÖÜ")
TR_EVIDENCE = frozenset(
    "ama bana benim bir biz bizim bu cok daha gibi gore icin ile kadar nasil ne olan olarak sen siz sonra ve veya "
    "yok".split())


def looks_turkish(text):
    """At least 15 % of the words have a Turkish letter or are common Turkish function words."""
    words = WORD_RE.findall(text)
    hits = sum(bool(TR_CHARS & set(w)) or normalise(w) in TR_EVIDENCE for w in words)
    return bool(words) and hits >= 0.15 * len(words)
