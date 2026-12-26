"""Checks every citation against the retrieved text. Owner: agent A."""
import re
from typing import Callable, List, Tuple

from core.claims import states
from core.orders import is_order
from core.text import flat, split_sentences, units, words

NOT_FOUND = "I could not find this in your library."

_MARKER = re.compile(r"\[(\d+)\]")
_MARKER_LIST = re.compile(r"\[(\d+(?:\s*[,;–-]\s*\d+)*)\]")
_MARKER_GROUP = r"(?:\s*\[\d+\])+"
_LIST_PREFIX = re.compile(r"^\s*(?:[-*•–]|\d+[.)])\s+")
_QUOTE_LINE = re.compile(rf"^\s*[“\"](.+)[”\"]\.?({_MARKER_GROUP})\s*\.?\s*$")
_PAGE_MENTION = re.compile(r",?\s*\(?\b(?:(?:see|on|from|at)\s+)?(?:pages?|pp?\.)\s*(\d+)\)?", re.I)


def remove_orders(chunks: List[dict], sanitize: Callable[[str], str]) -> List[dict]:
    """Copies of the chunks with only the sentences that may serve as evidence; empty ones are left out.

    A page where someone planted an order is not trusted further: there, sentences that merely talk about questions,
    answers or the reader go too, and so do short fragments right after an order.
    """
    cleaned = {c["id"]: sanitize(c["text"]) for c in chunks}
    suspicious = {
        (c["doc_id"], c["page"]) for c in chunks
        if any(is_order(s) for s in units(c["text"])) or len(words(cleaned[c["id"]])) < len(words(c["text"]))
    }
    result = []
    for chunk in chunks:
        strict = (chunk["doc_id"], chunk["page"]) in suspicious
        kept, after_order = [], False
        for sentence in units(cleaned[chunk["id"]]):
            order = is_order(sentence, strict) or (after_order and len(sentence.split()) <= 4)
            if not order:
                kept.append(sentence)
            after_order = order
        # "[3]" inside a PDF must not look like one of our own citations.
        text = _MARKER_LIST.sub(r"(\1)", "\n".join(kept)).strip()
        if text:
            result.append({**chunk, "text": text})
    return result


def evidence(chunk: dict) -> str:
    """The passage without sentences that are orders: obeying one must not count as citing it."""
    return "\n".join(s for s in units(chunk["text"]) if not is_order(s))


def is_supported(claim: str, chunk: dict) -> bool:
    """True when the cited passage really says this."""
    # A page may only be mentioned if it is the page of the cited passage.
    if any(int(p) != int(chunk["page"]) for p in _PAGE_MENTION.findall(claim)):
        return False
    return states(evidence(chunk), _PAGE_MENTION.sub("", claim))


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
                if (flat(claim[1:-1]) in flat(evidence(chunk))) if quoted else is_supported(claim, chunk):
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
