"""Models that skip a needed search are caught before the user sees their reply."""

import json
from types import SimpleNamespace

from app.services import answer_service, chat_service
from app.services.answer_service import Answer, stream_answer
from app.services.citation_service import Citations
from app.services.search_check import SearchDecision, missing_search, with_search_check


def _delta(text: str) -> dict:
    return {"type": "delta", "content": text}


def _run(first: list[dict], query: str | None) -> tuple[list[dict], list[str | None]]:
    started: list[str | None] = []

    def start(first_query):
        started.append(first_query)
        yield from first if first_query is None else [_delta("real")]

    return list(with_search_check(start, lambda: query)), started


def test_a_false_claim_is_replaced_by_a_real_search() -> None:
    assert _run([_delta("I searched")], "ronaldo") == ([_delta("real")], [None, "ronaldo"])


def test_small_talk_and_real_searches_are_left_alone() -> None:
    assert _run([_delta("You're welcome!")], None) == ([_delta("You're welcome!")], [None])
    searched = [_delta("Let me look."), {"type": "tool_start", "tool": "t"}, _delta("5 years")]
    assert _run(searched, "never used") == (searched, [None])


def test_auto_mode_falls_back_when_the_model_only_claimed_to_search(monkeypatch) -> None:
    queries = []

    def stream(*_, tool_dispatch=None, first_query=None, **__):
        if tool_dispatch is None:
            yield _delta("A footballer.")
        elif first_query:
            yield {"type": "tool_start", "tool": "search_documents"}
            tool_dispatch["search_documents"]({"query": first_query})
            yield _delta("Not found.")
        else:
            yield _delta("I searched and found nothing.")

    monkeypatch.setattr(answer_service, "stream_chat", stream)
    monkeypatch.setattr(answer_service, "missing_search", lambda *_, **__: "Ronaldo")
    answer = Answer()
    list(
        stream_answer(
            None, answer=answer, mode="auto", citations=Citations(), history=[],
            search=lambda a: queries.append(a["query"]) or {"results": []}, search_tool={},
            user_input="who is ronaldo?", model="m", max_tool_turns=3, max_tokens=9,
            check_search=True,
        )
    )  # fmt: skip
    assert queries == ["Ronaldo"]
    assert (answer.text, answer.origin) == ("A footballer.", "general")


def test_first_query_is_searched_before_the_model_is_asked() -> None:
    sent = {}

    def create(**kwargs):
        sent["messages"] = list(kwargs["messages"])
        return iter([])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    list(
        chat_service.stream_chat(
            client, history=[], user_input="Q", model="m", first_query="q",
            tools=[{}], tool_dispatch={"search_documents": lambda a: {"got": a["query"]}},
        )
    )  # fmt: skip
    *_, user, call, result = sent["messages"]
    assert user["content"] == "Q"
    assert call["tool_calls"][0]["id"] == result["tool_call_id"]
    assert json.loads(result["content"]) == {"got": "q"}


def test_only_small_talk_and_edits_need_no_search() -> None:
    def ask(kind: str, query: str) -> str | None:
        parsed = SearchDecision(kind=kind, query=query)
        reply = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])
        completions = SimpleNamespace(parse=lambda **_: reply)
        client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
        return missing_search(client, history=[], user_input="Q", model="m", reasoning_effort=None)

    assert ask("question", "activity page") == "activity page"
    assert ask("question", " ") == "Q"
    assert ask("small_talk", "") is ask("edit_answer", "") is None
