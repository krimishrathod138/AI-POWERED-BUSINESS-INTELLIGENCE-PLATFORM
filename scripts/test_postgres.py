"""Run the backend test suite against a real PostgreSQL 16 (embedded via the `pgserver` pip package, no Docker).

    cd backend && .venv/Scripts/python ../scripts/test_postgres.py [extra pytest args]
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pgserver
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "storage" / "pgdata-test"


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    srv = pgserver.get_server(str(DATA), cleanup_mode="stop")
    with psycopg.connect(srv.get_uri("postgres"), autocommit=True) as conn:
        conn.execute("DROP DATABASE IF EXISTS insightiq_test")
        conn.execute("CREATE DATABASE insightiq_test")
    uri = srv.get_uri("insightiq_test").replace("postgresql://", "postgresql+psycopg://", 1)
    env = {**os.environ, "TEST_DATABASE_URL": uri}
    print("Running tests on embedded PostgreSQL", flush=True)
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:warnings", *sys.argv[1:]],
                          cwd=ROOT / "backend", env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main())
