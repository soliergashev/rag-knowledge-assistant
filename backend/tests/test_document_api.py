"""The document API: what a key opens, and what it does not."""

import logging
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services import workspace_documents
from app.services.document_service import clean_filename
from app.services.hashing_service import compute_content_hash
from app.services.rate_limiter import RateLimiter
from app.services.workspace_service import create_api_key, hash_secret

OURS, THEIRS = str(UUID(int=1)), str(UUID(int=2))
NOW = "2026-01-01T00:00:00Z"
KEY = "rka_" + "k" * 43


class Library:
    """Stands in for Supabase, which here applies no access rules of its own."""

    def __init__(self):
        self.rows, self.files, self.changes = [], {}, 0
        self.keys = {hash_secret(KEY): {"key_id": str(uuid4()), "workspace_id": OURS}}
        self.storage = SimpleNamespace(from_=lambda _: self)

    def add(self, name, workspace=OURS, body=b"old", **values):
        doc = str(uuid4())
        path = f"{workspace}/{doc}/{name}"
        row = {
            "id": doc, "workspace_id": workspace, "filename": name, "storage_path": path,
            "status": "ready", "error": None, "chunk_count": 2, "byte_size": len(body),
            "metadata": {"category": "policy"}, "content_hash": compute_content_hash(body),
            "created_at": NOW, "updated_at": NOW,
        }  # fmt: skip
        self.rows.append(row | values)
        self.files[path] = body
        return doc

    def rpc(self, name, params):
        assert name == "use_api_key"
        found = self.keys.get(params["presented_hash"])
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=[found] if found else []))

    def upload(self, path, file, file_options):
        assert path not in self.files
        self.files[path] = file

    def remove(self, paths):
        for path in paths:
            self.files.pop(path, None)

    def table(self, name):
        assert name == "documents"
        return _Query(self)


class _Query:
    def __init__(self, library):
        self.library, self.filters, self.action = library, [], "select"
        self.values, self.most, self.sorted = None, None, False

    def _filter(self, test):
        self.filters.append(test)
        return self

    def eq(self, column, value):
        return self._filter(lambda r: r[column] == value)

    def in_(self, column, values):
        return self._filter(lambda r: r[column] in values)

    def gt(self, column, value):
        return self._filter(lambda r: r[column] > value)

    def select(self, *_, **__):
        return self

    def order(self, column):
        assert column == "id"
        self.sorted = True
        return self

    def limit(self, most):
        self.most = most
        return self

    def _write(self, action, values=None):
        self.action, self.values = action, values
        return self

    def insert(self, values):
        return self._write("insert", values)

    def update(self, values):
        return self._write("update", values)

    def delete(self):
        return self._write("delete")

    def execute(self):
        db = self.library
        rows = [r for r in db.rows if all(f(r) for f in self.filters)]
        if self.action != "select":
            db.changes += 1
        if self.action == "insert":
            rows = [{"metadata": {}, "created_at": NOW, "updated_at": NOW, **self.values}]
            db.rows += rows
        elif self.action == "update":
            for row in rows:
                row.update(self.values)
        elif self.action == "delete":
            db.rows = [r for r in db.rows if r not in rows]
        if self.sorted:
            rows = sorted(rows, key=lambda r: r["id"])
        return SimpleNamespace(data=rows[: self.most], count=len(rows))


@pytest.fixture
def library(monkeypatch):
    library = Library()
    monkeypatch.setattr(workspace_documents, "get_service_supabase", lambda: library)
    return library


@pytest.fixture
def client(library):
    # As in production: a crash gives a response instead of an exception.
    with TestClient(app, raise_server_exceptions=False) as client:
        client.headers["Authorization"] = f"Bearer {KEY}"
        yield client


def send(client, name="a.txt", body=b"new"):
    return client.post("/api/v1/documents", files={"file": (name, body)})


def error(response):
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message"}
    return response.status_code, response.json()["error"]["code"]


def calls(document):
    return [
        ("POST", "/api/v1/documents"),
        ("GET", "/api/v1/documents"),
        ("GET", f"/api/v1/documents/{document}"),
        ("DELETE", f"/api/v1/documents/{document}"),
    ]


def test_from_the_first_upload_to_deletion(client, library):
    first = send(client)
    assert (first.status_code, first.json()["result"]) == (202, "created")
    doc = first.json()["id"]
    [row] = library.rows
    assert row["workspace_id"] == OURS and row["user_id"] is None
    assert row["storage_path"] == f"{OURS}/{doc}/document.txt"

    assert (send(client).json()["result"], library.changes) == ("unchanged", 1)
    changed = send(client, body=b"newer").json()
    assert (changed["result"], changed["id"], changed["status"]) == ("updated", doc, "pending")
    assert library.files == {row["storage_path"]: b"newer"}

    row |= {"status": "ready", "chunk_count": 3, "metadata": {"category": "policy"}}
    assert client.get(f"/api/v1/documents/{doc}").json() == {
        "id": doc, "filename": "a.txt", "status": "ready", "error": None, "category": "policy",
        "passages": 3, "byte_size": 5, "created_at": NOW, "updated_at": NOW,
    }  # fmt: skip
    assert client.delete(f"/api/v1/documents/{doc}").status_code == 204
    assert (library.rows, library.files) == ([], {})
    assert error(client.get(f"/api/v1/documents/{doc}")) == (404, "not_found")


