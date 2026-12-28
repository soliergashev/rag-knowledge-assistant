"""Roles and invitations."""

import hashlib
import threading

import psycopg
import pytest

from .conftest import ANNA, BEN, CARL, MIA, NEW, add_user, uid

TOKEN = "a-long-random-token"


def refused(db, user, query, params, code):
    with pytest.raises(psycopg.errors.RaiseException, match=code):
        db.as_user(user, query, params)


def invite(db, email="new@example.com", role="user", by=ANNA, token=TOKEN):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    return db.as_user(by, "select create_invitation(%s, %s, %s)", [email, role, token_hash])[0][0]


def accept(db, user, token=TOKEN):
    return str(db.as_user(user, "select accept_invitation(%s)", [token])[0][0])


def role_of(db, user):
    rows = db.run("select workspace_id::text, role from workspace_members where user_id = %s", [user])
    return rows[0] if rows else None


def test_the_last_admin_cannot_leave_or_step_down(db):
    refused(db, ANNA, "select set_member_role(%s, 'user')", [ANNA], "last_admin")
    refused(db, ANNA, "select remove_member(%s)", [ANNA], "last_admin")
    db.as_user(ANNA, "select set_member_role(%s, 'admin')", [MIA])
    db.as_user(ANNA, "select set_member_role(%s, 'user')", [ANNA])
    assert role_of(db, ANNA) == (ANNA, "user") and role_of(db, MIA) == (ANNA, "admin")


def test_two_admins_demoting_each_other_at_once_leave_one(db):
    db.as_user(ANNA, "select set_member_role(%s, 'admin')", [MIA])
    first, second = db.connect(ANNA), db.connect(MIA)
    errors = []

    def demote_anna():
        try:
            second.execute("select set_member_role(%s, 'user')", [ANNA])
        except psycopg.Error as e:
            errors.append(str(e))

    with first.transaction():
        first.execute("select set_member_role(%s, 'user')", [MIA])
        thread = threading.Thread(target=demote_anna)
        thread.start()
        thread.join(0.5)
        assert thread.is_alive(), "the second change must wait for the first"
    thread.join(10)
    assert len(errors) == 1 and "not_admin" in errors[0]
    assert role_of(db, ANNA) == (ANNA, "admin") and role_of(db, MIA) == (ANNA, "user")


def test_an_admin_has_no_power_over_other_workspaces(db):
    for query in ("select remove_member(%s)", "select set_member_role(%s, 'admin')"):
        refused(db, BEN, query, [MIA], "last_admin|not_a_member")
    db.run("insert into workspace_members values (%s, %s, 'admin')", [BEN, NEW])
    for query in ("select remove_member(%s)", "select set_member_role(%s, 'user')"):
        refused(db, BEN, query, [MIA], "not_a_member")
    invitation = invite(db, "x@example.com")
    db.as_user(BEN, "select revoke_invitation(%s)", [invitation])
    assert len(db.run("select 1 from workspace_invitations")) == 1
    assert db.as_user(BEN, "select 1 from workspace_invitations") == []


def test_everyone_sees_the_members_of_their_own_workspace(db):
    emails = [r[1] for r in db.as_user(MIA, "select * from list_members()")]
    assert sorted(emails) == ["anna@example.com", "mia@example.com"]
    assert [r[1] for r in db.as_user(BEN, "select * from list_members()")] == ["ben@example.com"]


def test_joining_with_an_invitation(db):
    invite(db, " New@Example.com ")
    assert accept(db, NEW) == ANNA
    assert role_of(db, NEW) == (ANNA, "user")
    refused(db, NEW, "select accept_invitation(%s)", [TOKEN], "invitation_invalid")


def test_an_empty_workspace_is_replaced(db):
    invite(db, "carl@example.com", "admin")
    accept(db, CARL)
    assert role_of(db, CARL) == (ANNA, "admin")
    assert db.run("select 1 from workspaces where id = %s", [CARL]) == []


@pytest.mark.parametrize("kept, removed", [("documents", "threads"), ("threads", "documents")])
def test_joining_never_deletes_documents_or_chats(db, kept, removed):
    db.run(f"delete from {removed} where workspace_id = %s", [BEN])
    invite(db, "ben@example.com")
    refused(db, BEN, "select accept_invitation(%s)", [TOKEN], "workspace_not_empty")
    assert role_of(db, BEN) == (BEN, "admin")
    assert len(db.as_user(BEN, f"select 1 from {kept}")) == 1


def test_invitations_that_must_not_work(db):
    refused(db, NEW, "select accept_invitation(%s)", ["guess"], "invitation_invalid")

    invite(db, "someone@example.com", token="for someone else")
    refused(db, NEW, "select accept_invitation(%s)", ["for someone else"], "invitation_other_email")

    add_user(db, uid(6), "late@example.com", confirmed=False)
    invite(db, "late@example.com", token="unconfirmed")
    refused(db, uid(6), "select accept_invitation(%s)", ["unconfirmed"], "invitation_other_email")

    invitation = invite(db)
    db.as_user(ANNA, "select revoke_invitation(%s)", [invitation])
    refused(db, NEW, "select accept_invitation(%s)", [TOKEN], "invitation_invalid")

    invite(db)
    db.run("update workspace_invitations set expires_at = now() - interval '1 second'")
    refused(db, NEW, "select accept_invitation(%s)", [TOKEN], "invitation_invalid")
    assert role_of(db, NEW) is None


def test_a_new_invitation_replaces_the_earlier_one(db):
    invite(db, role="admin", token="first")
    invite(db, role="user", token="second")
    refused(db, NEW, "select accept_invitation(%s)", ["first"], "invitation_invalid")
    accept(db, NEW, "second")
    assert role_of(db, NEW) == (ANNA, "user")
    refused(db, ANNA, "select create_invitation(%s, 'admin', 'h')", ["NEW@example.com"], "already_member")


@pytest.mark.parametrize("change", ["set_member_role(%s, 'user')", "remove_member(%s)"])
def test_invitations_from_a_former_admin_stop_working(db, change):
    db.as_user(ANNA, "select set_member_role(%s, 'admin')", [MIA])
    invite(db, by=MIA, role="admin")
    db.as_user(ANNA, f"select {change}", [MIA])
    refused(db, NEW, "select accept_invitation(%s)", [TOKEN], "invitation_invalid")


def test_workspaces_for_new_accounts(db):
    def create(user, only_if_first):
        return db.as_user(None, "select create_workspace_for(%s, %s)", [user, only_if_first],
                          role="service_role")[0][0]

    assert create(NEW, True) is None and role_of(db, NEW) is None
    workspace = str(create(NEW, False))
    assert role_of(db, NEW) == (workspace, "admin")
    assert str(create(NEW, False)) == workspace
    assert str(create(MIA, True)) == ANNA and role_of(db, MIA) == (ANNA, "user")
