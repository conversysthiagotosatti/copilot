"""Apply all SQL migrations in infra/postgres/migrations (idempotent tracking)."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS_DIR = ROOT / "infra" / "postgres" / "migrations"


def _load_env() -> None:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip())


def _database_url() -> str:
    raw = os.environ.get(
        "DATABASE_URL",
        "postgresql://cloudcopilot:cloudcopilot@127.0.0.1:5432/cloudcopilot",
    )
    url = raw.replace("postgresql://", "postgresql+asyncpg://", 1)
    if not url.startswith("postgresql+asyncpg://"):
        url = f"postgresql+asyncpg://{url.split('://', 1)[-1]}"
    return url


def _statements(sql: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        buf.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            buf = []
            if stmt:
                parts.append(stmt)
    if buf:
        tail = "\n".join(buf).strip().rstrip(";").strip()
        if tail:
            parts.append(tail)
    return parts


async def _table_exists(conn, name: str) -> bool:
    row = await conn.scalar(
        text(
            "SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = :t"
        ),
        {"t": name},
    )
    return bool(row)


async def _mark_applied(conn, filename: str) -> None:
    await conn.execute(
        text(
            """
            INSERT INTO schema_migrations (filename)
            VALUES (:f)
            ON CONFLICT (filename) DO NOTHING
            """
        ),
        {"f": filename},
    )


async def _apply_file(engine, path: Path) -> None:
    name = path.name
    sql = path.read_text(encoding="utf-8")
    stmts = _statements(sql)
    async with engine.begin() as conn:
        for stmt in stmts:
            try:
                await conn.execute(text(stmt))
            except Exception as exc:
                err = str(exc).lower()
                if "already exists" in err or "duplicate" in err:
                    continue
                if "insufficientprivilege" in err.replace(" ", "") or "permission denied" in err:
                    continue
                raise
        await _mark_applied(conn, name)


async def main() -> int:
    _load_env()
    url = _database_url()
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    if not files:
        print(f"No migrations in {MIGRATIONS_DIR}")
        return 1

    engine = create_async_engine(url, pool_pre_ping=True)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    filename VARCHAR(256) PRIMARY KEY,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                )
                """
            )
        )

    for path in files:
        name = path.name
        async with engine.connect() as conn:
            done = await conn.scalar(
                text("SELECT 1 FROM schema_migrations WHERE filename = :f"),
                {"f": name},
            )
        if done:
            print(f"SKIP: {name}")
            continue

        if name == "003_agent_runtime.sql":
            async with engine.connect() as conn:
                if await _table_exists(conn, "agent_runtime_workflow_runs"):
                    async with engine.begin() as conn2:
                        await _mark_applied(conn2, name)
                    print(f"SKIP (tables exist): {name}")
                    continue

        print(f"Applying {name}...")
        try:
            await _apply_file(engine, path)
            print(f"OK: {name}")
        except Exception as exc:
            print(f"FAIL: {name} — {exc}")
            await engine.dispose()
            return 1

    async with engine.connect() as conn:
        applied = (
            await conn.execute(
                text("SELECT filename FROM schema_migrations ORDER BY filename")
            )
        ).fetchall()
        judge = await _table_exists(conn, "judge_results")
        rag_g = await _table_exists(conn, "rag_groundedness_scores")
    await engine.dispose()

    print("\nApplied migrations:")
    for row in applied:
        print(f"  - {row[0]}")
    print(f"judge_results: {'yes' if judge else 'no'}")
    print(f"rag_groundedness_scores: {'yes' if rag_g else 'no'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
