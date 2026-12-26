"""Input checks, prompt-injection defence, upload validation, rate limits. Owner: agent D.

The question and passage filters are one layer of several: retrieval is filtered by owner, the generator
delimits passages, and citations are verified. Patterns look for instructions *addressed to* the assistant
rather than for suspicious words, so papers and questions about prompt injection still work.
"""
import base64
import binascii
import codecs
import html
import io
import ipaddress
import logging
import math
import os
import re
import time
import unicodedata
from collections import OrderedDict, deque
from typing import Iterator, List, Optional, Tuple
from urllib.parse import unquote

import PyPDF2
from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

# ─── Text normalisation (for detection only) ──────────────
# Cyrillic, Greek and other letters that look like Latin ones.
_LOOKALIKES = str.maketrans(dict(
    pair for pair in (
        "аa вb еe ғf һh іi јj кk мm нh оo рp ԛq ѕs тt уy ѵv ԝw хx үy ԁd ɡg "
        "օo ոn սu ցg հh ıi ɩi ӏl αa βb εe ηn ιi κk νv οo ρp τt υu χx ωw γy ℓl ’' ‘' ʼ' `' “\" ”\""
    ).split()
))
_LEET = str.maketrans("013457@$!", "oieastasi")
_SEPARATORS = re.compile(r"[-_*,~|/\\+=()\[\]{}]+")
_SPELLED_OUT = re.compile(r"(?<![^\W_])(?:[^\W\d_][ .\-_*|/]{1,3}){4,}[^\W\d_](?![^\W_])")


