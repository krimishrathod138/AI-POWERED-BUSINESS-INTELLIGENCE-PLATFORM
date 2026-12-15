from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_super_admin
from app.core.database import get_db
from app.models import AuditLog, Dataset, User, Workspace
from app.repositories import user_repo
from app.schemas.auth import AdminUserUpdateIn, ProfileUpdateIn, UserOut
from app.schemas.common import Page, paginate_params
from app.services import audit_service

router = APIRouter(tags=["Users"])


@router.patch("/users/me", response_model=UserOut)
def update_profile(body: ProfileUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value.strip() if isinstance(value, str) else value)
    db.commit()
    return user


# ---------------------------------------------------------------- administration (super admin only)
@router.get("/admin/users", response_model=Page[UserOut], tags=["Administration"])
def admin_list_users(
    page: int = 1,
    page_size: int = 25,
    q: str | None = Query(default=None, max_length=100),
    _: User = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    offset, limit = paginate_params(page, page_size)
    rows, total = user_repo.list_users(db, offset, limit, q)
    return Page(items=[UserOut.model_validate(r) for r in rows], total=total, page=page, page_size=limit)


@router.patch("/admin/users/{user_id}", response_model=UserOut, tags=["Administration"])
def admin_update_user(
    user_id: str, body: AdminUserUpdateIn, admin: User = Depends(require_super_admin), db: Session = Depends(get_db)
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if target.id == admin.id and (body.role == "user" or body.is_active is False):
        raise HTTPException(400, "You cannot demote or deactivate yourself")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(target, field, value)
    audit_service.record(db, "admin.user_updated", user_id=admin.id, entity_type="user", entity_id=target.id,
                         details=body.model_dump(exclude_unset=True), commit=False)
    db.commit()
    return target


@router.get("/admin/stats", tags=["Administration"])
def admin_stats(_: User = Depends(require_super_admin), db: Session = Depends(get_db)):
    return {
        "users": db.scalar(select(func.count()).select_from(User)),
        "active_users": db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(True))),
        "workspaces": db.scalar(select(func.count()).select_from(Workspace)),
        "datasets": db.scalar(select(func.count()).select_from(Dataset)),
        "storage_bytes": db.scalar(select(func.coalesce(func.sum(Dataset.file_size), 0))),
    }


@router.get("/admin/audit-logs", tags=["Administration"])
def admin_audit_logs(
    page: int = 1, page_size: int = 50, _: User = Depends(require_super_admin), db: Session = Depends(get_db)
):
    offset, limit = paginate_params(page, page_size)
    total = db.scalar(select(func.count()).select_from(AuditLog))
    rows = db.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": a.id, "action": a.action, "user_email": email, "workspace_id": a.workspace_id,
                "entity_type": a.entity_type, "entity_id": a.entity_id, "details": a.details,
                "ip_address": a.ip_address, "created_at": a.created_at,
            }
            for a, email in rows
        ],
        "total": total, "page": page, "page_size": limit,
    }
