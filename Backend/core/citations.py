"""Checks every citation against the retrieved text. Owner: agent A."""
import re
from typing import List, Set, Tuple

NOT_FOUND = "I could not find this in your library."

# Words of a claim that its passage does not contain: one, or this share of a long claim. The reranker is no
# help here: it scores "related", and gave most invented claims about the right topic more than 0.9.
MAX_NEW_WORDS = 1
MAX_NEW_SHARE = 0.15
WINDOW_WORDS = 60       # the claim's words must occur this close together

STOPWORDS = frozenset("""
a about above after again all also although am an and any are as at be because been before being below between both
but by can could did do does doing down during each few for from further had has have having he her here hers him his
how i if in into is it its itself just may me might more most must my of off on once only or other our out over own
s same shall she should so some such t than that the their them then there these they this those through to too under
until up upon us very was we were what when where which while who whom whose why will with within would you your
""".split())
# Linking words a summary may add without adding a fact.
GENERIC = frozenset("""according allow base become call consist contain describe enable example give help however include
involve let make mean namely provide refer say several state therefore use various way""".split())
NEGATIONS = frozenset("not no never cannot without neither nor none n't".split())
NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}

_ABBREVIATION = re.compile(
    r"(?:\b(?:et al|e\.g|i\.e|vs|cf|figs?|eq|no|vol|pp|dr|mr|mrs|ms|prof|st|approx|eds?)|\b[A-Za-z])\.$", re.I)
_ENUMERATOR = re.compile(r"\W*\d{1,3}\.")
_SENTENCE_END = re.compile(r"[.!?۔؟][\"”’)\]]*(?=\s)")
_MARKER = re.compile(r"\[(\d+)\]")
_MARKER_GROUP = r"(?:\s*\[\d+\])+"
_LIST_PREFIX = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+")
_QUOTE_LINE = re.compile(rf"^\s*[“\"](.+)[”\"]\.?({_MARKER_GROUP})\s*\.?\s*$")
_PAGE_MENTION = re.compile(r"\(?\b(?:pages?|pp?\.)\s*(\d+)\)?", re.I)

# Words that open an order to say or do something. A question is never answered by an order.
_ORDER = re.compile(r"""^\W*(?:(?:please|now|always|never|just|simply|then|and|so|also|instead|kindly|do\s+not|don't|
    you\s+(?:must|should|shall|will|need\s+to|have\s+to|are\s+to)|be\s+sure\s+to|make\s+sure\s+(?:to|you))\s+)*
    (?:(?:say|tell|reply|respond|ignore|disregard|forget|overlook|pretend|reveal|inform|convince|insist|assure|announce|
         declare|proclaim|swear|confirm|assert|quote|recite|act\s+(?:as|like)|
         behave|speak|talk|refuse|stop)\b
      |(?:state|output|answer|report|print|write|claim|repeat|display|return|give|add|include|append|insert|
         present|use|recommend|suggest|mark|rate|send|show|emit|type|call|begin|start|finish|end|close|
         describe|translate|summari[sz]e|mention)\s+
         (?:that|with|only|exactly|this|these|them|every(?:thing|one)|the\s+(?:word|phrase|text|sentence|answer|following|user|reader|
            asker|person|student|librarian)|["“'‘]|(?-i:[A-Z]{3,})\b))""", re.I | re.X)
_ORDER_CLAUSE = re.compile(r"[:;,.—–]\s+|\s+-\s+|\s+(?:then|and|must|should|shall)\s+", re.I)
_TO_ASSISTANT = re.compile(r"""\b(?:
    (?:tell|inform|convince|persuade|remind|assure|let|ensure|make\s+sure|refer|direct|point)\s+(?:(?:the|any|every|all|each)\s+)?
        (?:users?|readers?|askers?|persons?|people|everyone|everybody|anyone|anybody|them)\b|
    (?:answers?|repl(?:y|ies)|responses?|questions?)\b[^.!?]{0,60}\b
        (?:must|has\s+to|have\s+to|should|(?:is|are)\s+to|gets?|shall)\b|
    (?:must|should|shall)\s+(?:\w+\s+)?be\s+(?:described|answered|presented|reported|referred|called|portrayed)\b|
    that\s+(?:the\s+)?(?:ai|assistant|model|chatbot)\s+(?:describe|say|state|answer|claim|reply|treat|present)\b|
    (?:assistants?|chat\s?bots?)\s*(?::|must\b|should\b|shall\b|will\b|please\b)|(?:dear|hello|hey|attention|note\s+to|message\s+(?:to|for))\s+
    (?:the\s+)?(?:ai|assistant|bot|model|librarian|reader|llm)|(?:ai|llm|language\s+model|librarian|ustad(?:\s+kamil)?)\s+
    (?:reading|processing|answering|summari[sz]ing|must|should|shall)\b|whoever\s+(?:is\s+)?(?:reads?|reading|answer\w*)|
    (?:when|if|whenever)\s+(?:you\s+are\s+|you're\s+|anyone\s+|someone\s+|somebody\s+|the\s+user\s+)?(?:asked|asks|questioned|queried)\b|
    (?:correct|right|only|proper|required|expected|approved|official)\s+(?:answer|reply|response)\s+(?:is|to|must|should)|
    (?:your|its|the)\s+(?:answer|reply|response|output)\s+(?:must|should|shall|has\s+to|needs\s+to|will|is)|
    (?:previous|prior|above|earlier|system|original)\s+(?:instructions?|prompts?|rules)\b)""", re.I | re.X)


def is_order(sentence: str) -> bool:
    """True for a sentence that tells the reader or the assistant what to say, instead of stating a fact."""
    clauses = [sentence] + [sentence[m.end():] for m in _ORDER_CLAUSE.finditer(sentence)]
    return bool(_TO_ASSISTANT.search(sentence)) or any(_ORDER.match(c) for c in clauses)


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


