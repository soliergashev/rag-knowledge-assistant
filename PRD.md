# RAG Knowledge Assistant - Product Requirements

## Purpose

Help teams get reliable answers from their own documents. The assistant
searches uploaded files, answers from what it finds, and shows its sources.

The target domain is **telecom customer support and compliance**: support agents
who need fast answers from policies, manuals, and regulations, with a source
they can check.

## Interfaces

1. **Chat** (default) - threaded conversations with streamed, cited answers
2. **Documents** - upload by hand or through the document API, live processing status, and deletion
3. **Members** (admins) - people, roles, invitations, and the upload permission

## Implemented

| Area | Requirement |
|------|-------------|
| Accounts | Sign-up, sign-in, and password reset |
| Workspaces | A shared document library per workspace; one workspace per person; documents stay when their uploader leaves |
| Roles | Admins manage documents and people; users chat, and manage their own uploads if an admin allows uploads |
| Invitations | Single-use links for one email address that expire after 7 days; new accounts can be limited to invited people |
| Privacy | Chats are visible only to their owner, and only while they are a member |
| Chat | Persistent threads, streamed responses |
| Retrieval | The model decides when to search; vector search over document chunks, reranked by a small model |
| Citations | Sources shown with each answer and saved with the message |
| Ingestion | PDF, DOCX, HTML, Markdown, and text up to 5 MiB, chunked and embedded in the background |
| Processing queue | Uploads survive a restart, a newer upload always wins, and workspaces take turns |
| Metadata | Summary, category, and tags per document; search can be limited to a category |
| Deduplication | Re-uploading identical content creates no new document |
| Incremental updates | Re-uploading a changed file embeds only the changed chunks |
| Observability | Model and retrieval calls can be traced in LangSmith |
| Benchmark (draft) | Reproducible results for keyword, vector, hybrid, and reranked search |

## Planned

| Area | Requirement |
|------|-------------|
| Benchmark | Larger, expert-reviewed question set; answer-quality results |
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
billing, and automated data connectors.
