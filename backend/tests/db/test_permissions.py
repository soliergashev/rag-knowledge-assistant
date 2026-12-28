"""What each person can and cannot do when they call the database directly."""

import psycopg
import pytest

from .conftest import (
    ANNA, ANNA_CHAT, ANNA_DOC, BEN, BEN_CHAT, BEN_DOC, CARL, MIA, MIA_CHAT, MIA_DOC, NEW, VECTOR, uid,
)

FRESH = uid(99)


def insert_document(owner, workspace, folder=None):
    folder = folder or workspace
    return (
        "insert into documents (id, user_id, workspace_id, filename, byte_size, storage_path)"
        f" values ('{FRESH}', '{owner}', '{workspace}', 'fresh.txt', 1, '{folder}/{FRESH}/fresh.txt')"
    )


def insert_chunk(doc, owner):
    return (
        "insert into document_chunks (document_id, user_id, chunk_index, content, embedding)"
        f" values ('{doc}', '{owner}', 7, 'planted', '{VECTOR}')"
    )


def insert_file(path):
    return f"insert into storage.objects (bucket_id, name) values ('documents', '{path}')"


def delete_file(doc):
    return f"delete from storage.objects where split_part(name, '/', 2) = '{doc}'"


def outcome(db, user, query, role="authenticated"):
    """'refused', or the number of rows. Any other error is a mistake in the test."""
    try:
        result = db.as_user(user, query, role=role)
    except psycopg.errors.InsufficientPrivilege:
        return "refused"
    return len(result) if isinstance(result, list) else result


# name, statement, uploads switched on, who must fail, who must succeed
CASES = [
    ("upload", lambda who: insert_document(who, ANNA), False, [MIA, BEN, NEW], [ANNA]),
    ("upload when allowed", lambda who: insert_document(who, ANNA), True, [BEN, NEW], [ANNA, MIA]),
    ("store a file", lambda who: insert_file(f"{ANNA}/{FRESH}/a.txt"), False, [MIA, BEN, NEW], [ANNA]),
    ("store a file when allowed", lambda who: insert_file(f"{ANNA}/{FRESH}/a.txt"), True, [BEN, NEW], [ANNA, MIA]),
    ("store a file in someone's document", lambda who: insert_file(f"{ANNA}/{ANNA_DOC}/a.txt"), True, [MIA, BEN], [ANNA]),
    ("change own upload", lambda who: f"update documents set status = 'pending' where id = '{MIA_DOC}'", False, [MIA, BEN, NEW], [ANNA]),
    ("change own upload when allowed", lambda who: f"update documents set status = 'pending' where id = '{MIA_DOC}'", True, [BEN], [ANNA, MIA]),
    ("change someone's document", lambda who: f"update documents set metadata = '{{}}' where id = '{ANNA_DOC}'", True, [MIA, BEN, NEW], [ANNA]),
    ("delete own upload", lambda who: f"delete from documents where id = '{MIA_DOC}'", False, [MIA, BEN], [ANNA]),
    ("delete own upload when allowed", lambda who: f"delete from documents where id = '{MIA_DOC}'", True, [BEN], [ANNA, MIA]),
    ("delete someone's document", lambda who: f"delete from documents where id = '{ANNA_DOC}'", True, [MIA, BEN, NEW], [ANNA]),
    ("plant a passage", lambda who: insert_chunk(ANNA_DOC, who), True, [MIA, BEN, NEW], [ANNA]),
    ("plant a passage in own upload", lambda who: insert_chunk(MIA_DOC, who), False, [MIA, BEN], [ANNA]),
    ("delete someone's passages", lambda who: f"delete from document_chunks where document_id = '{ANNA_DOC}'", True, [MIA, BEN], [ANNA]),
    ("delete someone's file", lambda who: delete_file(ANNA_DOC), True, [MIA, BEN, NEW], [ANNA]),
    ("delete own file", lambda who: delete_file(MIA_DOC), False, [MIA, BEN], [ANNA]),
    ("read documents", lambda who: f"select 1 from documents where id = '{ANNA_DOC}'", False, [BEN, CARL, NEW], [ANNA, MIA]),
    ("read passages", lambda who: f"select 1 from document_chunks where document_id = '{ANNA_DOC}'", False, [BEN, CARL, NEW], [ANNA, MIA]),
    ("read files", lambda who: f"select 1 from storage.objects where name like '{ANNA}/%'", False, [BEN, CARL, NEW], [ANNA, MIA]),
    ("see the workspace", lambda who: f"select 1 from workspaces where id = '{ANNA}'", False, [BEN, NEW], [ANNA, MIA]),
    ("see the members", lambda who: f"select 1 from workspace_members where workspace_id = '{ANNA}'", False, [BEN, NEW], [ANNA, MIA]),
    # Chats are private, even from admins.
    ("read a user's chat", lambda who: f"select 1 from threads where id = '{MIA_CHAT}'", False, [ANNA, BEN], [MIA]),
    ("read a user's messages", lambda who: f"select 1 from messages where thread_id = '{MIA_CHAT}'", False, [ANNA, BEN], [MIA]),
    ("write in a user's chat", lambda who: f"insert into messages (thread_id, role, content) values ('{MIA_CHAT}', 'user', 'x')", False, [ANNA, BEN], [MIA]),
    ("read an admin's chat", lambda who: f"select 1 from messages where thread_id = '{ANNA_CHAT}'", False, [MIA, BEN], [ANNA]),
    # Managing the workspace.
    ("switch uploads on", lambda who: "select set_members_can_upload(true)", False, [MIA, NEW], [ANNA]),
    ("rename", lambda who: "select rename_workspace('Mine')", False, [MIA, NEW], [ANNA]),
    ("become an admin", lambda who: f"select set_member_role('{MIA}', 'admin')", False, [MIA, NEW], [ANNA]),
    ("remove a member", lambda who: f"select remove_member('{MIA}')", False, [MIA, NEW], [ANNA]),
    ("invite", lambda who: "select create_invitation('x@example.com', 'admin', 'h')", False, [MIA, NEW], [ANNA]),
    ("revoke an invitation", lambda who: f"select revoke_invitation('{FRESH}')", False, [MIA, NEW], [ANNA]),
]


