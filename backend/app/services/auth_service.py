"""Authentication business logic: registration, login, refresh rotation, password reset."""
from __future__ import annotations

import logging
import uuid
from datetime import timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    password_policy_error,
    utcnow,
    verify_password,
)
from app.models import PasswordReset, RefreshToken, User
from app.repositories import user_repo
from app.services import audit_service

log = logging.getLogger("insightiq.auth")

# Pre-computed hash so failed logins for unknown emails take similar time (user enumeration defence).
_DUMMY_HASH = hash_password("dummy-password-For-timing-1")


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _check_policy(password: str) -> None:
    err = password_policy_error(password)
    if err:
        raise HTTPException(status_code=422, detail=err)


def register(db: Session, email: str, full_name: str, password: str, ip: str | None = None) -> User:
    _check_policy(password)
    if user_repo.get_by_email(db, email):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    # The very first account on a fresh install becomes the super admin.
    is_first = (db.scalar(select(func.count()).select_from(User)) or 0) == 0
    user = User(
        email=email.lower(),
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role="super_admin" if is_first else "user",
    )
    db.add(user)
    db.flush()
    audit_service.record(db, "user.register", user_id=user.id, entity_type="user", entity_id=user.id, ip=ip, commit=False)
    db.commit()
    return user


def _issue_tokens(db: Session, user: User, family_id: str | None = None, user_agent: str | None = None) -> tuple[str, str, RefreshToken]:
    s = get_settings()
    raw = new_opaque_token()
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        family_id=family_id or str(uuid.uuid4()),
        expires_at=utcnow() + timedelta(days=s.refresh_token_days),
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(rt)
    db.flush()
    return create_access_token(user.id, user.role), raw, rt


def login(db: Session, email: str, password: str, ip: str | None = None, user_agent: str | None = None):
    user = user_repo.get_by_email(db, email)
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not verify_password(password, user.password_hash):
        audit_service.record(db, "user.login_failed", user_id=user.id, ip=ip)
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")
    user.last_login_at = utcnow()
    access, refresh, _ = _issue_tokens(db, user, user_agent=user_agent)
    audit_service.record(db, "user.login", user_id=user.id, ip=ip, commit=False)
    db.commit()
    return user, access, refresh


def refresh(db: Session, raw_token: str, user_agent: str | None = None):
    """Rotate a refresh token. Re-use of a rotated token revokes the whole token family."""
    now = utcnow()
    rt = user_repo.get_refresh_by_hash(db, hash_token(raw_token))
    if rt is None:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if rt.revoked_at is not None:
        # Token reuse detected → likely theft. Kill the family.
        user_repo.revoke_family(db, rt.family_id, now)
        audit_service.record(db, "auth.refresh_reuse_detected", user_id=rt.user_id, commit=False)
        db.commit()
        log.warning("Refresh token reuse detected for user %s", rt.user_id)
        raise HTTPException(status_code=401, detail="Refresh token reuse detected; please log in again")
    if _aware(rt.expires_at) < now:
        raise HTTPException(status_code=401, detail="Refresh token expired")
    user = db.get(User, rt.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    access, new_raw, new_rt = _issue_tokens(db, user, family_id=rt.family_id, user_agent=user_agent)
    rt.revoked_at = now
    rt.replaced_by_id = new_rt.id
    db.commit()
    return user, access, new_raw


def logout(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    rt = user_repo.get_refresh_by_hash(db, hash_token(raw_token))
    if rt is not None:
        user_repo.revoke_family(db, rt.family_id, utcnow())
        db.commit()


def forgot_password(db: Session, email: str, ip: str | None = None) -> str | None:
    """Create a reset token. Always behaves the same whether or not the email exists."""
    user = user_repo.get_by_email(db, email)
    if user is None or not user.is_active:
        return None
    raw = new_opaque_token()
    db.add(
        PasswordReset(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=utcnow() + timedelta(minutes=get_settings().password_reset_minutes),
        )
    )
    audit_service.record(db, "user.password_reset_requested", user_id=user.id, ip=ip, commit=False)
    db.commit()
    # Emailed by the route when SMTP is configured. Never logged.
    return raw


def reset_password(db: Session, raw_token: str, new_password: str) -> None:
    _check_policy(new_password)
    pr = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == hash_token(raw_token)))
    now = utcnow()
    if pr is None or pr.used_at is not None or _aware(pr.expires_at) < now:
        raise HTTPException(status_code=400, detail="Reset link is invalid or has expired")
    user = db.get(User, pr.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="Reset link is invalid or has expired")
    user.password_hash = hash_password(new_password)
    pr.used_at = now
    user_repo.revoke_all_for_user(db, user.id, now)
    audit_service.record(db, "user.password_reset", user_id=user.id, commit=False)
    db.commit()


def change_password(db: Session, user: User, current: str, new: str) -> None:
    if not verify_password(current, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    _check_policy(new)
    user.password_hash = hash_password(new)
    audit_service.record(db, "user.password_changed", user_id=user.id, commit=False)
    db.commit()
