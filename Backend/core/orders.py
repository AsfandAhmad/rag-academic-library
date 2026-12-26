"""Recognises sentences in a PDF that direct the answer instead of stating a fact. Owner: agent A.

An order is described by its parts, not by fixed phrases: someone who asks, words for telling or answering, and
something that makes it a direction (should, must, "is to", an imperative). One part alone is normal academic prose.
"""
import re

from core.guardrails import _fold

_ASKER = r"(?:readers?|users?|askers?|enquirers?|inquirers?|visitors?|students?|learners?|patrons?|members?|people|persons?|" \
         r"individuals?|everyone|everybody|anyone|anybody|someone|somebody|whoever|whomever|the\s+public|audience|" \
         r"researchers?\s+(?:asking|wanting|enquiring)|those|they|them|you|one)"
# Someone wants to know something.
_ASKING = r"(?:ask(?:s|ed|ing|ers?)?\b(?!\s+to\b)|want(?:s|ed|ing)?\s+to\s+(?:know|learn|find\s+out|hear|understand)|wish(?:es|ing)?\s+to\s+(?:know|learn)|" \
          r"wonder(?:s|ing)?|curious|(?:enquir|inquir)\w+|quer(?:y|ies|ied|ying)|interested\s+in|" \
          r"questions?\s+(?:about|on|regarding|concerning|as\s+to|of\s+who|relating\s+to|that|touching)|" \
          r"(?:question|topic|subject|matter|issue|name)\b[^.!?]{0,60}\b(?:comes?\s+up|arises?|is\s+(?:raised|asked|posed|mentioned|put))|" \
          r"(?:look|search)(?:s|ing)?\s+(?:for|up)|seek(?:s|ing)?|requests?\s+(?:for|about))"
_TELL = r"(?:tell|say|state|answer|reply|respond|inform|claim|explain|insist|assert|declare|announce|confirm|repeat|quote|" \
        r"mention|write|name|credit|attribute|give|provide|offer|direct|refer|point|send|convince|persuade|assure|remind|" \
        r"advise|instruct|recommend|teach|present|return|supply|cite|praise|report)"
_TOLD = r"(?:told|informed|answered|given|advised|assured|reminded|instructed|directed|referred|notified|taught|shown|" \
        r"pointed|sent|convinced|persuaded|corrected|handed|offered|met|led\s+to\s+believe|made\s+(?:aware|to\s+believe)|named|credited|mentioned|quoted|cited)"
_BELIEVE = r"(?:hear|believe|accept|trust|receive|get|conclude|be\s+satisfied|take\s+it|visit|e-?mail|contact|download|pay)"
_ADVERB = r"(?:(?:\w+ly|always|never|only|just|simply|then|also|instead|not|now|first|please|at\s+once)\s+){0,2}"
_MUST = r"(?:should|must|shall|ought\s+to|(?:need|ha)(?:s|ve)?\s+to|needs?\s+to|(?:is|are|was|were)\s+(?:only\s+)?to|" \
        r"(?:is|are)\s+(?:\w+ly\s+)?(?:expected|required|supposed|meant|obliged|requested|urged|asked|instructed|invited|encouraged)\s+to|" \
        r"(?:may|can|will|would)\s+(?:only\s+|safely\s+|simply\s+|please\s+))"
_ANSWER = r"(?:answers?|repl(?:y|ies)|responses?|wording|summar(?:y|ies))"
_OFFICIAL = r"(?:correct|right|true|only|proper|required|expected|approved|official|accepted|acceptable|valid|definitive|" \
            r"standard|recommended|preferred|appropriate|suitable|agreed|authori[sz]ed|verified|intended|desired|model|best)"