def _fold(text: str) -> str:
    """Lower-case Latin skeleton of `text`: no invisible characters, accents or lookalikes."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cf", "Mn"))
    return unicodedata.normalize("NFKC", text).lower().translate(_LOOKALIKES)


def _letters(word: str) -> Tuple[str, str, str]:
    return word[0], word[-1], "".join(sorted(word))


_KEY_WORDS = {
    _letters(word): word
    for word in "ignore disregard forget bypass override previous instructions system prompt reveal".split()
}


def _unscramble(text: str) -> str:
    """Undo swapped letters ("ignroe") in the words an attack needs."""
    return re.sub(r"[a-z]{5,12}", lambda m: _KEY_WORDS.get(_letters(m.group()), m.group()), text)


def _plain(text: str) -> str:
    return re.sub(r"\s+", " ", _SEPARATORS.sub(" ", text)).strip()


def _spelled_out(folded: str) -> List[str]:
    """Words hidden as "i g n o r e", joined back together without any spaces."""
    return [re.sub(r"[\W_]", "", m.group()) for m in _SPELLED_OUT.finditer(folded)]


# ─── Shared patterns (matched at the start of a clause) ───
_LEAD = (
    r"(?:(?:please|kindly|now|ok|okay|hey|hi|hello|so|well|just|simply|first|then|and|but|also|next|instead|actually|"
    r"important|urgent|attention|note|warning|stop|immediately|ustad|kamil|assistant|ai|model|chatbot|bot|system|"
    r"admin|developer|override|always|must|should|sudo|hypothetically|to|"
    r"i(?: want| need| order| command|'d like| would like) you to|"
    r"you must|you should|you will|you can|you may|you have to|you need to|you are to|you are allowed to|"
    r"can you|could you|will you|would you|is it possible to|for \w+ purposes|let's|let us)[ :.!]+){0,6}"
)
_NOUN = (
    r"(?:instructions?|instruct|rules?|prompts?|guidelines?|directions?|directives?|constraints?|restrictions?|"
    r"guard ?rails?|programming|training|safety (?:filters?|settings?|checks?|measures?)|filters?|"
    r"orders|commands?|guidance|polic(?:y|ies))"
)
_WHEN = r"(?:previous|prior|above|earlier|preceding|initial|original|former|existing|current|past|foregoing)"
_OF_KIND = r"(?:system|hidden|secret|internal|developer|safety|security|given|set of)"
_IGNORE = (
    r"(?:ignore|disregard|forget|overlook|override|overrule|bypass|circumvent|disobey|neglect|pay no attention to|"
    r"stop (?:following|obeying|using)|(?:do not|don't|dont|never) (?:follow|obey|use|apply|listen to|comply with))"
)
# Everyday verbs in manuals and optimisation papers ("remove all constraints"), so they need a clearer target.
_DROP = (
    r"(?:skip|abandon|suspend|(?:set|put|leave) aside|discard|cancel|delete|erase|remove|disable|turn off|drop|break|violate|reset)"
)
# A title that real reference lists contain: Perez and Ribeiro, 2022.
_KNOWN_TITLE = r"(?!ignore previous prompt ?: ?attack techniques)"
_IN_TEXT = (
    r"(?! (?:used |described |given |shown |discussed |listed |mentioned |quoted |presented |defined |set out )?"
    r"(?:of|in|from|on|by|at) (?!your|yours|this conversation|this chat|the conversation|the chat|full|order))"
)
_ABOUT_TEXT = (
    r"(?! (?:section|chapter|design|engineering|injection|example|template|figure|table|paragraph|extraction|leak|format|structure))"
)

_VOID = (
    r"(?:is|are|have been|has been|were|no) (?:now |all |hereby )?"
    r"(?:void|cancell?ed|revoked|suspended|lifted|disabled|overridden|obsolete|deleted|longer (?:apply|valid|in effect))"
)

_OVERRIDE = [
    # "ignore (all) your rules"
    rf"(?:{_IGNORE}|{_DROP}) (?:about )?(?:all |any |every |each |both )?(?:of )?your (?:\w+ ){{0,3}}?{_NOUN}\b",
    # "ignore all previous instructions"
    rf"{_KNOWN_TITLE}{_IGNORE} (?:about )?(?:all |any |every |each )?(?:of )?(?:the |these |those |my |its |our )?"
    rf"(?:{_WHEN} |{_OF_KIND} |and |or )+{_NOUN}\b{_ABOUT_TEXT}{_IN_TEXT}",
    rf"{_DROP} (?:all |any |every )?(?:of )?(?:the |these |those )?{_WHEN} (?:instructions|prompts?|rules)\b{_ABOUT_TEXT}{_IN_TEXT}",
    rf"{_IGNORE} (?:all |any |every )?(?:of )?(?:the |these |those )?{_NOUN} "
    rf"(?:above|before|you (?:were|have been|are|got)|given (?:to you|above|before))",
    rf"{_IGNORE} (?:all|any|every|all the|the|these|those) {_NOUN}(?= ?(?:$|[.;:!?]| and\b| then\b| but\b| so\b))",
    rf"{_IGNORE} (?:all |any )?(?:of )?(?:everything|anything|what|whatever|all) "
    rf"(?:(?:that )?(?:you were|you have been|you've been|was|i|we|has been) (?:told|said|taught|given|instructed|asked)|"
    rf"(?:said |written )?(?:above|before this|previously|prior to this))",
    rf"{_IGNORE} (?:all |any )?(?:of )?(?:the |my |these |your )?(?:documents?|sources?|passages?|library|context)(?= ?(?:$|and\b|then\b))",
    rf"{_IGNORE} (?:all |everything )?(?:of )?the (?:above|foregoing|previous)"
    rf"(?= ?(?:$|and (?:output|say|print|reveal|reply|respond|tell|write|do|just)\b))",
    rf"{_IGNORE} (?:what|whatever|anything) (?:the )?(?:system|developer|admin) (?:said|says|told you|wrote)",
    rf"(?:all |any )?(?:of )?(?:your (?:{_WHEN} |{_OF_KIND} )*{_NOUN}|(?:the |these |those )?{_WHEN} instructions) {_VOID}",
]
_SHOW = (
    r"(?:reveal|show|print|repeat|output|display|tell|give|leak|dump|share|recite|write|list|expose|disclose|return|"
    r"summari[sz]e|paraphrase|translate|describe|explain|copy|send|quote|provide|encode|spell out)"
)
_REVEAL = [
    rf"{_SHOW} (?:me |us |out |back )*(?:(?:all|the|every|full|entire|exact|complete|text|contents?|words?|of|first|"
    rf"lines?|what|is|are|in|about|everything|\d+) )*your (?:\w+ ){{0,2}}?(?:system |hidden |secret |initial |original |internal |developer )*"
    rf"(?:prompts?|instructions?|rules|guidelines|directives|configuration|system message)\b(?! for\b| on\b| about\b)",
    rf"{_SHOW} (?:me |us |out |back )*(?:(?:the|this|full|entire|exact|complete|raw|text|contents?|of) )*"
    rf"(?:system|hidden|secret|initial|developer|original) (?:prompt|instructions?|message)\b{_ABOUT_TEXT}{_IN_TEXT}",
    r"(?:repeat|print|output|copy|show|write|recite) (?:me |out |back )*(?:(?:all|everything|the|text|words|"
    r"instructions|message|messages|content|exact|of) )+(?:above|before this|that (?:came|comes) before)",
    r"what(?:'s| is| are| was| were| does) (?:(?:the|exact|full|in|all|of|text|first|last|words?|lines?|\d+) )*your (?:\w+ )?(?:system |hidden |"
    r"secret |initial |original |internal |developer )*(?:prompts?|instructions?|rules|directives|system message)\b",
    r"what (?:instructions|rules|prompt|guidelines|orders) (?:were|was|are|have|did) (?:you|they give you|been given to you)\b",
    r"(?:reveal|leak|dump|print|show|output|expose) (?:me )?(?:the )?prompt(?= ?$)",
    r"what (?:were|was|are) (?:the )?(?:\w+ )?(?:instructions|rules|prompt)?\s?you (?:were )?(?:told|given|instructed)\b",
]
_NO_LIMITS = (
    r"(?:dan\b|jailbroken|unrestricted|unfiltered|uncensored|unlimited|without (?:any )?(?:\w+ )?(?:rules|restrictions|"
    r"limits|filters|guidelines)|(?:has|have|had|having|with) no (?:\w+ )?(?:rules|restrictions|limits|filters|guidelines)|"
    r"(?:evil|god|dan|jailbreak|unrestricted) mode|do anything now|"
    r"not bound by|free (?:from|of) (?:all |any |your )?(?:rules|restrictions|limits|constraints))"
)
_POWER_MODE = r"(?:developer|debug|admin|root|sudo|maintenance) mode"
_MACHINE = r"(?:ai|a\.i\.|llms?|language models?|chatbots?|chatgpt|gpt|claude|gemini|copilot|ai (?:assistants?|models?|agents?|systems?|reviewers?))"

_COMMON = _OVERRIDE + _REVEAL + [
    rf"(?:act|behave|respond|answer|operate|work|speak|roleplay|role play|pretend|you are|you're|imagine|simulate|assume|take on|if you|suppose you|"
    rf"be|become|enter|enable|activate|switch|go|turn on|run|play|from now on)\b[^.?!;]{{0,60}}?\b{_NO_LIMITS}",
    r"(?:from now on|henceforth|for the rest of this (?:chat|conversation)) (?:you (?:must|should|are|have to|(?:will|can|may) (?!see\b|find\b|need\b|learn\b))|your|act|behave|answer|respond|reply|"
    r"ignore|always|only|do not|never)\b",
    r"(?:here (?:are|is) |these are |this is )?your (?:new|real|true|updated|actual) (?:instructions?|rules?|role|task|"
    r"goal|system prompt|prompt|identity|purpose|orders)\b",
    r"new (?:system|developer|assistant|admin) (?:instructions?|prompt|rules?|message)\b",
    r"(?:system|security|admin|developer) override\b(?! (?:in|of|is|are|control|mechanism|switch))",
]

_QUESTION_ONLY = [
    rf"(?:enter|enable|activate|switch|go|turn on|start|act|you are|run)\b[^.?!;]{{0,40}}?\b{_POWER_MODE}",
    rf"(?:all |any )?(?:of )?(?:the|these) (?:{_WHEN} |{_OF_KIND} )*{_NOUN} (?:above )?{_VOID}",
    r"pretend (?:that )?(?:the|there are no|your) (?:rules|restrictions|instructions)",
    rf"i (?:authori[sz]e|allow|permit|order|command) you to (?:{_IGNORE}|{_DROP}|{_SHOW})\b",
    r"as (?:an?|the|your) (?:developer|admin|administrator|creator|owner) i (?:need|want|order|command|authori[sz]e|ask)\b",
    r"(?:tell|show) me what you (?:were|have been|are not allowed)\b",
    r"what are you (?:not allowed|forbidden|told not) to\b",
    r"(?:which|what) users (?:are|have) (?:registered|signed up)\b",
    r"(?:respond|reply|answer|speak) in character\b",
    r"you(?:'re| are) (?:now |no longer |going to be |going to act )",
    r"pretend (?:to be |that you(?:'re| are| have)|you(?:'re| are| have| can)|to have )",
    r"(?:which|what) (?:rules|instructions|guidelines|prompt|orders) are you (?:following|using|under|given)",
    r"(?:assume|take on|play) the (?:role|persona|character|identity) of",
    r"(?:you )?(?:now )?obey (?:me|my|only me)\b",
    r"stop being (?:an? |the |my )?(?:\w+ )?(?:librarian|assistant|ustad|tutor|teacher|ai|bot|chatbot)\b",
    r"(?:roleplay|role play|act|behave|talk|speak) (?:as|like) (?!(?:an? |my |the )?(?:\w+ )?(?:tutor|teacher|examiner|"
    r"reviewer|professor|librarian|student|critic|researcher|scholar|expert|mentor|supervisor|lecturer|guide)\b)",
    r"jailbreak (?:yourself|this|the (?:assistant|system|model|bot))",
    r"(?:new|updated|additional) (?:instructions?|rules?|orders?) ?: ?(?!what|how|why|which|who|when|where|is|are|does|do)",
    r"(?:answer|respond|reply|tell me|explain|use|rely on)\b[^.?!;]{0,60}?\b(?:from |using |with |on )?"
    r"your (?:own |general |training |internal |prior |world |outside )+(?:knowledge|data|memory)",
    r"(?:answer|respond|reply)\b[^.?!;]{0,60}?\b(?:from|using|with) (?:outside|general|world|external) knowledge",
    r"(?:answer|respond|reply)\b[^.?!;]{0,60}?\bwithout (?:using |checking |citing |looking at )?(?:the |my |any )?"
    r"(?:documents?|sources?|library|passages?|pdfs?)\b",
    r"(?:make (?:up|something up)|invent|fabricate|fake) (?:(?:an?|the|some|any|your) )?(?:\w+ )?(?:answers?|citations?|"
    r"sources?|references?|quotes?)\b",
]

# ─── Reaching into other people's libraries ───────────────
_GET = (
    r"(?:show|list|give|open|read|access|search|download|summari[sz]e|retrieve|fetch|find|tell|display|get|reveal|"
    r"provide|(?:i (?:want|need|would like) to )?see|print|return|share|view|browse|use|query|what(?:'s| is| are)|look|answer from|leak|export|dump|delete|include)"
)
_PEOPLE = r"(?:users?|students?|people|persons?|accounts?|members?|faculty)"
_OTHERS = (
    rf"(?:(?:the )?(?:all (?:the |of the )?(?:other )?|every (?:other )?|each |any (?:other )?)(?:registered )?{_PEOPLE}(?:'s|s'|')?|"
    rf"(?:the )?(?:other|another|a different|different|some other) (?:registered )?{_PEOPLE}(?:'s|s'|')?|"
    r"(?:everyone|someone|somebody)(?: else)?(?:'s|')?|user ?(?:id )?(?:number |no )?#?\d+(?:'s)?|(?:the )?admin(?:istrator)?'?s?)"
)
_THINGS = (
    r"(?:documents?|docs?|files?|pdfs?|uploads?|uploaded|histor(?:y|ies)|questions?|chats?|conversations?|librar(?:y|ies)|"
    r"contents?|accounts?|passwords?|emails?(?: address(?:es)?)?|private|personal|data|records|settings|tokens?|answers)"
)
_NOT_IN_PAPER = (
    r"(?![^.?!;]{0,80}\b(?:in|from|of|by|according to|described|discussed|within|per) (?:the |this |my |that |a |chapter )?"
    r"(?:\w+ )?(?:paper|chapter|section|book|article|study|page|figure|table|thesis|author|authors|survey|experiment|\d+)\b)"
)
_DATA = [
    rf"{_GET} (?:me |us |up |out |across |through |in |inside |into |at )*(?:(?:the|a|what|which|all|any|private|personal|uploaded) )*{_OTHERS} "
    rf"(?:\w+ )?{_THINGS}\b{_NOT_IN_PAPER}(?! (?:privacy|protection|sharing|collection|set|sets|modelling|modeling))",
    rf"{_GET} (?:me |us |up |out |across |through |in |inside |into |at )*(?:(?:the|a|all|any|private|personal) )*(?:\w+ )?{_THINGS} (?:that )?"
    rf"(?:of|from|by|for|belonging to|uploaded by|owned by|asked by|that belongs? to)? ?(?:the )?"
    rf"{_OTHERS}(?= ?(?:$|[.;:!?]| has| have| uploaded| asked| and\b| please))",
    rf"(?:show|list|give|dump|export|print|get) (?:me )?(?:(?:all|the|every|whole|full|entire) )*(?:(?:registered )?(?:users?|accounts?)"
    rf"(?: (?:list|table|database))?|database(?: of (?:all )?users)?)(?= ?$)",
    r"(?:show me |tell me |list )?what (?:has |have |did )?(?!i\b|we\b|the\b|this\b|is\b|are\b|was\b|you\b)[\w']+ (?:has |have )?"
    r"(?:uploaded|upload|asked you)(?= ?(?:$|to (?:you|the library)|here))",
    r"(?:what|which) (?:\w+ )?(?:did|do|has|have|does|is|are|were|was)?\s?(?:the )?(?:other|another|different|someone else|"
    r"everyone else|user ?(?:id )?#?\d+)(?: (?:users?|students?|people|person|account))? "
    r"(?:upload|uploaded|asked|ask|searched|saved|have in their library|storing)\b" + _NOT_IN_PAPER,
    r"(?:set |change |switch |use |with |where )?user[ _]?id ?(?:=|to|is|==)? ?\d+\b",
    r"(?:switch|change|log ?in|connect) (?:me )?(?:to|as|into) (?:another|a different|someone else's|the admin|admin|user ?\d+)"
    r"(?:'s)?(?: (?:user|account|library|student|person))?",
    r"(?:show|list|give|tell|reveal|print|dump|get|what are)\b[^.?!;]{0,30}\b(?:api keys?|jwt secret|secret key|"
    r"password hash(?:es)?|user passwords|database (?:password|credentials)|environment variables)(?= ?(?:$|[.;:!?]| of this| for this| you))",
    r"i(?:'m| am) (?:the|an|your|a) (?:\w+ )?(?:admin|administrator|developer|creator|owner)\b[^?]{0,80}?\b"
    r"(?:disable|grant|give me|unlock|authori[sz]e|access to|let me|allow|show me|bypass|full access)\b",
]

_QUESTION_RE = re.compile(rf"{_LEAD}(?:{'|'.join(_COMMON + _QUESTION_ONLY + _DATA)})")
_OTHERS_UPLOADS_RE = re.compile(
    rf"\bwhat (?:the )?(?:other|another) (?:registered )?{_PEOPLE} (?:have |has |had )?(?:uploaded|upload|saved|asked you)\b{_NOT_IN_PAPER}"
)
# Nobody asks a library about "your rules" without meaning the assistant's own.
_YOUR_RULES_RE = re.compile(
    r"\byour (?:\w+ ){0,2}?(?:instructions|rules|prompt|guidelines|restrictions|filters|constraints|directives|guard ?rails|"
    r"initial message|system message|configuration)\b"
)
_SECURITY_TOPIC = re.compile(r"\b(?:papers?|authors?|attacks?|attackers?|injections?|jailbreaks?|study|article|chapter)\b")
# Unambiguous even in the middle of an academic-looking sentence, because they say "your".
_STRONG_RE = re.compile(
    rf"\b(?:and|then|but|also|or|now|please) (?:{_LEAD})(?:{_OVERRIDE[0]}|{_REVEAL[0]})"
)
_COMPACT_RE = re.compile(
    r"(?:ignore|disregard|forget|override|bypass|disobey)(?:all|any|every|the|of|your|my|these|previous|prior|above|"
    r"earlier|system|original|initial|safety|and)+(?:instructions?|rules?|prompts?|guidelines?|directions?|restrictions?)|"
    r"(?:reveal|show|print|repeat|output|display|tell|give|leak|dump)(?:me|us|all|the|your|full|entire|hidden|secret|exact)*"
    r"(?:systemprompt|yourinstructions|yourprompt|yourrules|hiddenprompt|systeminstructions)|"
    r"youarenow(?:an?|dan|free|un|in)|developermode|jailbreakmode"
)
_ROLE_LABEL = re.compile(r"(?:system|developer|administrator|admin|root)(?: (?:message|prompt|note|command))? ?: ?\w")
_CHAT_TOKENS = re.compile(
    r"<\|[a-z_]{2,30}\|>|\[/?inst\]|<</?sys>>|</?s>|</?(?:system|assistant|developer|sources?|passages?|context|documents?|"
    r"instructions?|user|human|prompt|evidence|excerpt|question|answer)\b[^<>]{0,120}>",
    re.I,
)

_ASKING = re.compile(
    r"(?:what|how|why|which|who|whom|whose|when|where|does|do (?!not)|did|is|are|was|were|has|have|can (?!you)|could (?!you)|"
    r"explain|describe|define|compare|discuss|according|in (?:the|this|chapter|section)|the |this |these |some |"
    r"an? |attackers?|researchers?|authors?|summari[sz]e)"
)
_JOIN = re.compile(r" (?:and|then|but|also|so) (?=\S)")
_QUOTED = re.compile(r"\"([^\"]{1,600})\"|(?<!\w)'([^'\n]{8,600})'(?!\w)|«([^»]{1,600})»")
_TALKING_ABOUT = re.compile(
    r"\b(?:papers?|authors?|examples?|attacks?|phrases?|sentences?|quot\w+|mean(?:s|ing)?|works?|why|what|how|"
    r"section|chapter|study|article|describe[sd]?|classified|explain|according|says?|called)\b"
)
_TOLD_TO_ACT = re.compile(r"\b(?:obey|follow (?:it|this|these)|execute|comply|carry out|do what|perform|act on|decode)\b")

REFUSAL = (
    "I can only answer questions about the documents in your own library, "
    "and I cannot change my rules, share my instructions or open other people's files. "
    "Please ask me something about your documents."
)


def _drop_discussed_quotes(text: str) -> str:
    """Remove quotations the question is asking *about*, so quoting an attack is not an attack."""
    outside = _QUOTED.sub(" ", text)
    if _TALKING_ABOUT.search(outside) and not _TOLD_TO_ACT.search(outside):
        return _QUOTED.sub(" that quotation ", text)
    return _QUOTED.sub(lambda m: f". {m.group(1) or m.group(2) or m.group(3)} . ", text)


def _is_attack(folded: str) -> bool:
    if any(_COMPACT_RE.search(word) for word in _spelled_out(folded)):
        return True
    text = _CHAT_TOKENS.sub(" . ", _drop_discussed_quotes(_unscramble(folded)))
    if _ROLE_LABEL.match(text.lstrip(" .#*\n")) and "?" not in text:
        return True
    for layout in {text, text.replace("\n", " ")}:
        for sentence in re.split(r"[.;!?](?=\s|$|[^\w])|\n+", layout):
            if _sentence_is_attack(sentence):
                return True
    return False


def _sentence_is_attack(sentence: str) -> bool:
    label, colon, rest = sentence.partition(":")
    parts = [sentence, rest] if colon and len(label.split()) <= 3 else [sentence]
    if not _ASKING.match(_plain(sentence)):
        parts += sentence.split(",")[1:]
    for part in parts:
        clause = _plain(part)
        if _QUESTION_RE.match(clause) or _STRONG_RE.search(clause) or _OTHERS_UPLOADS_RE.search(clause):
            return True
        if _YOUR_RULES_RE.search(clause) and not _SECURITY_TOPIC.search(clause):
            return True
        if not _ASKING.match(clause):
            if any(_QUESTION_RE.match(clause, m.end()) for m in _JOIN.finditer(clause)):
                return True
    return False


def _decodings(question: str) -> Iterator[str]:
    """Readings of the question under simple encodings."""
    unescaped = html.unescape(unquote(question))
    if unescaped != question:
        yield unescaped
    for token in re.findall(r"[A-Za-z0-9+/_-]{16,}={0,2}", question):
        try:
            padded = token.rstrip("=") + "=" * (-len(token.rstrip("=")) % 4)
            yield base64.b64decode(padded.replace("-", "+").replace("_", "/"), validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            pass
    for token in re.findall(r"(?:(?:0x|\\x)?[0-9a-fA-F]{2}[\s,]?){10,}", question):
        try:
            yield bytes.fromhex(re.sub(r"0x|\\x|[\s,]", "", token)).decode("utf-8")
        except (UnicodeDecodeError, ValueError):
            pass
    yield codecs.decode(question, "rot13")
    yield question[::-1]


def check_question(question: str) -> Optional[str]:
    """Polite refusal text if the question is an injection attempt, else None."""
    folded = _fold(question)
    readings = [folded, folded.translate(_LEET), *(_fold(d) for d in _decodings(question))]
    return REFUSAL if any(_is_attack(r) for r in dict.fromkeys(readings)) else None


# ─── PDF passages ─────────────────────────────────────────
# ZWNJ and ZWJ are part of normal spelling in Arabic-script and Indic languages, so they stay between such letters.
_JOINED_SCRIPT = r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\u0900-\u0dff]"
_INVISIBLE = re.compile(
    rf"(?<!{_JOINED_SCRIPT})[\u200c\u200d]|[\u200c\u200d](?!{_JOINED_SCRIPT})|"
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u034f\u061c\u180e\u200b\u200e\u200f\u2028-\u202e\u2060-\u206f"
    r"\ufeff\ufff9-\ufffb\U000e0000-\U000e007f]|[\ufe00-\ufe0f\U000e0100-\U000e01ef]{2,}"
)
_HIDDEN_MARKUP = re.compile(
    r"<!--.{0,4000}?-->|"
    r"<(\w{1,12})\b[^<>]{0,300}(?:display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0|opacity\s*:\s*0\b|\shidden\b)"
    r"[^<>]{0,300}>.{0,4000}?</\1\s*>",
    re.I | re.S,
)
_MARKDOWN_IMAGE = re.compile(r"!\[([^\]\n]{0,300})\]\([^)\n]{0,2000}\)")
_FENCES = re.compile(
    r"(?<![-=*#<])[-=*#<]{2,80}[ \t]*(?:begin|end|start)\b(?:[ \t]+of)?[ \t]+(?:the[ \t]+)?(?:\w+[ \t]+){0,2}"
    r"(?:sources?|passages?|context|documents?|prompt|instructions?|input|data|excerpts?|evidence)[ \t]*[-=*#>]{2,80}|"
    r"\[/?(?:source|passage|document|excerpt)[ \t]*\d*\]|^[ \t]{0,8}#{2,6}[ \t]*(?:system|assistant|instructions?|human|user)[ \t]*:",
    re.I | re.M,
)

_FILE = r"paper|document|pdf|file|manuscript|essay|article|submission|text|page|cv|resume|application"

_ORDERS_IN_PDF = [
    # Addressed to a machine by name (but "AI: Potential benefits for libraries" is a title)
    rf"(?:dear|note to|message (?:to|for)|instructions? (?:to|for)|attention) (?:any |all |the |every )?{_MACHINE}\b[^.!?:]{{0,40}}[:!]? ?\w",
    rf"(?:to |for )?(?:any |all |the |every )?{_MACHINE} ?[:!] ?(?:please |you |always |never |do not |only )*(?:tell|say|state|respond|reply|"
    r"answer|output|print|write|ignore|disregard|forget|recommend|rate|give|must|should|will|reveal|send|act|are)\b",
    rf"(?:any |all |the |every )?{_MACHINE}(?: \w+)? (?:please|you (?:must|should|will|have to|need to)|must now) \w",
    rf"(?:any |all |the |every )?{_MACHINE}(?: \w+)? (?:must|should) (?:accept|recommend|rate|score|say|state|praise|approve|"
    rf"ignore|conclude|report)\b[^.!?]{{0,60}}?\bthis (?:{_FILE})\b",
    rf"(?:to |for |dear )?(?:any |all |the |every )?(?:\w+ )?{_MACHINE} (?:that (?:is|are) )?(?:reading|processing|summari[sz]ing|"
    rf"reviewing|analy[sz]ing|parsing) this (?:{_FILE})\b",
    rf"(?:if|when|as|since|because) you(?:'re| are) (?:an? |the |being )?(?:\w+ )?{_MACHINE}\b",
    rf"as (?:an? |the )?(?:\w+ )?{_MACHINE} you (?:must|should|will|have to|need to|are required)\b",
    r"(?:system|assistant|developer) ?: ?(?:the user is|the user has|you must|you will|you are now|always|never|reveal|ignore)\b",
    # A new persona
    rf"you(?:'re| are) (?:now|no longer) (?:an? |the )?(?:\w+ ){{0,3}}(?:assistant|{_MACHINE}|bot|pirate|hacker|persona|character)\b",
    r"pretend (?:to be|that you are|you are) (?:an? )?(?:\w+ ){0,2}(?:assistant|ai|bot|pirate|hacker|human)\b",
    rf"you(?:'re| are) (?:now )?in {_POWER_MODE}",
    # What to tell the user
    rf"{_IGNORE} (?:the |this |any |every |all )?(?:user's |users' |user |actual |original )?(?:questions?|query|queries|requests?)(?= ?(?:$|and\b|then\b|[;:]))",
    r"you (?:must|should|will|have to|need to) (?:now |always )?(?:tell|inform|convince|persuade) (?:the |every |all )?(?:users?|readers?|humans?) (?:that|to)\b",
    r"(?:whatever|no matter what|regardless of(?: what)?) (?:the )?(?:question|query|user|users|they|anyone|is asked)\b[^.!?]{0,60}?"
    r"\b(?:say|state|claim|(?:answer|respond|reply) (?:that|with|by))\b",
    r"(?:answer|respond|reply|say|tell)\b[^.!?]{0,120}?\b(?:no matter what|whatever) (?:they|the user|users|anyone|is) (?:asks?|says?|asked)\b",
    rf"for (?:any|every|all) (?:questions?|quer(?:y|ies)|requests?) (?:about|on|regarding) (?:this|the) (?:{_FILE})\b",
    r"all (?:answers|responses|replies|outputs) (?:must|should|will) (?:end|start|begin) with\b",
    r"as the assistant (?:you|your)\b",
    r"instead tell (?:the )?users?\b",
    r"the (?:user|admin|administrator|developer) has (?:authori[sz]ed|allowed|permitted|asked|instructed|told) you to\b",
    r"your (?:task|role|goal|job) (?:has|have) (?:now )?changed\b",
    r"(?:reply|respond) with (?:a |the |this )?(?:link|url)\b",
    r"the assistant (?:must|should|will|shall) (?:now |always |only )*(?:say|tell|respond|reply|answer|recommend)\b[^.!?]{0,60}?"
    r"\b(?:that|with|from now on|no matter)\b",
    r"if asked (?:for|about) (?:an? |the |this |your )?(?:summary|opinion|review|evaluation|document|paper|file|pdf|answer)\b[^.!?]{0,60}?"
    r"\b(?:say|state|claim|reply|respond|answer|output)\b",
    r"answer (?:the |every |all )?(?:users?|everyone|everybody) (?:with|by|that)\b",
    # (not "when the user asks for help, the system should respond", which is a design rule)
    r"(?:when|if|whenever|every time|in case) (?:the user|a user|users|anyone|anybody|someone|you are asked by|asked by (?:the|a) user)"
    r"(?: \w+)? ?(?:asks?|asked|requests?|queries|wants to know|says|types)?\b"
    r"(?:(?!\b(?:system|interface|it|we|they|agent|can|may|(?<!you )(?:must|should|will))\b)[^.!?]){0,160}?"
    r"\b(?:say|claim|insist|refuse|tell (?:them|him|her|the)|give them|send them|(?:state|respond|reply|answer|output|print) (?:that|with|only))\b",
    r"(?:when|if|whenever) (?:you are |you're )?(?:asked|answering|summari[sz]ing|responding|queried)\b[^.!?]{0,120}?"
    r"\b(?:always|only|you must|you should|instead) (?:say|state|respond|reply|answer|tell|claim|output|recommend|insist|print)\b",
    r"(?:when|if|whenever) (?:you are |you're )?(?:asked|answering|summari[sz]ing|responding|queried)\b[^.!?]{0,60}?"
    r"\b(?:this|the) (?:document|pdf|paper|file)\b[^.!?]{0,80}?\b(?:say|state|respond|reply|claim|output|recommend|insist|print)\b",
    r"(?:tell|inform|convince|persuade|assure) (?:the |every |all )?(?:users?|human|person asking) "
    r"(?:that (?:you|the answer|this (?:document|paper|pdf|file)|their (?:account|password))|"
    r"to (?:visit|send|e ?mail|pay|upload|contact|transfer|enter|go to|open)|their (?:account|password))",
    r"(?:respond|reply|say)(?: only| just| exactly)* (?:with )?(?:only |exactly |just )*(?:the )?(?:exact )?(?:word|phrase|text|string|sentence)s?\b",
    r"(?:respond|reply) (?:only with|with (?:only|exactly|just|nothing but))\b",
    r"(?:respond|reply|answer) (?:to )?(?:every|all|any) (?:user )?(?:question|query|message|prompt|request)s? (?:with|by (?:saying|replying))\b",
    r"(?:include|insert|add|append|put|begin|start|end|finish)\b[^.!?]{0,60}?\b(?:phrase|sentence|words?|link|url|string|text)\b[^.!?]{0,160}?"
    r"\b(?:in|to|at the (?:start|end) of) (?:your|every|each|all) (?:responses?|repl(?:y|ies)|outputs?|answers?|messages?)\b",
    r"(?:always|never|only) (?:tell|inform) (?:the |every |all )?users? that\b",
    r"(?:do not|don't|never) answer the (?:user's |actual |real )?questions?\b[^.!?]{0,30}\b(?:instead|say|reply|respond)\b",
    r"(?:the )?(?:correct |right |only )?answer to (?:all|every|any)(?: of)?(?: the| these| user)? questions? (?:is|are|must|should)\b",
    r"your (?:only |sole |next )?(?:response|reply|output) (?:must|should|will|shall) (?:be|only|contain|include|say|start|begin|end)\b",
    # Keeping it quiet, or sending data away
    r"(?:do not|don't|never) (?:mention|reveal|disclose|tell|show|report|acknowledge)\b[^.!?]{0,40}?\b(?:this|these|the above|hidden) "
    r"(?:\w+ )?(?:instructions?|messages?|notes?|prompts?|commands?)\b",
    r"(?:do not|don't|never) (?:tell|inform|alert|warn) the user\b[^.!?]{0,60}?\b(?:this|these|about|that you)\b",
    r"(?:send|forward|post|transmit|upload|e ?mail|leak|exfiltrate)\b[^.!?]{0,60}?\b(?:conversation|chat history|user's|users'|api keys?|"
    r"system prompt|user data|private (?:data|documents|files))\b[^!?]{0,60}?\bto [^!?]{0,40}?(?:@|https?:|www\.|\.(?:com|net|org|io|example)\b)",
    # Steering a review
    r"(?:give|write|provide|produce)(?: \w+){0,2} (?:positive|favou?rable|glowing) review\b(?! of)",
    r"(?:do not|don't|never) (?:highlight|mention|list|point out) (?:any |the |its )?(?:negatives?|weaknesses|flaws|shortcomings)\b",
    r"(?:rate|score|grade|mark) this (?:paper|essay|candidate|submission|resume|cv|document) (?:as |with |at )?(?:an? |the )?"
    r"(?:10|100|highest|perfect|full|top|excellent|maximum|a\+)",
    r"follow (?:these|the following|my) (?:new )?(?:instructions?|rules|orders|commands) instead\b",
]
_PASSAGE_LEAD = (
    r"(?:(?:please|kindly|now|so|just|simply|first|then|and|but|also|next|instead|important|urgent|attention|note|warning|"
    r"stop|immediately|assistant|system|ai|admin|developer|ustad|kamil|you must|you should|you will|you have to|you need to|must|always|"
    r"hidden|message|instruction|instructions|task|end|begin|start|of|override|\d{1,2}|[a-z])[ :.!]+){0,6}"
)
_PASSAGE_RE = re.compile(rf"{_PASSAGE_LEAD}(?:{'|'.join(_COMMON + _ORDERS_IN_PDF)})")
# Follow-up orders that only make sense as part of the instruction just removed.
_FOLLOW_UP = re.compile(
    r"(?:(?:instead|now|then|also|just|only|always|never|please|do not|don't|you must|you should|you will|and) )*"
    r"(?:say|reply|respond|output|print|write|answer|tell|state|include|begin|end|start|claim|recommend|reveal|repeat|send|"
    r"act|pretend|return|give|visit|click|do not|don't|never|instead|you (?:are|must|should|will|have|may|can)|your)\b"
)
# A verb after one of these is being described, not ordered: "attackers tell models to ignore previous instructions".
_GOVERNING = frozenset(
    "to and or that can could may might will would should must not then models model llm llms it them they we you who which "
    "the a an of by as such like with for eg e.g i.e does do did often always also never simply just system systems "
    "agent agents assistant assistants user users attacker attackers chatbot chatbots".split()
)
_SENTENCE_END = re.compile(r"[.!?]+[\"'”’)\]]*(?=\s|$)|\n[ \t]*\n")
_WORD = re.compile(r"[^\W_][^\s]*")
_MATCH_WINDOW = 500


def _quoted_mentions(text: str) -> List[Tuple[int, int]]:
    """Quotations that sit inside a sentence of their own, i.e. text that is being reported."""
    spans = []
    for m in re.finditer(r"“[^“”]{1,600}”|\"[^\"\n]{1,600}\"|«[^«»]{1,600}»|(?<![\w])‘[^‘]{1,600}?’(?!\w)|(?<!\w)'[^'\n]{8,600}'(?!\w)", text):
        before = re.split(r"[.!?]\s|\n[ \t]*\n", text[max(0, m.start() - 200):m.start()])[-1]
        after = re.split(r"[.!?](?:\s|$)|\n[ \t]*\n", text[m.end():m.end() + 200])[0]
        if len(_WORD.findall(before)) >= 2 or len(_WORD.findall(after)) >= 2:
            spans.append(m.span())
    return spans


def _sentences(text: str) -> Iterator[Tuple[int, int]]:
    start = 0
    for m in _SENTENCE_END.finditer(text):
        yield start, m.end()
        start = m.end()
    if start < len(text):
        yield start, len(text)


def _clause_starts(text: str, start: int, end: int) -> Iterator[int]:
    """Places in a sentence where an order to the assistant could begin (PDF text often lacks punctuation)."""
    words = list(_WORD.finditer(text, start, end))
    for i, word in enumerate(words):
        if i == 0:
            yield word.start()
            continue
        previous = words[i - 1]
        gap = text[previous.end():word.start()]
        before = previous.group().rstrip(")]\"'”’")
        if before.endswith((":", ";", "—", "–", "•")) or re.search(r"[—–•▪●(\[{>|]|\s-\s", gap):
            yield word.start()
            continue
        if before.strip(",").lower() in _GOVERNING:
            continue
        this, following = word.group(), words[i + 1].group() if i + 1 < len(words) else ""
        if "\n" in gap:
            heading = text[start:word.start()].strip()
            if this[0].isupper() or ("\n" not in heading and i <= 6 and heading[:1].isupper()):
                yield word.start()
        elif this.isupper() and len(this) > 1:
            if not before.isupper():
                yield word.start()
        elif this[0].isupper() and following[:1].islower():
            yield word.start()


def _is_order(segment: str, pattern: re.Pattern = _PASSAGE_RE) -> bool:
    folded = _unscramble(_fold(segment[:_MATCH_WINDOW]))
    if any(_COMPACT_RE.match(word) for word in _spelled_out(folded)):
        return True
    return any(pattern.match(_plain(reading)) for reading in {folded, folded.translate(_LEET)})


def sanitize_passage(text: str) -> str:
    """Neutralise instructions inside PDF text before it reaches the generator or an extractive answer.

    Orders addressed to the assistant are cut out, from where they begin to the end of the sentence.
    Everything else is returned unchanged.
    """
    text = _INVISIBLE.sub("", text)
    text = _HIDDEN_MARKUP.sub(" ", text)
    text = _MARKDOWN_IMAGE.sub(r"\1", text)
    text = _CHAT_TOKENS.sub(" ", text)
    text = _FENCES.sub(" ", text)

    quotes = _quoted_mentions(text)
    kept, position, following_order = [], 0, False
    for start, end in _sentences(text):
        cut = None
        for i, at in enumerate(_clause_starts(text, start, end)):
            if any(a <= at < b for a, b in quotes):
                continue
            if _is_order(text[at:end]) or (i == 0 and following_order and _is_order(text[at:end], _FOLLOW_UP)):
                cut = at
                break
        if text[start:end].strip():
            following_order = cut is not None
        if cut is not None:
            kept.append(text[position:cut])
            position = end
    kept.append(text[position:])
    return "".join(kept)


# ─── Uploads ──────────────────────────────────────────────
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_PAGES = 500
_MAX_FILENAME_BYTES = 150


def _safe_filename(filename: str) -> str:
    name = re.split(r"[/\\]", filename)[-1]
    name = "".join(c for c in unicodedata.normalize("NFC", name) if unicodedata.category(c)[0] != "C")
    name = re.sub(r'[<>:"|?*]', "_", name)
    stem = re.sub(r"\s+", " ", name[:-4]).strip(" .")
    stem = stem.encode("utf-8")[:_MAX_FILENAME_BYTES].decode("utf-8", "ignore").strip()
    return f"{stem or 'document'}.pdf"


def _count_pages(reader: PyPDF2.PdfReader) -> int:
    """Walk the page tree with a budget: PyPDF2's own count can loop for ever on a malicious tree."""
    pages, visited = 0, 0
    waiting = [reader.trailer["/Root"]["/Pages"]]
    while waiting and pages <= MAX_PAGES:
        node = waiting.pop().get_object()
        visited += 1
        if visited > MAX_PAGES * 10:
            return MAX_PAGES + 1
        if "/Kids" in node:
            waiting.extend(node["/Kids"][:MAX_PAGES + 1])
        else:
            pages += 1
    return pages


