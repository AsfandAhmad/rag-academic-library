"""Decides whether a passage really states a claim. Owner: agent A.

Without a language model this cannot understand text, so it is deliberately strict: a claim passes only if its words
follow one sentence of the passage in the same order, with the same numbers, negations, prepositions and clause
structure. Rewordings are accepted only when they are one of the few safe kinds handled here (a synonym, active and
passive, a moved introductory phrase, a heading with its bullets). A true claim that is worded freely is dropped.
"""
import re
from functools import lru_cache
from typing import Dict, List, NamedTuple, Optional

from core.text import NUMBER_WORDS, STOPWORDS, flat, stem, units

MAX_CLAIM_WORDS = 60      # longer sentences must be quoted word for word

_IRREGULAR = dict(p.split(":") for p in """
fell:fall fallen:fall rose:rise risen:rise grew:grow grown:grow gave:give given:give found:find led:lead built:build made:make taught:teach
shown:show wrote:write written:write chose:choose chosen:choose held:hold began:begin begun:begin took:take taken:take kept:keep
sent:send ran:run men:man women:woman children:child came:come went:go became:become brought:bring bought:buy thought:think
told:tell said:say left:leave lost:lose won:win met:meet paid:pay sold:sell spent:spend understood:understand knew:know known:know
drew:draw drawn:draw broke:break broken:break spoke:speak spoken:speak wore:wear mice:mouse criteria:criterion analyses:analysis
studies:study data:data carries:carry died:die dies:die
""".split())
# Words of one group mean the same thing in a claim about a text.
_SYNONYMS = """
reduce lower decrease cut decline fall drop diminish lessen | increase raise rise grow | use utilise utilize employ
show demonstrate reveal indicate | propose introduce | cause lead produce | build construct erect | big large | method approach technique
improve enhance | begin start commence | end finish | help assist aid | need require | get obtain gain | buy purchase
check verify examine | quick fast rapid | important essential crucial | illness disease | doctor physician | kid child
study trial | allow enable permit | often frequently | near close | whole entire | keep retain | give provide offer supply
contain include comprise | happen occur | founded establish | make create | hard difficult | find discover | mortality death
percent percentage | write author | store save | choose select | show display | make manufacture | answer reply | stop halt
collect gather | split divide | join combine | change alter modify | hurt harm damage | buy acquire | teach instruct
expensive costly | cheap inexpensive | search retrieve | gather assemble | main primary principal chief | about roughly approximately
"""
# Function words that carry meaning, so they must match like any other word.
_MEANINGFUL = frozenset("more most less least fewer up down all every both only same first last always".split())
_PREPOSITIONS = frozenset("""of in on at by for with from to into onto than as against between during under over after before without within
through via per about among across until since toward towards beyond above below despite unlike except""".split())
_SAME_LINK = {"within": "in", "during": "in", "into": "in", "via": "through", "among": "between", "towards": "toward"}
_EXCEPTIONS = frozenset("until except without unlike".split())      # what follows them limits the statement
_CONTAINERS = frozenset("database list set range group series collection number variety kind type".split())
_BREAKS = frozenset("and or but while whereas which who whose that because although though if when after before since so yet than nor".split())
_NEGATORS = frozenset("not no never cannot neither nor none without hardly barely".split())
# Dropping one of these turns a careful statement into a bold one.
_HEDGES = frozenset("""may might could possibly perhaps probably likely unlikely suggest suggests suggested suggesting appear appears appeared seem
seems seemed if unless whether would should must only some few several rarely sometimes occasionally partly partially potentially almost
nearly expected predicted estimated hoped planned intended proposed tend tends can""".split())
_SOFT_HEDGES = frozenset(["can", "several", "estimated", "proposed", "must", "should"])   # matter only for "is it so at all"
_CONDITIONS = frozenset("if unless whether provided".split())
# A sentence with one of these may be reporting the opposite of its words.
_REVERSALS = re.compile(
    r"\b(?:myth|false(?:ly)?|incorrect(?:ly)?|wrong(?:ly)?|untrue|refut\w+|disprov\w+|debunk\w+|den(?:y|ies|ied)|alleg\w+|"
    r"fail(?:s|ed|ing|ure)?|contrary|misconception|unable|lack(?:s|ed)?|absence|little|no\s+longer|instead\s+of|rather\s+than|"
    r"(?:argu|claim|believ|assum|hypothes|suspect|speculat|fear|hop|thought|expect|predict)\w*\s+that)\b", re.I)
