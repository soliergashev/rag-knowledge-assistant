# Agentic RAG

A full-stack Retrieval-Augmented Generation app. Upload your documents and chat with an assistant that answers from them — with streaming responses and inline citations.

## Features

- **Agentic retrieval** — the LLM decides when to search your documents via tool calling, rather than retrieving blindly on every message.
- **Chat** — threaded conversations with token-by-token streaming over SSE.
- **Document ingestion** — drag-and-drop upload, background chunking + embedding, live processing status.
- **Smart re-ingestion** — content-hash deduplication and incremental updates that only re-embed changed chunks.
- **Multi-tenant security** — Postgres Row-Level Security so users only ever see their own data.
- **Observability** — every LLM and retrieval call traced in LangSmith.

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | React, TypeScript, Tailwind, shadcn/ui, Vite |
| Backend | Python, FastAPI |
| Database | Supabase (Postgres + pgvector + Auth + Storage) |
| AI Models | OpenAI (embeddings), OpenRouter (chat) |
| Observability | LangSmith |

## How It Works

1. **Ingest** — documents are split into overlapping chunks, embedded, and stored in pgvector.
2. **Retrieve** — the user's query is embedded and matched against chunks by cosine similarity (top-k).
3. **Generate** — retrieved passages are fed to the LLM, which answers and cites its sources.

## Getting Started

**Backend**
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in your keys
uvicorn app.main:app --reload
```

**Frontend**
```bash
cd frontend
npm install
npm run dev
```

Set your Supabase, OpenAI, and OpenRouter credentials in `backend/.env`.