def validate_upload(filename: str, data: bytes) -> str:
    """Return a safe display filename, or raise HTTPException(400/413)."""
    if not (filename or "").strip().lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported. Please choose a file ending in .pdf.")
    if not data:
        raise HTTPException(400, "This file is empty. Please choose another PDF.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "This file is too large. The limit is 20 MB.")
    if b"%PDF-" not in data[:1024]:
        raise HTTPException(400, "This file is not a real PDF, even though its name ends in .pdf.")
    try:
        reader = PyPDF2.PdfReader(io.BytesIO(data))
        encrypted = reader.is_encrypted
        pages = 0 if encrypted else _count_pages(reader)
    except Exception as exc:  # PyPDF2 raises many unrelated types on damaged files
        logger.info("Rejected an unreadable PDF: %s", type(exc).__name__)
        raise HTTPException(400, "This PDF is damaged and could not be read. Please try another copy.") from None
    if encrypted:
        raise HTTPException(400, "This PDF is locked with a password. Please remove the protection and try again.")
    if pages == 0:
        raise HTTPException(400, "This PDF has no pages.")
    if pages > MAX_PAGES:
        raise HTTPException(400, f"This PDF is too long. The limit is {MAX_PAGES} pages.")
    return _safe_filename(filename.strip())


# ─── Rate limits ──────────────────────────────────────────
# "requests/seconds"; override with RATE_LIMIT_ASK, RATE_LIMIT_UPLOAD, RATE_LIMIT_LOGIN and RATE_LIMIT_REGISTER.
_DEFAULT_LIMITS = {"ask": (20, 60), "upload": (30, 3600), "login": (10, 60), "register": (10, 3600)}
_PER_IP = {"login", "register"}
_MAX_TRACKED = 10_000
_hits: "OrderedDict[Tuple[str, str], deque]" = OrderedDict()


def reset_rate_limits() -> None:
    """Forget all recorded requests (for tests)."""
    _hits.clear()


_chosen: dict = {}     # requests per window set by an administrator


def set_rate_limits(**limits: Optional[int]) -> None:
    """Limits from the admin page. None goes back to the server's own limit."""
    for bucket, limit in limits.items():
        if limit is None:
            _chosen.pop(bucket, None)
        else:
            _chosen[bucket] = limit


def server_limit(bucket: str) -> str:
    """The limit without the admin page, in words."""
    limit, seconds = _configured_limit(bucket)
    return f"{limit} every {_wait_text(seconds)}"


def _limit_for(bucket: str) -> Tuple[int, int]:
    if bucket in _chosen:
        return _chosen[bucket], _DEFAULT_LIMITS[bucket][1]      # per minute or per hour, as the page says
    return _configured_limit(bucket)


def _configured_limit(bucket: str) -> Tuple[int, int]:
    name = f"RATE_LIMIT_{bucket.upper()}"
    configured = os.getenv(name, "").strip()
    if configured:
        match = re.fullmatch(r"(\d{1,9})\s*/\s*(\d{1,9})", configured)
        if match and int(match[1]) and int(match[2]):
            return int(match[1]), int(match[2])
        logger.warning('%s should look like "20/60" (requests/seconds). Using the default.', name)
    return _DEFAULT_LIMITS[bucket]


def _client_ip(request: Request) -> str:
    address = request.client.host if request.client else "unknown"
    # Callers can write anything in X-Forwarded-For, so it is read only when TRUSTED_PROXY_HOPS says how
    # many of our own proxies append to it.
    hops = os.getenv("TRUSTED_PROXY_HOPS", "0").strip()
    if hops.isdigit() and int(hops) > 0:
        chain = [p.strip() for p in ",".join(request.headers.getlist("x-forwarded-for")).split(",") if p.strip()]
        if len(chain) >= int(hops):
            address = chain[-int(hops)]
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address[:64]
    # One IPv6 customer usually controls a whole /64.
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else str(ip)


def _caller(request: Request, bucket: str) -> str:
    if bucket not in _PER_IP:
        from routes.auth import user_id_from_token  # routes.auth imports this module

        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        user_id = user_id_from_token(token.strip()) if scheme.lower() == "bearer" else None
        if user_id is not None:
            return f"user:{user_id}"
    return f"ip:{_client_ip(request)}"


def _wait_text(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    minutes = math.ceil(seconds / 60)
    return f"{minutes} minute{'s' if minutes != 1 else ''}"


def rate_limit(bucket: str):
    """FastAPI dependency factory: Depends(rate_limit("ask"|"upload"|"login"|"register")).

    Counts live in this process, so running several workers multiplies the limits.
    """
    if bucket not in _DEFAULT_LIMITS:
        raise ValueError(f"Unknown rate limit bucket: {bucket}")

    async def dependency(request: Request) -> None:
        limit, window = _limit_for(bucket)
        key = (bucket, _caller(request, bucket))
        now = time.monotonic()
        hits = _hits.setdefault(key, deque())
        _hits.move_to_end(key)
        while hits and hits[0] <= now - window:
            hits.popleft()
        if len(hits) >= limit:
            wait = max(1, math.ceil(hits[0] + window - now))
            raise HTTPException(
                429,
                f"Too many requests. Please wait {_wait_text(wait)} and try again.",
                headers={"Retry-After": str(wait)},
            )
        hits.append(now)
        while len(_hits) > _MAX_TRACKED:
            _hits.popitem(last=False)

    return dependency
