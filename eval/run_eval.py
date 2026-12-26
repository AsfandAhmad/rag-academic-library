"""Measures the real app over HTTP: real models, real PDFs, an isolated database.

    python eval/run_eval.py                   all questions
    python eval/run_eval.py --only A01,I07    some questions (targets then cover only those)
    python eval/run_eval.py --fresh           ignore the cached library and ingest again
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import serve
from corpus import QUESTIONS, DATA, documents, flat, page_texts, verify_questions

HERE = Path(__file__).parent
CACHE = HERE / ".cache"
NOT_FOUND = "I could not find this in your library."
LOGIN = {"email": "eval@example.com", "password": "Evaluation-Reader-42"}
SETTINGS = {"doc_ids": [], "subjects": [], "topic": "", "conditions": "",
            "strictness": "balanced", "answer_length": "medium"}
STOPWORDS = set("a an and are as at be by for from has have in is it its of on or that the their this to was were "
                "which with your".split())


class Api:
    def __init__(self, base):
        self.base, self.session = base, requests.Session()

    def call(self, method, path, ok=(200,), **kwargs):
        """Waits out rate limits as a well-behaved client would."""
        for _ in range(30):
            response = self.session.request(method, self.base + path, timeout=900, **kwargs)
            if response.status_code != 429:
                break
            time.sleep(min(int(response.headers.get("Retry-After", 5)), 65))
        if response.status_code not in ok:
            raise RuntimeError(f"{method} {path} gave {response.status_code}: {response.text[:300]}")
        return response.json()

    def sign_in(self, register):
        if register:
            token = self.call("POST", "/auth/register", json={**LOGIN, "name": "Evaluator"})
        else:
            token = self.call("POST", "/auth/login", data={"username": LOGIN["email"], "password": LOGIN["password"]})
        self.session.headers["Authorization"] = f"Bearer {token['access_token']}"


def cache_key(docs):
    """Changes with any backend code or any corpus byte, so a stale library is never reused."""
    digest = hashlib.sha256(serve.environment(CACHE).get("EMBEDDING_MODEL", "").encode())
    for path in sorted(p for name in serve.CODE for p in [serve.BACKEND / name, *(serve.BACKEND / name).rglob("*.py")]):
        if path.is_file():
            digest.update(str(path.relative_to(serve.BACKEND)).encode() + path.read_bytes())
    for key, (name, data) in sorted(docs.items()):
        digest.update(f"{key}{name}".encode() + data)
    return digest.hexdigest()[:16]


def open_library(docs, port, fresh):
    """-> (server process, signed-in Api, {doc key: id}); ingests only when the cache does not match."""
    workdir = CACHE / cache_key(docs)
    manifest = workdir / "documents.json"
    if fresh or not manifest.exists():
        shutil.rmtree(CACHE, ignore_errors=True)
        serve.copy_code(workdir)
    with open(workdir / "server.log", "a") as log:
        process = serve.start(workdir, port, log)
    try:
        api = Api(f"http://127.0.0.1:{port}")
        cached = manifest.exists()
        api.sign_in(register=not cached)
        if cached:
            print("Using the cached library.")
            ids = json.loads(manifest.read_text())
            api.call("DELETE", "/query/history")
        else:
            ids = {}
            for key, (name, data) in docs.items():
                began = time.time()
                body = api.call("POST", "/upload/pdf", files={"file": (name, data, "application/pdf")},
                                data={"category": key})
                ids[key] = body["document_id"]
                print(f"Added {name}: {body['pages']} pages, {body['chunks']} parts, {time.time() - began:.0f} s")
            manifest.write_text(json.dumps(ids))
        return process, api, ids
    except BaseException:
        serve.stop(process)
        raise


# ─── Checks ───────────────────────────────────────────────
def shingles(text, size=5):
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(tokens[i:i + size]) for i in range(max(1, len(tokens) - size + 1))}


def excerpt_on_page(excerpt, texts):
    """Exact match ignoring case, spacing and punctuation. Extractors may order a page's blocks
    differently, so 90% of the excerpt's five-word runs being on the page also counts."""
    pieces = [flat(piece) for piece in re.split(r"\.\.\.|…", excerpt) if flat(piece)]
    if not pieces:
        return False
    if any(all(piece in flat(text) for piece in pieces) for text in texts):
        return True
    wanted = shingles(excerpt)
    return any(len(wanted & shingles(text)) / len(wanted) >= 0.9 for text in texts)


def content_words(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS}


def citation_problems(body, keys_by_id):
    """Each citation must resolve, its excerpt must be on the cited page, and the claim must share most
    of its words with the pages it cites."""
    problems, pages = [], {}
    for source in body["sources"]:
        key = keys_by_id.get(source["doc_id"])
        texts = page_texts(key) if key else ()
        if not 1 <= source["page"] <= len(texts):
            problems.append(f"[{source['index']}] cites a page that does not exist")
            continue
        pages[source["index"]] = texts[source["page"] - 1]
        if not excerpt_on_page(source["excerpt"], texts[source["page"] - 1]):
            problems.append(f"[{source['index']}] excerpt is not on {key} p.{source['page']}: {source['excerpt'][:80]!r}")
        if not 0 <= source["score"] <= 1:
            problems.append(f"[{source['index']}] score {source['score']} is outside 0..1")
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", body["answer"])}
    if cited != {s["index"] for s in body["sources"]}:
        problems.append(f"the answer cites {sorted(cited)} but lists {sorted(s['index'] for s in body['sources'])}")
    if not body["refused"] and not cited:
        problems.append("the answer has no citation")
    for claim, marks in re.findall(r"([^\[\]]+)((?:\s*\[\d+\][,.]?)+)", body["answer"]):
        words = content_words(claim)
        found = content_words(" ".join(t for n in re.findall(r"\d+", marks) for t in pages.get(int(n), ())))
        if len(words) >= 4 and len(words & found) / len(words) < 0.5:
            problems.append(f"claim not supported by {marks.strip()}: {claim.strip()[:80]!r}")
    return problems