@pytest.mark.parametrize(
    "header", [None, "", "Bearer", "Basic abc", "Bearer rka_", f"Bearer {KEY[:-1]}x", "Bearer a.b.c"]
)
def test_without_a_valid_key_every_call_is_refused_alike(client, library, header):
    doc = library.add("a.txt")
    del client.headers["Authorization"]
    headers = {} if header is None else {"Authorization": header}
    answers = {
        client.request(method, url, headers=headers, files=files).text
        for method, url in calls(doc)
        for files in [{"file": ("b.txt", b"b")} if method == "POST" else None]
    }
    assert answers == {
        '{"error":{"code":"invalid_key","message":"The API key is missing or not valid."}}'
    }
    assert library.changes == 0


def test_a_revoked_key_stops_at_once(client, library):
    assert client.get("/api/v1/documents").status_code == 200
    library.keys.clear()
    response = client.get("/api/v1/documents")
    assert error(response) == (401, "invalid_key")
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_another_workspace_is_out_of_reach(client, library):
    theirs = library.add("a.txt", THEIRS, b"theirs")
    before = [dict(r) for r in library.rows]
    assert client.get("/api/v1/documents").json() == {"documents": [], "next_cursor": None}
    for method in ("GET", "DELETE"):
        assert error(client.request(method, f"/api/v1/documents/{theirs}")) == (404, "not_found")
    # The same name, and then the same content, do not touch or reveal theirs.
    assert send(client).json()["result"] == "created"
    assert send(client, "b.txt", b"theirs").json()["result"] == "created"
    assert library.rows[:1] == before
    assert library.files[before[0]["storage_path"]] == b"theirs"


def test_a_key_opens_nothing_else(client):
    schema = app.openapi()["paths"]
    tried = 0
    for path, methods in schema.items():
        for method in methods:
            if path in ("/health", "/api/invitations/preview"):
                continue
            url = path.format_map(dict.fromkeys(
                ("thread_id", "message_id", "document_id", "user_id", "invitation_id", "key_id"), str(UUID(int=9))
            ))  # fmt: skip
            response = client.request(method.upper(), url)
            assert response.status_code == 401, (method, path)
            assert KEY not in response.text
            tried += 1
    assert tried > 20


def test_the_reference_lists_only_public_calls(client):
    schema = client.get("/api/v1/openapi.json").json()
    assert set(schema["paths"]) == {"/documents", "/documents/{document_id}"}
    assert schema["servers"] == [{"url": "/api/v1"}]
    assert client.get("/api/v1/docs").status_code == 200


@pytest.mark.parametrize("status", ["ready", "failed"])
def test_content_stored_under_another_name_is_not_reported_as_saved(client, library, status):
    library.add("a.txt", body=b"same", status=status)
    library.add("b.txt")
    for name in ("b.txt", "c.txt"):
        response = send(client, name, b"same")
        assert error(response) == (409, "conflict") and "a.txt" in response.text
    assert library.changes == 0


def test_a_failed_document_can_be_sent_again(client, library):
    library.add("a.txt", body=b"new", status="failed", error="broken")
    response = send(client).json()
    assert (response["result"], response["status"], response["error"]) == ("updated", "pending", None)


@pytest.mark.parametrize(
    ("name", "body", "code"),
    [
        ("a.exe", b"x", "invalid_file"),
        ("a.txt", b"", "invalid_file"),
        ("a/b.txt", b"x", "invalid_file"),
        ("a\\b.txt", b"x", "invalid_file"),
        ("a" * 200 + ".txt", b"x", "invalid_file"),
    ],
)
def test_unusable_files_are_refused(client, library, name, body, code):
    assert error(send(client, name, body)) == (400, code)
    assert library.files == {}


def test_a_file_that_is_too_large_is_refused(client, library, monkeypatch):
    monkeypatch.setattr(get_settings(), "MAX_UPLOAD_BYTES", 3)
    assert send(client, body=b"123").status_code == 202
    assert error(send(client, body=b"1234")) == (400, "invalid_file")


def test_different_names_are_different_documents(client, library):
    names = ["тариф.txt", "абвгд.txt", "a b.txt", "a_b.txt", "a(1).txt", "a[1].txt", "資料.txt", "a&#%.txt"]
    sent = [send(client, name, name.encode()).json() for name in names]
    assert [d["filename"] for d in sent] == names
    assert {d["result"] for d in sent} == {"created"}
    assert len(library.files) == len(names)
    assert all(path.isascii() and path.endswith("/document.txt") for path in library.files)
    assert send(client, "тариф.txt", b"newer").json()["id"] == sent[0]["id"]


