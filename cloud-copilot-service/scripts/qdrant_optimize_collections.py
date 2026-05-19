#!/usr/bin/env python3
"""Optimize Qdrant collections: HNSW tuning + payload indexes for all tenant collections."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config.settings import get_settings
from app.rag.qdrant_client import build_qdrant_client
from app.rag.qdrant_optimize import ensure_collection_optimized


def main() -> int:
    parser = argparse.ArgumentParser(description="Optimize Qdrant RAG collections")
    parser.add_argument("--prefix", default=None, help="Filter collections by name prefix")
    args = parser.parse_args()
    settings = get_settings()
    client = build_qdrant_client(settings)
    names = [c.name for c in client.get_collections().collections]
    if args.prefix:
        names = [n for n in names if n.startswith(args.prefix)]
    if not names:
        print("No collections found.")
        return 0
    for name in sorted(names):
        ensure_collection_optimized(name, settings)
        print(f"optimized: {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
