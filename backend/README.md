# Backend

FastAPI service for chat, document ingestion, and retrieval. Chat runs through
OpenRouter, embeddings through OpenAI, and data lives in Supabase (Postgres,
pgvector, Storage).

See the [root README](../README.md#getting-started) for full setup, including
database migrations and environment variables.

## Layout

| Path | Purpose |
|------|---------|
| `app/routers/` | HTTP endpoints: threads, messages, chat (SSE), documents, workspace, invitations, health |
| `app/services/` | Chat tool loop, ingestion, retrieval, embeddings, hashing, workspaces, and the queue that processes documents |
| `app/auth/` | Supabase JWT verification |
| `app/db/migrations/` | SQL migrations, applied in numeric order |
| `scripts/` | Backfills after a change of the chunker or search model, and `set_admin` to recover a workspace without an admin |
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

`tests/db/` runs the migrations on a real database and checks who can read and change
what. These tests run on GitHub, and are skipped locally unless you point them to a
Postgres server with pgvector on your own computer:

```bash
pip install "psycopg[binary]"
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres pytest tests/db
```
