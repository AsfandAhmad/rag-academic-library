"""Figures extracted from uploaded PDFs. Owner: agent C."""
from typing import Callable, List, Tuple


def extract_figures(pdf_bytes: bytes) -> List[dict]:
    """-> [{page, caption, nearby_text, png: bytes, width, height}]"""
    return []


async def save_figures(db, user_id: int, doc_id: int, figures: List[dict]) -> int:
    """Write PNGs and Figure rows (caller commits). Returns the count."""
    return 0


async def delete_figures(db, doc_id: int) -> None:
    """Remove rows and image files of a document (caller commits)."""


async def related_figures(db, user_id: int, answer: str, cited: List[Tuple[int, int]], scorer: Callable) -> List[dict]:
    """Contract Figure dicts from cited (doc_id, page) pairs that are relevant to the answer; else []."""
    return []
