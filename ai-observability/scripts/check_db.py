import asyncio
from sqlalchemy import text
from app.repositories.postgres import get_session_factory


async def main():
    f = get_session_factory()
    async with f() as db:
        for q in [
            "SELECT COUNT(*) FROM telemetry_events",
            "SELECT tenant_id, COUNT(*) FROM telemetry_events GROUP BY tenant_id LIMIT 10",
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name LIKE '%telemetry%'",
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name LIKE 'cloud_marketplace%copilot%'",
        ]:
            try:
                r = await db.execute(text(q))
                print(q[:70], "->", r.fetchall())
            except Exception as e:
                print("ERR", q[:50], e)


if __name__ == "__main__":
    asyncio.run(main())
