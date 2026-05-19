#!/usr/bin/env python3
"""Quick latency probe for chat + Prometheus histograms (local dev)."""

from __future__ import annotations

import argparse
import asyncio
import os
import statistics
import time
import uuid

import httpx


async def _one_chat(
    client: httpx.AsyncClient,
    *,
    base_url: str,
    token: str,
    tenant_id: str,
    message: str,
    use_rag: bool,
    stream: bool,
) -> float:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    body = {
        "tenant_id": tenant_id,
        "session_id": str(uuid.uuid4()),
        "messages": [{"role": "user", "content": message}],
        "use_rag": use_rag,
    }
    path = "/api/v1/chat/completions/stream" if stream else "/api/v1/chat/completions"
    t0 = time.perf_counter()
    if stream:
        async with client.stream("POST", f"{base_url}{path}", json=body, headers=headers, timeout=180.0) as resp:
            resp.raise_for_status()
            first_token_at: float | None = None
            async for line in resp.aiter_lines():
                if line.startswith("data:") and first_token_at is None:
                    first_token_at = time.perf_counter()
            _ = first_token_at
    else:
        r = await client.post(f"{base_url}{path}", json=body, headers=headers, timeout=180.0)
        r.raise_for_status()
    return time.perf_counter() - t0


def _percentile(samples: list[float], p: float) -> float:
    if not samples:
        return 0.0
    ordered = sorted(samples)
    idx = min(len(ordered) - 1, int(len(ordered) * p))
    return ordered[idx]


async def main() -> None:
    parser = argparse.ArgumentParser(description="Profile cloud-copilot chat latency")
    parser.add_argument("--base-url", default=os.getenv("COPILOT_BASE_URL", "http://127.0.0.1:8020"))
    parser.add_argument("--token", default=os.getenv("COPILOT_JWT", ""))
    parser.add_argument("--tenant-id", default=os.getenv("COPILOT_TENANT_ID", ""))
    parser.add_argument("--message", default="Resuma em uma frase o que é HPE GreenLake.")
    parser.add_argument("--iterations", type=int, default=5)
    parser.add_argument("--no-rag", action="store_true")
    parser.add_argument("--stream", action="store_true")
    args = parser.parse_args()
    if not args.token or not args.tenant_id:
        raise SystemExit("Defina --token e --tenant-id (ou COPILOT_JWT / COPILOT_TENANT_ID)")

    samples: list[float] = []
    async with httpx.AsyncClient() as client:
        for i in range(args.iterations):
            elapsed = await _one_chat(
                client,
                base_url=args.base_url.rstrip("/"),
                token=args.token,
                tenant_id=args.tenant_id,
                message=args.message,
                use_rag=not args.no_rag,
                stream=args.stream,
            )
            samples.append(elapsed)
            print(f"  run {i + 1}: {elapsed:.2f}s")

    print("\n--- summary ---")
    print(f"mean: {statistics.mean(samples):.2f}s")
    print(f"p50:  {_percentile(samples, 0.50):.2f}s")
    print(f"p95:  {_percentile(samples, 0.95):.2f}s")
    print(f"p99:  {_percentile(samples, 0.99):.2f}s")
    print(f"\nPrometheus: {args.base_url}/api/v1/metrics")
    print("  cloud_copilot_chat_latency_seconds")
    print("  cloud_copilot_rag_retrieval_latency_seconds")
    print("  cloud_copilot_llm_latency_seconds")


if __name__ == "__main__":
    asyncio.run(main())
