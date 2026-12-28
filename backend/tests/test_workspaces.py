"""Who may call what. The database rules themselves are tested in tests/db."""

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from postgrest.exceptions import APIError

from app import deps
from app.config import get_settings
from app.main import app
from app.models.chat import CurrentUser
from app.routers import documents
from app.services import workspace_service
from app.services.hashing_service import compute_content_hash

ME, OTHER = "00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"
WORKSPACE = "00000000-0000-0000-0000-0000000000aa"
DOC = "00000000-0000-0000-0000-0000000000d0"
NOW = "2026-01-01T00:00:00Z"


class FakeSupabase:
    """Tables as lists of rows, and a record of every change."""

    def __init__(self, **tables):
        self.tables, self.calls, self.refuse = tables, [], {}
        self.insert_error = None
        self.storage = SimpleNamespace(from_=lambda _: self.files)
        self.files = SimpleNamespace(
            upload=lambda path, **_: self.calls.append(("store", path)),
            remove=lambda paths: self.calls.append(("unstore", *paths)),
        )

    def table(self, name):
        return _Query(self, name)

    def rpc(self, name, params):
        def execute():
            if name in self.refuse:
                raise APIError({"message": self.refuse[name], "code": "P0001"})
            self.calls.append((name, params))
            return SimpleNamespace(data=self.tables.get(name))

        return SimpleNamespace(execute=execute)


class _Query:
    def __init__(self, db, name):
        self.db, self.name, self.filters = db, name, []
        self.action, self.values, self.one = "select", None, False

    def eq(self, column, value):
        self.filters.append(lambda r: str(r.get(column)) == str(value))
        return self

    def in_(self, column, values):
        self.filters.append(lambda r: r.get(column) in values)
        return self

    def select(self, *_):
        return self

    def order(self, *_, **__):
        return self

    gt = limit = order

    def single(self):
        self.one = True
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
        rows = [r for r in self.db.tables.get(self.name, []) if all(f(r) for f in self.filters)]
        if self.action != "select":
            if self.action == "insert" and self.db.insert_error:
                raise self.db.insert_error
            self.db.calls.append((self.action, self.name))
        if self.action == "update":
            for row in rows:
                row.update(self.values)
        if self.action == "insert":
            defaults = {"embedding_model": "m", "created_at": NOW, "updated_at": NOW}
            rows = [{**defaults, **self.values}]
        return SimpleNamespace(data=rows[0] if self.one else rows)


def database(role="admin", uploads=False, owner=ME):
    members = []
    if role:
        workspace = {"id": WORKSPACE, "name": "Acme", "members_can_upload": uploads}
        members = [{"user_id": ME, "role": role, "workspaces": workspace}]
    path = f"{WORKSPACE}/{DOC}/a.txt"
    document = {
        "id": DOC, "workspace_id": WORKSPACE, "user_id": owner, "filename": "a.txt", "storage_path": path, "status": "ready",
        "content_hash": "old", "byte_size": 1, "embedding_model": "m",
        "created_at": NOW, "updated_at": NOW,
    }  # fmt: skip
    return FakeSupabase(workspace_members=members, documents=[document], create_api_key=OTHER)


@pytest.fixture
def call(monkeypatch):
    service = FakeSupabase()
    monkeypatch.setattr(workspace_service, "get_service_supabase", lambda: service)
    monkeypatch.setattr(documents, "wake_workers", lambda: None)

    def request(db, method, url, **kwargs):
        app.dependency_overrides[deps.get_current_user] = lambda: CurrentUser(id=ME, email="me@x.co")
        app.dependency_overrides[deps.get_user_supabase_dep] = lambda: db
        with TestClient(app, headers={"Authorization": "Bearer t"}) as client:
            return client.request(method, url, **kwargs)

    request.service = service
    yield request
    app.dependency_overrides.clear()


def upload(call, db, name="new.txt"):
    return call(db, "POST", "/api/documents", files={"file": (name, b"hello")})


ADMIN_ONLY = [
    ("GET", "/api/workspace/api-keys", None, 200),
    ("POST", "/api/workspace/api-keys", {"name": "Sync"}, 201),
    ("DELETE", f"/api/workspace/api-keys/{OTHER}", None, 204),
    ("PATCH", "/api/workspace", {"members_can_upload": True}, 204),
    ("PATCH", f"/api/workspace/members/{OTHER}", {"role": "admin"}, 204),
    ("DELETE", f"/api/workspace/members/{OTHER}", None, 204),
    ("GET", "/api/workspace/invitations", None, 200),
    ("DELETE", f"/api/workspace/invitations/{DOC}", None, 204),
]


@pytest.mark.parametrize(("method", "url", "body", "ok"), ADMIN_ONLY)
def test_only_admins_manage_the_workspace(call, method, url, body, ok):
    assert call(database("admin"), method, url, json=body).status_code == ok
    for role in ("user", None):
        db = database(role, uploads=True)
        assert call(db, method, url, json=body).status_code == 403
        assert db.calls == []


@pytest.mark.parametrize(
    ("role", "uploads", "allowed"),
    [("admin", False, True), ("user", True, True), ("user", False, False), (None, True, False)],
)
def test_uploading(call, role, uploads, allowed):
    db = database(role, uploads)
    response = upload(call, db)
    assert response.status_code == (201 if allowed else 403)
    if allowed:
        assert db.calls[0][0] == "store" and db.calls[0][1].startswith(f"{WORKSPACE}/")
        assert response.json()["user_id"] == ME
    else:
        assert db.calls == []


