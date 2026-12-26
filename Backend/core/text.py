"""Sentences and words of PDF text, shared by search, answers and the citation check. Owner: agent A."""
import re
from typing import List, Set

STOPWORDS = frozenset("""
a about above after again all also although am an and any are as at be because been before being below between both
but by can could did do does doing down during each few for from further had has have having he her here hers him his
how i if in into is it its itself just may me might more most must my of off on once only or other our out over own
s same shall she should so some such t than that the their them then there these they this those through to too under
until up upon us very was we were what when where which while who whom whose why will with within would you your
""".split())
NEGATIONS = frozenset("not no never cannot without neither nor none n't".split())
NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}

_ABBREVIATION = re.compile(
    r"(?:\b(?:et al|e\.g|i\.e|vs|cf|figs?|eq|no|vol|pp|dr|mr|mrs|ms|prof|st|approx|eds?)|\b[A-Za-z])\.$", re.I)
_ENUMERATOR = re.compile(r"\W*\d{1,3}\.")
_SENTENCE_END = re.compile(r"[.!?۔؟][\"”’)\]]*(?=\s)")


def split_sentences(text: str) -> List[str]:
    """Split running text into sentences, leaving abbreviations, initials and list numbers alone."""
    parts, start = [], 0
    for match in _SENTENCE_END.finditer(text):
        so_far = text[start:match.start() + 1].strip()
        if match.group().startswith(".") and (_ABBREVIATION.search(so_far) or _ENUMERATOR.fullmatch(so_far)):
            continue
        rest = text[match.end():].lstrip()
        if rest[:1].islower():
            continue
        parts.append(text[start:match.end()].strip())
        start = match.end()
    parts.append(text[start:].strip())
    return [p for p in parts if p]


def units(text: str) -> List[str]:
    """The sentences, bullets and headings of a stored passage (one per line)."""
    return [s for line in text.split("\n") for s in split_sentences(line)]


_REFERENCE = [re.compile(p, re.I) for p in (
    r"\bet\s+al\b", r"\(?\b(?:19|20)\d\d[a-z]?\b\)?[.,:]", r"\bpp?\.\s*\d|\b\d+\s*[–-]\s*\d+\s*[.,]", r"\bvol(?:ume)?\b|\b\d+\s*\(\d+\)", r"\bdoi\b|https?://|\bisbn\b|\barxiv\b",
    r"\b(?:press|proceedings|proc|journal|transactions|conference|publishers?|springer|elsevier|wiley|eds?)\b", r"^\W*\[?\d{1,3}[\].]\s*[A-Z]", r"(?-i:\b[A-Z][a-z]+,\s+(?:[A-Z]\.\s*)+)",
)]


def reference_flags(sentences: List[str]) -> List[bool]:
    """Which sentences belong to a bibliography entry. Entries fall apart into sentences, so neighbours count too."""
    signs = [{i for i, p in enumerate(_REFERENCE) if p.search(s)} for s in sentences]
    found = []
    for i in range(len(signs)):
        before, after = set().union(*signs[max(0, i - 2):i]), set().union(*signs[i + 1:i + 3])
        found.append(len(before | signs[i] | after) >= 3 and bool(signs[i] or (before and after)))
    return found


def is_reference_list(text: str) -> bool:
    flags = reference_flags(units(text))
    return sum(flags) > len(flags) / 2


def pieces(text: str, size: int) -> List[str]:
    """The passage in parts of about `size` words, cut between sentences. Neighbours share one sentence."""
    sentences, found, start = units(text), [], 0
    while start < len(sentences):
        end, count = start + 1, len(sentences[start].split())
        while end < len(sentences) and count + len(sentences[end].split()) <= size:
            count += len(sentences[end].split())
            end += 1
        found.append(" ".join(sentences[start:end]))
        if end == len(sentences):
            break
        start = max(start + 1, end - 1)
    return found


def stem(word: str) -> str:
    word = word.lower()
    for suffix in ("izations", "ization", "ations", "ation", "ingly", "ments", "ment", "ness", "ions", "ion",
                   "ing", "ies", "ed", "ly", "es", "s", "e", "y"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3 and not word.endswith("ss"):
            word = word[:-len(suffix)]
            break
    # "stopped" -> "stop", "planning" -> "plan"
    if len(word) > 3 and word[-1] == word[-2] and word[-1] not in "ls":
        word = word[:-1]
    return word


def words(text: str) -> List[str]:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.replace("’", "'"))
    text = re.sub(r"n't\b", " not", text)
    return re.findall(r"\d+(?:\.\d+)?|[^\W\d_]+\d*|\d+", text)


def content_stems(text: str) -> Set[str]:
    return {stem(w) for w in words(text)
            if w.lower() not in STOPWORDS and w.lower() not in NEGATIONS and not w[0].isdigit()}


def flat(text: str) -> str:
    return " ".join(text.split()).lower()
