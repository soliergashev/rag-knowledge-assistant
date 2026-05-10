from dataclasses import dataclass

from app.services.embedding_service import embed_batch


@dataclass
class _Datum:
    embedding: list[float]


@dataclass
class _Response:
    data: list[_Datum]


class _FakeEmbeddings:
    def __init__(self, vectors: list[list[float]]) -> None:
        self._vectors = vectors
        self.last_kwargs: dict | None = None

    def create(self, **kwargs) -> _Response:
        self.last_kwargs = kwargs
        return _Response(data=[_Datum(embedding=v) for v in self._vectors])


class _FakeOpenAI:
    def __init__(self, vectors: list[list[float]]) -> None:
        self.embeddings = _FakeEmbeddings(vectors)


def test_embed_batch_returns_one_vector_per_input() -> None:
    vectors = [[0.0] * 1536, [1.0] * 1536]
    client = _FakeOpenAI(vectors)
    out = embed_batch(client, ["a", "b"], "text-embedding-3-small")  # type: ignore[arg-type]
    assert len(out) == 2
    assert all(len(v) == 1536 for v in out)
    assert client.embeddings.last_kwargs == {
        "model": "text-embedding-3-small",
        "input": ["a", "b"],
    }
