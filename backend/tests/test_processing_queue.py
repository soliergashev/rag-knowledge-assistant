"""The workers. What the database guarantees is tested in tests/db/test_queue.py."""

import threading
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.services import processing_queue
from app.services.processing_queue import ClaimLost, Job, Workers


class Queue:
    """Stands in for Supabase: hands out documents and records calls."""

    def __init__(self, documents=0, void=()):
        self.waiting = [str(uuid4()) for _ in range(documents)]
        self.calls, self.void, self.down = [], void, False

    def rpc(self, name, params):
        if self.down:
            raise ConnectionError("unreachable")
        self.calls.append((name, params))
        data = name not in self.void
        if name == "claim_document":
            data = [
                {"document_id": self.waiting.pop(0), "workspace_id": str(uuid4()),
                 "storage_path": "w/d/a.txt", "embedding_model": "m", "claim_id": str(uuid4())}
            ] if self.waiting else []  # fmt: skip
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=data))

    def named(self, name):
        return [p for n, p in self.calls if n == name]


def until(condition):
    deadline = time.monotonic() + 3
    while not condition():
        assert time.monotonic() < deadline, "took too long"
        time.sleep(0.005)


@pytest.fixture
def run(monkeypatch):
    started = []

    def start(queue, process, count=1):
        monkeypatch.setattr(processing_queue, "get_service_supabase", lambda: queue)
        workers = Workers(process, count)
        started.append(workers)
        workers.start()
        return workers

    yield start
    for workers in started:
        workers.stop()


def test_at_most_the_set_number_run_at_once_and_all_finish(run):
    running, most, lock = 0, 0, threading.Lock()

    def process(job):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.01)
        with lock:
            running -= 1
        job.finish()

    queue = Queue(12)
    run(queue, process, count=3)
    until(lambda: len(queue.named("finish_document")) == 12)
    assert most == 3


def test_an_upload_wakes_an_idle_worker(run):
    queue = Queue()
    workers = run(queue, lambda job: job.finish())
    until(lambda: queue.calls)
    time.sleep(0.05)
    queue.waiting.append(str(uuid4()))
    workers.wake()
    until(lambda: queue.named("finish_document"))


def test_a_failure_is_recorded_and_the_worker_goes_on(run):
    def process(job):
        if not queue.named("finish_document"):
            raise ValueError("no text in this file")
        job.finish()

    queue = Queue(2)
    run(queue, process)
    until(lambda: len(queue.named("finish_document")) == 2)
    assert [c["problem"] for c in queue.named("finish_document")] == ["no text in this file", None]


def test_a_void_claim_stops_the_work_without_marking_a_failure(run):
    def process(job):
        job.save_labels({})
        pytest.fail("went on")

    queue = Queue(1, void=("save_document_labels",))
    run(queue, process)
    until(lambda: len(queue.named("claim_document")) >= 2)
    assert queue.named("finish_document") == []


def test_stopping_hands_the_document_back(run):
    begun, end = threading.Event(), threading.Event()

    def process(_):
        begun.set()
        end.wait(3)

    queue = Queue(2)
    workers = run(queue, process)
    begun.wait(3)
    workers.stop()
    [released] = queue.named("release_document")
    assert released["claim"] and len(queue.waiting) == 1
    end.set()
    time.sleep(0.05)
    assert len(queue.waiting) == 1, "no new work after stopping"


def test_a_long_document_stays_claimed(run, monkeypatch):
    monkeypatch.setattr(processing_queue, "_HEARTBEAT_SECONDS", 0.01)

    def process(job):
        until(lambda: len(queue.named("renew_claim")) >= 3)
        job.finish()

    queue = Queue(1)
    run(queue, process)
    until(lambda: queue.named("finish_document"))
    time.sleep(0.05)
    beats = len(queue.named("renew_claim"))
    time.sleep(0.05)
    assert len(queue.named("renew_claim")) == beats, "stops when finished"


def test_an_unreachable_database_is_logged_once_and_retried(run, monkeypatch, caplog):
    monkeypatch.setattr(processing_queue, "_IDLE_SECONDS", 0.01)
    queue = Queue(1)
    queue.down = True
    run(queue, lambda job: job.finish())
    time.sleep(0.1)
    assert sum("cannot read the processing queue" in r.message for r in caplog.records) == 1
    queue.down = False
    until(lambda: queue.named("finish_document"))


def test_passages_are_sent_in_parts_and_only_the_first_replaces():
    queue = Queue(1)
    job = processing_queue.claim_job(queue)
    job.replace_chunks("m", [{"chunk_index": i} for i in range(450)])
    parts = queue.named("save_document_chunks")
    assert [(p["is_first"], len(p["chunks"])) for p in parts] == [(True, 200), (False, 200), (False, 50)]
    lost = Job(Queue(void=("save_document_chunks",)), job._row.model_dump())
    with pytest.raises(ClaimLost):
        lost.replace_chunks("m", [{}])
