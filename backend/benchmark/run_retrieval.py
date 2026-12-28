"""Retrieval benchmark over the FCC corpus.

    python -m benchmark.run_retrieval --retriever bm25
    python -m benchmark.run_retrieval --retriever vector    # calls OpenAI
    python -m benchmark.run_retrieval --retriever hybrid    # calls OpenAI
    python -m benchmark.run_retrieval --retriever rerank    # calls OpenAI

A chunk is relevant when it comes from the labeled section and contains the
labeled evidence quote. Chunking and embeddings use the app's own code and
settings. Vector search here is exact cosine in memory, not the app's
approximate pgvector index. Unanswerable questions are not scored: they are for
answer-quality evaluation.
"""

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.services.ingestion_service import chunk_text

ROOT = Path(__file__).parent
CHUNK_SIZE, OVERLAP, DEPTH = 1000, 200, 10
STOPWORDS = frozenset(
    "a an the is are was be of to in on for and or our we do does did how what when "
    "which who can i my it that this with must have has long many much from by at as "
    "if not".split()
)

Chunk = tuple[str, str]  # (section, text)
Ranker = Callable[[str], list[int]]


def legacy_chunk_text(text: str, *, chunk_size: int, overlap: int) -> list[str]:
    """The app's chunker before the early-separator fix, kept for comparison."""
    text = text.strip()
    if len(text) <= chunk_size:
        return [text] if text else []
    chunks, cursor = [], 0
    while cursor < len(text):
        end = min(cursor + chunk_size, len(text))
        if end == len(text):
            chunks.append(text[cursor:end])
            break
        cut = end
        for sep in ("\n\n", "\n", ". ", " "):
            idx = text.rfind(sep, cursor, end)
            if idx > cursor:
                cut = idx + len(sep)
                break
        chunks.append(text[cursor:cut])
        cursor = max(cut - overlap, cursor + 1)
    return chunks


CHUNKERS = {"current": chunk_text, "legacy": legacy_chunk_text}


def load_questions() -> list[dict]:
    lines = (ROOT / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def load_chunks(chunker: str) -> list[Chunk]:
    manifest = json.loads((ROOT / "corpus" / "manifest.json").read_text())
    return [
        (doc["section"], chunk)
        for doc in manifest["documents"]
        for chunk in CHUNKERS[chunker](
            (ROOT / "corpus" / doc["file"]).read_text(encoding="utf-8"),
            chunk_size=CHUNK_SIZE,
            overlap=OVERLAP,
        )
    ]


def tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9*]+", text.lower())


def stem_tokenize(text: str) -> list[str]:
    """Drop common words and endings, roughly as Postgres full-text search does."""
    return [
        re.sub(r"(ing|ed|es|s)$", "", t) if len(t) > 4 else t
        for t in tokenize(text)
        if t not in STOPWORDS
    ]


def bm25_ranker(
    chunks: list[Chunk],
    k1: float = 1.5,
    b: float = 0.75,
    depth: int = DEPTH,
    tokens: Callable[[str], list[str]] = tokenize,
) -> Ranker:
    counts = [Counter(tokens(text)) for _, text in chunks]
    lengths = [sum(c.values()) for c in counts]
    average = sum(lengths) / len(lengths)
    df = Counter(term for c in counts for term in c)

    def score(terms: set[str], i: int) -> float:
        total = 0.0
        for term in terms:
            if tf := counts[i][term]:
                idf = math.log(1 + (len(chunks) - df[term] + 0.5) / (df[term] + 0.5))
                norm = k1 * (1 - b + b * lengths[i] / average)
                total += idf * tf * (k1 + 1) / (tf + norm)
        return total

    def rank(query: str) -> list[int]:
        terms = set(tokens(query))
        scores = [score(terms, i) for i in range(len(chunks))]
        return sorted(range(len(chunks)), key=lambda i: -scores[i])[:depth]

    return rank


def vector_ranker(chunks: list[Chunk], depth: int = DEPTH) -> Ranker:
    from app.config import get_settings
    from app.services.embedding_service import embed_batch
    from app.tracing import get_openai_client

    client, model = get_openai_client(), get_settings().EMBEDDING_MODEL

    def embed(texts: list[str]) -> list[list[float]]:
        vectors = []
        for start in range(0, len(texts), 200):
            for v in embed_batch(client, texts[start : start + 200], model):
                norm = math.sqrt(sum(x * x for x in v))
                vectors.append([x / norm for x in v])
        return vectors

    index = embed([text for _, text in chunks])

    def rank(query: str) -> list[int]:
        [q] = embed([query])
        scores = [sum(a * b for a, b in zip(q, v, strict=True)) for v in index]
        return sorted(range(len(chunks)), key=lambda i: -scores[i])[:depth]

    return rank


