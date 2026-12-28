"""Turn text into search vectors, with OpenAI or a local model."""

from dataclasses import dataclass

from langsmith import traceable
from openai import OpenAI

from app.config import get_settings
from app.tracing import get_local_client, get_openai_client

_TEXTS_PER_REQUEST = 200  # OpenAI caps both inputs and total tokens per request.


@dataclass(frozen=True)
class Embedder:
    client: OpenAI
    model: str
    # The width of the database column.
    dimensions: int
    # Some models expect an instruction before a question, but not before a passage.
    query_prefix: str = ""


def get_embedder() -> Embedder:
    s = get_settings()
    if s.use_local_search:
        return Embedder(
            get_local_client(),
            s.LOCAL_EMBEDDING_MODEL,
            s.EMBEDDING_DIM,
            s.LOCAL_EMBEDDING_QUERY_PREFIX,
        )
    return Embedder(get_openai_client(), s.EMBEDDING_MODEL, s.EMBEDDING_DIM)


@traceable(run_type="embedding", name="embed_passages")
def embed_passages(embedder: Embedder, texts: list[str]) -> list[list[float]]:
    return [
        _fit(d.embedding, embedder)
        for i in range(0, len(texts), _TEXTS_PER_REQUEST)
        for d in embedder.client.embeddings.create(
            model=embedder.model, input=texts[i : i + _TEXTS_PER_REQUEST]
        ).data
    ]


def embed_query(embedder: Embedder, query: str) -> list[float]:
    [vector] = embed_passages(embedder, [embedder.query_prefix + query])
    return vector


def _fit(vector: list[float], embedder: Embedder) -> list[float]:
    """Pad a shorter vector with zeros, which leaves cosine similarity unchanged."""
    missing = embedder.dimensions - len(vector)
    if missing < 0:
        raise ValueError(
            f"{embedder.model} returns {len(vector)} numbers per text, but the database "
            f"holds {embedder.dimensions}. Choose a smaller embedding model."
        )
    return vector + [0.0] * missing