@pytest.mark.parametrize(
    ("role", "uploads", "owner", "allowed"),
    [
        ("admin", False, OTHER, True),
        ("admin", False, None, True),
        ("user", True, ME, True),
        ("user", True, OTHER, False),
        ("user", True, None, False),
        ("user", False, ME, False),
    ],
)
def test_changing_a_document(call, role, uploads, owner, allowed):
    for method, url in (("DELETE", ""), ("POST", "/reprocess")):
        db = database(role, uploads, owner)
        response = call(db, method, f"/api/documents/{DOC}{url}")
        assert response.status_code == (204 if allowed else 403)
        assert bool(db.calls) == allowed


@pytest.mark.parametrize(("owner", "status"), [(ME, 200), (OTHER, 409)])
def test_a_user_cannot_replace_someone_elses_document(call, owner, status):
    db = database("user", True, owner)
    response = upload(call, db, "a.txt")
    assert response.status_code == status
    assert bool(db.calls) == (status == 200)


def test_losing_a_race_for_a_name_leaves_no_file_behind(call):
    db = database()
    db.insert_error = APIError({"message": "duplicate", "code": "23505"})
    assert upload(call, db).status_code == 409
    assert [c[0] for c in db.calls] == ["store", "unstore"] and db.calls[0][1] == db.calls[1][1]


@pytest.mark.parametrize(
    ("status", "role", "queued"), [("failed", "admin", True), ("ready", "admin", False), ("failed", "user", False)]
)
def test_uploading_a_failed_file_again_retries_it(call, status, role, queued):
    db = database(role, uploads=True, owner=OTHER)
    db.tables["documents"][0] |= {"status": status, "content_hash": compute_content_hash(b"hello")}
    response = upload(call, db, "copy.txt")
    assert response.status_code == 200
    assert response.json()["status"] == ("pending" if queued else status)
    assert [c[0] for c in db.calls] == (["unstore", "store", "update"] if queued else [])


@pytest.mark.parametrize("allow_new", [True, False])
def test_a_new_account(call, monkeypatch, allow_new):
    monkeypatch.setattr(get_settings(), "ALLOW_NEW_WORKSPACES", allow_new)
    response = call(database(None), "GET", "/api/workspace")
    assert response.status_code == 200 and response.json() is None
    assert call.service.calls == [
        ("create_workspace_for", {"target": ME, "only_if_first": not allow_new})
    ]
    assert call(database(None), "POST", "/api/threads", json={}).status_code == 403


def test_an_existing_member_never_reaches_the_service_client(call):
    response = call(database("user"), "GET", "/api/workspace").json()
    assert (response["name"], response["role"]) == ("Acme", "user")
    assert call.service.calls == []


def test_an_invitation_link_is_returned_once_and_stored_as_a_hash(call):
    db = database()
    db.tables["create_invitation"] = DOC
    response = call(
        db, "POST", "/api/workspace/invitations", json={"email": " New@Example.com", "role": "user"}
    )
    token = response.json()["token"]
    assert response.status_code == 201 and len(token) >= 43
    (_, sent) = db.calls[0]
    assert sent["invitee"] == "new@example.com"
    assert sent["new_token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert token not in str(db.calls)


@pytest.mark.parametrize("body", [{"email": "nobody"}, {"email": "a@b.co", "role": "owner"}, {}])
def test_bad_invitations_are_refused(call, body):
    assert call(database(), "POST", "/api/workspace/invitations", json=body).status_code == 422


def test_previewing_an_invitation_needs_no_account(call):
    with TestClient(app) as client:
        url, body = "/api/invitations/preview", {"token": "secret"}
        assert client.post(url, json=body).status_code == 404
        call.service.tables["workspace_invitations"] = [
            {
                "token_hash": hashlib.sha256(b"secret").hexdigest(),
                "email": "a@b.co",
                "role": "user",
                "workspaces": {"name": "Acme"},
            }
        ]
        assert client.post(url, json=body).json() == {
            "workspace_name": "Acme", "email": "a@b.co", "role": "user",
        }  # fmt: skip
        assert client.post(url, json={"token": "guess"}).status_code == 404
        assert client.post("/api/invitations/accept", json=body).status_code in (401, 403)


@pytest.mark.parametrize("code", list(workspace_service._REFUSALS))
def test_refusals_from_the_database_become_messages(call, code):
    db = database(None)
    db.refuse["accept_invitation"] = code
    response = call(db, "POST", "/api/invitations/accept", json={"token": "x"})
    assert response.status_code in (403, 404, 409)
    assert response.json()["detail"].endswith(".") and code not in response.json()["detail"]


def test_every_refusal_in_the_migrations_has_a_message():
    import re

    migrations = (Path(__file__).parents[1] / "app/db/migrations").glob("*.sql")
    sql = "".join(p.read_text() for p in migrations)
    raised = set(re.findall(r"raise exception '(\w+)'", sql))
    assert raised == set(workspace_service._REFUSALS)


def test_only_these_modules_skip_the_access_rules():
    root = Path(__file__).parents[1] / "app"
    users = {p.name for p in root.rglob("*.py") if "get_service_supabase" in p.read_text()}
    assert users == {
        "supabase_client.py", "workspace_service.py", "processing_queue.py", "workspace_documents.py"
    }  # fmt: skip
