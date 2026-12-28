"""The processing queue: nothing is lost, done twice, or overwritten by an old worker."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from .conftest import (
    ANNA, ANNA_DOC, BEN, BEN_DOC, MIA, MIA_DOC, MIGRATIONS, VECTOR, apply, uid,
)


def worker(db, query, params=()):
    return db.as_user(None, query, params, role="service_role")


def claim(db):
    rows = worker(db, "select document_id::text, claim_id::text from claim_document()")
    return rows[0] if rows else None


def call(db, function, *args):
    marks = ", ".join(["%s"] * len(args))
    return worker(db, f"select {function}({marks})", args)[0][0]


def queue(db, *docs):
    for doc in docs:
        db.run("update documents set status = 'pending' where id = %s", [doc])


def status(db, doc):
    return db.run("select status::text, error from documents where id = %s", [doc])[0]


def go_silent(db, doc):
    db.run("update document_jobs set heartbeat_at = now() - interval '3 minutes' where document_id = %s", [doc])


def chunk(index, text):
    return {"chunk_index": index, "content": text, "content_hash": text, "embedding": json.loads(VECTOR), "page_start": 1, "page_end": 2}


def save(db, doc, token, first, *chunks):
    return call(db, "save_document_chunks", doc, token, first, "a-model", json.dumps(chunks))


def contents(db, doc):
    return [r[0] for r in db.run("select content from document_chunks where document_id = %s order by chunk_index", [doc])]


def test_a_document_from_start_to_finish(db):
    assert claim(db) is None
    queue(db, ANNA_DOC)
    doc, token = claim(db)
    assert doc == ANNA_DOC and status(db, doc)[0] == "chunking"
    assert claim(db) is None
    assert call(db, "save_document_labels", doc, token, '{"category": "policy"}')
    assert status(db, doc)[0] == "embedding"
    assert contents(db, doc) == ["text of refunds.txt"], "searchable until the new text is there"
    assert save(db, doc, token, True, chunk(0, "one"), chunk(1, "two"))
    assert save(db, doc, token, False, chunk(2, "three"))
    assert call(db, "finish_document", doc, token)
    assert contents(db, doc) == ["one", "two", "three"]
    assert db.run(
        "select status::text, chunk_count, embedding_model, metadata->>'category' from documents where id = %s", [doc]
    ) == [("ready", 3, "a-model", "policy")]
    assert db.run("select distinct workspace_id::text, user_id::text, page_end from document_chunks where document_id = %s", [doc]) == [(ANNA, ANNA, 2)]
    assert db.run("select count(*) from document_jobs") == [(0,)]


def test_many_workers_never_share_a_document(db):
    docs = [uid(100 + i) for i in range(20)]
    for i, doc in enumerate(docs):
        db.run(
            "insert into documents (id, user_id, workspace_id, filename, byte_size, storage_path)"
            " values (%s, %s, %s, %s, 1, %s)",
            [doc, BEN, BEN, f"{i}.txt", f"{BEN}/{doc}/{i}.txt"],
        )
    connections = [db.connect(None, "service_role") for _ in range(5)]

    def drain(conn):
        found = []
        while row := conn.execute("select document_id::text from claim_document()").fetchone():
            found.append(row[0])
        return found

    with ThreadPoolExecutor(5) as pool:
        claimed = [doc for found in pool.map(drain, connections) for doc in found]
    assert sorted(claimed) == docs


def test_a_claim_in_progress_is_skipped_and_not_waited_for(db):
    queue(db, ANNA_DOC, BEN_DOC)
    first = db.connect(None, "service_role")
    with first.transaction():
        one = first.execute("select document_id::text from claim_document()").fetchone()[0]
        second = db.connect(None, "service_role")
        second.execute("set statement_timeout = '2s'")
        two = second.execute("select document_id::text from claim_document()").fetchone()[0]
    assert {one, two} == {ANNA_DOC, BEN_DOC}


def test_work_of_a_crashed_worker_is_taken_over(db):
    queue(db, ANNA_DOC)
    doc, old = claim(db)
    assert call(db, "renew_claim", doc, old)
    go_silent(db, doc)
    assert claim(db)[0] == doc
    # The first worker was only slow, and comes back.
    assert not call(db, "renew_claim", doc, old)
    assert not save(db, doc, old, True, chunk(0, "old"))
    assert not call(db, "save_document_labels", doc, old, "{}")
    assert not call(db, "finish_document", doc, old, "too late")
    assert not call(db, "release_document", doc, old)
    assert status(db, doc) == ("chunking", None) and contents(db, doc) == ["text of refunds.txt"]


def test_a_document_that_crashes_every_worker_fails(db):
    queue(db, ANNA_DOC)
    for _ in range(3):
        assert claim(db)[0] == ANNA_DOC
        go_silent(db, ANNA_DOC)
    assert claim(db) is None
    state, error = status(db, ANNA_DOC)
    assert state == "failed" and "interrupted" in error
    queue(db, ANNA_DOC)
    assert claim(db)[0] == ANNA_DOC, "trying again starts from zero"


def test_an_upload_during_processing_wins(db):
    queue(db, ANNA_DOC)
    doc, old = claim(db)
    assert save(db, doc, old, True, chunk(0, "old"))
    # What the app sends when a changed file is uploaded.
    assert db.as_user(
        ANNA,
        "update documents set byte_size = 5, content_hash = 'new', status = 'pending', error = null where id = %s",
        [doc],
    ) == 1
    assert not save(db, doc, old, False, chunk(1, "old"))
    assert not call(db, "finish_document", doc, old)
    assert status(db, doc)[0] == "pending"
    again, new = claim(db)
    assert again == doc and save(db, doc, new, True, chunk(0, "new")) and call(db, "finish_document", doc, new)
    assert contents(db, doc) == ["new"]


def test_an_upload_waits_for_a_running_write_without_a_deadlock(db):
    queue(db, ANNA_DOC)
    doc, token = claim(db)
    conn, done = db.connect(None, "service_role"), []

    def upload():
        done.append(db.as_user(ANNA, "update documents set status = 'pending' where id = %s", [doc]))

    with conn.transaction():
        conn.execute("select save_document_chunks(%s, %s, true, 'm', %s)", [doc, token, json.dumps([chunk(0, "old")])])
        thread = threading.Thread(target=upload)
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
        assert conn.execute("select finish_document(%s, %s)", [doc, token]).fetchone()[0]
    thread.join(5)
    assert done == [1] and status(db, doc)[0] == "pending" and claim(db)[0] == doc


def test_a_worker_waits_for_a_running_upload_without_a_deadlock(db):
    queue(db, ANNA_DOC)
    doc, token = claim(db)
    upload, result = db.connect(ANNA), []
    with upload.transaction():
        upload.execute("update documents set byte_size = 5 where id = %s", [doc])
        thread = threading.Thread(
            target=lambda: result.append(call(db, "finish_document", doc, token))
        )
        thread.start()
        thread.join(0.3)
        assert thread.is_alive()
        # Reaches for the job, which the waiting worker must not hold already.
        upload.execute("update documents set status = 'pending' where id = %s", [doc])
    thread.join(5)
    assert result == [False] and status(db, doc)[0] == "pending"


def test_workspaces_take_turns(db):
    queue(db, ANNA_DOC, uid(12), MIA_DOC, BEN_DOC)
    db.run("update document_jobs set queued_at = now() + interval '1 hour' where document_id = %s", [BEN_DOC])
    assert claim(db)[0] in (ANNA_DOC, uid(12), MIA_DOC)
    assert claim(db)[0] == BEN_DOC


def test_failing_and_releasing(db):
    queue(db, ANNA_DOC)
    doc, token = claim(db)
    assert call(db, "finish_document", doc, token, "x" * 900)
    assert status(db, doc) == ("failed", "x" * 500)
    queue(db, doc)
    doc, token = claim(db)
    assert call(db, "release_document", doc, token) and status(db, doc)[0] == "pending"
    assert claim(db)[0] == doc


def test_a_deleted_document_ends_its_job(db):
    queue(db, ANNA_DOC)
    doc, token = claim(db)
    assert db.as_user(ANNA, "delete from documents where id = %s", [doc]) == 1
    assert not save(db, doc, token, True, chunk(0, "x")) and not call(db, "finish_document", doc, token)
    assert db.run("select count(*) from document_jobs") == [(0,)]


def test_only_the_backend_reaches_the_queue(db):
    queue(db, ANNA_DOC)
    doc, token = claim(db)
    statements = [
        "select * from document_jobs", "delete from document_jobs", "select * from claim_document()",
        f"select renew_claim('{doc}', '{token}')", f"select lock_claim('{doc}', '{token}')",
        f"select save_document_labels('{doc}', '{token}', '{{}}')",
        f"select save_document_chunks('{doc}', '{token}', true, 'm', '[]')",
        f"select finish_document('{doc}', '{token}')", f"select release_document('{doc}', '{token}')",
    ]  # fmt: skip
    for who, role in ((ANNA, "authenticated"), (MIA, "authenticated"), (None, "anon")):
        for statement in statements:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                db.as_user(who, statement, role=role)


def test_the_queue_functions_are_closed_to_everyone_else(db):
    names = ["queue_document", "claim_document", "renew_claim", "lock_claim",
             "save_document_labels", "save_document_chunks", "finish_document", "release_document"]  # fmt: skip
    assert db.run(
        "select count(*), bool_or(has_function_privilege('anon', oid, 'execute')"
        " or has_function_privilege('authenticated', oid, 'execute'))"
        " from pg_proc where proname = any(%s)",
        [names],
    ) == [(len(names), False)]


def test_the_migration_queues_unfinished_documents(legacy_db):
    legacy_db.run("update documents set status = 'embedding' where id = %s", [BEN_DOC])
    for path in MIGRATIONS:
        if path.name[:3] in ("014", "015"):
            apply(legacy_db, path)
    assert legacy_db.run("select document_id::text from document_jobs") == [(BEN_DOC,)]


def test_the_previous_app_version_keeps_working(db):
    """It processes documents itself, as the signed-in user, and leaves no jobs behind."""
    for state in ("pending", "chunking", "embedding", "ready"):
        assert db.as_user(ANNA, "update documents set status = %s where id = %s", [state, ANNA_DOC]) == 1
    assert db.run("select count(*) from document_jobs") == [(0,)]
