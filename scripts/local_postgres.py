"""Start an embedded PostgreSQL server for local development (no Docker required).

Uses the `pgserver` pip package (bundled PostgreSQL binaries). Prints a DATABASE_URL.

    python scripts/local_postgres.py            # start (stays running until Ctrl+C)
    python scripts/local_postgres.py --check    # start, run alembic upgrade head + a smoke query, stop
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import pgserver
import psycopg

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "storage" / "pgdata"


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    srv = pgserver.get_server(str(DATA), cleanup_mode="stop")
    # pgserver's psql() helper breaks on paths containing spaces → talk to the server with psycopg.
    with psycopg.connect(srv.get_uri("postgres"), autocommit=True) as conn:
        if conn.execute("SELECT 1 FROM pg_database WHERE datname='insightiq'").fetchone() is None:
            conn.execute("CREATE DATABASE insightiq")
    uri = srv.get_uri("insightiq").replace("postgresql://", "postgresql+psycopg://", 1)
    print(f"DATABASE_URL={uri}", flush=True)
    if "--check" in sys.argv:
        env = {**__import__("os").environ, "DATABASE_URL": uri}
        backend = ROOT / "backend"
        py = backend / ".venv" / ("Scripts" if sys.platform == "win32" else "bin") / "python"
        r = subprocess.run([str(py), "-m", "alembic", "upgrade", "head"], cwd=backend, env=env)
        if r.returncode:
            return r.returncode
        r = subprocess.run([str(py), "-m", "alembic", "check"], cwd=backend, env=env)
        with psycopg.connect(srv.get_uri("insightiq")) as conn:
            tables = [t for (t,) in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY 1")]
        print(f"{len(tables)} tables: {', '.join(tables)}")
        return r.returncode
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
