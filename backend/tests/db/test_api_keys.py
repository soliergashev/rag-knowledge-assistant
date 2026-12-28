"""API keys: only admins manage them, and a key opens only its own workspace."""

import hashlib

import psycopg
import pytest

from .conftest import ANNA, BEN, MIA, NEW


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def create(db, user, key, days=None):
    return db.as_user(
        user, "select create_api_key('Sync', 'rka_abcd', %s, %s)::text", [digest(key), days]
    )[0][0]


def listed(db, user):
    return db.as_user(user, "select id::text, created_by from list_api_keys()")


def use(db, key):
    return db.as_user(
        None, "select workspace_id::text from use_api_key(%s)", [digest(key)], role="service_role"
    )


def test_a_key_opens_only_the_workspace_it_was_made_in(db):
    anna, ben = create(db, ANNA, "a"), create(db, BEN, "b")
    assert use(db, "a") == [(ANNA,)] and use(db, "b") == [(BEN,)]
    assert use(db, "unknown") == []
    assert listed(db, ANNA) == [(anna, "anna@example.com")]
    assert listed(db, BEN) == [(ben, "ben@example.com")]


@pytest.mark.parametrize("user", [MIA, NEW, None])
def test_only_admins_create_list_and_revoke(db, user):
    key = create(db, ANNA, "a")
    role = "authenticated" if user else "anon"
    for query in (
        "select create_api_key('x', 'rka_x', repeat('a', 64))",
        f"select revoke_api_key('{key}')",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.as_user(user, query, role=role)
    if user:
        assert listed(db, user) == []
    assert use(db, "a") == [(ANNA,)]


def test_a_former_admin_can_no_longer_manage_keys_but_the_key_stays(db):
    db.run("update workspace_members set role = 'admin' where user_id = %s", [MIA])
    key = create(db, MIA, "m")
    db.as_user(ANNA, "select remove_member(%s)", [MIA])
    assert listed(db, MIA) == [] and use(db, "m") == [(ANNA,)]
    db.run("delete from auth.users where id = %s", [MIA])
    assert listed(db, ANNA) == [(key, None)] and use(db, "m") == [(ANNA,)]


def test_revoking_works_at_once_and_only_in_the_own_workspace(db):
    key = create(db, ANNA, "a")
    db.as_user(BEN, "select revoke_api_key(%s)", [key])
    assert use(db, "a") == [(ANNA,)]
    db.as_user(ANNA, "select revoke_api_key(%s)", [key])
    assert use(db, "a") == [] and listed(db, ANNA) == []


def test_a_key_expires(db):
    create(db, ANNA, "a", days=30)
    [(days,)] = db.run("select extract(day from expires_at - now())::int from api_keys")
    assert days in (29, 30) and use(db, "a") == [(ANNA,)]
    db.run("update api_keys set expires_at = now() - interval '1 second', last_used_at = null")
    assert use(db, "a") == []
    assert db.run("select last_used_at from api_keys") == [(None,)]
    assert len(listed(db, ANNA)) == 1, "still listed, so an admin sees why it stopped"


def test_the_last_use_is_recorded_at_most_once_a_minute(db):
    create(db, ANNA, "a")
    use(db, "a")
    [(first,)] = db.run("select last_used_at from api_keys")
    use(db, "a")
    assert first and db.run("select last_used_at from api_keys") == [(first,)]
    db.run("update api_keys set last_used_at = now() - interval '2 minutes'")
    use(db, "a")
    assert db.run("select last_used_at > now() - interval '1 minute' from api_keys") == [(True,)]


@pytest.mark.parametrize("user", [ANNA, MIA, None])
def test_nobody_reads_or_changes_the_table_or_looks_up_a_key(db, user):
    create(db, ANNA, "a")
    role = "authenticated" if user else "anon"
    for query in (
        "select key_hash from api_keys",
        "select id from api_keys",
        "update api_keys set revoked_at = null",
        "delete from api_keys",
        "select * from use_api_key('x')",
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.as_user(user, query, role=role)


def test_the_plain_key_is_refused(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.as_user(ANNA, "select create_api_key('Sync', 'rka_abcd', 'rka_not_hashed')")


def test_at_most_20_working_keys(db):
    keys = [create(db, ANNA, f"k{i}") for i in range(20)]
    with pytest.raises(psycopg.errors.RaiseException, match="too_many_keys"):
        create(db, ANNA, "one more")
    create(db, BEN, "other workspace")
    db.as_user(ANNA, "select revoke_api_key(%s)", [keys[0]])
    create(db, ANNA, "one more")
