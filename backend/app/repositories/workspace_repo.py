from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Dashboard, Dataset, User, Workspace, WorkspaceMember


def list_for_user(db: Session, user: User) -> list[tuple[Workspace, str]]:
    if user.role == "super_admin":
        member_roles = dict(
            db.execute(select(WorkspaceMember.workspace_id, WorkspaceMember.role).where(WorkspaceMember.user_id == user.id)).all()
        )
        return [(w, member_roles.get(w.id, "workspace_admin")) for w in db.scalars(select(Workspace).order_by(Workspace.created_at))]
    rows = db.execute(
        select(Workspace, WorkspaceMember.role)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
        .order_by(Workspace.created_at)
    ).all()
    return [(w, r) for w, r in rows]


def counts(db: Session, workspace_ids: list[str]) -> dict[str, dict[str, int]]:
    out = {wid: {"dataset_count": 0, "dashboard_count": 0, "member_count": 0} for wid in workspace_ids}
    if not workspace_ids:
        return out
    for model, key in ((Dataset, "dataset_count"), (Dashboard, "dashboard_count"), (WorkspaceMember, "member_count")):
        for wid, n in db.execute(
            select(model.workspace_id, func.count()).where(model.workspace_id.in_(workspace_ids)).group_by(model.workspace_id)
        ):
            out[wid][key] = n
    return out


def members(db: Session, workspace_id: str) -> list[tuple[WorkspaceMember, User]]:
    return list(
        db.execute(
            select(WorkspaceMember, User)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id == workspace_id)
            .order_by(WorkspaceMember.created_at)
        ).all()
    )


def get_member(db: Session, workspace_id: str, member_id: str) -> WorkspaceMember | None:
    return db.scalar(
        select(WorkspaceMember).where(WorkspaceMember.id == member_id, WorkspaceMember.workspace_id == workspace_id)
    )


def admin_count(db: Session, workspace_id: str) -> int:
    return db.scalar(
        select(func.count()).select_from(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.role == "workspace_admin"
        )
    ) or 0


def activity(db: Session, workspace_id: str, offset: int, limit: int):
    total = db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.workspace_id == workspace_id)) or 0
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.workspace_id == workspace_id)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return rows, total
