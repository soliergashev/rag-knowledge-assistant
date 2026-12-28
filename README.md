# RAG Knowledge Assistant

A full-stack Retrieval-Augmented Generation app. Upload your documents and chat with an assistant that answers from them — with streaming responses and inline citations.

## Features

- **Agentic retrieval** — the LLM decides when to search your documents via tool calling, rather than retrieving blindly on every message.
- **Chat** — threaded conversations with token-by-token streaming over SSE.
- **Document ingestion** — drag-and-drop upload of PDF, Word, HTML, Markdown, and text files, background chunking + embedding, live processing status.
- **Document labels and filters** — each document gets a summary, category, and tags; the assistant can limit a search to one category.
- **Smart re-ingestion** — content-hash deduplication and incremental updates that only re-embed changed chunks.
- **Multi-tenant security** — Postgres Row-Level Security so users only ever see their own data.
- **Observability** — every LLM and retrieval call traced in LangSmith.

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | React, TypeScript, Tailwind, shadcn/ui, Vite |
| Backend | Python, FastAPI |
| Database | Supabase (Postgres + pgvector + Auth + Storage) |
| AI Models | OpenAI (embeddings, document labels), OpenRouter (chat) |
| Observability | LangSmith |

## How It Works

1. **Ingest** — documents are split into overlapping chunks, embedded, and stored in pgvector.
2. **Retrieve** — the user's query is embedded and matched against chunks by cosine similarity, then a small model reranks the 20 closest and keeps the best 5.
3. **Generate** — retrieved passages are fed to the LLM, which answers and cites its sources.

## Getting Started

**Prerequisites:** Python 3.11+, a current Node.js LTS release, a [Supabase](https://supabase.com) project, and API keys for OpenAI (embeddings) and OpenRouter (chat). LangSmith is optional.

**1. Database**

In the Supabase SQL editor, run every file in [`backend/app/db/migrations/`](backend/app/db/migrations) in numeric order, starting with `001_threads.sql`. This creates the tables, security policies, vector search function, and private storage bucket.

**2. Backend**
```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in your keys
uvicorn app.main:app --reload
```

To run without LangSmith, set `LANGSMITH_TRACING=false` and leave `LANGSMITH_API_KEY` empty.

**3. Frontend** (in a second terminal)
```bash
cd frontend
npm install
cp .env.example .env   # Supabase URL, anon key, and backend URL
npm run dev
```

Only the Supabase **anon** key belongs in `frontend/.env`. The service-role key bypasses Row-Level Security and must stay in `backend/.env`.

**4. Try it**

Open http://localhost:5173, sign up, upload a file from [`backend/sample_docs/`](backend/sample_docs) on the Documents page, and ask about it in a new chat. Uploads can be PDF, Word (`.docx`), HTML, Markdown, or text files up to 5 MiB. Scanned PDFs need text recognition (OCR) first.

## Tests

```bash
cd backend && source venv/bin/activate && pytest
```

## Benchmark

A draft [telecom retrieval benchmark](backend/benchmark) tests search on 42 questions about FCC consumer and carrier rules. How often the exact answer passage is in the top 5 results:

| Keyword (BM25) | Vector | Hybrid | Vector + reranking (used by the app) |
|---|---|---|---|
| 74% | 86% | 95% | **98%** |

These results are preliminary: the set is small and the questions are awaiting expert review.

## Status and Roadmap

Working today: chat, ingestion, reranked retrieval with citations, category filtering, deduplication, and incremental re-ingestion.

Planned: a larger, expert-reviewed benchmark that also covers answer quality.

## License

[MIT](LICENSE)
