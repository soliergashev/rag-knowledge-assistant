"""Citations are stored with the assistant message and returned with history."""

import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.deps import (
    get_current_user,
    get_openai_dep,
    get_openrouter_dep,
    get_user_supabase_dep,
)
from app.main import app
from app.models.chat import CurrentUser, SendMessageRequest
from app.routers import chat
from app.services import answer_service
from app.services.citation_service import strip_markers

THREAD_ID = str(uuid4())
SOURCE = {"document_id": "d1", "document_name": "a.md", "chunk_index": 2, "score": 0.9, "category": "article"}

NO_PAGES = {"page_start": None, "page_end": None}


class _Query:
    def __init__(self, db: "_FakeSupabase", table: str) -> None:
        self._db, self._table, self._columns = db, table, "*"

    def select(self, columns: str) -> "_Query":
        self._columns = columns
        return self

    def insert(self, row: dict) -> "_Query":
        self._db.rows[self._table].append(
            {"id": str(uuid4()), "created_at": "2026-01-01T00:00:00Z", **row}
        )
        return self

    def eq(self, *_: object) -> "_Query":
        return self

    order = limit = eq

    def update(self, changes: dict) -> "_Query":
        self._db.updates.append((self._table, changes))
        return self

    def execute(self) -> SimpleNamespace:
        rows = self._db.rows[self._table]
        if self._columns != "*":
            wanted = [c.strip() for c in self._columns.split(",")]
            rows = [{k: r[k] for k in wanted if k in r} for r in rows]
        return SimpleNamespace(data=list(rows))


class _FakeSupabase:
    def __init__(self) -> None:
        now = "2026-01-01T00:00:00Z"
        thread = {
            "id": THREAD_ID,
            "user_id": str(uuid4()),
            "title": "Existing",
            "created_at": now,
            "updated_at": now,
        }
        self.rows: dict[str, list[dict]] = {"threads": [thread], "messages": [], "documents": []}
        self.updates: list[tuple[str, dict]] = []

    def table(self, name: str) -> _Query:
        return _Query(self, name)


@pytest.fixture
def client():
    db = _FakeSupabase()
    app.dependency_overrides.update(
        {
            get_current_user: lambda: CurrentUser(id="u1"),
            get_user_supabase_dep: lambda: db,
            get_openai_dep: lambda: None,
            get_openrouter_dep: lambda: None,
        }
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def _passage(chunk_index: int) -> dict:
    return {**SOURCE, **NO_PAGES, "chunk_index": chunk_index, "content": f"text {chunk_index}"}


def _send_then_reload(client, monkeypatch, searches: list[list[int]], answer: str):
    """Run `searches` (chunk indexes found by each), answer, then reload history."""
    found = iter(searches)
    monkeypatch.setattr(
        chat.retrieval_service,
        "search_documents",
        lambda **_: {"results": [_passage(i) for i in next(found)]},
    )
    shown: list[dict] = []

    def stream(*_, tool_dispatch, **__):
        yield {"type": "tool_start", "tool": "search_documents"}
        for _search in searches:
            shown.extend(tool_dispatch["search_documents"]({"query": "q"})["results"])
        yield {"type": "delta", "content": answer}
        yield {"type": "final", "assistant_text": answer}
        yield {"type": "done"}

    monkeypatch.setattr(answer_service, "stream_chat", stream)
    url = f"/api/threads/{THREAD_ID}/messages"
    sent = client.post(url, json={"content": "hi"})
    assert sent.status_code == 200
    events = [json.loads(line[6:]) for line in sent.text.splitlines() if line]
    streamed = next(e["sources"] for e in events if e["type"] == "sources")
    _, assistant = client.get(url).json()
    assert assistant["sources"] == streamed
    assert assistant["origin"] == ("documents" if streamed else "not_found")
    assert assistant["id"] == next(e["message_id"] for e in events if e["type"] == "start")
    return assistant["sources"], shown


def test_only_cited_sources_are_shown_and_survive_reload(client, monkeypatch) -> None:
    sources, shown = _send_then_reload(
        client, monkeypatch, [[2, 5], [5, 8]], "A fact [3]. Another [1, 3]. Bad [9]."
    )
    # Chunk 5 was found twice and keeps one number.
    assert [r["number"] for r in shown] == [1, 2, 2, 3]
    assert sources == [
        {**SOURCE, **NO_PAGES, "chunk_index": 8, "number": 3, "excerpt": "text 8"},
        {**SOURCE, **NO_PAGES, "chunk_index": 2, "number": 1, "excerpt": "text 2"},
    ]


def test_answer_that_cites_nothing_has_no_sources(client, monkeypatch) -> None:
    sources, _ = _send_then_reload(client, monkeypatch, [[2]], "I could not find it.")
    assert sources == []


def test_old_markers_are_hidden_from_the_model() -> None:
    assert strip_markers("Due in 30 days [1]. See [2, 3] too.") == "Due in 30 days. See too."


def _send_events(monkeypatch, parts: list[str]):
    """The response body of one question, unread, and the fake database."""
    db = _FakeSupabase()

    def stream(*_, tool_dispatch, **__):
        tool_dispatch["search_documents"]({"query": "q"})
        for part in parts:
            yield {"type": "delta", "content": part}

    searched: list[dict] = []
    monkeypatch.setattr(
        chat.retrieval_service,
        "search_documents",
        lambda **kwargs: searched.append(kwargs) or {"results": [_passage(1)]},
    )
    monkeypatch.setattr(answer_service, "stream_chat", stream)
    monkeypatch.setattr(chat, "AnswerStream", lambda events: events)
    document_id = uuid4()
    body = chat.send_message(
        thread_id=THREAD_ID,
        body=SendMessageRequest(content="hi", document_ids=[document_id]),
        user=CurrentUser(id="u1"),
        user_sb=db,
        openrouter_client=None,
        local_client=None,
        openai_client=None,
    )
    return body, db, searched, str(document_id)


def test_stopping_keeps_the_text_already_shown(monkeypatch) -> None:
    body, db, _, _ = _send_events(monkeypatch, ["First [1]. ", "Second."])
    next(event for event in body if b"First" in event)
    body.close()
    _, assistant = db.rows["messages"]
    assert assistant["content"] == "First [1]. "
    assert [s["chunk_index"] for s in assistant["sources"]] == [1]


def test_selected_documents_limit_the_search(monkeypatch) -> None:
    body, _, searched, document_id = _send_events(monkeypatch, ["Fact [1]."])
    list(body)
    assert [s["document_ids"] for s in searched] == [[document_id]]


def test_a_disconnect_closes_the_answer() -> None:
    closed = []

    def events():
        try:
            while True:
                yield b"data: {}\n\n"
        finally:
            closed.append(True)

    async def disconnect_after_first_event() -> None:
        started = asyncio.Event()

        async def receive() -> dict:
            await started.wait()
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            if message["type"] == "http.response.body":
                started.set()

        await chat.AnswerStream(events())({"type": "http"}, receive, send)
        assert closed == [True]

    asyncio.run(asyncio.wait_for(disconnect_after_first_event(), timeout=5))
