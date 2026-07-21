#!/usr/bin/env python3
"""Run complete dancing-links instances over a range of interval lengths."""

from __future__ import annotations

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


def probe(n: int, seconds: int, min_modulus: int, seed: int) -> dict:
    completed = subprocess.run(
        [
            "./search_dancing_links",
            "--n",
            str(n),
            "--seconds",
            str(seconds),
            "--min-modulus",
            str(min_modulus),
            "--seed",
            str(seed + 104729 * n),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    row = json.loads(completed.stdout)
    row["seed"] = seed + 104729 * n
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--stop", type=int, required=True)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--min-modulus", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20260720)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                probe, n, args.seconds, args.min_modulus, args.seed
            ): n
            for n in range(args.start, args.stop + 1)
        }
        with args.output.open("a", encoding="utf-8") as handle:
            for future in as_completed(futures):
                row = future.result()
                line = json.dumps(row, separators=(",", ":"))
                print(line, flush=True)
                handle.write(line + "\n")
                handle.flush()


if __name__ == "__main__":
    main()
