# Telecom Retrieval Benchmark

Measures whether search finds the passage that answers a telecom support or
compliance question.

**Status: draft v0.** The questions and labels were drafted with AI assistance
and have not yet been reviewed by a telecom expert. Treat results as preliminary.

## Data

- **Corpus:** 72 sections of FCC rules (47 CFR Part 64), from the
  [eCFR](https://www.ecfr.gov), edition 2026-12-22. `corpus/manifest.json`
  records each section's source URL and checksum. U.S. federal regulations are
  in the public domain.
- **Questions:** `questions.jsonl` has 42 answerable questions, each with an
  answer, section, and exact evidence quote, plus 8 that the corpus does not
  answer. The 8 are reserved for testing refusals and are not scored here.

This is a research dataset, not legal advice.

## Results

1,000-character chunks with 200 overlap, 42 questions. Vector search uses
`text-embedding-3-small`:

| Search | Chunker | Chunks | Passage hit@1 | Passage hit@5 | Passage hit@10 | MRR@10 | Section hit@5 |
|---|---|---|---|---|---|---|---|
| BM25 | Before fix | 6,886 | 0.405 | 0.643 | 0.738 | 0.500 | 0.857 |
| BM25 | Current | 484 | 0.429 | 0.738 | 0.857 | 0.563 | 0.976 |
| Vector | Current | 484 | 0.667 | 0.857 | 0.952 | 0.758 | 0.976 |
| Hybrid | Current | 484 | 0.667 | 0.952 | 0.976 | 0.774 | 0.976 |
| **Vector + rerank** (used by the app) | Current | 484 | **0.738** | **0.976** | **1.000** | **0.849** | **1.000** |

The benchmark corpus exposed a chunking bug: a paragraph break early in a window
advanced the splitter by one character, producing runs of near-identical chunks.
Fixing it cut the number of chunks by 93%.

- **Hybrid** merges vector search and stemmed BM25 by reciprocal rank fusion.
- **Vector + rerank** has `gpt-4o-mini` pick the best 5 of the 20 closest chunks. It
  adds one model call, about 1 second per search. Adding hybrid candidates before
  reranking did not improve results in testing.
- Vector similarity is computed in memory here and in Postgres in the app; both are exact.

**Metrics.** *Passage hit@k*: a chunk with the evidence quote is in the top k.
*Section hit@k*: any chunk from the right section is in the top k. *MRR@10*: mean
of 1/rank of the first correct passage.

**Limits.** With 42 questions, one question moves a score by about 0.024, so small
differences are not meaningful. Reranked scores vary by about one question between
runs, and the search designs were compared on this same set, so expect somewhat
lower scores on new questions. Each question has one labeled section, so a valid
answer elsewhere counts as a miss. These scores measure retrieval, not the
quality of generated answers.

## Reproduce

From `backend/`, with the virtual environment active:

```bash
python -m benchmark.run_retrieval --retriever bm25
python -m benchmark.run_retrieval --retriever bm25 --chunker legacy
# These need backend/.env and call OpenAI
python -m benchmark.run_retrieval --retriever vector
python -m benchmark.run_retrieval --retriever hybrid
python -m benchmark.run_retrieval --retriever rerank
```

Raw results, including per-question ranks, are written to `results/`. To rebuild
the corpus: `python -m benchmark.build_corpus --date 2026-12-22`.
