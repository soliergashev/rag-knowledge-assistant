from uuid import UUID

from fastapi import APIRouter, Depends, status
from supabase import Client

from app.deps import get_current_user, get_user_supabase_dep, require_admin
from app.models.chat import CurrentUser
from app.models.workspace import (
    ApiKeyCreate,
    ApiKeyOut,
    InvitationCreate,
    InvitationOut,
    InvitationPreview,
    InvitationToken,
    MemberOut,
    Membership,
    NewApiKey,
    NewInvitation,
    RoleUpdate,
    WorkspaceUpdate,
)
from app.services import workspace_service

router = APIRouter(prefix="/api/workspace", tags=["workspace"])
invitations_router = APIRouter(prefix="/api/invitations", tags=["invitations"])


@router.get("")
def get_workspace(
    user: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> Membership | None:
    """The caller's workspace, or null if they need an invitation."""
    return workspace_service.get_or_create_membership(user_sb, user.id)


@router.patch("", status_code=status.HTTP_204_NO_CONTENT)
def update_workspace(
    body: WorkspaceUpdate,
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    workspace_service.update_workspace(user_sb, body)


@router.get("/members")
def list_members(
    _: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> list[MemberOut]:
    return workspace_service.list_members(user_sb)


@router.patch("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def set_role(
    user_id: UUID,
    body: RoleUpdate,
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    workspace_service.set_role(user_sb, user_id, body.role)


@router.delete("/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(
    user_id: UUID,
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    workspace_service.remove_member(user_sb, user_id)


@router.get("/invitations")
def list_invitations(
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> list[InvitationOut]:
    return workspace_service.list_invitations(user_sb)


@router.post("/invitations", status_code=status.HTTP_201_CREATED)
def create_invitation(
    body: InvitationCreate,
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> NewInvitation:
    return workspace_service.create_invitation(user_sb, body.email, body.role)


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invitation(
    invitation_id: UUID,
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    workspace_service.revoke_invitation(user_sb, invitation_id)


@router.get("/api-keys")
def list_api_keys(
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> list[ApiKeyOut]:
    return workspace_service.list_api_keys(user_sb)


@router.post("/api-keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    body: ApiKeyCreate,
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> NewApiKey:
    return workspace_service.create_api_key(user_sb, body.name, body.expires_in_days)


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: UUID,
    _: Membership = Depends(require_admin),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    workspace_service.revoke_api_key(user_sb, key_id)


# The token is sent in the body, so that it does not end up in server logs.
@invitations_router.post("/preview")
def preview_invitation(body: InvitationToken) -> InvitationPreview:
    """Needs no sign-in: the page shows this before the person has an account."""
    return workspace_service.preview_invitation(body.token)


@invitations_router.post("/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_invitation(
    body: InvitationToken,
    _: CurrentUser = Depends(get_current_user),
    user_sb: Client = Depends(get_user_supabase_dep),
) -> None:
    workspace_service.accept_invitation(user_sb, body.token)