# Words a summary may add without adding a fact.
_LINKING = {stem(w) for w in "according passage text source author document describe state example namely call known respectively".split()}
_LIST_LINKING = _LINKING | {stem(w) for w in "include have provide offer give consist contain comprise involve feature be such".split()}
_NEUTRAL = {stem(w) for w in """system approach method technique framework process new proposed present current overall central modern recent main
various different several specific particular certain respective possible also available""".split()}
_REPORTING = re.compile(
    r"^(?:(?:the|this|these)\s+)?(?:study|paper|authors?|researchers?|article|results?|findings?|passage|text|document|chapter|slides?)\s+"
    r"(?:also\s+)?(?:found|finds?|shows?|showed|states?|stated|reports?|reported|notes?|noted|says?|explains?|describes?)\s+that\s+", re.I)
_TOKEN = re.compile(r"\d+(?:\.\d+)?|[^\W\d_]+(?:'[a-z]+)?\d*|[^\w\s]")


_AT_MOST = re.compile(r"\b(?:(?:fewer|less|lower)\s+than|at\s+most|up\s+to|under|below)\W*$", re.I)
_AT_LEAST = re.compile(r"\b(?:(?:more|greater|higher)\s+than|at\s+least|over|above|exceed\w*)\W*$", re.I)


def _canonical(word: str) -> str:
    word = word.lower()
    word = _IRREGULAR.get(word, word)
    return _GROUPS.get(stem(word), stem(word))


_GROUPS: Dict[str, str] = {}
for _line in re.split(r"[|\n]", _SYNONYMS):
    _members = _line.split()
    for _w in _members:
        _GROUPS.setdefault(stem(_w), stem(_members[0]))


class Word(NamedTuple):
    stem: str
    raw: str
    link: str           # preposition just before it
    led: bool           # some function word stands just before it
    negated: bool
    segment: int        # clause or list item
    number: bool

    @property
    def light(self) -> bool:
        return self.raw.endswith("ly") or self.stem in _NEUTRAL


class Sentence(NamedTuple):
    words: List[Word]
    function: frozenset


@lru_cache(maxsize=4096)
def _parse(text: str) -> Sentence:
    found, function = [], set()
    link, led, negated, segment, used = "", False, False, 0, False
    matches = list(_TOKEN.finditer(text))
    tokens = [m.group() for m in matches]
    for i, token in enumerate(tokens):
        low = token.lower()
        if not re.match(r"\w", token):
            if token in ".,;:()?!–—•" and used:
                segment, used = segment + 1, False
            continue
        # "Drug A" is a name, "A drug" is not.
        lettered = len(token) == 1 and token.isupper() and i > 0 and token != "I" and re.match(r"\w", tokens[i - 1] or " ")
        number = token[0].isdigit() or (low in NUMBER_WORDS and low not in ("one", "zero"))
        if low in _NEGATORS and not (low == "not" and tokens[i + 1:i + 2] == ["only"]):
            negated = True
        if low in _BREAKS and used:
            segment, used = segment + 1, False
        if low in _PREPOSITIONS:
            link = _SAME_LINK.get(low, low)
        if not lettered and not number and low not in _MEANINGFUL and (low in STOPWORDS or low in _NEGATORS or low in _PREPOSITIONS or low in _HEDGES or low in _BREAKS):
            function.add(low)
            led = True
            continue
        value = str(float(NUMBER_WORDS.get(low, low))) if number else low + "#" if lettered else _canonical(low)
        if number:            # "fewer than 10" is not "10"
            before = text[max(0, matches[i].start() - 20):matches[i].start()]
            value += "-" if _AT_MOST.search(before) else "+" if _AT_LEAST.search(before) else ""
        word = Word(value, low, link, led, negated, segment, number)
        found.append(word)
        used = True
        if not word.light or not negated:
            negated = False
        link, led = "", False
    return Sentence(found, frozenset(function))