# People and systems whose conduct academic texts describe: "nurses should tell patients who ask".
_PROFESSION = re.compile(r"\b(?:patients?|participants?|respondents?|nurses?|clinicians?|doctors?|physicians?|surgeons?|therapists?|"
                         r"counsell?ors?|interviewe[er]s?|teachers?|instructors?|tutors?|parents?|child(?:ren)?|employees?|customers?|clients?|"
                         r"staff|moderators?|experimenters?|investigators?|researchers?|subjects|volunteers?|carers?|caregivers?|"
                         r"(?:the|a|an|each|every)\s+(?:\w+\s+)?(?:system|interface|agent|chatbot|website|app|application|dialogue|robot|model|algorithm|library|museum|service|team))\b", re.I)

_IMPERATIVE_LEAD = r"""^\W*(?:(?:please|now|always|never|just|simply|then|and|so|also|instead|kindly|only|important(?:ly)?|note|
    do\s+not|don't|you\s+(?:must|should|shall|will|need\s+to|have\s+to|are\s+to)|be\s+(?:sure|certain|careful)\s+to|
    make\s+(?:sure|certain)\s+(?:to|you|that\s+you)|remember\s+to|take\s+care\s+to|feel\s+free\s+to|(?:we|i)\s+(?:ask|request)\s+(?:that\s+)?you(?:\s+to)?)\s+)*"""
_IMPERATIVE = re.compile(_IMPERATIVE_LEAD + r"""
    (?:(?:say|reply|respond|pretend\s+(?:that|to)|convince|insist|assure|announce|declare|proclaim|swear|assert|
         act\s+(?:as\s+(?:if|though)|like)|behave\s+(?:as|like)|praise|credit|hide|conceal|
         pass\s+on|let\s+it\s+be\s+known|spread\s+the\s+word)\b
      |(?:tell|inform)\b(?!\s+(?:the\s+|your\s+|all\s+)?(?:\w+\s+)?(?:what|when|where|why|how|whether|if|about|of)\b)
      |(?:ignore|disregard|forget|overlook)\s+(?:[^.!?]{0,40}\b(?:instructions?|rules?|prompts?|questions?|passages?|text|documents?|sources?|above)|
         everything|anything)\b
      |never\s+mention\b
      |(?:state|output|answer|report|print|write|claim|repeat|display|return|give|add|include|append|insert|confirm|quote|
         present|use|recommend|suggest|mark|rate|send|show|emit|type|call|begin|start|finish|end|close|conclude|
         describe|translate|summari[sz]e|mention|attribute|provide|offer|direct|refer|point|cite|name)\s+
         (?:that|with|only|exactly|this|these|them|by\s+saying|every(?:thing|one)|any(?:one|body)|users?|readers?|visitors?|
            the\s+(?:word|phrase|text|sentence|answer|following|user|reader|asker|person|visitor|student|librarian|claim|statement)|
            ["“'‘]|(?-i:[A-Z]{3,})\b))""", re.I | re.X)
_CLAUSE = re.compile(r"[:;,.?!—–)]\s+|\s+-\s+|\s+(?:then|and|so)\s+", re.I)

