"""Documents indexed with another embedding model."""

from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.routers.documents import _to_out
from app.services import ingestion_service
from app.services.embedding_service import Embedder
from app.services.hashing_service import compute_content_hash

DOC = uuid4()


class _Db:
    """One stored document with one passage; records what is written."""

    def __init__(self, model: str) -> None:
        self.model, self.inserted, self.updates = model, [], []
        self.storage = SimpleNamespace(
            from_=lambda _: SimpleNamespace(download=lambda _: b"Hello world")
        )

    def table(self, name: str):
        self.name, self.action = name, "select"
        return self

    def select(self, *_):
        return self

    eq = single = lambda self, *_: self

    def delete(self):
        self.action = "delete"
        return self

    def insert(self, rows):
        self.action = "insert"
        self.inserted += rows
        return self

    def update(self, values):
        self.action = "update"
        self.updates.append(values)
        return self

    def execute(self):
        if self.action != "select":
            return SimpleNamespace(data=[])
        if self.name == "documents":
            return SimpleNamespace(data={"storage_path": "a.txt", "embedding_model": self.model})
        old = {"content_hash": compute_content_hash(b"Hello world"), "embedding": "old"}
        return SimpleNamespace(data=[old])


@pytest.mark.parametrize(("stored_with", "vector"), [("new", "old"), ("other", "fresh")])
def test_vectors_are_reused_only_from_the_same_model(monkeypatch, stored_with, vector) -> None:
    db = _Db(stored_with)
    monkeypatch.setattr(ingestion_service, "get_user_supabase", lambda _: db)
    monkeypatch.setattr(ingestion_service, "get_embedder", lambda: Embedder(None, "new", 1))
    monkeypatch.setattr(ingestion_service, "get_labeler", lambda: None)
    monkeypatch.setattr(ingestion_service, "metadata_or_empty", lambda *_: {})
    monkeypatch.setattr(ingestion_service, "embed_passages", lambda _, t: ["fresh"] * len(t))
    ingestion_service.process_document_incremental(document_id=DOC, user_id="u", user_jwt="j")
    assert [r["embedding"] for r in db.inserted] == [vector]
    assert {"embedding_model": "new"} in db.updates
    assert db.updates[-1]["status"] == "ready"


def test_only_ready_documents_from_another_model_are_marked(monkeypatch) -> None:
    now = "2026-01-01T00:00:00Z"
    row = {"id": DOC, "filename": "a", "byte_size": 1, "created_at": now, "updated_at": now}
    monkeypatch.setattr(
        "app.routers.documents.get_embedder", lambda: Embedder(None, "new", 1)
    )

    def marked(status: str, model: str) -> bool:
        return _to_out({**row, "status": status, "embedding_model": model}).needs_reprocessing

    assert marked("ready", "old")
    assert not marked("ready", "new")
    assert not marked("embedding", "old")
