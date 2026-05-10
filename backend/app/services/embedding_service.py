from langsmith import traceable
from openai import OpenAI


@traceable(run_type="embedding", name="embed_batch")
def embed_batch(
    openai_client: OpenAI, texts: list[str], model: str
) -> list[list[float]]:
    res = openai_client.embeddings.create(model=model, input=texts)
    return [d.embedding for d in res.data]