@pytest.mark.parametrize(
    "statement, uploads, blocked, allowed", [c[1:] for c in CASES], ids=[c[0] for c in CASES]
)
def test_only_the_right_people_can(db, statement, uploads, blocked, allowed):
    db.run("update workspaces set members_can_upload = %s where id = %s", [uploads, ANNA])
    # Allowed attempts are undone, so that each person starts from the same data.
    for who in blocked:
        assert outcome(db, who, statement(who)) in ("refused", 0), f"{who} was not blocked"
    for who in allowed:
        conn = db.connect(who)
        with conn.transaction(force_rollback=True):
            cur = conn.execute(statement(who))
            assert (len(cur.fetchall()) if cur.description else cur.rowcount) > 0
    assert outcome(db, None, statement(ANNA), role="anon") in ("refused", 0)


@pytest.mark.parametrize("who", [ANNA, MIA, BEN, NEW])
@pytest.mark.parametrize(
    "statement",
    [
        "insert into workspaces (name) values ('x')",
        "update workspaces set members_can_upload = true",
        "delete from workspaces",
        f"insert into workspace_members values ('{ANNA}', '{NEW}', 'admin')",
        "update workspace_members set role = 'admin'",
        "delete from workspace_members",
        f"insert into workspace_invitations (workspace_id, email, role, token_hash) values ('{ANNA}', 'x', 'admin', 'x')",
        "select token_hash from workspace_invitations",
        f"select create_workspace_for('{NEW}', false)",
        "select lock_workspace_as_admin()",
        f"select require_other_admin('{ANNA}', '{MIA}')",
        # Moving, renaming or reassigning a document.
        f"update documents set workspace_id = '{BEN}'",
        f"update documents set user_id = '{MIA}'",
        "update documents set filename = 'x'",
        f"update documents set storage_path = '{BEN}/{BEN_DOC}/refunds.txt'",
        f"update document_chunks set workspace_id = '{BEN}'",
        "update messages set content = 'x'",
    ],
)
def test_nobody_can_directly(db, who, statement):
    # A refusal that is 0 rows would mean the right exists, so only errors count.
    if statement.startswith("update document_chunks"):
        assert outcome(db, who, statement) in ("refused", 0)
    else:
        assert outcome(db, who, statement) == "refused"


def test_uploading_under_another_name_or_into_another_folder(db):
    db.run("update workspaces set members_can_upload = true")
    assert outcome(db, MIA, insert_document(ANNA, ANNA)) == "refused"
    assert outcome(db, MIA, insert_document(MIA, BEN)) == "refused"
    # A document that points at another company's file would let its owner read it.
    for who in (ANNA, MIA):
        with pytest.raises(psycopg.errors.CheckViolation):
            db.as_user(who, insert_document(who, ANNA, folder=BEN))


