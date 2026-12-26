"""What the real claim checker accepts and rejects. Slow: run with -m slow."""
import json
from pathlib import Path

import pytest

from claim_cases import FAITHFUL, FALSE
from core.citations import NOT_FOUND, verify_citations
from core.claims import states

pytestmark = pytest.mark.slow

SOURCES = [
    {"doc_id": 1, "page": 16, "text":
        "By grounding responses in retrieved knowledge from external sources, RAG systems significantly reduce "
        "hallucination, improve transparency, and allow users to trust that responses align with validated information."},
    {"doc_id": 1, "page": 10, "text":
        "Laboratory studies\n• Advantages:\n– specialist equipment available\n– uninterrupted environment\n"
        "• Disadvantages:\n– lack of context\n– difficult to observe several users cooperating"},
    {"doc_id": 1, "page": 4, "text":
        "Before any agent recommendation is executed, the Compliance Agent checks it against a database of hospital "
        "SOPs, Ministry of Health regulations, drug interaction rules, and clinical governance guidelines."},
]


@pytest.mark.parametrize("claim", [
    "RAG reduces hallucination by grounding responses in knowledge retrieved from external sources [1].",
    "Disadvantages of laboratory studies include a lack of context and difficulty observing several users [2].",
    "Laboratory studies provide specialist equipment and an uninterrupted environment [2].",
    "The Compliance Agent verifies recommendations before they are executed [3].",
    "The Compliance Agent checks each recommendation against hospital SOPs, regulations and drug interaction rules [3].",
])
def test_close_summaries_survive(claim):
    assert verify_citations(claim, SOURCES)[1]


@pytest.mark.parametrize("claim", [
    "RAG systems significantly reduce hallucination and library costs [1].",
    "RAG systems eliminate copyright problems for external sources [1].",
    "RAG systems reduce hallucination by retraining the model every night [1].",
    "Laboratory studies are cheap and quick [2].",
    "The Compliance Agent sends recommendations to the patient by email [3].",
    "The Compliance Agent checks recommendations against insurance prices [3].",
])
def test_invented_details_on_the_right_topic_are_dropped(claim):
    assert verify_citations(claim, SOURCES) == (NOT_FOUND, [])


def counts(cases):
    """-> (false claims accepted, true claims rejected)"""
    accepted = [claim for passage, claim, faithful in cases if not faithful and states(passage, claim)]
    rejected = [claim for passage, claim, faithful in cases if faithful and not states(passage, claim)]
    print(f"\nfalse accepted: {accepted}\ntrue rejected: {rejected}")
    return len(accepted), len(rejected)


# (false accepted, true rejected). Limits against regressions, set to what was measured: 92 false and 69 true claims
# used while building, then 87 and 50 held out. The goal is zero.
TUNED = (3, 7)
HELD_OUT = (2, 7)


def test_labelled_claims():
    accepted, rejected = counts([(*c, True) for c in FAITHFUL] + [(*c, False) for c in FALSE])
    assert accepted <= TUNED[0] and rejected <= TUNED[1]


def test_held_out_claims():
    """Written by people who had not seen the checker. Never tune on these."""
    rows = json.loads((Path(__file__).parent / "claims_held_out.json").read_text())
    accepted, rejected = counts([(r["source"], r["claim"], r["faithful"]) for r in rows])
    assert accepted <= HELD_OUT[0] and rejected <= HELD_OUT[1]
