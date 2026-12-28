from types import SimpleNamespace

from app.services import retrieval_service
from app.services.model_service import ModelConnection
from app.services.rerank_service import Ranking, rerank


class _OpenAI:
    def __init__(self, ranking: list[int] | None = None, error: Exception | None = None):
        self.ranking, self.error, self.calls = ranking, error, 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self._parse))

    def with_options(self, **options):
        self.options = options
        return self

    def _parse(self, **request):
        self.calls += 1
        self.request = request
        if self.error:
            raise self.error
        parsed = None if self.ranking is None else Ranking(ranking=self.ranking)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])


def _rerank(client: _OpenAI, n: int = 6, top_k: int = 3, local: bool = False) -> list[int]:
    reranker = ModelConnection(client, "m", local)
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


def test_local_models_get_time_to_load_and_do_not_think() -> None:
    local, cloud = _OpenAI([0]), _OpenAI([0])
    _rerank(local, local=True)
    _rerank(cloud)
    assert local.options["timeout"] > cloud.options["timeout"]
    assert local.request["reasoning_effort"] == "none"
    assert "reasoning_effort" not in cloud.request


def test_search_fetches_candidates_and_returns_reranked_top_k(monkeypatch) -> None:
    monkeypatch.setattr(retrieval_service, "embed_batch", lambda *_: [[0.0]])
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
        user_sb=SimpleNamespace(rpc=rpc), openai_client=None, query="q",
        top_k=3, embedding_model="m", candidates=20, reranker=ModelConnection(_OpenAI([7, 2]), "m"),
    )  # fmt: skip
    assert asked["match_count"] == 20
    assert [s["chunk_index"] for s in out["results"]] == [7, 2, 0]
