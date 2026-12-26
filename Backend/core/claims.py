"""Decides whether a passage really states a claim. Owner: agent A.

A small language model, trained to tell whether one sentence follows from another, compares the claim with each
sentence of the passage. Numbers are checked separately, because such models are careless about them.
"""
import re
import threading
from typing import List

import torch
from sentence_transformers import CrossEncoder

from core.text import NUMBER_WORDS, content_stems, flat, units, words

CLAIM_MODEL = "cross-encoder/nli-deberta-v3-base"
# Measured on labelled claims: lower values accept many more false claims, higher ones reject many more true ones.
MIN_ENTAILMENT = 0.995


_POINTS_BACK = re.compile(r"^\W*(?:\w+\s+){0,7}(?:it|its|they|their|them|this|these|those|he|she|his|her|such)\b", re.I)


class EntailmentModel:
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        print(f"🔄 Loading claim checker: {CLAIM_MODEL}")
        self.model = CrossEncoder(CLAIM_MODEL, max_length=256)
        labels = self.model.model.config.id2label
        self.column = next(i for i, name in labels.items() if name.lower().startswith("entail"))
        print("✅ Claim checker loaded")

    @classmethod
    def get_instance(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
        return cls._instance

    def score(self, premises: List[str], claim: str) -> List[float]:
        """How surely each premise states the claim, 0 to 1."""
        logits = self.model.predict([(p, claim) for p in premises], convert_to_tensor=True, show_progress_bar=False)
        return torch.softmax(logits, dim=1)[:, self.column].tolist()


def get_entailment_model() -> EntailmentModel:
    return EntailmentModel.get_instance()


def _lists(sentences: List[str]) -> List[str]:
    """Headings joined with the bullets below them, as "heading: bullet; bullet"."""
    def fragment(s):
        return not re.search(r"[.!?][\"”’)\]]*$", s)

    joined, title, label, items = [], "", "", []

    def close():
        if items:
            body = "; ".join(items)
            if title:
                joined.append(f"{title}: {body}")
            if label:
                joined.append(f"{label} of {title}: {body}" if title else f"{label}: {body}")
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


def _numbers(text: str) -> set:
    found = {NUMBER_WORDS.get(w.lower(), w) for w in words(text) if w.lower() != "one"}      # seldom a number
    return {w for w in found if w[0].isdigit()}


def _premises(passage: str) -> List[str]:
    """Each sentence, "it" and the like with the sentence before, and headings with their bullets."""
    sentences = units(passage)
    pairs = [f"{a} {b}" for a, b in zip(sentences, sentences[1:]) if _POINTS_BACK.search(b)]
    return list(dict.fromkeys(sentences + pairs + _lists(sentences)))


def states(passage: str, claim: str) -> bool:
    """True when the passage says what the claim says."""
    if claim.rstrip().endswith("?") or not content_stems(claim):
        return False
    premises = _premises(passage)
    if flat(claim).rstrip(" .") in {flat(p).rstrip(" .") for p in premises}:
        return True
    numbers, about = _numbers(claim), content_stems(claim)
    likely = [p for p in premises if numbers <= _numbers(p) and about & content_stems(p) and not p.endswith("?")]
    return bool(likely) and max(get_entailment_model().score(likely, claim)) >= MIN_ENTAILMENT
