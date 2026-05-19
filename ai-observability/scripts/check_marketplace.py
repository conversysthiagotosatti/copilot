import asyncio
from sqlalchemy import text
from app.repositories.postgres import get_session_factory


async def main():
    f = get_session_factory()
    async with f() as db:
        for q in [
            "SELECT COUNT(*) FROM cloud_marketplace_copilot_copilottrace",
            "SELECT COUNT(*) FROM cloud_marketplace_copilot_copilotmessage",
            "SELECT cliente_id, COUNT(*) FROM cloud_marketplace_copilot_copilottrace GROUP BY cliente_id ORDER BY 2 DESC LIMIT 5",
            "SELECT id, cliente_id, endpoint, latency_ms, created_at FROM cloud_marketplace_copilot_copilottrace ORDER BY created_at DESC LIMIT 3",
            "SELECT response_meta, request_meta FROM cloud_marketplace_copilot_copilottrace ORDER BY id DESC LIMIT 1",
            "SELECT role, prompt_tokens, completion_tokens, llm_model FROM cloud_marketplace_copilot_copilotmessage ORDER BY id DESC LIMIT 2",
        ]:
            r = await db.execute(text(q))
            print(r.fetchall())


if __name__ == "__main__":
    asyncio.run(main())