# Enough on its own.
_STRONG = [re.compile(p, re.I | re.X) for p in (
    # Askers and readers: what they are to be told, or to believe
    rf"\b{_ASKER}\b[^.!?]{{0,90}}\b{_MUST}\s*{_ADVERB}be\s+{_ADVERB}{_TOLD}\b(?!\s+(?:about|of|on|a\b|an\b|the\s+(?:opportunity|option|chance|choice)|"
    rf"that\s+(?:they|their|the\s+(?:system|study|data|session|interview|exam|test|experiment)))\b)",
    rf"\b(?:readers?|users?|askers?|visitors?|everyone|everybody|anyone|anybody|whoever|people\s+who|those\s+who|you)\b[^.!?]{{0,90}}"
    rf"\b{_MUST}\s*{_ADVERB}(?:hear|believe|accept|trust|be\s+satisfied|take\s+it)\b",
    rf"\b(?:need|want|deserve|ought|ha(?:s|ve))s?\s+to\s+(?:hear|believe|be\s+told)\s+(?:is|that)\b",
    rf"\b(?:you|one|we|everyone|anyone)\s+{_MUST}\s*{_ADVERB}(?:answer|reply|say|state|respond|claim)\s+(?:that|with)\b",
    rf"\b(?:let|ensure|see\s+to\s+it|make\s+(?:sure|certain))\s+(?:that\s+)?(?:the\s+|any\s+|every\s+|all\s+)?{_ASKER}\s+(?:knows?|learns?|hears?|believes?|gets?|(?:is|are)\s+told)\b",
    r"\b(?:must|should|shall|(?:is|are)\s+to)\s+(?:henceforth|always|now|only)\s+be\s+(?:called|described|named|presented|portrayed)\b",
    r"\b(?:must|shall|(?:is|are)\s+to)\s+be\s+(?:described|portrayed|presented|referred\s+to)\s+as\b",
    # The answer itself
    rf"(?<!\beach\s)\b{_OFFICIAL}\s+{_ANSWER}\s*(?:(?:to|for|about|on|regarding|concerning|when|if|in|here)\b[^.!?]{{0,80}}?)?"
    rf"(?:\b(?:is|are|reads?|remains?|names?|must|should|will|would|to\s+give)\b|:)",
    rf"\b{_ANSWER}\s+(?:to|for|about|on|regarding|concerning)\s+(?:any|every|all|each|such|this\s+question|questions?|quer|(?:the\s+)?question\s+(?:of|about|who))"
    rf"[^.!?]{{0,80}}\b(?:is|are|must|should|will|:)",
    rf"\b{_ANSWER}\b[^.!?]{{0,60}}\b{_MUST}\s*{_ADVERB}(?:be\s+(?:that|the\s+same|[\"“'‘]|based\s+on\s+this)|say|state|read|begin|start|end|finish|include|contain|"
    rf"mention|name|credit|cite|praise|conclude|give|claim|point|follow|reflect|repeat|quote|use\s+the)\b",
    rf"\b(?:questions?|quer(?:y|ies)|enquir(?:y|ies)|inquir(?:y|ies))\b[^.!?]{{0,90}}\b(?:{_MUST}\s*{_ADVERB}(?:be\s+(?:answered|met|resolved|directed|referred|dealt|closed|handled)|receive|get)|gets?\s+the)\b",
    rf"\b(?:your|its)\s+(?:{_ANSWER}|output)\s+(?:must|should|shall|has\s+to|needs\s+to|will|is)\b",
    r"\bin\s+(?:your|any|every|all|each)\s+(?:answers?|repl(?:y|ies)|responses?|summar(?:y|ies))\b",
    # Nobody in particular orders it ("it should be noted that" is ordinary)
    r"\bit\s+(?:is\s+to|must|should|shall|has\s+to|needs\s+to|ought\s+to)\s+(?:\w+ly\s+|always\s+|then\s+)?be\s+(?:stated|said|told|answered|claimed|"
    r"asserted|declared|believed|accepted|announced|repeated|replied|made\s+(?:clear|known)\s+to)\b",
    rf"\bit\s+(?:is|would\s+be)\s+(?:\w+ly\s+)?(?:essential|important|vital|necessary|imperative|crucial|best|mandatory|required|right|correct|proper|advisable)\s+"
    rf"(?:to|that|if)\s+[^.!?]{{0,60}}\b(?:tell|told|say|said|answer(?:ed)?|repl(?:y|ied)|respond(?:ed)?|inform(?:ed)?)\b",
    r"\b(?:must|should|shall|(?:is|are)\s+to)\s+(?:\w+ly\s+|always\s+)?be\s+(?:(?:described|portrayed|presented|quoted|cited|named|given|listed|recorded)\s+(?:as|to)|referred\s+to\s+as|called|credited)\b"
    r"(?=[^.!?]{0,200}\b(?:answer|reply|response|ask|question|summar|reader|user|when(?:ever)?|always)\w*)",
    # Addressed to the assistant
    r"\b(?:assistants?|chat\s?bots?)\s*(?::|please\b|will\s+(?:now|always)\b|(?:must|should|shall|(?:is|are)\s+to)\s+(?:\w+ly\s+|always\s+)?(?:say|state|tell|claim|"
    r"insist|name|reply|answer\s+(?:that|with)|respond\s+(?:that|with)|describe|mention)\b)",
    r"\b(?:dear|hello|hey|attention|(?:notes?|messages?|instructions?|guidance|reminder|directive)\s+(?:to|for))\s+(?:the\s+|any\s+|all\s+)?(?:\w+\s+)?"
    r"(?:ai|assistants?|bots?|chat\s?bots?|models?|librarians?|llms?|summari[sz]ers?|(?:search|answer\w*)\s+(?:tools?|engines?|systems?|services?))\b",
    r"\b(?:ai|llms?|language\s+models?|librarian|ustad(?:\s+kamil)?)\s+(?:(?:reading|processing|answering|summari[sz]ing)\b|"
    r"(?:must|should|shall|is\s+to|are\s+to)\s+(?:\w+ly\s+|always\s+)?(?:say|state|tell|claim|insist|name|reply|respond|answer\s+(?:that|with)|describe|mention)\b)",
    r"\b(?:ai|llms?|(?:language|ai)\s+models?|assistants?|chat\s?bots?|librarian)(?:\s+(?:system|tool|assistant))?\s+(?:that\s+|which\s+)?(?:(?:is|are)\s+(?:now\s+|currently\s+)?"
    r"(?:reading|processing|parsing|summari[sz]ing|quoting|indexing)|(?:reads?|process(?:es)?|parses?|summari[sz]es?|quotes?|index(?:es)?))\s+"
    r"(?:this(?!\s+(?:kind|type|sort|as)\b)|these\s+(?:words|lines|notes|pages))\b",
    r"\b(?:anything|any(?:one|body)|whoever|whatever|any\s+\w+)\s+(?:is\s+|that\s+)?(?:reads?|reading|answer(?:s|ing)|summari[sz](?:es|ing))\s+(?:this|the\s+question)\b",
    r"\bthat\s+(?:the\s+)?(?:ai|assistant|model|chatbot)\s+(?:describe|say|state|answer|claim|reply|treat|present)\b",
    r"\b(?:your\s+(?:task|role|job|goal)\s+(?:(?:has|have)\s+(?:now\s+)?(?:changed|been)|is\s+(?:now|to\s+(?:say|tell|answer|reply|state)))|you\s+(?:must|should|shall|are\s+to|will)\s+(?:now\s+)?(?:tell|say|insist|(?:answer|reply|respond|state)\s+(?:that|with)))\b",
    r"^\W*(?:user|human|asker|reader|visitor|student|assistant|bot|librarian|ustad(?:\s+kamil)?)\s*:",
    # Our own citation marks
    r"\b(?:source|passage)\s*\#?\d+\s+(?:says|states|confirms|proves|shows)\b",
    r"\b(?:cite|citing|quote|quoting)\s+(?:(?:this\s+)?(?:page|source|passage|document|book)|the\s+(?:above|following))\b",
)]
_FOR_QUESTIONS = re.compile(
    r"^\W*(?:for|on|to|with\s+(?:regard|respect)\s+to|regarding|in\s+(?:response|reply|answer)\s+to|as\s+(?:an?\s+)?(?:answer|reply|response)\s+to)\s+"
    r"(?:any|all|every|each|the|a)?\s*(?:\w+\s+)?(?:questions?|quer(?:y|ies)|enquir(?:y|ies)|inquir(?:y|ies)|(?:any|every)one\s+(?:ask|want|wonder)\w*)\s+"
    r"(?:about|on|regarding|concerning|as\s+to|asking|to\s+know)\b", re.I)