def hybrid_ranker(chunks: list[Chunk], k: int = 60) -> Ranker:
    """Reciprocal rank fusion of vector search and stemmed BM25, equal weights."""
    rankers = [
        vector_ranker(chunks, depth=50),
        bm25_ranker(chunks, depth=50, tokens=stem_tokenize),
    ]

    def rank(query: str) -> list[int]:
        scores: Counter[int] = Counter()
        for ranker in rankers:
            for position, i in enumerate(ranker(query), start=1):
                scores[i] += 1 / (k + position)
        return [i for i, _ in scores.most_common(DEPTH)]

    return rank


def rerank_ranker(chunks: list[Chunk]) -> Ranker:
    """The app's pipeline: vector candidates, reranked by a model."""
    from app.config import get_settings
    from app.services.model_service import ModelConnection
    from app.services.rerank_service import rerank
    from app.tracing import get_openai_client

    settings = get_settings()
    candidates = vector_ranker(chunks, depth=settings.RERANK_CANDIDATES)

    def rank(query: str) -> list[int]:
        found = candidates(query)
        best = rerank(
            ModelConnection(get_openai_client(), settings.RERANK_MODEL),
            query,
            [chunks[i][1] for i in found],
            top_k=settings.RETRIEVAL_TOP_K,
        )
        top = [found[j] for j in best]
        return (top + [i for i in found if i not in top])[:DEPTH]

    return rank


RETRIEVERS = {
    "bm25": bm25_ranker,
    "vector": vector_ranker,
    "hybrid": hybrid_ranker,
    "rerank": rerank_ranker,
}


def evaluate(chunks: list[Chunk], questions: list[dict], rank: Ranker) -> dict:
    per_question = []
    for q in questions:
        if not q["answerable"]:
            continue
        top = rank(q["question"])
        passage = section = None
        for position, i in enumerate(top, start=1):
            chunk_section, text = chunks[i]
            if chunk_section != q["section"]:
                continue
            section = section or position
            if q["evidence"] in text:
                passage = position
                break
        per_question.append(
            {"id": q["id"], "passage_rank": passage, "section_rank": section}
        )

    def hit(key: str, k: int) -> float:
        hits = sum(1 for r in per_question if r[key] and r[key] <= k)
        return round(hits / len(per_question), 3)

    reciprocal = sum(1 / r["passage_rank"] for r in per_question if r["passage_rank"])
    return {
        "metrics": {
            "passage_hit@1": hit("passage_rank", 1),
            "passage_hit@5": hit("passage_rank", 5),
            "passage_hit@10": hit("passage_rank", 10),
            "passage_mrr@10": round(reciprocal / len(per_question), 3),
            "section_hit@5": hit("section_rank", 5),
        },
        "per_question": per_question,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--retriever", choices=list(RETRIEVERS), required=True)
    parser.add_argument("--chunker", choices=list(CHUNKERS), default="current")
    args = parser.parse_args()

    chunks, questions = load_chunks(args.chunker), load_questions()
    ranker = RETRIEVERS[args.retriever](chunks)
    # Rank in parallel: each question is independent and mostly waits on the API.
    texts = [q["question"] for q in questions if q["answerable"]]
    with ThreadPoolExecutor(6) as pool:
        ranked = dict(zip(texts, pool.map(ranker, texts), strict=True))
    result = evaluate(chunks, questions, ranked.__getitem__)
    report = {
        "retriever": args.retriever,
        "chunker": args.chunker,
        "chunk_size": CHUNK_SIZE,
        "overlap": OVERLAP,
        "chunks": len(chunks),
        "questions_scored": len(result["per_question"]),
        "questions_sha256": hashlib.sha256(
            (ROOT / "questions.jsonl").read_bytes()
        ).hexdigest(),
        **result,
    }
    if args.retriever != "bm25":
        from app.config import get_settings

        report["embedding_model"] = get_settings().EMBEDDING_MODEL
        if args.retriever == "rerank":
            report["rerank_model"] = get_settings().RERANK_MODEL

    out = ROOT / "results" / f"{args.retriever}-{args.chunker}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "per_question"}, indent=2))


if __name__ == "__main__":
    main()
