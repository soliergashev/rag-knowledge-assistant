from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints, model_validator

Role = Literal["admin", "user"]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Token = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class Membership(BaseModel):
    """The workspace of the person making a request, and what they may do in it."""

    id: UUID
    name: str
    role: Role
    members_can_upload: bool

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def can_upload(self) -> bool:
        return self.is_admin or self.members_can_upload


class WorkspaceUpdate(BaseModel):
    name: Name | None = None
    members_can_upload: bool | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if self.name is None and self.members_can_upload is None:
            raise ValueError("nothing to change")
        return self


class MemberOut(BaseModel):
    user_id: UUID
    email: str
    role: Role
    created_at: datetime


class RoleUpdate(BaseModel):
    role: Role


class InvitationCreate(BaseModel):
    email: Email
    role: Role = "user"


class InvitationOut(BaseModel):
    id: UUID
    email: str
    role: Role
    created_at: datetime
    expires_at: datetime


class NewInvitation(BaseModel):
    id: UUID
    # Part of the link. Returned only now: the database keeps just a hash of it.
    token: str


class ApiKeyCreate(BaseModel):
    name: Name
    # None: does not expire.
    expires_in_days: Annotated[int, Field(ge=1, le=3650)] | None = None


class ApiKeyOut(BaseModel):
    id: UUID
    name: str
    prefix: str
    # Null when that account was deleted.
    created_by: str | None
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime | None


class NewApiKey(BaseModel):
    id: UUID
    # Returned only now: the database keeps just a hash of it.
    key: str


class InvitationToken(BaseModel):
    token: Token


class InvitationPreview(BaseModel):
    workspace_name: str
    email: str
    role: Role
