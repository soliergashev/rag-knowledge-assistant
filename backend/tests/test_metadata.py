from types import SimpleNamespace

from app.models.metadata import DocumentMetadata
from app.routers.chat import build_search_tool
from app.services import retrieval_service
from app.services.embedding_service import Embedder
from app.services.metadata_service import metadata_or_empty
from app.services.model_service import ModelConnection


def _openai(parsed=None, error: Exception | None = None):
    def parse(**_):
        if error:
            raise error
        message = SimpleNamespace(parsed=parsed)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    return ModelConnection(client, "m")


def test_labels_are_normalized() -> None:
    m = DocumentMetadata(
        summary="s", category="  Service  Policy ", tags=["Billing", "billing ", "", "SMS"]
    )
    assert m.category == "service policy"
    assert m.tags == ["billing", "sms"]
    assert DocumentMetadata(summary="", category=" ", tags=[]).category == "uncategorized"


def test_extraction_success_and_failures() -> None:
    good = DocumentMetadata(summary="s", category="policy", tags=["sms"])
    assert metadata_or_empty(_openai(good), "text") == good.model_dump()
    assert metadata_or_empty(_openai(None), "text") == {}
    assert metadata_or_empty(_openai(error=RuntimeError("down")), "text") == {}


def test_search_tool_offers_only_existing_values() -> None:
    bare = build_search_tool([])["function"]["parameters"]["properties"]
    assert set(bare) == {"query"}
    full = build_search_tool(["policy"])["function"]["parameters"]["properties"]
    assert full["category"]["enum"] == ["policy"]
    assert set(full) == {"query", "category"}


class _Rpc:
    """Returns rows only for unfiltered calls, or for a matching category."""

    def __init__(self, category: str) -> None:
        self.category, self.filters = category, []

    def rpc(self, _name: str, params: dict):
        f = params["filter_jsonb"]
        self.filters.append(f)
        row = {
            "content": "c",
            "document_id": "d",
            "document_name": "n",
            "document_metadata": {"category": self.category},
            "chunk_index": 0,
            "similarity": 0.5,
        }
        rows = [row] if f is None or f.get("category") == self.category else []
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=rows))


def _search(monkeypatch, sb: _Rpc, **filters) -> dict:
    monkeypatch.setattr(retrieval_service, "embed_query", lambda *_: [0.0])
    return retrieval_service.search_documents(
        user_sb=sb, embedder=Embedder(None, "m", 1), query="q", top_k=5,
        candidates=20, reranker=ModelConnection(None, "m"), **filters
    )


def test_matching_filter_is_applied(monkeypatch) -> None:
    sb = _Rpc("policy")
    out = _search(monkeypatch, sb, category="policy")
    assert sb.filters == [{"category": "policy"}]
    assert out["results"][0]["category"] == "policy"
    assert "note" not in out


def test_filter_without_matches_falls_back_to_all_documents(monkeypatch) -> None:
    sb = _Rpc("policy")
    out = _search(monkeypatch, sb, category="invoice")
    assert sb.filters == [{"category": "invoice"}, None]
    assert len(out["results"]) == 1
    assert "note" in out
