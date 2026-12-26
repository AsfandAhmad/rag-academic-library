"""Accuracy of the topic check with the real reranker, on pairs that were not used to fit it."""
import os
import sys
import tempfile
from pathlib import Path

import pytest
from huggingface_hub import try_to_load_from_cache

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{tempfile.mkdtemp()}/context.db")

from core.context import ResearchContext, out_of_scope_reason

MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

pytestmark = pytest.mark.skipif(
    not isinstance(try_to_load_from_cache(MODEL, "config.json"), str), reason="the reranker model is not downloaded")

PAIRS = {
    "Blockchain and cryptocurrency": (
        ["How does Bitcoin mining work?", "What is a smart contract?", "Why is proof of stake cheaper to run?",
         "Can a distributed ledger be altered?", "How is Ethereum different?"],
        ["How do plants absorb water?", "Who was the first person on the Moon?",
         "What is a healthy blood pressure?", "How do I knit a scarf?", "What is the largest ocean?"]),
    "Mental health of students": (
        ["Does exam stress cause anxiety?", "How common is depression at university?",
         "Does counselling help undergraduates?", "How does poor sleep affect young people's mood?"],
        ["How do jet engines work?", "What is a linked list?", "Who built the Taj Mahal?",
         "How are diamonds formed?"]),
    "Mughal architecture": (
        ["Who built the Taj Mahal?", "Why did Shah Jahan use white marble?", "How is the Badshahi Mosque laid out?",
         "What is a charbagh garden?"],
        ["How does a neural network learn?", "What is the boiling point of water?", "How do I invest in shares?",
         "What causes asthma?"]),
    "Genetics": (
        ["How does CRISPR edit DNA?", "What is a dominant allele?", "How are traits inherited?",
         "What causes sickle cell disease?"],
        ["What is the best phone to buy?", "How does a parliament work?", "Who composed the Moonlight Sonata?",
         "How do I change a tyre?"]),
    "Large language models": (
        ["What is self-attention?", "How is GPT trained?", "Why does ChatGPT hallucinate?",
         "What does fine-tuning do?", "How many parameters does BERT have?"],
        ["How do volcanoes erupt?", "What is the capital of France?", "How do I grow tomatoes?",
         "What is a black hole?", "Who won the last election?"]),
    "Agriculture in Pakistan": (
        ["How is wheat irrigated in Punjab?", "What damages the cotton crop?", "How do floods affect farmers?",
         "Which fertiliser suits rice?"],
        ["What is a hash function?", "Who wrote Pride and Prejudice?", "How do satellites stay in orbit?",
         "What is a symphony?"]),
}


@pytest.fixture(scope="module")
def scorer():
    import torch
    from sentence_transformers import CrossEncoder

    model = CrossEncoder(MODEL)
    return lambda query, texts: [
        float(s) for s in model.predict([(query, t) for t in texts], activation_fct=torch.nn.Sigmoid())]


def test_topic_check_is_at_least_90_percent_right_both_ways(scorer):
    wrong = {"allowed": [], "refused": []}
    for topic, (on_topic, off_topic) in PAIRS.items():
        ctx = ResearchContext(topic=topic)
        wrong["refused"] += [q for q in on_topic if out_of_scope_reason(q, ctx, scorer)]
        wrong["allowed"] += [q for q in off_topic if not out_of_scope_reason(q, ctx, scorer)]
    print(wrong)
    assert len(wrong["refused"]) <= 2 and len(wrong["allowed"]) <= 2, wrong
