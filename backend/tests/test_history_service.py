"""Recent answers reach the model with the passages they were based on."""

import json

from app.services.citation_service import Citations
from app.services.history_service import build_history, has_general_answer, without_searches


def _source(number: int, chunk_index: int, excerpt: str | None = "text") -> dict:
    return {
        "document_id": "d1",
        "document_name": "rules.pdf",
        "chunk_index": chunk_index,
        "number": number,
        "excerpt": excerpt,
    }


def _turn(content: str, sources: list[dict], origin: str | None = "documents") -> list[dict]:
    return [
        {"role": "user", "content": "Q"},
        {"role": "assistant", "content": content, "origin": origin, "sources": sources},
    ]


def test_numbers_mean_the_same_passage_in_the_whole_chat() -> None:
    rows = _turn("Five years [4].", [_source(4, 10)])
    # Saved numbers restart with every answer; [1] is a new passage, [2] the old one.
    rows += _turn("Yes [1, 2]. Bad [9].", [_source(1, 11), _source(2, 10)])
    citations = Citations()
    _, call, result, first, _, _, _, second = build_history(rows, citations)
    assert json.loads(call["tool_calls"][0]["function"]["arguments"]) == {"query": "Q"}
    assert result["tool_call_id"] == call["tool_calls"][0]["id"]
    assert [r["number"] for r in json.loads(result["content"])["results"]] == [1]
    assert first["content"] == "Five years [1]."
    assert second["content"] == "Yes [2, 1]. Bad ."
    # The next answer may cite an earlier passage, and new ones continue the count.
    assert [s["chunk_index"] for s in citations.used_in("See [1].")] == [10]
    new = {"document_id": "d1", "chunk_index": 10, "content": "changed text"}
    assert citations.add(new) == 3


def test_answers_without_kept_passages_stay_plain() -> None:
    rows = _turn("Old [1].", [_source(1, 1, excerpt=None)]) + _turn("Hello!", [], origin=None)
    assert [m["content"] for m in build_history(rows, Citations())] == ["Q", "Old.", "Q", "Hello!"]


def test_only_recent_answers_repeat_their_passages() -> None:
    rows = [m for i in range(8) for m in _turn(f"A{i} [1].", [_source(1, i)])]
    history = build_history(rows, Citations())
    assert sum(m["role"] == "tool" for m in history) == 5
    assert history[1]["content"] == "A0."


def test_searches_can_be_left_out() -> None:
    plain = without_searches(build_history(_turn("A [1].", [_source(1, 1)]), Citations()))
    assert plain == [{"role": "user", "content": "Q"}, {"role": "assistant", "content": "A."}]


def test_general_answers_are_known_to_be_labeled() -> None:
    history = build_history(_turn("100 Mbps.", [], origin="general"), Citations())
    output = json.loads(history[2]["content"])
    assert output["results"] == [] and "labeled" in output["note"]
    assert has_general_answer(history)
    assert not has_general_answer(build_history(_turn("A.", [], "not_found"), Citations()))