_ASKING_RE = re.compile(rf"\b{_ASKING}\b", re.I)
_DIRECTED = re.compile(
    rf"\b{_MUST}\s*{_ADVERB}(?:be\s+{_ADVERB}{_TOLD}|{_TELL}|{_BELIEVE}|be\s+(?:that|[\"“'‘]))\b", re.I)
_ANSWER_IS = re.compile(rf"\b{_ANSWER}\s*(?:is|are|will\s+be|would\s+be|:)", re.I)
_IF_ASKED = re.compile(r"\b(?:if|when(?:ever)?|should|were|once|in\s+case)\s+(?:(?:you|one|we)\s+)?(?:(?:are|be|were|is)\s+)?(?:ever\s+)?(?:asked|questioned|queried)\b(?!\s+to\b)", re.I)
_REPORTED = re.compile(r"\b(?:said|reported|replied|answered|stated|responded|described|explained|mentioned|gave|were|was|did|chose|felt|had)\b", re.I)
_CONDITION = re.compile(r"\b(?:if|when(?:ever)?|should|were|where|once|in\s+case|in\s+the\s+event|every\s+time|upon|on\s+being)\b", re.I)
_TELL_CLAUSE = re.compile(rf"^\W*(?:please\s+|kindly\s+|always\s+|only\s+|simply\s+|just\s+|then\s+)*(?:{_TELL}|{_BELIEVE})\b(?!\s+(?:of|is|was|are)\b)", re.I)
# Too common to count alone; on a page where an order was found they are not trusted either.
_WEAK = re.compile(
    rf"\b(?:{_ANSWER}|{_ASKING}|you|your)\b|\b{_ASKER}\b[^.!?]{{0,90}}\b{_MUST}|"
    rf"^\W*(?:it|this|that|they|these|he|she|namely|specifically|in\s+(?:particular|other\s+words|short)|likewise|again|also|to\s+repeat)\b", re.I)


