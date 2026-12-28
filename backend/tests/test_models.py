"""Choosing a chat model per question."""

from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import APIConnectionError

from app.config import get_settings
from app.deps import (
    get_current_user,
    get_local_dep,
    get_openai_dep,
    get_openrouter_dep,
    get_user_supabase_dep,
)
from app.main import app
from app.models.chat import CurrentUser
from app.routers import chat
from app.services import model_service


class _LocalServer:
    def __init__(self, installed: list[str] | None) -> None:
        self.installed = installed
        self.models = self

    def with_options(self, **_):
        return self

    def list(self):
        if self.installed is None:
            raise APIConnectionError(request=httpx.Request("GET", "http://local"))
        return SimpleNamespace(data=[SimpleNamespace(id=i) for i in self.installed])


@pytest.fixture
def client():
    app.dependency_overrides.update(
        {
            get_current_user: lambda: CurrentUser(id="u1"),
            get_user_supabase_dep: lambda: None,
            get_openai_dep: lambda: "openai",
            get_openrouter_dep: lambda: "openrouter",
            get_local_dep: lambda: "local",
        }
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize(
    ("installed", "available"), [(["rag-gemma4:latest"], ["rag-gemma4"]), (None, [])]
)
def test_only_installed_local_models_are_available(client, installed, available) -> None:
    app.dependency_overrides[get_local_dep] = lambda: _LocalServer(installed)
    models = client.get("/api/models").json()
    assert models[0]["id"] == get_settings().CHAT_MODEL
    assert [m["id"] for m in models if m["local"] and m["available"]] == available
    assert all(m["available"] for m in models if not m["local"])


def test_default_model_is_offered_even_if_not_listed(monkeypatch) -> None:
    settings = SimpleNamespace(CHAT_MODEL="vendor/new", CHAT_MODELS=[], LOCAL_ONLY=False)
    monkeypatch.setattr(model_service, "get_settings", lambda: settings)
    assert [m.label for m in model_service.list_models()] == ["new"]


@pytest.mark.parametrize(
    ("model", "chat_client", "rerank_client", "top_k"),
    [(None, "openrouter", "openai", 5), ("rag-gemma4", "local", None, 10)],
)
def test_question_goes_to_the_chosen_model(
    client, monkeypatch, model, chat_client, rerank_client, top_k
) -> None:
    used: dict = {}
    thread = SimpleNamespace(title="Existing")
    db = SimpleNamespace(
        table=lambda _: SimpleNamespace(insert=lambda _: SimpleNamespace(execute=lambda: None))
    )
    app.dependency_overrides[get_user_supabase_dep] = lambda: db
    monkeypatch.setattr(chat.thread_service, "get_thread", lambda *_: thread)
    monkeypatch.setattr(chat.thread_service, "mark_active", lambda *_: None)
    monkeypatch.setattr(chat, "_load_history", lambda *_: [])
    monkeypatch.setattr(chat.retrieval_service, "list_categories", lambda _: [])

    def search(**kwargs):
        reranker = kwargs["reranker"]
        used.update(reranker=reranker and reranker.client, top_k=kwargs["top_k"])
        return {"results": []}

    def answer(client, *, answer, search, model, **_):
        used.update(chat=client, model=model)
        search({"query": "q"})
        answer.text = "Hi"
        yield {"type": "delta", "content": "Hi"}

    monkeypatch.setattr(chat.retrieval_service, "search_documents", search)
    monkeypatch.setattr(chat, "stream_answer", answer)
    body = {"content": "hi", "model": model}
    assert client.post(f"/api/threads/{uuid4()}/messages", json=body).status_code == 200
    expected = model or get_settings().CHAT_MODEL
    assert used == {
        "chat": chat_client,
        "model": expected,
        "reranker": rerank_client,
        "top_k": top_k,
    }


def test_unlisted_model_is_refused_before_anything_is_saved(client, monkeypatch) -> None:
    monkeypatch.setattr(chat.thread_service, "get_thread", lambda *_: None)
    body = {"content": "hi", "model": "openai/most-expensive"}
    assert client.post(f"/api/threads/{uuid4()}/messages", json=body).status_code == 422
