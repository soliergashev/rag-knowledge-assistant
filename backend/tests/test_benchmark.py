"""Keep the benchmark's labels and corpus honest."""

import hashlib
import json

from benchmark.run_retrieval import ROOT, evaluate, load_chunks, load_questions


def test_corpus_matches_manifest() -> None:
    manifest = json.loads((ROOT / "corpus" / "manifest.json").read_text())
    for doc in manifest["documents"]:
        data = (ROOT / "corpus" / doc["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == doc["sha256"], doc["file"]


def test_every_evidence_quote_is_in_a_chunk_of_its_section() -> None:
    chunks = load_chunks("current")
    for q in load_questions():
        if q["answerable"]:
            assert any(s == q["section"] and q["evidence"] in t for s, t in chunks), q["id"]


def test_evidence_quotes_are_unambiguous() -> None:
    for q in load_questions():
        if q["answerable"]:
            path = ROOT / "corpus" / f"47-cfr-{q['section']}.md"
            assert path.read_text(encoding="utf-8").count(q["evidence"]) == 1, q["id"]


def test_question_ids_are_unique() -> None:
    ids = [q["id"] for q in load_questions()]
    assert len(ids) == len(set(ids))


def test_evaluate_scores_ranks() -> None:
    chunks = [("1", "other"), ("1", "the evidence"), ("2", "the evidence")]
    questions = [
        {"id": "a", "question": "x", "answerable": True, "section": "1", "evidence": "evidence"},
        {"id": "b", "question": "x", "answerable": False},
    ]
    result = evaluate(chunks, questions, lambda _: [2, 0, 1])
    assert result["per_question"] == [{"id": "a", "passage_rank": 3, "section_rank": 2}]
    assert result["metrics"]["passage_mrr@10"] == 0.333
    assert result["metrics"]["passage_hit@1"] == 0.0
