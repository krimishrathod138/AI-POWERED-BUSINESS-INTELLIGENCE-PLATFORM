"""Shared FastAPI dependencies: authentication, RBAC and workspace tenancy."""
from __future__ import annotations

from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, Path, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User, Workspace, WorkspaceMember
from app.models.workspace import ROLE_RANK

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    try:
        payload = decode_access_token(creds.credentials)
    except jwt.PyJWTError:
        raise unauthorized from None
    user = db.get(User, payload.get("sub"))
    if user is None or not user.is_active:
        raise unauthorized
    return user


def require_super_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "super_admin":
        raise HTTPException(status_code=403, detail="Super admin privileges required")
    return user


@dataclass
class WorkspaceContext:
    workspace: Workspace
    user: User
    role: str

    @property
    def id(self) -> str:
        return self.workspace.id


class WorkspaceAccess:
    """Resolve workspace membership server-side and enforce a minimum workspace role.

    Non-members receive 404 (not 403) so workspace existence is not leaked across tenants.
    Super admins are treated as workspace admins everywhere.
    """

    def __init__(self, min_role: str = "viewer") -> None:
        self.min_role = min_role

    def __call__(
        self,
        workspace_id: str = Path(..., min_length=36, max_length=36),
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> WorkspaceContext:
        ws = db.get(Workspace, workspace_id)
        if ws is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        if user.role == "super_admin":
            return WorkspaceContext(ws, user, "workspace_admin")
        member = db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user.id
            )
        )
        if member is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        if ROLE_RANK[member.role] < ROLE_RANK[self.min_role]:
            raise HTTPException(status_code=403, detail=f"Requires {self.min_role.replace('_', ' ')} role")
        return WorkspaceContext(ws, user, member.role)


ws_viewer = WorkspaceAccess("viewer")
ws_analyst = WorkspaceAccess("analyst")
ws_admin = WorkspaceAccess("workspace_admin")


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
