#!/usr/bin/env python3
"""Probe exact choices for the least modulus of a three-hit IRDCS."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parent
BINARY = ROOT / "search_dancing_links"


def probe(n: int, modulus: int, seconds: int, seed: int) -> dict:
    completed = subprocess.run(
        [
            str(BINARY),
            "--n",
            str(n),
            "--seconds",
            str(seconds),
            "--min-modulus",
            str(modulus),
            "--require-modulus",
            str(modulus),
            "--seed",
            str(seed + 104729 * modulus),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    return json.loads(completed.stdout.strip().splitlines()[-1])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--seconds", type=int, default=10)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--start-modulus", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20260720)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    stop_modulus = (args.n - 1) // 2
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(probe, args.n, modulus, args.seconds, args.seed): modulus
            for modulus in range(args.start_modulus, stop_modulus + 1)
        }
        with args.output.open("w", encoding="utf-8") as handle:
            for future in concurrent.futures.as_completed(futures):
                result = future.result()
                result["required_modulus"] = futures[future]
                encoded = json.dumps(result, separators=(",", ":"))
                handle.write(encoded + "\n")
                handle.flush()
                print(
                    f"m={result['required_modulus']} {result['status']} "
                    f"nodes={result['nodes']}",
                    flush=True,
                )
                if result["status"] == "SAT":
                    for pending in futures:
                        pending.cancel()
                    print(encoded, flush=True)
                    return


if __name__ == "__main__":
    main()
