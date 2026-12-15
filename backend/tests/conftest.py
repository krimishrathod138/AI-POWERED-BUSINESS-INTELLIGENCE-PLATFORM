"""Test fixtures: isolated DB + temp storage per test session.

SQLite by default; set TEST_DATABASE_URL (e.g. an empty PostgreSQL database) to run the suite against PostgreSQL.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="insightiq-test-"))
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{(_TMP / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_TMP / "storage")
os.environ["ENVIRONMENT"] = "test"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["JOB_SWEEPER_ENABLED"] = "false"  # tests call job_recovery directly
os.environ["SMTP_HOST"] = ""  # never send real email from tests
# TEST_REDIS_URL=fakeredis:// (or a real redis://) runs the whole suite with the shared rate limiter and KPI cache.
os.environ["REDIS_URL"] = os.environ.get("TEST_REDIS_URL", "")
os.environ["AI_PROVIDER"] = "none"  # deterministic engine unless a test overrides it
os.environ["AI_ROUTING"] = "llm_first"  # ignore a developer's local .env

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402,F401
from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

SAMPLE_DIR = Path(__file__).resolve().parents[2] / "data" / "sample"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session", autouse=True)
def _db():
    Base.metadata.drop_all(engine)  # clean slate (matters for a reused PostgreSQL test database)
    Base.metadata.create_all(engine)
    # First account becomes super admin – create it up front so test users are regular users.
    from app.core.database import SessionLocal
    from app.services import auth_service

    with SessionLocal() as db:
        auth_service.register(db, "root@example.com", "Root Admin", "RootPass123!")
    yield
    engine.dispose()
    shutil.rmtree(_TMP, ignore_errors=True)


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


_counter = {"n": 0}


def make_user(client: TestClient, name: str = "user") -> dict:
    """Register + login a fresh user, return {'headers', 'user', 'email', 'password'}."""
    _counter["n"] += 1
    email = f"{name}{_counter['n']}@example.com"
    password = "StrongPass1!"
    r = client.post("/api/v1/auth/register", json={"email": email, "full_name": f"{name.title()} Tester", "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password}, headers={"X-Token-Delivery": "body"})
    assert r.status_code == 200, r.text
    data = r.json()
    return {
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
        "user": data["user"],
        "email": email,
        "password": password,
        "refresh": data["refresh_token"],
    }


def create_workspace(client: TestClient, u: dict, name: str = "Acme Corp") -> str:
    r = client.post("/api/v1/workspaces", headers=u["headers"], json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def upload_dataset(client: TestClient, u: dict, ws: str, path: Path, name: str | None = None,
                   sheet: str | None = None, content: bytes | None = None, filename: str | None = None) -> dict:
    data = content if content is not None else path.read_bytes()
    fname = filename or path.name
    r = client.post(f"/api/v1/workspaces/{ws}/uploads", headers=u["headers"], files={"file": (fname, data)})
    assert r.status_code == 200, r.text
    staged = r.json()
    r = client.post(
        f"/api/v1/workspaces/{ws}/uploads/{staged['upload_id']}/import", headers=u["headers"],
        json={"name": name or fname.rsplit(".", 1)[0], "sheet": sheet, "allow_duplicate": True},
    )
    assert r.status_code == 201, r.text
    ds_id = r.json()["id"]
    r = client.get(f"/api/v1/workspaces/{ws}/datasets/{ds_id}", headers=u["headers"])
    assert r.json()["status"] == "ready", r.json()
    return r.json()


@pytest.fixture()
def user(client):
    return make_user(client, "alice")


@pytest.fixture()
def other_user(client):
    return make_user(client, "mallory")
