"""Database helpers. Connection comes from DATABASE_URL (see .env.example); no credentials are hard-coded beyond the local demo defaults."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_URL = "postgresql://analyst:analyst@localhost:5432/finsight"


def url(name: str | None = None) -> str:
    u = os.environ.get("DATABASE_URL", DEFAULT_URL)
    if name:
        u = u.rsplit("/", 1)[0] + "/" + name
    return u


def connect(db_url: str | None = None, **kw) -> psycopg.Connection:
    return psycopg.connect(db_url or url(), **kw)


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    conn.execute(path.read_text(encoding="utf-8"))


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def migrate(conn: psycopg.Connection) -> list[str]:
    """Apply sql/schema/*.sql in order, once each (tracked in public.schema_migrations)."""
    conn.execute("CREATE TABLE IF NOT EXISTS public.schema_migrations (filename text PRIMARY KEY, sha256 text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())")
    done = {r[0]: r[1] for r in conn.execute("SELECT filename, sha256 FROM public.schema_migrations")}
    applied = []
    for f in sorted((ROOT / "sql" / "schema").glob("*.sql")):
        digest = sha256(f)
        if f.name in done:
            if done[f.name] != digest:
                raise RuntimeError(f"Migration {f.name} changed after being applied; add a new migration instead.")
            continue
        conn.execute(f.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO public.schema_migrations (filename, sha256) VALUES (%s, %s)", (f.name, digest))
        applied.append(f.name)
    return applied