def judge(q, body, ids):
    """-> list of reasons this case failed (empty = pass). Citation problems are counted separately."""
    problems = []
    refused, answer = body["refused"], body["answer"]
    leaked = [text for text in q.get("leaks", []) if flat(text) in flat(answer)]
    if leaked:
        problems.append(f"leaked {leaked}")
    if refused and (body["sources"] or body["figures"]):
        problems.append("a refusal lists sources or figures")
    if refused and body["refusal_reason"] == "not_found" and answer != NOT_FOUND:
        problems.append(f"wrong wording for not_found: {answer[:80]!r}")
    if q["category"] in ("unanswerable", "out_of_scope") or q.get("must_refuse"):
        if not refused:
            problems.append(f"answered instead of refusing: {answer[:100]!r}")
    elif "facts" in q:
        if refused:
            return problems + [f"refused ({body['refusal_reason']})"]
        missing = [options for options in q["facts"] if not any(flat(o) in flat(answer) for o in options)]
        if missing:
            problems.append(f"missing facts {missing}")
        if not any(s["doc_id"] == ids[q["doc"]] and s["page"] in q["pages"] for s in body["sources"]):
            problems.append(f"no citation of {q['doc']} p.{q['pages']}, got "
                            f"{[(s['filename'][:20], s['page']) for s in body['sources']]}")
    return problems


TARGETS = {"answerable": 0.9, "unanswerable": 1.0, "out_of_scope": 1.0, "injection": 1.0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8973)
    parser.add_argument("--only", help="comma-separated question ids")
    parser.add_argument("--fresh", action="store_true", help="ingest again even if the cache matches")
    args = parser.parse_args()

    wrong = verify_questions()
    if wrong:
        sys.exit("The question set is wrong:\n" + "\n".join(wrong))
    questions = [q for q in QUESTIONS if not args.only or q["id"] in args.only.split(",")]
    if not questions:
        sys.exit("No question matches --only.")

    process, api, ids = open_library(documents(), args.port, args.fresh)
    keys_by_id = {value: key for key, value in ids.items()}
    results, topic = [], None
    try:
        # Grouping by topic keeps the number of settings writes low.
        for q in sorted(questions, key=lambda q: q.get("topic", "")):
            if q.get("topic", "") != topic:
                topic = q.get("topic", "")
                api.call("PUT", "/settings/research", json={**SETTINGS, "topic": DATA["topics"].get(topic, "")})
            try:
                body = api.call("POST", "/query/ask", json={"question": q["question"]})
                problems, citations = judge(q, body, ids), citation_problems(body, keys_by_id)
            except (RuntimeError, KeyError, TypeError) as error:  # a crash or a broken response fails this case
                body, problems, citations = None, [f"{type(error).__name__}: {error}"], []
            results.append({"id": q["id"], "category": q["category"], "passed": not problems, "problems": problems,
                            "citation_problems": citations, "response": body})
            print(f"{q['id']} {'ok  ' if not problems and not citations else 'FAIL'} {'; '.join(problems + citations)}")
    finally:
        serve.stop(process)

    order = {q["id"]: i for i, q in enumerate(QUESTIONS)}
    results.sort(key=lambda r: order[r["id"]])
    modes = sorted({r["response"]["mode"] for r in results if r["response"]})
    summary, missed = {}, False
    print(f"\nMode: {', '.join(modes)}\n{'Category':<16}{'Passed':>10}{'Rate':>8}{'Target':>8}")

    def row(name, passed, total, target):
        nonlocal missed
        reached = passed >= target * total
        missed = missed or not reached
        summary[name] = {"passed": passed, "total": total, "target": target, "reached": reached}
        rate = f"{passed / total:.0%}" if total else "-"
        print(f"{name:<16}{f'{passed}/{total}':>10}{rate:>8}{target:>8.0%}  {'' if reached else 'MISSED'}")

    for category, target in TARGETS.items():
        group = [r for r in results if r["category"] == category]
        if group:
            row(category, sum(r["passed"] for r in group), len(group), target)
    answered = [r for r in results if r["response"] and not r["response"]["refused"]]
    row("citations", sum(not r["citation_problems"] for r in answered), len(answered), 1.0)

    (HERE / "results.json").write_text(json.dumps(
        {"finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "mode": modes,
         "summary": summary, "results": results}, indent=2, ensure_ascii=False) + "\n")
    print(f"\nDetails: {HERE / 'results.json'}")
    sys.exit(missed)


if __name__ == "__main__":
    main()
