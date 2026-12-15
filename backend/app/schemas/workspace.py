from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

RolePattern = "^(workspace_admin|analyst|viewer)$"


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str | None
    owner_id: str
    created_at: datetime
    updated_at: datetime
    my_role: str | None = None
    dataset_count: int = 0
    dashboard_count: int = 0
    member_count: int = 0


class MemberIn(BaseModel):
    email: EmailStr
    role: str = Field(pattern=RolePattern)


class MemberUpdate(BaseModel):
    role: str = Field(pattern=RolePattern)


class MemberOut(BaseModel):
    id: str
    user_id: str
    email: str
    full_name: str
    role: str
    created_at: datetime


class ActivityOut(BaseModel):
    id: str
    action: str
    user_email: str | None
    entity_type: str | None
    entity_id: str | None
    details: dict | None
    created_at: datetime
