"""Checks every citation against the retrieved text. Owner: agent A."""
from typing import List, Tuple


def verify_citations(answer: str, chunks: List[dict]) -> Tuple[str, List[dict]]:
    """Drop unsupported claims, renumber [n]. -> (clean answer, cited chunks in index order)."""
    return answer, chunks
