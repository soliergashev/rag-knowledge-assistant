# Backend — RAG Masterclass M1

FastAPI backend that fronts OpenAI's Responses API (with managed conversations
and `file_search`) and a Supabase Postgres for thread metadata + auth.

## Setup

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # then fill in real values
```

### Apply the database migration

In the Supabase dashboard SQL editor, paste and run
`app/db/migrations/001_threads.sql`.

### Seed the vector store (one-time)

```bash
source venv/bin/activate
python -m scripts.seed_vector_store
# paste the printed VECTOR_STORE_ID into backend/.env
```

## Run

```bash
source venv/bin/activate
uvicorn app.main:app --reload
# http://localhost:8000/health → {"status":"ok"}
```

## Test

```bash
source venv/bin/activate
pytest
```
