r"""Run measured OmniMind AI engine benchmarks across configurations.

Compares `raw`, `harness`, and `harness_verified` on `factual`, `coding`, and
`reasoning` suites using the configured provider (defaults to `simulator` for fast
dry runs; pass `--provider ollama --model qwen3:4b` for live local measurements).

Usage (PowerShell):
    Set-Location "d:\harees_private\OmniMind AI"
    .\backend\.venv\Scripts\python.exe infrastructure\scripts\run_engine_benchmark.py --provider simulator --model omnimind-sim-v1
    .\backend\.venv\Scripts\python.exe infrastructure\scripts\run_engine_benchmark.py --provider ollama --model qwen3:4b --suites factual --max-questions 3
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.rsi.benchmark_engine import run_benchmark  # noqa: E402


async def _main() -> None:
    parser = argparse.ArgumentParser(description="OmniMind AI Engine Benchmark Runner")
    parser.add_argument("--provider", default="simulator", help="LLM provider (simulator | ollama | ...)")
    parser.add_argument("--model", default="omnimind-sim-v1", help="Model identifier")
    parser.add_argument("--suites", nargs="+", default=["factual", "coding", "reasoning"], help="Benchmark suites")
    parser.add_argument("--configs", nargs="+", default=["raw", "harness", "harness_verified"], help="Pipeline configs")
    parser.add_argument("--max-questions", type=int, default=5, help="Questions per suite")
    args = parser.parse_args()

    print(f"\nOmniMind AI Benchmark — provider={args.provider} model={args.model} max_questions={args.max_questions}\n")
    print("| Suite | Config | Questions | Accuracy | Avg Latency (ms) | Tokens/sec | Unsupported Ratio |")
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: |")

    for suite in args.suites:
        for cfg in args.configs:
            res = await run_benchmark(
                suite,
                configuration=cfg,
                provider=args.provider,
                model=args.model,
                max_questions=args.max_questions,
            )
            print(
                f"| {suite} | {cfg} | {res['total_questions']} | "
                f"{res['accuracy'] * 100:.1f}% | {res['avg_latency_ms']:.1f} | "
                f"{res['avg_tokens_per_sec']:.2f} | {res['avg_unsupported_ratio'] * 100:.1f}% |"
            )

    print("\nSaved JSON reports to benchmarks/evaluation_results/\n")


if __name__ == "__main__":
    asyncio.run(_main())
