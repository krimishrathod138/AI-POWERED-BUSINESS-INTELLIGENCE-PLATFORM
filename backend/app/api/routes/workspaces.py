from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceContext, get_current_user, ws_admin, ws_viewer
from app.core.database import get_db
from app.models import User
from app.repositories import workspace_repo
from app.schemas.common import Page, paginate_params
from app.schemas.workspace import ActivityOut, MemberIn, MemberOut, MemberUpdate, WorkspaceIn, WorkspaceOut, WorkspaceUpdate
from app.services import workspace_service

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


def _out(db: Session, ws, role: str) -> WorkspaceOut:
    c = workspace_repo.counts(db, [ws.id])[ws.id]
    return WorkspaceOut.model_validate(ws).model_copy(update={"my_role": role, **c})


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = workspace_repo.list_for_user(db, user)
    counts = workspace_repo.counts(db, [w.id for w, _ in rows])
    return [WorkspaceOut.model_validate(w).model_copy(update={"my_role": r, **counts[w.id]}) for w, r in rows]


@router.post("", response_model=WorkspaceOut, status_code=201)
def create_workspace(body: WorkspaceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = workspace_service.create(db, user, body.name, body.description)
    return _out(db, ws, "workspace_admin")


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    return _out(db, ctx.workspace, ctx.role)


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(body: WorkspaceUpdate, ctx: WorkspaceContext = Depends(ws_admin), db: Session = Depends(get_db)):
    ws = workspace_service.update(db, ctx.user, ctx.workspace, body.model_dump(exclude_unset=True))
    return _out(db, ws, ctx.role)


@router.delete("/{workspace_id}", status_code=204)
def delete_workspace(ctx: WorkspaceContext = Depends(ws_admin), db: Session = Depends(get_db)):
    workspace_service.delete(db, ctx.user, ctx.workspace)


@router.get("/{workspace_id}/members", response_model=list[MemberOut])
def list_members(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    return [
        MemberOut(id=m.id, user_id=u.id, email=u.email, full_name=u.full_name, role=m.role, created_at=m.created_at)
        for m, u in workspace_repo.members(db, ctx.id)
    ]


@router.post("/{workspace_id}/members", response_model=MemberOut, status_code=201)
def add_member(body: MemberIn, ctx: WorkspaceContext = Depends(ws_admin), db: Session = Depends(get_db)):
    m = workspace_service.add_member(db, ctx.user, ctx.workspace, body.email, body.role)
    u = db.get(User, m.user_id)
    return MemberOut(id=m.id, user_id=u.id, email=u.email, full_name=u.full_name, role=m.role, created_at=m.created_at)


@router.patch("/{workspace_id}/members/{member_id}", response_model=MemberOut)
def update_member(member_id: str, body: MemberUpdate, ctx: WorkspaceContext = Depends(ws_admin), db: Session = Depends(get_db)):
    m = workspace_service.update_member(db, ctx.user, ctx.workspace, member_id, body.role)
    u = db.get(User, m.user_id)
    return MemberOut(id=m.id, user_id=u.id, email=u.email, full_name=u.full_name, role=m.role, created_at=m.created_at)


@router.delete("/{workspace_id}/members/{member_id}", status_code=204)
def remove_member(member_id: str, ctx: WorkspaceContext = Depends(ws_admin), db: Session = Depends(get_db)):
    workspace_service.remove_member(db, ctx.user, ctx.workspace, member_id)


@router.get("/{workspace_id}/activity", response_model=Page[ActivityOut])
def activity(page: int = 1, page_size: int = 30, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    offset, limit = paginate_params(page, page_size)
    rows, total = workspace_repo.activity(db, ctx.id, offset, limit)
    items = [
        ActivityOut(id=a.id, action=a.action, user_email=email, entity_type=a.entity_type, entity_id=a.entity_id,
                    details=a.details, created_at=a.created_at)
        for a, email in rows
    ]
    return Page(items=items, total=total, page=page, page_size=limit)
