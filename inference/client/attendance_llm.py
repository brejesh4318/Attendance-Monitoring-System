"""Ask the local vLLM server questions about a downloaded attendance sheet.

    python inference/client/attendance_llm.py                       # newest file in downloads/
    python inference/client/attendance_llm.py --file downloads/x.xlsx \
        --question "Which employees were absent more than 3 days?"

Design notes (the "proper inference" part):
  * Numbers are computed in pandas, not by the model. LLMs are bad at counting
    rows; they are good at explaining a table you already computed.
  * The system prompt is identical on every call, so vLLM's prefix cache can
    reuse its KV blocks (watch "Prefix cache hit rate" in Grafana).
  * We stream the answer and time the first token (TTFT) client-side, so you
    can compare it with the server-side TTFT panel.
  * The table is trimmed to a token budget so we never exceed --max-model-len.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import pandas as pd
from openai import OpenAI

BASE_URL = os.getenv("VLLM_BASE_URL", "http://localhost:8000/v1")
API_KEY = os.getenv("VLLM_API_KEY", "change-me")
MODEL = os.getenv("VLLM_MODEL", "attendance-llm")

SYSTEM_PROMPT = (
    "You are an assistant for an HR attendance monitoring system. "
    "You receive an attendance table (CSV) and pre-computed statistics. "
    "Answer only from that data. If the data does not contain the answer, say so. "
    "Be concise; use bullet points and names/IDs exactly as they appear."
)

# Rough rule of thumb: ~4 characters per token for English/CSV text.
CHARS_PER_TOKEN = 4


def newest_sheet(folder: str = "downloads") -> Path:
    files = sorted(Path(folder).glob("*.xls*"), key=lambda p: p.stat().st_mtime)
    if not files:
        sys.exit(f"No .xls/.xlsx files in {folder}/ - run `python run.py` first or pass --file.")
    return files[-1]


def load_sheet(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path)
    # Report exports often have title rows above the real header; drop fully empty rows/cols.
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def quick_stats(df: pd.DataFrame) -> str:
    """Deterministic facts the model should not have to compute itself."""
    lines = [f"rows: {len(df)}", f"columns: {', '.join(df.columns)}"]
    for col in df.columns:
        s = df[col]
        if s.dtype == object and 1 < s.nunique() <= 12:  # status-like column, e.g. Present/Absent/Leave
            counts = s.value_counts().to_dict()
            lines.append(f"value counts for '{col}': {counts}")
    return "\n".join(lines)


def table_within_budget(df: pd.DataFrame, max_tokens: int) -> tuple[str, bool]:
    csv = df.to_csv(index=False)
    budget = max_tokens * CHARS_PER_TOKEN
    if len(csv) <= budget:
        return csv, False
    cut = csv[:budget].rsplit("\n", 1)[0]
    return cut, True


def ask(question: str, df: pd.DataFrame, table_tokens: int, max_tokens: int) -> None:
    table, truncated = table_within_budget(df, table_tokens)
    user = (
        f"Statistics:\n{quick_stats(df)}\n\n"
        f"Attendance table{' (TRUNCATED)' if truncated else ''}:\n{table}\n\n"
        f"Question: {question}"
    )
    client = OpenAI(base_url=BASE_URL, api_key=API_KEY)

    t0 = time.perf_counter()
    ttft = None
    n_chunks = 0
    stream = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}],
        temperature=0.2,          # low: we want factual, repeatable answers
        max_tokens=max_tokens,    # always cap output; unbounded output = unbounded latency
        stream=True,
        stream_options={"include_usage": True},
    )
    usage = None
    for chunk in stream:
        if chunk.usage:
            usage = chunk.usage
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta.content or ""
        if delta and ttft is None:
            ttft = time.perf_counter() - t0
        n_chunks += 1
        print(delta, end="", flush=True)
    total = time.perf_counter() - t0
    print("\n")
    if truncated:
        print("[warn] table was truncated to fit the context window; answer may be incomplete")
    if usage:
        decode = max(total - (ttft or 0), 1e-6)
        print(
            f"[stats] prompt={usage.prompt_tokens} tok, output={usage.completion_tokens} tok, "
            f"TTFT={ttft:.2f}s, total={total:.2f}s, decode speed={usage.completion_tokens / decode:.1f} tok/s"
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path)
    ap.add_argument("--question", default="Summarise attendance: who was absent or late most often?")
    ap.add_argument("--table-tokens", type=int, default=5000,
                    help="token budget for the CSV; keep it below MAX_MODEL_LEN minus max-tokens")
    ap.add_argument("--max-tokens", type=int, default=512)
    args = ap.parse_args()

    path = args.file or newest_sheet()
    print(f"Using {path}\n")
    ask(args.question, load_sheet(path), args.table_tokens, args.max_tokens)


if __name__ == "__main__":
    main()
