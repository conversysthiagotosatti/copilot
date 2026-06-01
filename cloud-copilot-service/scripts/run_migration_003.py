"""Apply 003_agent_runtime.sql to PostgreSQL."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "infra" / "postgres" / "migrations" / "003_agent_runtime.sql"


def _urls() -> list[str]:
    env_url = os.environ.get("DATABASE_URL", "")
    if env_url:
        u = env_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if not u.startswith("postgresql+asyncpg://"):
            u = f"postgresql+asyncpg://{u.split('://', 1)[-1]}"
        return [u]
    return [
        "postgresql+asyncpg://cloudcopilot:cloudcopilot@127.0.0.1:5432/cloudcopilot",
        "postgresql+asyncpg://postgres:123@127.0.0.1:5432/cloudcopilot",
        "postgresql+asyncpg://postgres:123@127.0.0.1:5432/copilot_cloud_marketplace",
    ]


async def _ensure_cloudcopilot_db() -> None:
    admin = create_async_engine(
        "postgresql+asyncpg://postgres:123@127.0.0.1:5432/postgres",
        isolation_level="AUTOCOMMIT",
    )
    try:
        async with admin.connect() as conn:
            exists = await conn.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = 'cloudcopilot'")
            )
            if not exists:
                await conn.execute(text("CREATE DATABASE cloudcopilot"))
                print("Created database: cloudcopilot")
            role = await conn.scalar(
                text("SELECT 1 FROM pg_roles WHERE rolname = 'cloudcopilot'")
            )
            if not role:
                await conn.execute(
                    text("CREATE USER cloudcopilot WITH PASSWORD 'cloudcopilot'")
                )
                print("Created user: cloudcopilot")
            await conn.execute(
                text("GRANT ALL PRIVILEGES ON DATABASE cloudcopilot TO cloudcopilot")
            )
    finally:
        await admin.dispose()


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


async def _apply(url: str) -> bool:
    sql = MIGRATION.read_text(encoding="utf-8")
    engine = create_async_engine(url, pool_pre_ping=True)
    try:
        async with engine.begin() as conn:
            for stmt in _statements(sql):
                await conn.execute(text(stmt))
        async with engine.connect() as conn:
            rows = (
                await conn.execute(
                    text(
                        """
                        SELECT tablename FROM pg_tables
                        WHERE schemaname = 'public'
                          AND tablename LIKE 'agent_runtime_%'
                        ORDER BY tablename
                        """
                    )
                )
            ).fetchall()
        print(f"Migration applied: {url.split('@', 1)[-1]}")
        print("Tables:", [r[0] for r in rows])
        return True
    except Exception as exc:
        print(f"Failed {url.split('@', 1)[-1]}: {exc}")
        return False
    finally:
        await engine.dispose()


async def main() -> int:
    if not MIGRATION.is_file():
        print(f"Migration file not found: {MIGRATION}")
        return 1

    try:
        await _ensure_cloudcopilot_db()
    except Exception as exc:
        print(f"Note: could not ensure cloudcopilot DB ({exc})")

    for url in _urls():
        if await _apply(url):
            return 0

    print("Could not connect to PostgreSQL. Start Postgres and check DATABASE_URL.")
    return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