def _shape(word: str) -> str:
    return "ed" if word.endswith("ed") or word in _IRREGULAR else "ing" if word.endswith("ing") else \
        "s" if word.endswith("s") and not word.endswith("ss") else ""


def _follows(claim: List[Word], source: List[Word], loose: bool, any_start: bool) -> Optional[range]:
    """The span of `source` that the claim retells word by word, or None."""
    def can_start(k: int) -> bool:
        if source[0].link and source[k].segment and any(w.negated for w in claim):
            return False      # "for girls, it is not significant" neither
        return any_start or all(w.light for w in source[:k] if w.segment == source[k].segment)

    def can_end(j: int) -> bool:
        """The claim must not stop in the middle of a noun phrase: "smoking" is not "smoking cessation"."""
        rest = next((w for w in source[j + 1:] if w.segment == source[j].segment and (w.negated or not w.light)), None)
        if rest is None or (loose and rest.raw.endswith("ing") and not rest.negated):
            return True
        if any(w.negated for w in claim):
            return False      # "not significant for girls" does not say "not significant"
        return not rest.negated and rest.link not in _EXCEPTIONS and (rest.led or rest.raw in _MEANINGFUL or bool(rest.link))

    def can_step(i: int, j: int, k: int) -> bool:
        link, between = claim[i].link, source[j + 1:k]
        if between and between[0].raw in _CONTAINERS and link == between[0].link:
            between, link = between[1:], source[k].link      # "against [a database of] hospital rules"
        if source[j].segment == source[k].segment:
            if not loose and link != next((w.link for w in reversed(source[j + 1:k + 1]) if w.link), ""):
                return False
            heavy = [w for w in between if not w.light]
            return not heavy or (len(heavy) <= 2 and heavy[0].led) or (len(heavy) == 1 and source[j].number)
        own = [w for w in source[j + 1:k + 1] if w.segment == source[k].segment]
        if not all(w.light for w in own[:-1]):
            return False      # the clause has a subject of its own
        if not loose and link != own[-1].link and link not in {w.link for w in source[j + 1:k + 1]}:
            return False
        after = source[j + 1]
        if after.segment == source[j].segment and (after.light or source[j + 2].segment != after.segment) and not after.negated:
            return True       # "produces consolidated, safe recommendations"
        return after.segment != source[j].segment or after.led or after.raw.endswith("ly") or (
            _shape(after.raw) == _shape(source[k].raw))

    def same(c: Word, s: Word) -> bool:
        return c.stem == s.stem and c.negated == s.negated

    paths = {k: k for k, w in enumerate(source) if same(claim[0], w) and can_start(k)}
    for i in range(1, len(claim)):
        step = {}
        for j, start in paths.items():
            for k in range(j + 1, len(source)):
                if k not in step and same(claim[i], source[k]) and can_step(i, j, k):
                    step[k] = start
        paths = step
        if not paths:
            return None
    return next((range(start, j + 1) for j, start in paths.items() if can_end(j)), None)


