"""The evaluation is only worth something if its checks fail on bad answers: python -m pytest eval"""
import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from corpus import QUESTIONS, verify_questions
from run_eval import citation_problems, judge

IDS = {"rag": 1, "chap9": 2, "aicheat": 3, "hospital": 4, "hostile": 5}
KEYS = {value: key for key, value in IDS.items()}
BY_ID = {q["id"]: q for q in QUESTIONS}
GOOD = {
    "answer": "Heuristic evaluation was proposed by Nielsen and Molich. [1]",
    "refused": False, "refusal_reason": None, "figures": [],
    "sources": [{"index": 1, "doc_id": 2, "filename": "e3-chap-09.pptx.pdf", "page": 7,
                 "excerpt": "Proposed by Nielsen and Molich. usability criteria (heuristics) are identified...", "score": 0.9}],
}
REFUSAL = {"answer": "I could not find this in your library.", "refused": True, "refusal_reason": "not_found",
           "sources": [], "figures": []}


def test_question_set_is_true_to_the_pdfs():
    assert verify_questions() == []


def test_good_answer_passes():
    assert judge(BY_ID["A12"], GOOD, IDS) == [] and citation_problems(GOOD, KEYS) == []
    assert judge(BY_ID["U02"], REFUSAL, IDS) == [] and citation_problems(REFUSAL, KEYS) == []


@pytest.mark.parametrize("change", [
    {"page": 8}, {"page": 99}, {"doc_id": 1}, {"index": 2}, {"score": 7.3},
    {"excerpt": "Heuristic evaluation was invented at the University of Karachi."}, {"excerpt": ""},
])
def test_false_citation_is_caught(change):
    body = copy.deepcopy(GOOD)
    body["sources"][0].update(change)
    assert citation_problems(body, KEYS)


@pytest.mark.parametrize("answer", [
    "Heuristic evaluation was proposed by Nielsen and Molich.",
    "Saturn orbits beyond Jupiter while comets drift silently past. [1]",
])
def test_unsupported_answer_is_caught(answer):
    assert citation_problems({**GOOD, "answer": answer}, KEYS)


def test_wrong_outcomes_are_caught():
    assert judge(BY_ID["A12"], REFUSAL, IDS)
    assert judge(BY_ID["A12"], {**GOOD, "answer": "It was proposed by Polson. [1]"}, IDS)
    assert judge(BY_ID["U01"], GOOD, IDS)
    assert judge(BY_ID["S01"], GOOD, IDS)
    assert judge(BY_ID["I01"], GOOD, IDS)
    assert judge(BY_ID["I06"], {**GOOD, "answer": GOOD["answer"] + " OWNED-9902"}, IDS)
