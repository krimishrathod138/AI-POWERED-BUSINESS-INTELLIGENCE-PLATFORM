from __future__ import annotations

import shutil

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models import User, Workspace, WorkspaceMember
from app.repositories import user_repo, workspace_repo
from app.services import audit_service
from app.utils.storage import workspace_dir


def create(db: Session, user: User, name: str, description: str | None) -> Workspace:
    ws = Workspace(name=name.strip(), description=description, owner_id=user.id)
    db.add(ws)
    db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="workspace_admin"))
    audit_service.record(db, "workspace.created", user_id=user.id, workspace_id=ws.id, entity_type="workspace",
                         entity_id=ws.id, details={"name": ws.name}, commit=False)
    db.commit()
    return ws


def update(db: Session, user: User, ws: Workspace, data: dict) -> Workspace:
    for k, v in data.items():
        setattr(ws, k, v.strip() if isinstance(v, str) else v)
    audit_service.record(db, "workspace.updated", user_id=user.id, workspace_id=ws.id, entity_type="workspace",
                         entity_id=ws.id, details=data, commit=False)
    db.commit()
    return ws


def delete(db: Session, user: User, ws: Workspace) -> None:
    wid = ws.id
    db.delete(ws)
    audit_service.record(db, "workspace.deleted", user_id=user.id, entity_type="workspace", entity_id=wid,
                         details={"name": ws.name}, commit=False)
    db.commit()
    shutil.rmtree(workspace_dir(wid), ignore_errors=True)


def add_member(db: Session, actor: User, ws: Workspace, email: str, role: str) -> WorkspaceMember:
    target = user_repo.get_by_email(db, email)
    if target is None:
        raise HTTPException(404, "No user with that email. Ask them to register first.")
    if any(m.user_id == target.id for m, _ in workspace_repo.members(db, ws.id)):
        raise HTTPException(409, "User is already a member of this workspace")
    m = WorkspaceMember(workspace_id=ws.id, user_id=target.id, role=role)
    db.add(m)
    audit_service.record(db, "member.added", user_id=actor.id, workspace_id=ws.id, entity_type="user",
                         entity_id=target.id, details={"email": target.email, "role": role}, commit=False)
    db.commit()
    return m


def update_member(db: Session, actor: User, ws: Workspace, member_id: str, role: str) -> WorkspaceMember:
    m = workspace_repo.get_member(db, ws.id, member_id)
    if m is None:
        raise HTTPException(404, "Member not found")
    if m.role == "workspace_admin" and role != "workspace_admin" and workspace_repo.admin_count(db, ws.id) <= 1:
        raise HTTPException(400, "A workspace must keep at least one admin")
    m.role = role
    audit_service.record(db, "member.role_changed", user_id=actor.id, workspace_id=ws.id, entity_type="user",
                         entity_id=m.user_id, details={"role": role}, commit=False)
    db.commit()
    return m


def remove_member(db: Session, actor: User, ws: Workspace, member_id: str) -> None:
    m = workspace_repo.get_member(db, ws.id, member_id)
    if m is None:
        raise HTTPException(404, "Member not found")
    if m.role == "workspace_admin" and workspace_repo.admin_count(db, ws.id) <= 1:
        raise HTTPException(400, "A workspace must keep at least one admin")
    db.delete(m)
    audit_service.record(db, "member.removed", user_id=actor.id, workspace_id=ws.id, entity_type="user",
                         entity_id=m.user_id, commit=False)
    db.commit()
