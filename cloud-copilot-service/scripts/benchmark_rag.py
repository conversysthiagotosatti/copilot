#!/usr/bin/env python3
"""Benchmark RAG pipeline latency (P50/P95/P99) for a tenant."""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
from pathlib import Path
from uuid import UUID

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config.settings import get_settings
from app.rag.pipeline.orchestrator import retrieve_via_pipeline


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, int(p * (len(s) - 1)))
    return s[idx]


def _parse_openai_key_stdout(stdout: str) -> str:
    """Django shell pode imprimir banner; extrai linha que parece API key."""
    for line in reversed(stdout.splitlines()):
        token = line.strip()
        if token.startswith("sk-") and len(token) > 20:
            return token
    return stdout.strip()


def _mint_token(base_url: str, tenant_id: str) -> str:
    r = httpx.get(
        f"{base_url.rstrip('/')}/playground/mint-jwt",
        params={"tenant_id": tenant_id},
        timeout=10.0,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _run_via_api(
    *,
    base_url: str,
    token: str,
    tenant_id: str,
    query: str,
    openai_api_key: str | None = None,
) -> tuple[float, int]:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    body = {"tenant_id": tenant_id, "query": query, "top_k": 10, "multi_query": False}
    if openai_api_key:
        body["openai_api_key"] = openai_api_key
    t0 = time.perf_counter()
    r = httpx.post(
        f"{base_url.rstrip('/')}/api/v1/rag/query",
        json=body,
        headers=headers,
        timeout=120.0,
    )
    r.raise_for_status()
    data = r.json()
    ms = (time.perf_counter() - t0) * 1000
    return ms, len(data.get("chunks") or [])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", default=os.getenv("COPILOT_TENANT_ID", ""))
    parser.add_argument("--query", default="Como criar uma VM no VMware?")
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument(
        "--via-api",
        action="store_true",
        help="Mede via HTTP no cloud-copilot em execucao (evita lock do Qdrant local).",
    )
    parser.add_argument("--base-url", default=os.getenv("COPILOT_BASE_URL", "http://127.0.0.1:8020"))
    parser.add_argument("--token", default=os.getenv("COPILOT_JWT", ""))
    parser.add_argument("--openai-api-key", default=os.getenv("OPENAI_API_KEY", ""))
    parser.add_argument(
        "--cliente-id",
        type=int,
        default=int(os.getenv("COPILOT_DEFAULT_CLIENTE_ID", "1") or 1),
        help="Busca OPENAI_API_KEY no ParametroCliente (marketplace Django).",
    )
    args = parser.parse_args()

    openai_key = (args.openai_api_key or "").strip()
    if not openai_key and args.cliente_id:
        marketplace_root = ROOT.parent / "copilot-cloud-marketplace"
        mp_py = marketplace_root / ".venv" / "Scripts" / "python.exe"
        if marketplace_root.is_dir() and mp_py.is_file():
            import subprocess

            proc = subprocess.run(
                [
                    str(mp_py),
                    "manage.py",
                    "shell",
                    "-c",
                    "from cloud_marketplace_copilot.services.openai_key import resolve_openai_api_key; "
                    f"print(resolve_openai_api_key({args.cliente_id}), end='')",
                ],
                cwd=str(marketplace_root),
                capture_output=True,
                text=True,
                timeout=60,
            )
            if proc.returncode == 0:
                openai_key = _parse_openai_key_stdout(proc.stdout or "")
                if openai_key:
                    print(f"OpenAI key carregada do marketplace (cliente_id={args.cliente_id})")
            else:
                print(proc.stderr or proc.stdout, file=sys.stderr)
    if not args.tenant_id:
        raise SystemExit("Informe --tenant-id ou COPILOT_TENANT_ID")

    settings = get_settings()
    tenant_id = UUID(args.tenant_id)
    latencies: list[float] = []
    token = args.token
    if args.via_api and not token:
        token = _mint_token(args.base_url, args.tenant_id)
        print(f"JWT obtido via playground (tenant={args.tenant_id})")

    for i in range(args.warmup + args.runs):
        t0 = time.perf_counter()
        if args.via_api:
            ms, n_chunks = _run_via_api(
                base_url=args.base_url,
                token=token,
                tenant_id=args.tenant_id,
                query=args.query,
                openai_api_key=openai_key or None,
            )
        else:
            chunks = retrieve_via_pipeline(
                tenant_id,
                args.query,
                settings=settings,
                openai_api_key=openai_key or None,
            )
            ms = (time.perf_counter() - t0) * 1000
            n_chunks = len(chunks)
        if i >= args.warmup:
            latencies.append(ms)
            print(f"run {i - args.warmup + 1}: {ms:.1f}ms chunks={n_chunks}")

    print("---")
    print(f"P50: {percentile(latencies, 0.5):.1f}ms")
    print(f"P95: {percentile(latencies, 0.95):.1f}ms")
    print(f"P99: {percentile(latencies, 0.99):.1f}ms")
    print(f"mean: {statistics.mean(latencies):.1f}ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
