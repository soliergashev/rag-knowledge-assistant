from langsmith import traceable
from openai import OpenAI

_TEXTS_PER_REQUEST = 200  # OpenAI caps both inputs and total tokens per request.


@traceable(run_type="embedding", name="embed_batch")
def embed_batch(
    openai_client: OpenAI, texts: list[str], model: str
) -> list[list[float]]:
    return [
        d.embedding
        for i in range(0, len(texts), _TEXTS_PER_REQUEST)
        for d in openai_client.embeddings.create(
            model=model, input=texts[i : i + _TEXTS_PER_REQUEST]
        ).data
    ]
