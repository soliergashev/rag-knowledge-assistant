# Backend

FastAPI service for chat, document ingestion, and retrieval. Chat runs through
OpenRouter, embeddings through OpenAI, and data lives in Supabase (Postgres,
pgvector, Storage).

See the [root README](../README.md#getting-started) for full setup, including
database migrations and environment variables.

## Layout

| Path | Purpose |
|------|---------|
| `app/routers/` | HTTP endpoints: threads, messages, chat (SSE), documents, health |
| `app/services/` | Chat tool loop, ingestion, retrieval, embeddings, hashing |
| `app/auth/` | Supabase JWT verification |
| `app/db/migrations/` | SQL migrations, applied in numeric order |
| `scripts/` | One-off backfills for data created before the hash columns existed |
| `tests/` | Unit tests; no network access or real keys needed |

## Run

```bash
source venv/bin/activate
uvicorn app.main:app --reload
# http://localhost:8000/health → {"status":"ok"}
# http://localhost:8000/docs   → interactive API docs
```

## Test

```bash
source venv/bin/activate
pytest
```
