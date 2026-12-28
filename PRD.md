# RAG Knowledge Assistant - Product Requirements

## Purpose

Help people get reliable answers from their own documents. The assistant
searches uploaded files, answers from what it finds, and shows its sources.

The target domain is **telecom customer support and compliance**: support agents
who need fast answers from policies, manuals, and regulations, with a source
they can check.

## Interfaces

1. **Chat** (default) - threaded conversations with streamed, cited answers
2. **Documents** - manual upload, live processing status, and deletion

## Implemented

| Area | Requirement |
|------|-------------|
| Accounts | Sign-up and sign-in; users can access only their own data |
| Chat | Persistent threads, streamed responses |
| Retrieval | The model decides when to search; vector search over document chunks |
| Citations | Sources shown with each answer and saved with the message |
| Ingestion | `.md` and `.txt` up to 5 MiB, chunked and embedded in the background |
| Metadata | Summary, category, and tags per document; search can be limited to a category |
| Deduplication | Re-uploading identical content creates no new document |
| Incremental updates | Re-uploading a changed file embeds only the changed chunks |
| Observability | Model and retrieval calls can be traced in LangSmith |
| Benchmark (draft) | Reproducible keyword and vector search baselines on telecom questions |

## Planned

| Area | Requirement |
|------|-------------|
| Benchmark | Expert-reviewed questions; hybrid, reranked, and answer-quality results |
| Formats | PDF, DOCX, and HTML |
| Hybrid search | Combine keyword and vector search, then rerank |
| Structured data | Read-only text-to-SQL over public telecom datasets |
| Web search | Fallback when the documents do not contain the answer |
| Sub-agents | Isolated analysis of full documents |

## Constraints

- No LLM frameworks: direct SDK calls, with Pydantic for structured outputs
- Row-Level Security on every table
- Chat streams over Server-Sent Events; ingestion status uses Supabase Realtime
- Configuration through environment variables
- Public or synthetic data only in this repository; no customer data

## Out of Scope

Knowledge graphs, code execution, audio and video processing, fine-tuning,
billing, an admin interface, and automated data connectors.