def test_a_mac_and_other_systems_send_the_same_name(client):
    assert send(client, "cafe\u0301.txt").json()["filename"] == "caf\u00e9.txt"
    assert send(client, "caf\u00e9.txt", b"newer").json()["result"] == "updated"


def test_invisible_characters_are_not_part_of_a_name():
    assert clean_filename("folder/a\u202f1\u202e\x00\n.txt ") == "a 1 .txt"


def test_invalid_requests_have_the_same_format(client):
    for response in (
        client.post("/api/v1/documents"),
        client.get("/api/v1/documents/not-an-id"),
        client.get("/api/v1/documents", params={"status": "chunking"}),
        client.get("/api/v1/documents", params={"cursor": "x"}),
    ):
        assert error(response) == (422, "invalid_request")
    assert error(client.get("/api/v1/nothing")) == (404, "not_found")
    assert error(client.put("/api/v1/documents")) == (405, "method_not_allowed")


def test_a_full_workspace_still_accepts_updates(client, library, monkeypatch):
    monkeypatch.setattr(get_settings(), "MAX_DOCUMENTS_PER_WORKSPACE", 1)
    library.add("other.txt", THEIRS)
    assert send(client).status_code == 202
    assert error(send(client, "b.txt", b"b")) == (403, "limit_reached")
    assert send(client, body=b"newer").json()["result"] == "updated"


def test_pages_have_every_document_once(client, library):
    ids = {library.add(f"{i}.txt", body=b"%d" % i) for i in range(250)}
    library.add("theirs.txt", THEIRS)
    seen, cursor, sizes = [], None, []
    while True:
        page = client.get("/api/v1/documents", params={"cursor": cursor} if cursor else {}).json()
        seen += [d["id"] for d in page["documents"]]
        sizes.append(len(page["documents"]))
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert sizes == [100, 100, 50] and set(seen) == ids and len(seen) == 250


def test_a_full_last_page_has_no_next_page(client, library):
    for i in range(100):
        library.add(f"{i}.txt", body=b"%d" % i)
    assert client.get("/api/v1/documents").json()["next_cursor"] is None


def test_the_steps_of_processing_are_one_status(client, library):
    for i, stored in enumerate(("pending", "chunking", "embedding", "ready", "failed")):
        library.add(f"{i}.txt", body=b"%d" % i, status=stored)
    found = {
        status: sorted(
            d["filename"]
            for d in client.get("/api/v1/documents", params={"status": status}).json()["documents"]
        )
        for status in ("pending", "processing", "ready", "failed")
    }
    assert found == {
        "pending": ["0.txt"], "processing": ["1.txt", "2.txt"], "ready": ["3.txt"], "failed": ["4.txt"],
    }  # fmt: skip


def test_each_key_has_its_own_request_limit(client, library, monkeypatch):
    monkeypatch.setattr(get_settings(), "API_REQUESTS_PER_MINUTE", 3)
    assert [client.get("/api/v1/documents").status_code for _ in range(4)] == [200, 200, 200, 429]
    response = client.get("/api/v1/documents")
    assert error(response) == (429, "rate_limited")
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    other = "rka_" + "o" * 43
    library.keys[hash_secret(other)] = {"key_id": str(uuid4()), "workspace_id": OURS}
    headers = {"Authorization": f"Bearer {other}"}
    assert client.get("/api/v1/documents", headers=headers).status_code == 200


def test_the_request_limit_frees_up_again(monkeypatch):
    now = [100.0]
    monkeypatch.setattr("app.services.rate_limiter.time.monotonic", lambda: now[0])
    limiter = RateLimiter()
    assert [limiter.seconds_to_wait("k", 2) for _ in range(3)] == [0, 0, 60]
    now[0] += 59.5
    assert limiter.seconds_to_wait("k", 2) == 1
    now[0] += 0.5
    assert limiter.seconds_to_wait("k", 2) == 0


def test_a_crash_gives_nothing_away(client, library, caplog):
    caplog.set_level(logging.DEBUG)
    library.table = None
    response = client.get("/api/v1/documents")
    assert error(response) == (500, "internal_error")
    assert KEY not in caplog.text and hash_secret(KEY) not in caplog.text


def test_only_a_hash_of_a_new_key_reaches_the_database():
    sent = {}

    def rpc(name, params):
        sent.update(params)
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=str(uuid4())))

    new = create_api_key(SimpleNamespace(rpc=rpc), "Sync", 30)
    assert workspace_documents._KEY_RE.fullmatch(new.key)
    assert sent == {
        "key_name": "Sync", "key_prefix": new.key[:8], "new_key_hash": hash_secret(new.key),
        "valid_days": 30,
    }  # fmt: skip
