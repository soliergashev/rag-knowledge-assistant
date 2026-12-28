"""Documents indexed with another embedding model."""

from uuid import uuid4

import pytest

from app.routers.documents import _to_out
from app.services import ingestion_service
from app.services.embedding_service import Embedder
from app.services.hashing_service import compute_content_hash

DOC = uuid4()


class _Job:
    """A document with one stored passage; records what is written."""

    document_id, storage_path = DOC, "a.txt"

    def __init__(self, model: str) -> None:
        self.embedding_model, self.saved, self.finished = model, None, False

    def download(self) -> bytes:
        return b"Hello world"

    def stored_vectors(self) -> dict:
        return {compute_content_hash(b"Hello world"): "old"}

    def save_labels(self, labels: dict) -> None:
        assert self.saved is None

    def replace_chunks(self, model: str, chunks: list[dict]) -> None:
        self.saved = (model, chunks)

    def finish(self) -> None:
        self.finished = self.saved is not None


@pytest.mark.parametrize(("stored_with", "vector"), [("new", "old"), ("other", "fresh")])
def test_vectors_are_reused_only_from_the_same_model(monkeypatch, stored_with, vector) -> None:
    monkeypatch.setattr(ingestion_service, "get_embedder", lambda: Embedder(None, "new", 1))
    monkeypatch.setattr(ingestion_service, "get_labeler", lambda: None)
    monkeypatch.setattr(ingestion_service, "metadata_or_empty", lambda *_: {})
    monkeypatch.setattr(ingestion_service, "embed_passages", lambda _, t: ["fresh"] * len(t))
    job = _Job(stored_with)
    ingestion_service.process_document(job)
    model, [chunk] = job.saved
    assert (model, chunk["embedding"], chunk["content"]) == ("new", vector, "Hello world")
    assert job.finished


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
