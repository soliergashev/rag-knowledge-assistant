"""Workspaces, members, invitations and API keys.

The database decides what a person may do (migration 014). This module calls its
functions as that person, and turns refusals into messages for the interface.
"""

import hashlib
import secrets
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from postgrest.exceptions import APIError
from supabase import Client

from app.config import get_settings
from app.db.supabase_client import get_service_supabase
from app.models.workspace import (
    ApiKeyOut,
    InvitationOut,
    InvitationPreview,
    MemberOut,
    Membership,
    NewApiKey,
    NewInvitation,
    Role,
    WorkspaceUpdate,
)

API_KEY_PREFIX = "rka_"

_REFUSALS = {
    "not_admin": (403, "Only an admin can do this."),
    "last_admin": (409, "A workspace needs at least one admin. Make someone else an admin first."),
    "not_a_member": (404, "This person is not in your workspace."),
    "too_many_keys": (409, "This workspace already has 20 API keys. Revoke one you no longer use."),
    "already_member": (409, "This person is already in your workspace."),
    "invitation_invalid": (
        404,
        "This invitation has expired or is no longer valid. Ask an admin for a new one.",
    ),
    "invitation_other_email": (
        403,
        "This invitation is for another email address. Sign in with the address it was sent to.",
    ),
    "workspace_not_empty": (
        409,
        "Your account already has its own documents, chats or members, so it cannot join another "
        "workspace. Sign up with a different email address, or delete them first.",
    ),
}


def _call(user_sb: Client, function: str, **params):
    try:
        return user_sb.rpc(function, params).execute().data
    except APIError as e:
        refusal = _REFUSALS.get(e.message or "")
        if refusal is None:
            raise
        raise HTTPException(*refusal) from e


def find_membership(user_sb: Client, user_id: str) -> Membership | None:
    rows = (
        user_sb.table("workspace_members")
        .select("role, workspaces(id, name, members_can_upload)")
        .eq("user_id", user_id)
        .execute()
        .data
    )
    return Membership(role=rows[0]["role"], **rows[0]["workspaces"]) if rows else None


def get_or_create_membership(user_sb: Client, user_id: str) -> Membership | None:
    """A new account gets its own workspace on first use. With ALLOW_NEW_WORKSPACES
    off only the first account does, and None means: needs an invitation."""
    membership = find_membership(user_sb, user_id)
    if membership is not None:
        return membership
    only_if_first = not get_settings().ALLOW_NEW_WORKSPACES
    get_service_supabase().rpc(
        "create_workspace_for", {"target": user_id, "only_if_first": only_if_first}
    ).execute()
    return find_membership(user_sb, user_id)


def update_workspace(user_sb: Client, changes: WorkspaceUpdate) -> None:
    if changes.name is not None:
        _call(user_sb, "rename_workspace", new_name=changes.name)
    if changes.members_can_upload is not None:
        _call(user_sb, "set_members_can_upload", allowed=changes.members_can_upload)


def list_members(user_sb: Client) -> list[MemberOut]:
    return [MemberOut(**row) for row in _call(user_sb, "list_members") or []]


def set_role(user_sb: Client, user_id: UUID, role: Role) -> None:
    _call(user_sb, "set_member_role", target=str(user_id), new_role=role)


def remove_member(user_sb: Client, user_id: UUID) -> None:
    _call(user_sb, "remove_member", target=str(user_id))


def list_invitations(user_sb: Client) -> list[InvitationOut]:
    rows = (
        user_sb.table("workspace_invitations")
        .select("id, email, role, created_at, expires_at")
        .order("created_at", desc=True)
        .execute()
        .data
    )
    return [InvitationOut(**row) for row in rows or []]


def hash_secret(token: str) -> str:
    """Without salt: only for long random secrets, which nobody can guess."""
    return hashlib.sha256(token.encode()).hexdigest()


def create_invitation(user_sb: Client, email: str, role: Role) -> NewInvitation:
    token = secrets.token_urlsafe(32)
    invitation_id = _call(
        user_sb, "create_invitation", invitee=email, new_role=role, new_token_hash=hash_secret(token)
    )
    return NewInvitation(id=invitation_id, token=token)


def revoke_invitation(user_sb: Client, invitation_id: UUID) -> None:
    _call(user_sb, "revoke_invitation", invitation=str(invitation_id))


def list_api_keys(user_sb: Client) -> list[ApiKeyOut]:
    return [ApiKeyOut(**row) for row in _call(user_sb, "list_api_keys") or []]


def create_api_key(user_sb: Client, name: str, expires_in_days: int | None) -> NewApiKey:
    key = API_KEY_PREFIX + secrets.token_urlsafe(32)
    key_id = _call(
        user_sb,
        "create_api_key",
        key_name=name,
        key_prefix=key[:8],
        new_key_hash=hash_secret(key),
        valid_days=expires_in_days,
    )
    return NewApiKey(id=key_id, key=key)


def revoke_api_key(user_sb: Client, key_id: UUID) -> None:
    _call(user_sb, "revoke_api_key", target=str(key_id))


def preview_invitation(token: str) -> InvitationPreview:
    """What a link is for, shown before the person signs in or signs up.

    There is no signed-in user yet, so this reads past the policies. It returns
    only the one invitation whose secret token the caller has.
    """
    rows = (
        get_service_supabase()
        .table("workspace_invitations")
        .select("email, role, workspaces(name)")
        .eq("token_hash", hash_secret(token))
        .gt("expires_at", datetime.now(UTC).isoformat())
        .execute()
        .data
    )
    if not rows:
        raise HTTPException(*_REFUSALS["invitation_invalid"])
    row = rows[0]
    return InvitationPreview(
        workspace_name=row["workspaces"]["name"], email=row["email"], role=row["role"]
    )


def accept_invitation(user_sb: Client, token: str) -> None:
    _call(user_sb, "accept_invitation", token=token)
