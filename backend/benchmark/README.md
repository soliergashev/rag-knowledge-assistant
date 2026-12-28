# Telecom Benchmark

Measures two things on telecom support and compliance questions: whether search
finds the passage with the answer, and whether the assistant then answers correctly.

**Status: draft v0.** The questions and labels were drafted with AI assistance
and have not yet been reviewed by a telecom expert. Treat results as preliminary.

## Data

- **Corpus:** 72 sections of FCC rules (47 CFR Part 64), from the
  [eCFR](https://www.ecfr.gov), edition 2026-12-22. `corpus/manifest.json`
  records each section's source URL and checksum. U.S. federal regulations are
  in the public domain.
- **Questions:** `questions.jsonl` has 42 answerable questions, each with an
  answer, section, and exact evidence quote, plus 8 that the corpus does not
  answer. The 8 test refusals and are not part of the retrieval scores.

This is a research dataset, not legal advice.

## Retrieval results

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
answer elsewhere counts as a miss.

## Answer results

Each model answered all 50 questions once through the app's own search, reranking,
prompt, and citation code, in Documents only mode:

| Chat model | Correct (of 42) | Declined unanswerable (of 8) | Cited the labeled passage | Claims backed by citations | Median time |
|---|---|---|---|---|---|
| `claude-sonnet-5.6` | 41 (98%) | 8 | 100% | 93% | 4.4 s |
| **`claude-haiku-5.5`** (used by the app) | 40 (95%) | 8 | 98% | 80% | 3.4 s |
| `gemini-3.5-flash-lite` | 39 (93%) | 8 | 86% | 83% | 3.0 s |
| `gpt-6-luna` | 39 (93%) | 8 | 100% | 90% | 3.1 s |
| `gpt-4o-mini` | 35 (83%) | 8 | 88% | 88% | 3.9 s |

An earlier prompt let models add general knowledge when the documents had no
answer. Under it, one model declined only 1 of the 8 unanswerable questions. The
current prompt forbids this, and every model declined all 8.

- **Grading.** `gpt-6.1-terra` compares each answer with the reference and the rule
  text. It is not told which model wrote the answer. Citing the labeled passage is
  computed without a model.
- **Claims backed by citations** is strict: one unsupported detail in an otherwise
  correct answer fails it. It covers all answers except declined ones.
- **Checking the grades.** All answers graded wrong and a sample graded correct were
  read, but not by a telecom expert. The reader was an AI assistant made by the company
  behind two of the tested models. Most misses by the top four models are fine points,
  such as an exception that was left out. Several `gpt-4o-mini` misses are
  substantive, such as giving 10 business days instead of 5 years for how long a
  do-not-call request lasts. Grades were not changed by hand.
- **Limits.** One question is 2.4 points and each model ran once, so the top four
  are too close to rank. Regrading the same answers moved some models by one question.
  The prompt was adjusted using these questions, so expect lower scores on new ones.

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

For answers (calls OpenAI and OpenRouter, about 6 minutes per model on a new
OpenRouter account):

```bash
python -m benchmark.run_answers --model openai/gpt-4o-mini
python -m benchmark.run_answers --regrade   # grade the saved answers again
```

Raw results, including every answer and grade, are written to `results/`. To rebuild
the corpus: `python -m benchmark.build_corpus --date 2026-12-22`.
