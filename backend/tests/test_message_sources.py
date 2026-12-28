"""Citations are stored with the assistant message and returned with history."""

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


def _send_then_reload(client, monkeypatch, events: list[dict]) -> list[dict]:
    monkeypatch.setattr(chat, "stream_chat", lambda *a, **k: iter(events))
    url = f"/api/threads/{THREAD_ID}/messages"
    assert client.post(url, json={"content": "hi"}).status_code == 200
    r = client.get(url)
    assert r.status_code == 200
    return r.json()


def test_sources_from_every_search_survive_reload(client, monkeypatch) -> None:
    second = {**SOURCE, "chunk_index": 5}
    user, assistant = _send_then_reload(
        client,
        monkeypatch,
        [
            {"type": "tool_end", "tool": "search_documents", "sources": [SOURCE]},
            {"type": "tool_end", "tool": "search_documents", "sources": [second]},
            {"type": "final", "assistant_text": "answer"},
            {"type": "done"},
        ],
    )
    assert user["sources"] == []
    assert assistant["content"] == "answer"
    assert assistant["sources"] == [SOURCE, second]


def test_answer_without_search_has_no_sources(client, monkeypatch) -> None:
    _, assistant = _send_then_reload(
        client,
        monkeypatch,
        [{"type": "final", "assistant_text": "hello"}, {"type": "done"}],
    )
    assert assistant["sources"] == []