def test_a_passage_cannot_be_placed_in_another_workspace(db):
    db.as_user(
        ANNA,
        "insert into document_chunks (document_id, user_id, workspace_id, chunk_index, content,"
        " embedding) values (%s, %s, %s, 7, 'planted', %s)",
        [ANNA_DOC, ANNA, BEN, VECTOR],
    )
    assert db.run("select workspace_id::text from document_chunks where content = 'planted'") == [(ANNA,)]
    assert outcome(db, ANNA, insert_chunk(BEN_DOC, ANNA)) == "refused"


def test_search_covers_the_workspace_and_nothing_else(db):
    def found(user, extra=""):
        query = f"select document_name, content from search_document_chunks(%s::vector, 50{extra})"
        return sorted(r[0] for r in db.as_user(user, query, [VECTOR]))

    shared = ["devices.txt", "refunds.txt", "roaming.txt"]
    assert found(ANNA) == shared and found(MIA) == shared
    assert found(BEN) == ["refunds.txt"] and found(CARL) == [] and found(NEW) == []
    assert found(MIA, f", null, array['{BEN_DOC}']::uuid[]") == []


def test_a_name_is_used_once_in_a_workspace(db):
    db.run("update workspaces set members_can_upload = true")
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.as_user(MIA, insert_document(MIA, ANNA).replace("fresh.txt", "refunds.txt"))


def test_a_removed_member_loses_documents_and_old_chats(db):
    db.as_user(ANNA, "select remove_member(%s)", [MIA])
    for table in ("documents", "document_chunks", "threads", "messages", "storage.objects",
                  "workspaces", "workspace_members"):
        assert db.as_user(MIA, f"select 1 from {table}") == [], table
    assert db.as_user(MIA, "select * from list_members()") == []
    assert db.as_user(MIA, "select * from search_threads('secret')") == []
    assert outcome(db, MIA, f"insert into threads (user_id, title) values ('{MIA}', 'x')") != 1
    # What they uploaded stays.
    assert db.as_user(ANNA, "select 1 from documents where id = %s", [MIA_DOC]) == [(1,)]


def test_deleting_an_account_keeps_its_documents(db):
    db.run("update workspaces set members_can_upload = true")
    db.run("delete from auth.users where id = %s", [MIA])

    assert db.as_user(
        ANNA, "select user_id, status::text from documents where id = %s", [MIA_DOC]
    ) == [(None, "ready")]
    assert len(db.as_user(ANNA, "select 1 from storage.objects")) == 3
    names = db.as_user(ANNA, "select document_name from search_document_chunks(%s::vector, 9)", [VECTOR])
    assert ("devices.txt",) in names
    # Private chats go with the account.
    assert db.run("select 1 from threads where id = %s", [MIA_CHAT]) == []

    # Admins manage the document from now on, and other users do not.
    db.run("insert into workspace_members values (%s, %s, 'user')", [ANNA, NEW])
    assert outcome(db, NEW, f"delete from documents where id = '{MIA_DOC}'") == 0
    assert outcome(db, NEW, delete_file(MIA_DOC)) == 0
    assert outcome(db, ANNA, delete_file(MIA_DOC)) == 1
    assert outcome(db, ANNA, f"delete from documents where id = '{MIA_DOC}'") == 1


def test_deleting_the_only_admin_keeps_the_library(db):
    db.run("delete from auth.users where id = %s", [ANNA])
    assert len(db.as_user(MIA, "select 1 from documents")) == 3
    assert db.as_user(MIA, "select count(*) from threads where id = %s", [MIA_CHAT]) == [(1,)]


def test_every_table_has_row_level_security(db):
    assert db.run(
        "select relname from pg_class where relnamespace = 'public'::regnamespace"
        " and relkind = 'r' and not relrowsecurity"
    ) == []


def test_functions_that_skip_the_policies_are_safe(db):
    """They must fix their search path, and be closed to people who are not signed in."""
    rows = db.run(
        "select proname, proconfig, has_function_privilege('anon', oid, 'execute') from pg_proc"
        " where pronamespace = 'public'::regnamespace and prosecdef"
    )
    assert len(rows) >= 16
    for name, config, anon in rows:
        assert config == ['search_path=""'], name
        assert not anon, name
