"""Citations are stored with the assistant message and returned with history."""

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
from app.models.chat import CurrentUser
from app.routers import chat
from app.services.citation_service import strip_markers

THREAD_ID = str(uuid4())
SOURCE = {"document_id": "d1", "document_name": "a.md", "chunk_index": 2, "score": 0.9, "category": "article"}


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
    return {**SOURCE, "chunk_index": chunk_index, "content": f"text {chunk_index}"}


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
        for _search in searches:
            shown.extend(tool_dispatch["search_documents"]({"query": "q"})["results"])
        yield {"type": "final", "assistant_text": answer}
        yield {"type": "done"}

    monkeypatch.setattr(chat, "stream_chat", stream)
    url = f"/api/threads/{THREAD_ID}/messages"
    sent = client.post(url, json={"content": "hi"})
    assert sent.status_code == 200
    events = [json.loads(line[6:]) for line in sent.text.splitlines() if line]
    streamed = next(e["sources"] for e in events if e["type"] == "sources")
    _, assistant = client.get(url).json()
    assert assistant["sources"] == streamed
    return assistant["sources"], shown


def test_only_cited_sources_are_shown_and_survive_reload(client, monkeypatch) -> None:
    sources, shown = _send_then_reload(
        client, monkeypatch, [[2, 5], [5, 8]], "A fact [3]. Another [1, 3]. Bad [9]."
    )
    # Chunk 5 was found twice and keeps one number.
    assert [r["number"] for r in shown] == [1, 2, 2, 3]
    assert sources == [
        {**SOURCE, "chunk_index": 8, "number": 3},
        {**SOURCE, "chunk_index": 2, "number": 1},
    ]


def test_answer_that_cites_nothing_has_no_sources(client, monkeypatch) -> None:
    sources, _ = _send_then_reload(client, monkeypatch, [[2]], "I could not find it.")
    assert sources == []


def test_old_markers_are_hidden_from_the_model() -> None:
    assert strip_markers("Due in 30 days [1]. See [2, 3] too.") == "Due in 30 days. See too."
