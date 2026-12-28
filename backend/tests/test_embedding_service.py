from dataclasses import dataclass

from app.services.embedding_service import Embedder, embed_passages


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


def test_embed_passages_returns_one_vector_per_input() -> None:
    vectors = [[0.0] * 1536, [1.0] * 1536]
    client = _FakeOpenAI(vectors)
    out = embed_passages(Embedder(client, "text-embedding-3-small", 1536), ["a", "b"])  # type: ignore[arg-type]
    assert len(out) == 2
    assert all(len(v) == 1536 for v in out)
    assert client.embeddings.last_kwargs == {
        "model": "text-embedding-3-small",
        "input": ["a", "b"],
    }


def test_embed_passages_splits_long_input_and_keeps_order() -> None:
    from types import SimpleNamespace

    sizes = []

    def create(*, model: str, input: list[str]):
        sizes.append(len(input))
        return SimpleNamespace(data=[SimpleNamespace(embedding=[float(t)]) for t in input])

    client = SimpleNamespace(embeddings=SimpleNamespace(create=create))
    out = embed_passages(Embedder(client, "m", 1), [str(i) for i in range(450)])
    assert sizes == [200, 200, 50]
    assert out == [[float(i)] for i in range(450)]
