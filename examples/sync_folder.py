"""Keeps the document library the same as a folder, through the document API.

    pip install httpx
    export RAG_URL=https://assistant.example.com RAG_KEY=rka_...
    python sync_folder.py ./policies

Run it as often as you like: files that did not change are left alone. Folders inside
the folder are skipped. Exits with 1 if any file could not be added.

With --delete, documents that are not in the folder are deleted from the library. That
includes documents people uploaded in the app, so use it only if the folder has them all.
"""

import argparse
import os
import sys
import time
import unicodedata
from pathlib import Path

import httpx

TYPES = {".pdf", ".docx", ".html", ".htm", ".md", ".txt"}


def call(client: httpx.Client, method: str, url: str, **options) -> httpx.Response:
    """Waits and repeats the request when the limit per minute is reached."""
    while True:
        response = client.request(method, url, **options)
        if response.status_code != 429:
            return response
        time.sleep(int(response.headers["Retry-After"]))


def problem(response: httpx.Response) -> str:
    try:
        return response.json()["error"]["message"]
    except (ValueError, KeyError):
        return f"HTTP {response.status_code}"


def list_documents(client: httpx.Client) -> list[dict]:
    documents, cursor = [], None
    while True:
        response = call(client, "GET", "documents", params={"cursor": cursor} if cursor else {})
        if response.is_error:
            sys.exit(problem(response))
        page = response.json()
        documents += page["documents"]
        cursor = page["next_cursor"]
        if cursor is None:
            return documents


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--delete", action="store_true", help="delete documents not in the folder")
    args = parser.parse_args()

    files = sorted(p for p in args.folder.iterdir() if p.is_file() and p.suffix.lower() in TYPES)
    if not files:
        # Also protects the library if the folder is missing or was not mounted.
        sys.exit(f"No documents in {args.folder}")

    client = httpx.Client(
        base_url=os.environ["RAG_URL"].rstrip("/") + "/api/v1/",
        headers={"Authorization": f"Bearer {os.environ['RAG_KEY']}"},
        timeout=60,
    )
    # Stops here if the key does not work.
    before = list_documents(client)

    if args.delete:
        # A Mac may store "é" as two characters. The API always returns one.
        names = {unicodedata.normalize("NFC", p.name) for p in files}
        for document in before:
            if document["filename"] not in names:
                response = call(client, "DELETE", f"documents/{document['id']}")
                print("problem  " if response.is_error else "deleted  ", document["filename"])

    failed, waiting = 0, set()
    for path in files:
        response = call(client, "POST", "documents", files={"file": (path.name, path.read_bytes())})
        if response.is_error:
            failed += 1
            print("problem  ", path.name, "-", problem(response))
            continue
        document = response.json()
        print(f"{document['result']:9}", path.name)
        waiting.add(document["id"])

    while waiting:
        documents = [d for d in list_documents(client) if d["id"] in waiting]
        for document in documents:
            if document["status"] == "failed":
                failed += 1
                print("problem  ", document["filename"], "-", document["error"])
        waiting = {d["id"] for d in documents if d["status"] in ("pending", "processing")}
        if waiting:
            time.sleep(5)

    print(f"done, {failed} problems")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
