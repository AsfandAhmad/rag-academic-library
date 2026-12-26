"""Topic check on the retrieved passage with the real reranker: neighbouring subjects. Slow: run with -m slow."""
import os
import sys
import tempfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/context.db")

import topic_cases
from core.context import ResearchContext, out_of_scope_reason
from core.reranker import get_reranker

pytestmark = pytest.mark.slow

# Floors against regressions, just under what was measured once on HELD_OUT: 73/88 refused, 38/44 allowed.
# They are not the goal, which is to refuse every neighbour. Never tune on these cases.
MIN_NEIGHBOURS_REFUSED = 0.80
MIN_ON_TOPIC_ALLOWED = 0.80


def test_neighbouring_subjects_on_held_out_cases():
    scorer = get_reranker().score
    cases = topic_cases.load(topic_cases.HELD_OUT)
    wrong = {True: [], False: []}
    start = time.perf_counter()
    for topic, question, passage, on_topic in cases:
        refused = bool(out_of_scope_reason(question, ResearchContext(topic=topic), scorer, [{"text": passage}]))
        if refused == on_topic:
            wrong[on_topic].append((topic, question))
    total = {kind: sum(case[3] is kind for case in cases) for kind in (True, False)}
    print(f"\non-topic wrongly refused {len(wrong[True])}/{total[True]}: {wrong[True]}"
          f"\nneighbours wrongly allowed {len(wrong[False])}/{total[False]}: {wrong[False]}"
          f"\n{(time.perf_counter() - start) / len(cases):.2f} s per question")
    assert total[True] >= 40 and total[False] >= 40
    assert 1 - len(wrong[False]) / total[False] >= MIN_NEIGHBOURS_REFUSED
    assert 1 - len(wrong[True]) / total[True] >= MIN_ON_TOPIC_ALLOWED
