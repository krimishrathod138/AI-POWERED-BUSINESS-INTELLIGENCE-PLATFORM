from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import client_ip, get_current_user
from app.core import mailer
from app.core.config import get_settings
from app.core.database import get_db
from app.models import User
from app.schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    ForgotPasswordOut,
    LoginIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])
REFRESH_COOKIE = "iq_refresh"


def _set_refresh_cookie(response: Response, token: str) -> None:
    s = get_settings()
    samesite = s.refresh_cookie_samesite.lower()
    if samesite not in ("strict", "lax", "none"):
        samesite = "strict"
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.environment == "production" or samesite == "none",  # browsers drop SameSite=None without Secure
        samesite=samesite,
        path=f"{s.api_prefix}/auth",
    )


def _token_out(request: Request, user: User, access: str, refresh: str) -> TokenOut:
    # Browsers receive the refresh token only as an httpOnly cookie (not readable by JS / XSS).
    # Non-browser API clients may opt in to body delivery with the header `X-Token-Delivery: body`.
    in_body = request.headers.get("x-token-delivery", "").lower() == "body"
    return TokenOut(
        access_token=access,
        refresh_token=refresh if in_body else None,
        expires_in=get_settings().access_token_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    return auth_service.register(db, body.email, body.full_name, body.password, ip=client_ip(request))


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user, access, refresh = auth_service.login(
        db, body.email, body.password, ip=client_ip(request), user_agent=request.headers.get("user-agent")
    )
    _set_refresh_cookie(response, refresh)
    return _token_out(request, user, access, refresh)


@router.post("/refresh", response_model=TokenOut)
def refresh(
    request: Request,
    response: Response,
    body: RefreshIn | None = None,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    db: Session = Depends(get_db),
):
    raw = (body.refresh_token if body else None) or cookie_token
    if not raw:
        raise HTTPException(status_code=401, detail="Missing refresh token")
    user, access, new_refresh = auth_service.refresh(db, raw, user_agent=request.headers.get("user-agent"))
    _set_refresh_cookie(response, new_refresh)
    return _token_out(request, user, access, new_refresh)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    body: RefreshIn | None = None,
    cookie_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE),
    db: Session = Depends(get_db),
):
    auth_service.logout(db, (body.refresh_token if body else None) or cookie_token)
    s = get_settings()
    samesite = s.refresh_cookie_samesite.lower()
    if samesite == "none":  # a cross-site (embedded) browser only accepts the clearing cookie with the same attributes
        response.delete_cookie(REFRESH_COOKIE, path=f"{s.api_prefix}/auth", secure=True, httponly=True, samesite="none")
    else:
        response.delete_cookie(REFRESH_COOKIE, path=f"{s.api_prefix}/auth")
    response.status_code = 204
    return response


@router.post("/forgot-password", response_model=ForgotPasswordOut)
def forgot_password(body: ForgotPasswordIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    token = auth_service.forgot_password(db, body.email, ip=client_ip(request))
    out = ForgotPasswordOut(message="If an account exists for this email, a password reset link has been sent.")
    if token and mailer.enabled():
        # Sent after the response, so timing doesn't reveal whether the account exists.
        background.add_task(mailer.send_password_reset, body.email, token)
    elif token and get_settings().expose_reset_token:
        out.dev_reset_token = token  # development only: no mail server configured
    return out


@router.post("/reset-password")
def reset_password(body: ResetPasswordIn, db: Session = Depends(get_db)):
    auth_service.reset_password(db, body.token, body.new_password)
    return {"message": "Password updated. Please sign in with your new password."}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    auth_service.change_password(db, user, body.current_password, body.new_password)
    return {"message": "Password changed"}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
