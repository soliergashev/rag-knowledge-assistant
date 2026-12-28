from types import SimpleNamespace

from app.services import retrieval_service
from app.services.embedding_service import Embedder
from app.services.model_service import ModelConnection
from app.services.rerank_service import Ranking, rerank


class _OpenAI:
    def __init__(self, ranking: list[int] | None = None, error: Exception | None = None):
        self.ranking, self.error, self.calls = ranking, error, 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self._parse))

    def with_options(self, **_):
        return self

    def _parse(self, **_):
        self.calls += 1
        if self.error:
            raise self.error
        parsed = None if self.ranking is None else Ranking(ranking=self.ranking)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])


def _rerank(client: _OpenAI, n: int = 6, top_k: int = 3) -> list[int]:
    reranker = ModelConnection(client, "m")
    return rerank(reranker, "q", [str(i) for i in range(n)], top_k=top_k)


def test_uses_model_order() -> None:
    assert _rerank(_OpenAI([4, 0, 5])) == [4, 0, 5]


def test_ignores_bad_indexes_and_fills_gaps_in_similarity_order() -> None:
    assert _rerank(_OpenAI([4, 4, 99, -1])) == [4, 0, 1]


def test_failure_or_refusal_keeps_similarity_order() -> None:
    assert _rerank(_OpenAI(error=TimeoutError())) == [0, 1, 2]
    assert _rerank(_OpenAI(None)) == [0, 1, 2]


def test_skips_the_model_when_there_is_nothing_to_choose() -> None:
    client = _OpenAI([1, 0])
    assert _rerank(client, n=3) == [0, 1, 2]
    assert client.calls == 0


def _search(monkeypatch, reranker: ModelConnection | None) -> tuple[dict, list[int]]:
    monkeypatch.setattr(retrieval_service, "embed_query", lambda *_: [0.0])
    asked = {}

    def rpc(_name: str, params: dict):
        asked.update(params)
        rows = [
            {"content": f"c{i}", "document_id": "d", "document_name": "n",
             "document_metadata": {}, "chunk_index": i, "similarity": 0.5}
            for i in range(params["match_count"])
        ]  # fmt: skip
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=rows))

    out = retrieval_service.search_documents(
        user_sb=SimpleNamespace(rpc=rpc), embedder=Embedder(None, "m", 1), query="q",
        top_k=3, candidates=20, reranker=reranker,
    )  # fmt: skip
    return asked, [s["chunk_index"] for s in out["results"]]


def test_search_fetches_candidates_and_returns_reranked_top_k(monkeypatch) -> None:
    asked, found = _search(monkeypatch, ModelConnection(_OpenAI([7, 2]), "m"))
    assert (asked["match_count"], asked["query_model"]) == (20, "m")
    assert found == [7, 2, 0]


def test_search_without_a_reranker_keeps_similarity_order(monkeypatch) -> None:
    asked, found = _search(monkeypatch, None)
    assert asked["match_count"] == 3
    assert found == [0, 1, 2]
