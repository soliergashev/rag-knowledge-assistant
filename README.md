# RAG Knowledge Assistant

[![CI](https://github.com/soliergashev/rag-knowledge-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/soliergashev/rag-knowledge-assistant/actions/workflows/ci.yml)

A full-stack Retrieval-Augmented Generation app. A team shares a library of documents and chats with an assistant that answers from them — with streaming responses and inline citations.

## Features

- **Agentic retrieval** — the LLM decides when to search your documents via tool calling, rather than retrieving blindly on every message.
- **Two answer modes** — Documents only (the default) declines when the documents have no answer. Auto then falls back to general AI knowledge, clearly labeled.
- **Checkable citations** — numbered citations open the exact passage the model used, with its page for PDFs.
- **Chat** — streaming answers, stop, ratings, and chats that can be searched, starred, and renamed. Light and dark themes, desktop and mobile.
- **Document ingestion** — drag-and-drop upload of PDF, Word, HTML, Markdown, and text files, background chunking + embedding, live processing status. A queue in the database keeps uploads safe across restarts.
- **Document labels and filters** — each document gets a summary, category, and tags; the assistant can limit a search to one category, and users can pick which documents to search.
- **Smart re-ingestion** — content-hash deduplication and incremental updates that only re-embed changed chunks.
- **Cloud or local models** — choose Claude, GPT, or the open models Qwen and Gemma for each question. Search can also run locally, and one setting blocks every cloud AI service. Experimental, see [local models](backend/local_models).
- **Workspaces and roles** — admins manage the shared documents and invite people with a link. Users ask questions, and can upload if an admin allows it. Chats stay private, even from admins.
- **Document API** — a company's own systems add, update, and delete documents with an API key, see [Document API](docs/api.md).
- **Multi-tenant security** — Postgres Row-Level Security keeps each workspace's documents and each person's chats apart. [Tests](backend/tests/db) run on every push and try to break each rule.
- **Observability** — every LLM and retrieval call traced in LangSmith.

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | React, TypeScript, Tailwind, Vite |
| Backend | Python, FastAPI |
| Database | Supabase (Postgres + pgvector + Auth + Storage) |
| AI Models | OpenAI (embeddings, document labels), OpenRouter (cloud chat), Ollama (optional [local models](backend/local_models) for chat, search, and labels) |
| Observability | LangSmith |

## How It Works

```mermaid
flowchart LR
  subgraph Browser
    UI[React app]
  end
  subgraph Backend[FastAPI backend]
    Ingest[Parse, chunk, label, embed]
    Chat[Chat loop with search tool]
    Rerank[Rerank 20 to 5]
  end
  subgraph Supabase
    DB[(Postgres + pgvector<br/>Row-Level Security)]
    Files[(File storage)]
  end
  UI -- upload --> Ingest
  Systems[Company systems] -- document API --> Ingest
  Ingest --> Files
  Ingest --> DB
  DB -- live status --> UI
  UI -- question --> Chat
  Chat -- search --> DB
  DB -- candidates --> Rerank
  Rerank -- numbered passages --> Chat
  Chat -- streamed, cited answer --> UI
  Ingest -.-> OpenAI
  Rerank -.-> OpenAI
  Chat -.-> OpenRouter
```

1. **Ingest** — documents are split into overlapping chunks, embedded, and stored in pgvector.
2. **Retrieve** — the user's query is embedded and matched against chunks by cosine similarity, then a small model reranks the 20 closest and keeps the best 5. Local chat models get the 10 closest passages without reranking.
3. **Generate** — retrieved passages are fed to the LLM, which answers and cites its sources.

## Getting Started

**Prerequisites:** Python 3.11+, a current Node.js LTS release, a [Supabase](https://supabase.com) project, and API keys for OpenAI (embeddings) and OpenRouter (chat). LangSmith is optional.

**1. Database**

In the Supabase SQL editor, run every file in [`backend/app/db/migrations/`](backend/app/db/migrations) in numeric order, starting with `001_threads.sql`. This creates the tables, security policies, vector search function, and private storage bucket.

For links in confirmation and password reset emails, open **Authentication → URL Configuration** in Supabase. Set the Site URL to the app's address, such as `http://localhost:5173`, and add `http://localhost:5173/reset-password` to the redirect URLs.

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

You are the admin of your own workspace. To share it, open **Members**, create an invitation link, and send it to the person yourself; the app does not email it. The link works once, for 7 days, and only for the email address you entered.

| | Admin | User |
|---|---|---|
| Ask questions, open and download documents | Yes | Yes |
| Upload documents, and change or delete their own | Yes | If an admin allows it |
| Change or delete anyone's documents | Yes | No |
| Invite and remove people, change roles and settings | Yes | No |

Each person belongs to one workspace. An account that already has its own documents or chats cannot join another one. Documents stay in the library when the person who uploaded them leaves.

To upload documents from another system, see the [document API](docs/api.md). To run the app with Docker, on your own server or with local models only, see [self-hosting](docs/self-hosting.md).

## Tests

```bash
cd backend && source venv/bin/activate && pytest
```

The tests of the database rules need a Postgres server, see [backend](backend/README.md#test). GitHub runs them on every push.

## Benchmark

A draft [telecom benchmark](backend/benchmark) uses 50 questions about FCC consumer and carrier rules.

**Search.** How often the exact answer passage is in the top 5 results:

| Keyword (BM25) | Vector | Hybrid | Vector + reranking (used by the app) |
|---|---|---|---|
| 74% | 86% | 95% | **98%** |

**Answers.** Correct answers to 42 questions, by chat model. Every model also declined all 8 questions the documents cannot answer:

| Claude Sonnet 5.6 | Claude Haiku 5.5 | Gemini 3.5 Flash-Lite | GPT-6 Luna | GPT-4o mini |
|---|---|---|---|---|
| 98% | 95% | 93% | 93% | 83% |

**Fully local.** With search and answers both running on a laptop, Qwen 3.5 9B and Gemma 4 E4B each answered 34 of 42 correctly (81%) and also declined all 8. That is one short of the 35 set beforehand as the bar for recommending them, so local models are marked experimental.

These results are preliminary: the set is small, the top four models are too close to rank, answers were graded by a model, and the questions are awaiting expert review.

## Status and Roadmap

Working today: everything listed under Features.

Planned: a larger, expert-reviewed benchmark and a public demo.

## License

[MIT](LICENSE)
