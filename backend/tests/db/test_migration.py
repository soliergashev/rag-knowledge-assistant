"""014 must not lose or expose anything that existed before it."""

import pytest

from .conftest import ANNA, ANNA_DOC, BEN, CARL, MIGRATIONS, VECTOR, apply

TABLES = ("documents", "document_chunks", "threads", "messages", "storage.objects")
OLD_COLUMNS = (
    "id, user_id, filename, byte_size, storage_path, status, content_hash, metadata, updated_at"
)


def visible(db, user):
    """Everything that a person can see."""
    return {
        "documents": sorted(db.as_user(user, f"select {OLD_COLUMNS} from documents"), key=str),
        "chunks": sorted(db.as_user(user, "select id, content from document_chunks"), key=str),
        "chats": sorted(db.as_user(user, "select id, title from threads"), key=str),
        "messages": sorted(db.as_user(user, "select id, content from messages"), key=str),
        "files": sorted(db.as_user(user, "select name from storage.objects")),
        "search": sorted(
            db.as_user(
                user, "select chunk_id, content from search_document_chunks(%s::vector, 20)", [VECTOR]
            ),
            key=str,
        ),
        "chat search": sorted(db.as_user(user, "select id from search_threads('secret')")),
    }


def migrate(db):
    apply(db, next(p for p in MIGRATIONS if p.name.startswith("014")))


def test_existing_accounts_see_exactly_what_they_did(legacy_db):
    counts = {t: legacy_db.run(f"select count(*) from {t}") for t in TABLES}
    before = {user: visible(legacy_db, user) for user in (ANNA, BEN, CARL)}
    assert len(before[ANNA]["search"]) == 2 and len(before[BEN]["files"]) == 1

    migrate(legacy_db)

    assert {t: legacy_db.run(f"select count(*) from {t}") for t in TABLES} == counts
    assert {user: visible(legacy_db, user) for user in (ANNA, BEN, CARL)} == before
    assert legacy_db.run(
        "select count(*) from workspace_members where role = 'admin' and workspace_id = user_id"
    ) == [(3,)]


def test_the_previous_app_version_keeps_working(legacy_db):
    """It knows nothing about workspaces, and sends the same requests as before."""
    migrate(legacy_db)
    new = "00000000-0000-0000-0000-0000000000aa"
    path = f"{ANNA}/{new}/new.txt"
    user = legacy_db.as_user
    assert user(ANNA, "insert into storage.objects (bucket_id, name) values ('documents', %s)", [path]) == 1
    assert user(
        ANNA,
        "insert into documents (id, user_id, filename, byte_size, storage_path, status,"
        " chunk_count, content_hash) values (%s, %s, 'new.txt', 1, %s, 'pending', 0, 'x')"
        " returning id::text",
        [new, ANNA, path],
    ) == [(new,)]
    assert user(
        ANNA,
        "insert into document_chunks (document_id, user_id, chunk_index, content, embedding)"
        " values (%s, %s, 0, 'new text', %s)",
        [new, ANNA, VECTOR],
    ) == 1
    assert user(
        ANNA,
        "update documents set byte_size = 2, status = 'ready', error = null, chunk_count = 1,"
        " content_hash = 'y', metadata = '{}', embedding_model = 'text-embedding-3-small'"
        " where id = %s",
        [new],
    ) == 1
    assert len(user(ANNA, "select * from search_document_chunks(%s::vector, 20)", [VECTOR])) == 3
    assert user(ANNA, "delete from document_chunks where document_id = %s", [new]) == 1
    assert user(ANNA, "delete from storage.objects where name = %s", [path]) == 1
    assert user(ANNA, "delete from documents where id = %s", [new]) == 1

    [(chat,)] = user(ANNA, "insert into threads (user_id, title) values (%s, 'n') returning id", [ANNA])
    assert user(
        ANNA, "insert into messages (thread_id, role, content) values (%s, 'user', 'hi')", [chat]
    ) == 1
    assert user(ANNA, "update threads set title = 'renamed' where id = %s", [chat]) == 1
    assert user(ANNA, "delete from threads where id = %s", [chat]) == 1


def test_a_failed_migration_changes_nothing(legacy_db):
    import psycopg

    # A file outside its owner's folder, which the migration cannot accept.
    legacy_db.run("update documents set storage_path = 'elsewhere/x' where id = %s", [ANNA_DOC])
    with pytest.raises(psycopg.errors.CheckViolation):
        migrate(legacy_db)
    legacy_db.run("rollback")
    assert legacy_db.run("select to_regclass('public.workspaces')") == [(None,)]
    assert len(visible(legacy_db, ANNA)["documents"]) == 2
