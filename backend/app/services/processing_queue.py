"""Processes uploaded documents in the background, a few at a time.

The queue is in the database (migration 015): saving a document as 'pending' adds it.
A worker claims a document and presents the claim with every write. If the worker
stops, its claim expires and another worker starts the document again. If the file is
replaced meanwhile, the claim is void and the outdated work is dropped.

Workers are not signed in as a user, so this module skips the access rules. It only
touches the document that a claim is for.
"""

import logging
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from uuid import UUID

from pydantic import BaseModel
from supabase import Client

from app.config import get_settings
from app.db.supabase_client import get_service_supabase
from app.services.storage_service import download_file

logger = logging.getLogger(__name__)

# How long an idle worker waits before it looks again. An upload wakes it at once.
_IDLE_SECONDS = 10
# The database gives a document to another worker after 2 minutes without a sign of life.
_HEARTBEAT_SECONDS = 30
_ROWS_PER_REQUEST = 200


class ClaimLost(Exception):
    """The file was replaced or deleted, or another worker has taken over."""


class Job:
    """One claimed document. Every write fails with ClaimLost if the claim is void."""

    class _Row(BaseModel):
        document_id: UUID
        workspace_id: UUID
        storage_path: str
        embedding_model: str
        claim_id: UUID

    def __init__(self, sb: Client, row: dict) -> None:
        self._sb, self._row = sb, self._Row(**row)
        self.document_id = self._row.document_id
        self.storage_path = self._row.storage_path
        self.embedding_model = self._row.embedding_model

    def _call(self, function: str, **params) -> bool:
        claim = {"target": str(self.document_id), "claim": str(self._row.claim_id)}
        return bool(self._sb.rpc(function, {**claim, **params}).execute().data)

    def _write(self, function: str, **params) -> None:
        if not self._call(function, **params):
            raise ClaimLost

    def download(self) -> bytes:
        rows = (
            self._sb.table("documents")
            .select("content_hash")
            .eq("id", str(self.document_id))
            .execute()
            .data
        )
        if not rows:
            raise ClaimLost
        return download_file(self._sb, self.storage_path, rows[0]["content_hash"])

    def stored_vectors(self) -> dict[str, str]:
        """The vectors of the passages stored now, by content hash."""
        vectors: dict[str, str] = {}
        start = 0
        while True:
            rows = (
                self._sb.table("document_chunks")
                .select("content_hash, embedding")
                .eq("document_id", str(self.document_id))
                .order("chunk_index")
                .range(start, start + _ROWS_PER_REQUEST - 1)
                .execute()
                .data
            )
            if not rows:
                return vectors
            vectors |= {r["content_hash"]: r["embedding"] for r in rows if r["content_hash"]}
            start += len(rows)

    def save_labels(self, labels: dict) -> None:
        self._write("save_document_labels", labels=labels)

    def replace_chunks(self, model: str, chunks: list[dict]) -> None:
        for i in range(0, len(chunks), _ROWS_PER_REQUEST):
            part = chunks[i : i + _ROWS_PER_REQUEST]
            self._write("save_document_chunks", is_first=i == 0, model=model, chunks=part)

    def finish(self, problem: str | None = None) -> None:
        self._write("finish_document", problem=problem)

    def release(self) -> None:
        self._call("release_document")

    @contextmanager
    def kept_alive(self) -> Iterator[None]:
        done = threading.Event()

        def beat() -> None:
            while not done.wait(_HEARTBEAT_SECONDS):
                try:
                    if not self._call("renew_claim"):
                        return
                except Exception:
                    logger.warning("could not renew the claim on %s", self.document_id)

        thread = threading.Thread(target=beat, daemon=True)
        thread.start()
        try:
            yield
        finally:
            done.set()


def claim_job(sb: Client) -> Job | None:
    rows = sb.rpc("claim_document", {}).execute().data
    return Job(sb, rows[0]) if rows else None


class Workers:
    def __init__(self, process: Callable[[Job], None], count: int) -> None:
        self._process, self._count = process, count
        self._stopping = threading.Event()
        self._wake = threading.Event()
        self._active: dict[int, Job] = {}

    def start(self) -> None:
        for number in range(self._count):
            # Daemon threads: a long document must not keep the backend from stopping.
            threading.Thread(
                target=self._run, args=(number,), name=f"documents-{number}", daemon=True
            ).start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        """Hands unfinished documents back, so that they continue right after a restart."""
        self._stopping.set()
        self._wake.set()
        for job in list(self._active.values()):
            try:
                job.release()
            except Exception:
                logger.warning("could not hand back %s; it continues later", job.document_id)

    def _run(self, number: int) -> None:
        sb, last_error = None, None
        while not self._stopping.is_set():
            self._wake.clear()
            try:
                sb = sb or get_service_supabase()
                job = claim_job(sb)
                last_error = None
            except Exception as e:
                sb, job = None, None
                # Once, and not every few seconds while Supabase is unreachable.
                if str(e) != last_error:
                    last_error = str(e)
                    logger.error("cannot read the processing queue (is migration 015 applied?): %s", e)
            if job is None:
                self._wake.wait(_IDLE_SECONDS)
                continue
            self._active[number] = job
            try:
                if self._stopping.is_set():
                    job.release()
                else:
                    self._work(job)
            except Exception:
                # The claim expires, and the document is tried again.
                logger.exception("lost contact while processing %s", job.document_id)
                sb = None
            finally:
                del self._active[number]

    def _work(self, job: Job) -> None:
        with job.kept_alive():
            try:
                try:
                    self._process(job)
                except ClaimLost:
                    raise
                except Exception as e:
                    logger.exception("processing failed for %s", job.document_id)
                    job.finish(str(e) or type(e).__name__)
            except ClaimLost:
                logger.info("dropped outdated work on %s", job.document_id)


_workers: Workers | None = None


def start_workers(process: Callable[[Job], None]) -> None:
    global _workers
    _workers = Workers(process, get_settings().INGESTION_WORKERS)
    _workers.start()


def stop_workers() -> None:
    if _workers:
        _workers.stop()


def wake_workers() -> None:
    """Call after saving a document as 'pending', to start on it without delay."""
    if _workers:
        _workers.wake()
