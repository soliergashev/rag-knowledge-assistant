# Document API

Lets your own systems keep the document library up to date. People then ask about the
documents in the chat, as if someone had uploaded them in the app.

The API manages documents only. It cannot ask questions, read chats, or manage people.

## First upload

1. In the app, an admin opens **Members → API keys** and creates a key. It is shown once.
2. Set the address of the app and the key:
   ```bash
   export RAG_URL=http://localhost:8080
   export RAG_KEY=rka_...
   ```
   Port 8080 is the Docker version. In development, use the backend: `http://localhost:8000`.
3. Create a file and upload it:
   ```bash
   echo "The Comet plan costs 47 dollars per month." > comet_plan.txt
   curl -H "Authorization: Bearer $RAG_KEY" -F "file=@comet_plan.txt" "$RAG_URL/api/v1/documents"
   ```

```json
{
  "id": "0b7e1c1e-5a0c-4c55-9a43-0d8f6a3f7f0e",
  "filename": "comet_plan.txt",
  "status": "pending",
  "error": null,
  "category": null,
  "passages": 0,
  "byte_size": 43,
  "created_at": "2026-12-28T10:00:00Z",
  "updated_at": "2026-12-28T10:00:00Z",
  "result": "created"
}
```

The document is processed after the response. When its status is `ready`, ask in the chat
"How much does the Comet plan cost?"

## Calls

| Call | Result |
|---|---|
| `POST /api/v1/documents` | Adds or updates a document. Returns 202 and the document with a `result` |
| `GET /api/v1/documents` | Up to 100 documents. Pass `next_cursor` as `?cursor=` for the next page, until it is null. `?status=` returns only one status |
| `GET /api/v1/documents/{id}` | One document |
| `DELETE /api/v1/documents/{id}` | Deletes it, and returns 204 |

```bash
curl -H "Authorization: Bearer $RAG_KEY" "$RAG_URL/api/v1/documents?status=failed"
```

The running app has a reference page with every field at `/api/v1/docs`.

### Status

| `status` | Meaning |
|---|---|
| `pending` | Waiting to be processed |
| `processing` | Being processed |
| `ready` | The chat can use it |
| `failed` | See `error`. Uploading the same file again retries it |

While an updated document is processed, the chat keeps using its previous text.

### What an upload does

The **file name** identifies a document within the workspace.

| You send | `result` |
|---|---|
| A new name | `created` |
| The same name with new content | `updated`. The document keeps its `id` |
| The same name with the same content | `unchanged`, so repeating a call is safe |
| Content that is already stored under another name | Error 409, and nothing is stored |

Send the name without a folder. Two files named `prices.pdf` from different folders would
be the same document, so rename one of them.

## Errors

Every error has the same format. Use the `code` in a program; the message can change.

```json
{"error": {"code": "not_found", "message": "There is no document with this id."}}
```

| HTTP | `code` | Reason |
|---|---|---|
| 400 | `invalid_file` | Wrong type, empty, too large, or an unusable name |
| 401 | `invalid_key` | The key is missing, wrong, expired or revoked |
| 403 | `limit_reached` | The workspace has the most documents it can have. Updates still work |
| 404 | `not_found` | No such document in this workspace |
| 409 | `conflict` | The content exists under another name, or the document was changed at the same time |
| 422 | `invalid_request` | A field or parameter is missing or wrong |
| 429 | `rate_limited` | Too many requests. Wait for the seconds in the `Retry-After` header |
| 500 | `internal_error` | A problem in the app. Try again later |

A file over 6 MB can be refused before it reaches the app, with a 413 that is not JSON.

## Limits

| | Default | Setting in `backend/.env` |
|---|---|---|
| File size | 5 MiB | `MAX_UPLOAD_BYTES` |
| Requests per minute, for each key | 60 | `API_REQUESTS_PER_MINUTE` |
| Documents in a workspace | 1,000 | `MAX_DOCUMENTS_PER_WORKSPACE` |
| Working keys in a workspace | 20 | |

Files can be PDF, Word (`.docx`), HTML, Markdown or text. Requests are counted by each
running backend, so with two backends a key can send twice as many. The document limit
applies to the API, not to uploads in the app.

## Python

```python
import os
import time

import httpx

api = httpx.Client(
    base_url=os.environ["RAG_URL"] + "/api/v1/",
    headers={"Authorization": f"Bearer {os.environ['RAG_KEY']}"},
    timeout=60,
)

with open("comet_plan.txt", "rb") as file:
    response = api.post("documents", files={"file": file})
response.raise_for_status()
document = response.json()

while document["status"] in ("pending", "processing"):
    time.sleep(2)
    document = api.get(f"documents/{document['id']}").json()
print(document["status"], document["error"] or "")
```

## Keep a folder in sync

[`examples/sync_folder.py`](../examples/sync_folder.py) uploads every new and changed file
of a folder, and waits until all are processed. Run it by hand, or on a schedule:

```bash
pip install httpx
python examples/sync_folder.py ./policies
```

Add `--delete` to also delete documents that are not in the folder. **This includes
documents that people uploaded in the app.**

## Keep keys safe

- Anyone with a key can change and delete the workspace's documents. Store it like a
  password, never in a web page, a mobile app or a repository.
- Use one key for each system. Then you can revoke one without stopping the others.
- **Revoke** stops a key at once. To replace a key, create the new one first.
- A key belongs to the workspace. It keeps working when the admin who created it leaves,
  so revoke it if they may still have it.
- Over the internet, use the API only with HTTPS.