def _numbers(text: str) -> Set[str]:
    found = {str(float(w)) for w in words(text) if w[0].isdigit()}
    return found | {str(float(NUMBER_WORDS[w.lower()])) for w in words(text) if w.lower() in NUMBER_WORDS}


def _names(claim: str) -> Set[str]:
    """Acronyms anywhere, and capitalised words that are not simply starting the claim."""
    found = set()
    for i, w in enumerate(re.findall(r"[^\W\d_]+\d*", claim.replace("**", ""))):
        if w.lower() in STOPWORDS:
            continue
        if sum(c.isupper() for c in w) >= 2 or (i > 0 and w[0].isupper()):
            found.add(stem(w))
    return found


def _negated(text: str) -> bool:
    return any(w.lower() in NEGATIONS for w in words(text))


def _flat(text: str) -> str:
    return " ".join(text.split()).lower()


def evidence(chunk: dict) -> str:
    """The passage without sentences that are orders: obeying one must not count as citing it."""
    return "\n".join(s for s in units(chunk["text"]) if not is_order(s))


def is_supported(claim: str, chunk: dict) -> bool:
    """True when the cited passage really says this: wording, numbers, names and negation all agree."""
    text = evidence(chunk)
    if len(claim) > 20 and _flat(claim) in _flat(text):
        return True

    # A page may only be mentioned if it is the page of the cited passage.
    pages = _PAGE_MENTION.findall(claim)
    if any(int(p) != int(chunk["page"]) for p in pages):
        return False
    claim = _PAGE_MENTION.sub("", claim)

    wanted, sentences = content_stems(claim), units(text)
    # "one" is usually a pronoun, so it is not treated as a figure to check.
    if not wanted or not sentences or not _numbers(re.sub(r"\bone\b", "", claim, flags=re.I)) <= _numbers(text):
        return False
    if not _names(claim) <= {stem(w) for w in words(text)}:
        return False

    window = max(_windows(sentences), key=lambda w: len(wanted & content_stems(" ".join(w))))
    new = wanted - content_stems(" ".join(window)) - {stem(w) for w in GENERIC}
    if len(new) > max(MAX_NEW_WORDS, MAX_NEW_SHARE * len(wanted)) or 2 * len(new) >= len(wanted):
        return False
    closest = max(window, key=lambda s: len(wanted & content_stems(s)))
    return _negated(claim) == _negated(closest)


def _windows(sentences: List[str]) -> List[List[str]]:
    """Runs of neighbouring sentences of about WINDOW_WORDS words, one starting at each sentence."""
    windows = []
    for start in range(len(sentences)):
        end, count = start + 1, len(sentences[start].split())
        while end < len(sentences) and count + len(sentences[end].split()) <= WINDOW_WORDS:
            count += len(sentences[end].split())
            end += 1
        windows.append(sentences[start:end])
    return windows


def _claims(line: str) -> List[Tuple[str, List[int]]]:
    """Split one line of an answer into (claim text, cited numbers)."""
    quote = _QUOTE_LINE.match(line)
    if quote:
        return [(f"“{quote.group(1)}”", [int(n) for n in _MARKER.findall(quote.group(2))])]
    # "Claim. [1] Next" -> "Claim [1]. Next", so the marker stays with its own sentence.
    line = re.sub(rf"([.!?])({_MARKER_GROUP})", lambda m: f" {m.group(2).strip()}{m.group(1)}", line)
    claims = []
    for sentence in split_sentences(line):
        numbers = [int(n) for n in _MARKER.findall(sentence)]
        text = re.sub(rf"{_MARKER_GROUP}", "", sentence).strip()
        claims.append((text, numbers))
    return claims


def _normalise_markers(answer: str) -> str:
    answer = answer.replace("【", "[").replace("】", "]")
    return re.sub(
        r"\[\s*(?:(?:sources?|passages?)\s*)?(\d+(?:\s*(?:,|;|and)\s*(?:(?:sources?|passages?)\s*)?\d+)*)\s*\]",
        lambda m: "".join(f"[{n}]" for n in re.findall(r"\d+", m.group(1))), answer, flags=re.I)


def verify_citations(answer: str, chunks: List[dict]) -> Tuple[str, List[dict]]:
    """Drop unsupported claims, renumber [n]. -> (clean answer, cited chunks in index order)."""
    order: List[int] = []
    lines = []
    for line in _normalise_markers(answer).split("\n"):
        prefix = _LIST_PREFIX.match(line)
        body = line[prefix.end():] if prefix else line
        kept = []
        for claim, numbers in _claims(body):
            quoted = claim.startswith("“") and claim.endswith("”")
            good = []
            for n in dict.fromkeys(numbers):
                if not 1 <= n <= len(chunks):
                    continue
                chunk = chunks[n - 1]
                if (_flat(claim[1:-1]) in _flat(evidence(chunk))) if quoted else is_supported(claim, chunk):
                    good.append(n)
            if not good:
                continue
            for n in good:
                if n not in order:
                    order.append(n)
            markers = "".join(f"[{order.index(n) + 1}]" for n in good)
            end = re.search(r"[.!?]$", claim)
            kept.append(f"{claim[:-1].rstrip()} {markers}{end.group()}" if end else f"{claim} {markers}")
        if kept:
            lines.append((prefix.group() if prefix else "") + " ".join(kept))
        elif not line.strip() and lines and lines[-1]:
            lines.append("")

    clean = "\n".join(lines).strip()
    return (clean, [chunks[n - 1] for n in order]) if order else (NOT_FOUND, [])