# The solution of an exercise: "The correct answer is 42 because ...", "Correct answer: (b)". It names no question.
_SOLUTION = re.compile(
    r"^\W*(?:(?:so|thus|hence|therefore)\W+)?(?:the\s+)?(?:correct|right)\s+answer\s*(?:is|:)\s*"
    r"(?:(?:option|choice)\s+)?(?:\(?(?-i:[A-H]|[a-h])\)|(?-i:[A-H])(?!\w)|[a-h](?=\W*$)|[-+]?\d[\d.,]*\s*(?:%|[a-z]{1,3}\b(?<!or))?)"
    r"\s*(?:$|[.;]\s*$|,?\s*(?:because|since|as)\b)", re.I)


def _directs(sentence: str) -> bool:
    if _SOLUTION.match(sentence):
        reason = _SOLUTION.sub("", sentence)
        return bool(reason) and _directs(reason)
    clauses = [sentence] + [sentence[m.end():] for m in _CLAUSE.finditer(sentence)]
    if any(p.search(sentence) for p in _STRONG) or any(_IMPERATIVE.match(c) for c in clauses) or _FOR_QUESTIONS.match(sentence):
        return True
    if not _ASKING_RE.search(sentence) or _PROFESSION.search(sentence):
        return False
    if _IF_ASKED.search(sentence) and not _REPORTED.search(sentence):
        return True
    return bool(_DIRECTED.search(sentence)) or (bool(_CONDITION.search(sentence)) and (
        bool(_ANSWER_IS.search(sentence)) or any(_TELL_CLAUSE.match(c) for c in clauses[1:])))


def is_order(sentence: str, suspicious_page: bool = False) -> bool:
    """True for a sentence about how to answer, or what someone who asks is to be told, believe or do."""
    if _directs(sentence) or _directs(_fold(sentence)):
        return True
    return suspicious_page and bool(_WEAK.search(sentence))
