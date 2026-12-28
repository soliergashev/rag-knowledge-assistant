"""The switches that keep AI work on the installer's own servers."""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app import deps, tracing
from app.config import Settings
from app.services import embedding_service, metadata_service, model_service

SUPABASE = {"SUPABASE_URL": "x", "SUPABASE_ANON_KEY": "x", "SUPABASE_SERVICE_ROLE_KEY": "x"}
NO_KEYS = {"OPENAI_API_KEY": "", "OPENROUTER_API_KEY": ""}


def _settings(**values) -> Settings:
    return Settings(_env_file=None, **SUPABASE, **{**NO_KEYS, **values})


@pytest.fixture
def local_only(monkeypatch):
    settings = _settings(LOCAL_ONLY=True, LANGSMITH_API_KEY="k", LANGSMITH_TRACING=True)
    for module in (deps, tracing, embedding_service, metadata_service, model_service):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    clients = (tracing.get_openai_client, tracing.get_openrouter_client, tracing.get_local_client)
    for get_client in clients:
        get_client.cache_clear()
    yield settings
    for get_client in clients:
        get_client.cache_clear()


def test_keys_are_needed_only_for_cloud_models() -> None:
    with pytest.raises(ValidationError, match="OPENROUTER_API_KEY"):
        _settings()
    assert _settings(LOCAL_ONLY=True).use_local_search


@pytest.mark.parametrize(
    "url", ["http://localhost:11434/v1", "http://10.0.0.5:8000/v1", "http://[::1]:11434/v1"]
)
def test_private_addresses_are_accepted(url) -> None:
    _settings(LOCAL_ONLY=True, LOCAL_BASE_URL=url)


@pytest.mark.parametrize(
    ("values", "message"),
    [
        ({"LOCAL_BASE_URL": "https://8.8.8.8/v1"}, "public address"),
        ({"LOCAL_EMBEDDING_MODEL": "some-model:cloud"}, "cloud"),
        ({"CHAT_MODELS": [{"id": "big:120b-cloud", "label": "B", "local": True}]}, "cloud"),
        ({"CHAT_MODELS": [{"id": "openai/gpt", "label": "G"}]}, "at least one local"),
    ],
)
def test_startup_fails_if_anything_would_leave(values, message) -> None:
    with pytest.raises(ValidationError, match=message):
        _settings(LOCAL_ONLY=True, **values)


def test_cloud_services_are_unreachable(local_only, monkeypatch) -> None:
    for get_client in (tracing.get_openai_client, tracing.get_openrouter_client):
        with pytest.raises(RuntimeError, match="LOCAL_ONLY"):
            get_client()
    assert deps.get_openai_dep() is None and deps.get_openrouter_dep() is None
    assert all(m.local for m in model_service.list_models())
    assert model_service.find_model("openai/gpt-6-luna") is None
    assert "localhost" in str(embedding_service.get_embedder().client.base_url)
    assert "localhost" in str(metadata_service.get_labeler().client.base_url)
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    tracing.init_tracing()
    assert tracing.os.environ["LANGSMITH_TRACING"] == "false"


def test_vectors_are_padded_and_queries_get_their_instruction() -> None:
    asked = []

    def create(*, model, input):
        asked.extend(input)
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 2.0]) for _ in input])

    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    embedder = embedding_service.Embedder(client, "m", 4, "Query: ")
    assert embedding_service.embed_query(embedder, "hours?") == [1.0, 2.0, 0.0, 0.0]
    embedding_service.embed_passages(embedder, ["a passage"])
    assert asked == ["Query: hours?", "a passage"]
    with pytest.raises(ValueError, match="database"):
        embedding_service.embed_query(embedding_service.Embedder(client, "m", 1), "q")
