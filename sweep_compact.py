#!/usr/bin/env python3
"""Run independent compact-search probes over many interval lengths."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BINARY = ROOT / "search_compact"


def probe(n: int, seconds: int, min_modulus: int, base_seed: int) -> dict:
    command = [
        str(BINARY),
        "--n",
        str(n),
        "--seconds",
        str(seconds),
        "--min-modulus",
        str(min_modulus),
        "--seed",
        str(base_seed + 1_000_003 * n),
        "--restart-nodes",
        "200000",
    ]
    completed = subprocess.run(command, text=True, capture_output=True, check=False)
    if not completed.stdout.strip():
        return {"n": n, "status": "PROCESS_ERROR", "stderr": completed.stderr}
    return json.loads(completed.stdout.strip().splitlines()[-1])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--stop", type=int, required=True)
    parser.add_argument("--seconds", type=int, default=2)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--min-modulus", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20260720)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                probe, n, args.seconds, args.min_modulus, args.seed
            ): n
            for n in range(args.start, args.stop + 1)
        }
        with args.output.open("w", encoding="utf-8") as handle:
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                encoded = json.dumps(result, separators=(",", ":"))
                handle.write(encoded + "\n")
                handle.flush()
                print(
                    f"n={result['n']} {result['status']} "
                    f"best={result.get('best_covered', '-')}",
                    flush=True,
                )
                if result.get("status") == "SAT":
                    for pending in futures:
                        pending.cancel()
                    print(encoded, flush=True)
                    return


if __name__ == "__main__":
    main()