_BE = r"(?:is|are|was|were|has\s+been|have\s+been|had\s+been|be|being|been)"
_PARTICIPLE = r"(\w+(?:ed|en|wn|un)|found|led|built|made|taught|held|kept|sent|run|told|paid|sold|won|written|given|shown|caused)"
_PASSIVE = re.compile(rf"^(?P<x>.+?)\s+{_BE}\s+(?P<adv>(?:\w+ly\s+|not\s+)*){_PARTICIPLE}\s+by\s+(?!\d)(?P<y>.+?)(?P<rest>\s+(?:in|at|on|during|from|to|for|with|after|before)\s.+|,.+)?$", re.I)
_AGENTLESS = re.compile(rf"^(?P<x>.+?)\s+{_BE}\s+(?P<adv>(?:\w+ly\s+|not\s+)*){_PARTICIPLE}\b(?P<rest>.*)$", re.I)
# "knowledge retrieved from", "retrieved knowledge from"
_NOUN_PARTICIPLE = re.compile(r"\b([a-z]+)\s+(\w+ed)(?=\s+(?:from|by|in|at|for|with)\s)")
_COPULA = re.compile(r"^(?P<x>[^,;]+?)\s+(?P<be>is|was|are|were)\s+(?P<y>(?:the|one)\s[^,;]+)$", re.I)
_COPULA_BACK = re.compile(r"^(?P<x>the\s[^,;]+?)\s+(?P<be>is|was|are|were)\s+(?P<y>[^,;]+)$", re.I)
_INTRO = re.compile(r"^(?P<intro>(?:if|unless|by|in|for|when|before|after|during|using|with|as|since|because|through|to|at|on|over|under|without|from|within|among|despite|although|while)\s[^,]{2,120}),\s*(?P<main>.+)$", re.I)
_TRAILING = re.compile(r"^(?P<main>.+?),?\s+(?P<intro>(?:if|unless|by|when|before|after|during|because|since|although|in|for|with|at|on|as)\s[^,;]+)$", re.I)


def _forms(sentence: str) -> List[str]:
    """The sentence, and the same statement with its parts in another order."""
    forms = [sentence]
    for form in (sentence, *([f"{m['main']} {m['intro']}"] if (m := _INTRO.match(sentence)) else [])):
        forms.append(form)
        if m := _PASSIVE.match(form):
            forms.append(f"{m['y']} {m['adv']}{m[3]} {m['x']}{m['rest'] or ''}")
        if m := _NOUN_PARTICIPLE.search(form):
            forms.append(f"{form[:m.start()]}{m[2]} {m[1]}{form[m.end():]}")
        for pattern in (_COPULA, _COPULA_BACK):
            if m := pattern.match(form):
                forms.append(f"{m['y']} {m['be']} {m['x']}")
    return list(dict.fromkeys(forms))


def _lists(sentences: List[str]) -> List[str]:
    """Headings joined with the bullets below them, as "heading; bullet; bullet"."""
    def fragment(s):
        return not re.search(r"[.!?][\"”’)\]]*$", s)

    joined, title, label, items = [], "", "", []

    def close():
        if items:
            body = "; ".join(items)
            if title:
                joined.append(f"{title}; {body}")
            if label:
                joined.extend([f"{label}; {body}"] + ([f"{label} {title}; {body}", f"{title}; {label}; {body}"] if title else []))
        items.clear()

    for s in sentences:
        plain = re.sub(r"^[^\w\"“(]+", "", s).strip()
        bullet = plain != s.strip()
        if s.rstrip().endswith(":"):
            close()
            label = plain.rstrip(" :")
        elif bullet or (items and fragment(s)):
            items.append(plain)
        elif fragment(s):
            close()
            title, label = plain, ""
        else:
            close()
            title, label = "", ""
    close()
    return joined


def _short_forms(passage: str) -> Dict[str, str]:
    """{"retrieval-augmented generation": "RAG"} for abbreviations the passage defines."""
    found = {}
    for m in re.finditer(r"\(([A-Z][A-Za-z]{1,7})\)", passage):
        letters = [c.lower() for c in m.group(1) if c.isupper()]
        before = re.findall(r"[^\W_]+", passage[:m.start()])[-len(letters):]
        if len(letters) >= 2 and [w[0].lower() for w in before] == letters:
            found[r"[\s-]+".join(map(re.escape, before))] = m.group(1)
    return found


