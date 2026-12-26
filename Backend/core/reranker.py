from sentence_transformers import CrossEncoder
from typing import List, Dict
import threading
import torch

from core.text import is_reference_list, pieces

# Decides whether a passage answers the question, also when it is worded differently (SEER concept from paper).
EVIDENCE_MODEL = "mixedbread-ai/mxbai-rerank-base-v1"
# Much faster, and only good at shared wording. The topic check and the figure check are calibrated on it.
MATCH_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"


PIECE_WORDS = 60
REFERENCE_WEIGHT = 0.4      # for a piece of a bibliography


class Reranker:
    model_name = EVIDENCE_MODEL
    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        print(f"🔄 Loading re-ranker: {self.model_name}")
        self.model = CrossEncoder(self.model_name, max_length=512)
        print("✅ Re-ranker loaded")

    @classmethod
    def get_instance(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = cls()
        return cls._instance

    def score(self, query: str, texts: List[str]) -> List[float]:
        """Absolute relevance of each text to the query: sigmoid of the raw logit, comparable across queries."""
        if not texts:
            return []
        # Similar lengths together, so short texts are not padded to the longest one.
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        scores = self.model.predict(
            [(query, texts[i]) for i in order], batch_size=12, activation_fct=torch.nn.Sigmoid(), show_progress_bar=False)
        by_index = dict(zip(order, scores))
        return [float(by_index[i]) for i in range(len(texts))]

    def rerank(self, query: str, chunks: List[Dict], top_k: int = 5) -> List[Dict]:
        """The top_k chunks by relevance, each with an absolute `rerank_score`. Repeated passages are dropped.

        A passage counts as much as its best piece: on a dense page, one line that answers the question is lost
        among the others when the passage is scored as a whole.
        """
        unique = list({" ".join(c["text"].split()): c for c in reversed(chunks)}.values())[::-1]
        parts = [(chunk, part) for chunk in unique for part in pieces(chunk["text"], PIECE_WORDS)]
        for chunk in unique:
            chunk["rerank_score"] = 0.0
        for (chunk, part), score in zip(parts, self.score(query, [part for _, part in parts])):
            score *= REFERENCE_WEIGHT if is_reference_list(part) else 1
            chunk["rerank_score"] = max(chunk["rerank_score"], score)
        return sorted(unique, key=lambda c: c["rerank_score"], reverse=True)[:top_k]


class Matcher(Reranker):
    model_name = MATCH_MODEL
    _instance = None
    _lock = threading.Lock()


def get_reranker() -> Reranker:
    return Reranker.get_instance()


def get_matcher() -> Matcher:
    return Matcher.get_instance()
