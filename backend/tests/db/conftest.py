"""Runs the migrations and policies on a real, throwaway Postgres with pgvector.

Set TEST_DATABASE_URL to a local server to run these tests. Every test gets its
own new database, and existing databases are never touched.
"""

import json
import os
import uuid
from pathlib import Path

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
if not URL:
    collect_ignore_glob = ["test_*.py"]
else:
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import conninfo_to_dict, make_conninfo

    if conninfo_to_dict(URL).get("host") not in ("localhost", "127.0.0.1"):
        raise RuntimeError("TEST_DATABASE_URL must point to this computer")

HERE = Path(__file__).parent
MIGRATIONS = sorted((HERE.parents[1] / "app/db/migrations").glob("*.sql"))


def uid(n: int) -> str:
    return str(uuid.UUID(int=n))


# Accounts from before workspaces existed: two with documents, one without.
ANNA, BEN, CARL = uid(1), uid(2), uid(3)
# Joins Anna's workspace as a user, and has uploaded one document there.
MIA = uid(4)
# Signed up later, and belongs to no workspace.
NEW = uid(5)
ANNA_DOC, ANNA_DOC_2, BEN_DOC, MIA_DOC = uid(11), uid(12), uid(13), uid(14)
ANNA_CHAT, BEN_CHAT, MIA_CHAT = uid(21), uid(22), uid(23)
VECTOR = "[" + ",".join(["1"] + ["0"] * 1535) + "]"


def apply(db: "Database", path: Path) -> None:
    text = path.read_text()
    # Only for gen_random_uuid(), which Postgres has had built in since version 13.
    if not db.run("select 1 from pg_available_extensions where name = 'pgcrypto'"):
        text = text.replace('create extension if not exists "pgcrypto";', "")
    db.run(text)


class Database:
    def __init__(self, url: str):
        self.url = url
        self.admin = psycopg.connect(url, autocommit=True)
        self.opened = [self.admin]

    def run(self, query: str, params=None) -> list[tuple]:
        """As the database owner, past every policy."""
        cur = self.admin.execute(query, params)
        return cur.fetchall() if cur.description else []

    def connect(self, user: str | None, role: str = "authenticated"):
        """A connection with the rights of someone calling the Supabase API."""
        conn = psycopg.connect(self.url, autocommit=True)
        self.opened.append(conn)
        claims = json.dumps({"sub": user} if user else {})
        conn.execute("select set_config('request.jwt.claims', %s, false)", [claims])
        conn.execute(sql.SQL("set role {}").format(sql.Identifier(role)))
        return conn

    def as_user(self, user: str | None, query: str, params=None, role="authenticated"):
        """Returns the rows, or the number of changed rows."""
        with self.connect(user, role) as conn:
            cur = conn.execute(query, params)
            return cur.fetchall() if cur.description else cur.rowcount

    def close(self) -> None:
        for conn in self.opened:
            conn.close()


def add_document(db: Database, doc: str, owner: str, name: str, folder: str) -> None:
    path = f"{folder}/{doc}/{name}"
    db.run(
        "insert into documents (id, user_id, filename, byte_size, storage_path, status,"
        " chunk_count, content_hash) values (%s, %s, %s, 10, %s, 'ready', 1, %s)",
        [doc, owner, name, path, f"hash of {name}"],
    )
    db.run(
        "insert into document_chunks (document_id, user_id, chunk_index, content, embedding)"
        " values (%s, %s, 0, %s, %s)",
        [doc, owner, f"text of {name}", VECTOR],
    )
    db.run("insert into storage.objects (bucket_id, name) values ('documents', %s)", [path])


def add_chat(db: Database, chat: str, owner: str) -> None:
    db.run("insert into threads (id, user_id, title) values (%s, %s, 'Chat')", [chat, owner])
    db.run(
        "insert into messages (thread_id, role, content) values (%s, 'assistant', 'secret')",
        [chat],
    )


def add_user(db: Database, user: str, email: str, confirmed: bool = True) -> None:
    db.run(
        "insert into auth.users values (%s, %s, case when %s then now() end)",
        [user, email, confirmed],
    )


def _create(name: str, template: str = "template0") -> str:
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute(
            sql.SQL("create database {} template {}").format(
                sql.Identifier(name), sql.Identifier(template)
            )
        )
    return make_conninfo(URL, dbname=name)


def _drop(name: str) -> None:
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute(sql.SQL("drop database {} with (force)").format(sql.Identifier(name)))


@pytest.fixture(scope="session")
def legacy_template():
    """The database as it was before 014, with data."""
    name = f"test_{uuid.uuid4().hex}"
    db = Database(_create(name))
    db.run((HERE / "supabase_stub.sql").read_text())
    for path in MIGRATIONS:
        if path.name < "014":
            apply(db, path)
    for user, email in ((ANNA, "anna@example.com"), (BEN, "ben@example.com"),
                        (CARL, "carl@example.com")):
        add_user(db, user, email)
    add_document(db, ANNA_DOC, ANNA, "refunds.txt", ANNA)
    add_document(db, ANNA_DOC_2, ANNA, "roaming.txt", ANNA)
    # The same file in another account.
    add_document(db, BEN_DOC, BEN, "refunds.txt", BEN)
    add_chat(db, ANNA_CHAT, ANNA)
    add_chat(db, BEN_CHAT, BEN)
    db.close()
    yield name
    _drop(name)


@pytest.fixture(scope="session")
def template(legacy_template):
    name = f"test_{uuid.uuid4().hex}"
    db = Database(_create(name, legacy_template))
    for path in MIGRATIONS:
        if path.name >= "014":
            apply(db, path)
    add_user(db, MIA, "mia@example.com")
    add_user(db, NEW, "new@example.com")
    db.run("insert into workspace_members values (%s, %s, 'user')", [ANNA, MIA])
    db.run("alter table documents alter column workspace_id set default %s::uuid" % f"'{ANNA}'")
    db.run("alter table threads alter column workspace_id set default %s::uuid" % f"'{ANNA}'")
    add_document(db, MIA_DOC, MIA, "devices.txt", ANNA)
    add_chat(db, MIA_CHAT, MIA)
    db.run("alter table documents alter column workspace_id set default my_workspace_id()")
    db.run("alter table threads alter column workspace_id set default my_workspace_id()")
    db.close()
    yield name
    _drop(name)


def _copy(source: str):
    name = f"test_{uuid.uuid4().hex}"
    db = Database(_create(name, source))
    try:
        yield db
    finally:
        db.close()
        _drop(name)


@pytest.fixture
def legacy_db(legacy_template):
    yield from _copy(legacy_template)


@pytest.fixture
def db(template):
    yield from _copy(template)
