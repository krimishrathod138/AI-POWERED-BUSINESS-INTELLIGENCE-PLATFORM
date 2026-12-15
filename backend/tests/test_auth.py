from tests.conftest import make_user


def test_register_validates_password_policy(client):
    r = client.post("/api/v1/auth/register", json={"email": "weak@example.com", "full_name": "Weak", "password": "alllowercase1"})
    assert r.status_code == 422


def test_register_duplicate_email(client, user):
    r = client.post("/api/v1/auth/register", json={"email": user["email"].upper(), "full_name": "Dup", "password": "StrongPass1!"})
    assert r.status_code == 409


def test_login_and_me(client, user):
    r = client.get("/api/v1/auth/me", headers=user["headers"])
    assert r.status_code == 200
    assert r.json()["email"] == user["email"]
    assert "password_hash" not in r.json()


def test_password_stored_with_argon2(client, user):
    from app.core.database import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        u = db.get(User, user["user"]["id"])
        assert u.password_hash.startswith("$argon2")


def test_login_wrong_password(client, user):
    r = client.post("/api/v1/auth/login", json={"email": user["email"], "password": "WrongPass1!"})
    assert r.status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "WrongPass1!"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Invalid email or password"


def test_protected_route_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_refresh_rotation_and_reuse_detection(client, user):
    old = user["refresh"]
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": old}, headers={"X-Token-Delivery": "body"})
    assert r.status_code == 200
    new = r.json()["refresh_token"]
    assert new != old
    # Re-using the rotated token is detected and revokes the whole family
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": old})
    assert r.status_code == 401
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": new})
    assert r.status_code == 401


def test_logout_revokes_refresh(client, user):
    r = client.post("/api/v1/auth/logout", json={"refresh_token": user["refresh"]})
    assert r.status_code == 204
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": user["refresh"]})
    assert r.status_code == 401


def test_forgot_and_reset_password(client, user):
    r = client.post("/api/v1/auth/forgot-password", json={"email": user["email"]})
    assert r.status_code == 200
    token = r.json()["dev_reset_token"]
    assert token
    # unknown email returns identical message, no token
    r2 = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r2.json()["message"] == r.json()["message"]
    assert r2.json()["dev_reset_token"] is None

    r = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "NewStrong2@"})
    assert r.status_code == 200
    # token single-use
    r = client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "NewStrong3@"})
    assert r.status_code == 400
    assert client.post("/api/v1/auth/login", json={"email": user["email"], "password": "NewStrong2@"}).status_code == 200
    # existing refresh tokens revoked
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": user["refresh"]}).status_code == 401


def test_forgot_password_sends_email_when_smtp_configured(client, user, monkeypatch, caplog):
    import smtplib
    from urllib.parse import unquote

    from app.core.config import get_settings

    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            sent.append({"host": host, "port": port})

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            sent[-1]["tls"] = True

        def login(self, u, p):
            sent[-1]["login"] = u

        def send_message(self, msg):
            sent[-1]["msg"] = msg

    s = get_settings()
    monkeypatch.setattr(s, "smtp_host", "smtp.test.local")
    monkeypatch.setattr(s, "smtp_username", "mailer")
    monkeypatch.setattr(s, "frontend_url", "https://bi.example.com/")
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    caplog.set_level("DEBUG")

    r = client.post("/api/v1/auth/forgot-password", json={"email": user["email"]})
    assert r.status_code == 200 and r.json()["dev_reset_token"] is None  # emailed, not returned
    assert len(sent) == 1 and sent[0]["tls"] and sent[0]["login"] == "mailer"
    msg = sent[0]["msg"]
    assert msg["To"] == user["email"] and "Reset" in msg["Subject"]
    body = msg.get_content()
    link = next(w for w in body.split() if w.startswith("https://bi.example.com/reset-password?token="))
    token = unquote(link.split("token=", 1)[1])
    assert token not in caplog.text  # the secret never reaches the logs
    assert client.post("/api/v1/auth/reset-password", json={"token": token, "new_password": "Mailed9#Pass"}).status_code == 200

    # unknown account: same answer, no email
    r2 = client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert r2.json()["message"] == r.json()["message"] and len(sent) == 1


def test_profile_update(client, user):
    r = client.patch("/api/v1/users/me", headers=user["headers"], json={"full_name": "Alice Updated", "theme": "dark"})
    assert r.status_code == 200
    assert r.json()["theme"] == "dark"


def test_admin_routes_require_super_admin(client):
    u = make_user(client, "regular")
    assert u["user"]["role"] == "user"
    assert client.get("/api/v1/admin/users", headers=u["headers"]).status_code == 403
    r = client.post("/api/v1/auth/login", json={"email": "root@example.com", "password": "RootPass123!"})
    admin_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.get("/api/v1/admin/users", headers=admin_headers)
    assert r.status_code == 200 and r.json()["total"] >= 2


def test_browser_login_keeps_refresh_token_out_of_body(client, user):
    """Default (browser) login: refresh token only in an httpOnly cookie, never readable by JS."""
    r = client.post("/api/v1/auth/login", json={"email": user["email"], "password": user["password"]})
    assert r.status_code == 200
    assert r.json()["refresh_token"] is None
    cookie = r.headers["set-cookie"]
    assert "iq_refresh=" in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie.replace("samesite", "SameSite")
    # cookie-based refresh works
    client.cookies.clear()
    client.cookies.set("iq_refresh", r.cookies["iq_refresh"], path="/api/v1/auth")
    r2 = client.post("/api/v1/auth/refresh")
    assert r2.status_code == 200 and r2.json()["access_token"] and r2.json()["refresh_token"] is None