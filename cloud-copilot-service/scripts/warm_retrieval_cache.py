#!/usr/bin/env python3
"""Warm enterprise retrieval cache (Redis) with common operational queries."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.cache.retrieval.warming import DEFAULT_WARM_QUERIES, warm_retrieval_cache
from app.config.settings import get_settings


async def main() -> int:
    parser = argparse.ArgumentParser(description="Warm Conversys retrieval cache in Redis")
    parser.add_argument("--tenant-id", required=True, help="Tenant UUID")
    parser.add_argument("--query", action="append", dest="queries", help="Extra query to warm")
    args = parser.parse_args()

    tenant_id = UUID(args.tenant_id)
    queries = list(args.queries) if args.queries else None
    result = await warm_retrieval_cache(tenant_id, queries, settings=get_settings())
    print(result)
    return 0 if result.get("errors", 0) == 0 else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