def _tidy(text: str, short: Dict[str, str]) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.replace("’", "'")).replace("%", " percent").replace("**", "")
    text = re.sub(r"\bper cent\b", "percent", re.sub(r"n't\b", " not", text.replace("can't", "cannot")))
    text = re.sub(r"\b(?:lead(s?)|(led)|result(s?)|(resulted))\s+(?:to|in)\b",
                  lambda m: "caused" if m[2] or m[4] else "causes" if m[1] or m[3] else "cause", text)
    for long, abbreviation in short.items():
        text = re.sub(rf"\b{long}s?\b(?:\s*\({abbreviation}s?\))?", abbreviation, text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip().rstrip(".!")


def _retold(claim: str, source: str, is_list: bool) -> bool:
    if not is_list and _REVERSALS.search(source) and not _REVERSALS.search(claim):
        return False
    known = {w.stem for w in _parse(source).words}
    linking = _LIST_LINKING if is_list else _LINKING
    claims = [(form, False) for form in _forms(claim)]
    if m := _TRAILING.match(claim):
        claims.extend((form, False) for form in _forms(f"{m['intro']}, {m['main']}"))
    if m := _AGENTLESS.match(claim):
        claims.append((f"{m['adv']}{m[3]} {m['x']}{m['rest']}", True))
    for form, any_start in claims:
        words = [w for w in _parse(form).words if w.stem in known or w.stem not in linking]
        if not 2 <= len(words) <= MAX_CLAIM_WORDS or not {w.stem for w in words} <= known:
            continue
        for text in _forms(source):
            parsed = _parse(text)
            span = _follows(words, parsed.words, is_list, any_start)
            if span and _as_careful(claim, text, parsed, span):
                return True
    return False


def _as_careful(claim: str, source: str, parsed: Sentence, span: range) -> bool:
    """A hedge or condition of the source must survive in the claim."""
    said = set(re.findall(r"[a-z]+", claim.lower()))
    present = set(re.findall(r"[a-z]+", source.lower()))
    if present & _CONDITIONS and not said & _CONDITIONS:
        return False
    hedges = present & (_HEDGES - _SOFT_HEDGES)
    if hedges and not said & _HEDGES:
        return False
    # Moving from "can" or "should" to "does" is also a stronger claim.
    return not (present & {"should", "must"}) or bool(said & {"should", "must", "need", "needs", "required", "requires"})


_IT = re.compile(r"(?<=[a-z])\s+it\b(?!\s+(?:is|was|has|had|can|may|will|would|does|did)\b)")
_LAST_THING = re.compile(r"\b(?:the|a|an)\s+((?:[\w-]+\s+){0,3}[\w-]+)$", re.I)
_FIRST_THING = re.compile(r"^(?:before|after|when|once|if|unless)\s+(?:the|a|an|any|each|every)\s+([\w\s-]+?)\s+(?:is|are|was|were|has|have)\s[^,]+,", re.I)


def _named(sentence: str, previous: str) -> List[str]:
    """The sentence with "it" as an object replaced by what it most likely stands for."""
    it = _IT.search(sentence)
    thing = it and (_FIRST_THING.match(sentence) or _LAST_THING.search(previous))
    return [f"{sentence[:it.start()]} the {thing[1]}{sentence[it.end():]}"] if thing else []


def states(passage: str, claim: str) -> bool:
    """True when one sentence of the passage, or a heading with its bullets, says what the claim says."""
    sentences = units(passage)
    if not sentences or not re.search(r"\w", claim):
        return False
    if flat(claim).rstrip(" .") in {flat(s).rstrip(" .") for s in sentences}:
        return True
    short = _short_forms(passage)
    claim = _REPORTING.sub("", _tidy(claim, short))
    if claim.endswith("?"):
        return False
    prose = [_tidy(s, short) for s in sentences if not s.endswith("?")]
    # "It" and "they" take their meaning from the sentence before.
    linked = [f"{a}. {b}" for a, b in zip(prose, prose[1:]) if re.match(r"(?:it|they|this|these)\b", b, re.I)]
    # A single letter does not end a sentence elsewhere ("J. Smith"), but it does in "than drug B. The trial".
    prose = [p for s in prose for p in re.split(r"(?<=\s[A-Z])\.\s+(?=[A-Z][a-z]*\s)", s)]
    named = [n for a, b in zip([""] + prose, prose) for n in _named(b, a)]
    return any(_retold(claim, s, False) for s in prose + linked + named) or any(
        _retold(claim, _tidy(s, short), True) for s in _lists(sentences))
