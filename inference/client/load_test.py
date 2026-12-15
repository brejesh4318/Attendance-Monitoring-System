"""Tiny load generator so you can watch the Grafana dashboard react.

    python inference/client/load_test.py --concurrency 1 4 16 --requests 32

For each concurrency level it fires N streaming requests, keeping C in flight,
and prints client-side TTFT / inter-token latency / end-to-end latency and
total output throughput. Expected pattern on one GPU:

  * concurrency up  -> total tokens/s goes UP (batching is nearly free)
  * concurrency up  -> per-request ITL and TTFT go UP a bit
  * past capacity   -> "waiting" rises in Grafana and TTFT jumps (queueing)

The knee of that curve is your server's real capacity. For a more rigorous
benchmark use vLLM's own tool:  vllm bench serve --help
"""
from __future__ import annotations

import argparse
import asyncio
import os
import random
import statistics
import time

from openai import AsyncOpenAI

BASE_URL = os.getenv("VLLM_BASE_URL", "http://localhost:8000/v1")
API_KEY = os.getenv("VLLM_API_KEY", "change-me")
MODEL = os.getenv("VLLM_MODEL", "attendance-llm")

SYSTEM = "You are an assistant for an HR attendance monitoring system. Answer concisely."
NAMES = ["Asha", "Ravi", "Meena", "Arjun", "Priya", "Karan", "Divya", "Sanjay", "Neha", "Vikram"]


def fake_prompt() -> str:
    rows = ["name,date,status,in_time,out_time"]
    for d in range(1, 21):
        for n in random.sample(NAMES, 6):
            status = random.choice(["Present"] * 6 + ["Absent", "Late", "Leave"])
            rows.append(f"{n},2026-12-{d:02d},{status},09:{random.randint(0, 45):02d},18:{random.randint(0, 59):02d}")
    return "\n".join(rows) + "\n\nWho has the worst attendance and why? Give 3 bullets."


async def one(client: AsyncOpenAI, max_tokens: int) -> dict:
    t0 = time.perf_counter()
    first = None
    stamps = []
    out_tokens = 0
    stream = await client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": fake_prompt()}],
        max_tokens=max_tokens,
        temperature=0.7,
        stream=True,
        stream_options={"include_usage": True},
    )
    async for chunk in stream:
        if chunk.usage:
            out_tokens = chunk.usage.completion_tokens
        if chunk.choices and chunk.choices[0].delta.content:
            now = time.perf_counter()
            if first is None:
                first = now
            stamps.append(now)
    end = time.perf_counter()
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    return {
        "ttft": (first or end) - t0,
        "itl": statistics.mean(gaps) if gaps else 0.0,
        "e2e": end - t0,
        "tokens": out_tokens,
    }


def pct(values: list[float], p: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))]


async def run_level(concurrency: int, n: int, max_tokens: int) -> None:
    client = AsyncOpenAI(base_url=BASE_URL, api_key=API_KEY)
    sem = asyncio.Semaphore(concurrency)

    async def guarded():
        async with sem:
            return await one(client, max_tokens)

    t0 = time.perf_counter()
    results = await asyncio.gather(*(guarded() for _ in range(n)))
    wall = time.perf_counter() - t0
    ttft = [r["ttft"] for r in results]
    itl = [r["itl"] for r in results]
    e2e = [r["e2e"] for r in results]
    toks = sum(r["tokens"] for r in results)
    print(
        f"{concurrency:>5} | {pct(ttft, 50):6.2f} {pct(ttft, 95):6.2f} | "
        f"{pct(itl, 50) * 1000:6.1f} {pct(itl, 95) * 1000:6.1f} | "
        f"{pct(e2e, 50):6.2f} {pct(e2e, 95):6.2f} | {toks / wall:8.1f} | {n / wall:5.2f}"
    )


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--concurrency", type=int, nargs="+", default=[1, 4, 16])
    ap.add_argument("--requests", type=int, default=32, help="requests per concurrency level")
    ap.add_argument("--max-tokens", type=int, default=200)
    args = ap.parse_args()

    print("conc. | TTFT p50  p95 (s) | ITL p50 p95 (ms) | E2E p50  p95 (s) | out tok/s | req/s")
    for c in args.concurrency:
        await run_level(c, args.requests, args.max_tokens)


if __name__ == "__main__":
    asyncio.run(main())
