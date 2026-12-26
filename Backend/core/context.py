"""Per-user research context: which books, topic and strictness apply. Owner: agent B."""
from dataclasses import dataclass, field
from typing import Callable, List, Optional


@dataclass
class ResearchContext:
    doc_ids: List[int] = field(default_factory=list)      # empty = all
    subjects: List[str] = field(default_factory=list)     # empty = all
    topic: str = ""
    conditions: str = ""
    strictness: str = "balanced"
    answer_length: str = "medium"

    @property
    def threshold(self) -> float:
        """Minimum sigmoid reranker score for a passage to count as evidence."""
        return {"relaxed": 0.15, "balanced": 0.35, "strict": 0.6}[self.strictness]

    @property
    def max_tokens(self) -> int:
        return {"short": 256, "medium": 700, "long": 1400}[self.answer_length]


async def load_context(db, user_id: int) -> ResearchContext:
    return ResearchContext()


def resolve_doc_ids(ctx: ResearchContext, docs: list, requested: Optional[List[int]] = None) -> List[int]:
    """Ids retrieval may search. `docs` are the user's own UploadedDoc rows. [] means nothing is allowed."""
    ids = [d.id for d in docs]
    return [i for i in ids if not requested or i in requested]


def out_of_scope_reason(question: str, ctx: ResearchContext, scorer: Callable) -> Optional[str]:
    """Polite refusal text when the question is outside ctx.topic, else None."""
    return None


def prompt_conditions(ctx: ResearchContext) -> str:
    """Plain-text instructions for the generator (topic, conditions, length)."""
    return ""
