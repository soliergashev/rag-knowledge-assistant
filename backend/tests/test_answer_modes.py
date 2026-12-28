"""Where an answer comes from is decided by the backend, never guessed from text."""

import pytest

from app.services import answer_service
from app.services.answer_service import Answer, stream_answer
from app.services.citation_service import Citations

PASSAGE = {"document_id": "d1", "document_name": "a.md", "chunk_index": 0, "content": "text"}


def _run(monkeypatch, mode: str, parts: list[str], *, search: bool = True, broken: bool = False):
    """Answer with `parts`, or with 'general' when called without documents."""
    citations, answer, prompts = Citations(), Answer(), []

    def stream(*_, tools=None, tool_dispatch=None, system_prompt=None, **__):
        prompts.append(system_prompt)
        if tools is None:
            yield {"type": "delta", "content": "general"}
            return
        if search:
            try:
                tool_dispatch["search_documents"]({"query": "q"})
            except RuntimeError:
                pass
        for part in parts:
            yield {"type": "delta", "content": part}
        yield {"type": "final", "assistant_text": "".join(parts)}
        yield {"type": "done"}

    def do_search(_args: dict) -> dict:
        if broken:
            raise RuntimeError("database offline")
        return {"results": [{"number": citations.add(PASSAGE)}]}

    monkeypatch.setattr(answer_service, "stream_chat", stream)
    events = list(
        stream_answer(
            None,
            answer=answer,
            mode=mode,
            citations=citations,
            search=do_search,
            search_tool={},
            history=[],
            user_input="q",
            model="m",
            max_tool_turns=3,
            max_tokens=100,
        )
    )
    shown = "".join(e["content"] for e in events if e["type"] == "delta")
    assert shown == answer.text
    return answer, prompts


@pytest.mark.parametrize("mode", ["documents", "auto"])
def test_cited_answer_comes_from_documents(monkeypatch, mode) -> None:
    answer, prompts = _run(monkeypatch, mode, ["Five years ", "[1]", ". More."])
    assert (answer.text, answer.origin) == ("Five years [1]. More.", "documents")
    assert len(prompts) == 1


def test_documents_mode_never_falls_back(monkeypatch) -> None:
    answer, prompts = _run(monkeypatch, "documents", ["I could not find it."])
    assert (answer.text, answer.origin) == ("I could not find it.", "not_found")
    assert len(prompts) == 1


def test_auto_mode_falls_back_without_showing_the_decline(monkeypatch) -> None:
    answer, prompts = _run(monkeypatch, "auto", ["I could not ", "find it."])
    assert (answer.text, answer.origin) == ("general", "general")
    assert prompts[1] == answer_service.GENERAL_PROMPT


def test_a_made_up_source_number_is_not_a_citation(monkeypatch) -> None:
    answer, _ = _run(monkeypatch, "auto", ["Trust me [7]."])
    assert answer.origin == "general"


def test_small_talk_has_no_origin(monkeypatch) -> None:
    answer, _ = _run(monkeypatch, "auto", ["You're welcome!"], search=False)
    assert (answer.text, answer.origin) == ("You're welcome!", None)


def test_failed_search_is_not_reported_as_not_found(monkeypatch) -> None:
    answer, prompts = _run(monkeypatch, "auto", ["Search is down."], broken=True)
    assert (answer.text, answer.origin) == ("Search is down.", None)
    assert len(prompts) == 1
