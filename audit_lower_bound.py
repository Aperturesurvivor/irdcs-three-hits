#!/usr/bin/env python3
"""Audit the recorded exhaustive-search coverage behind the lower bound."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def rows(name: str) -> list[dict]:
    return [
        json.loads(line)
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main() -> None:
    whole: dict[int, str] = {}
    for name in (
        "resolved-whole-n4-97.jsonl",
        "resolved-whole-n98-101.jsonl",
    ):
        for row in rows(name):
            whole[row["n"]] = row["status"]

    assert set(whole) == set(range(4, 102))
    assert all(status == "UNSAT" for status in whole.values())

    hard = rows("resolved-hard-n102-107.jsonl")
    for n in range(102, 108):
        branch_status: dict[int, str] = {}
        for row in rows(f"sweep-min-n{n}.jsonl"):
            branch_status[row["required_modulus"]] = row["status"]
        for row in hard:
            if row["n"] == n:
                branch_status[row["required_modulus"]] = row["status"]

        expected = set(range(4, (n - 1) // 2 + 1))
        assert set(branch_status) == expected
        assert all(status == "UNSAT" for status in branch_status.values())

    print(
        "AUDIT PASS: every primitive instance n=4..107 is covered by an "
        "exhaustive UNSAT result; the least-modulus branch partitions for "
        "n=102..107 are complete."
    )


if __name__ == "__main__":
    main()
