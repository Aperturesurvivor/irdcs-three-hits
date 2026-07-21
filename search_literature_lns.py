#!/usr/bin/env python3
"""Large-neighborhood search seeded by the published length-158 IRDCS.

The published cover has 52 distinct moduli.  At a target length we extend its
congruence classes, retain a maximum-weight mutually compatible subset having
at least three hits, and repeatedly force random sub-neighborhoods of that seed
inside the full three-hit exact-cover model.
"""

from __future__ import annotations

import argparse
import json
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from ortools.sat.python import cp_model

from search_cp_sat import Candidate, candidates_for, compact_notation, verify


PUBLISHED_COMPACT = [
    40, 41, 42, 47, 43, 44, 45, 46, 50, 48, 52, 49, 73, 51, 62, 53, 68,
    71, 54, 55, 61, 113, 57, 77, 58, 81, 65, 67, 59, 30, 31, 32, 33, 34,
    35, 36, 37, 38, 39, 63, 89, 60, 72, 76, 64, 66, 78, 56, 69, 82, 80,
    79,
]


def published_classes() -> list[tuple[int, int]]:
    covered: set[int] = set()
    classes: list[tuple[int, int]] = []
    for modulus in PUBLISHED_COMPACT:
        first = next(value for value in range(1, 159) if value not in covered)
        covered.update(range(first, 159, modulus))
        classes.append((first % modulus, modulus))
    assert covered == set(range(1, 159))
    return classes


def maximum_compatible_seed(n: int) -> list[Candidate]:
    rows: list[Candidate] = []
    for residue, modulus in published_classes():
        first = residue or modulus
        hits = tuple(range(first, n + 1, modulus))
        if len(hits) >= 3:
            rows.append(Candidate(residue, modulus, hits))

    model = cp_model.CpModel()
    use = [model.new_bool_var(f"seed_{i}") for i in range(len(rows))]
    by_value: dict[int, list[int]] = {}
    for index, candidate in enumerate(rows):
        for value in candidate.hits:
            by_value.setdefault(value, []).append(index)
    for indices in by_value.values():
        if len(indices) > 1:
            model.add_at_most_one(use[index] for index in indices)
    model.maximize(
        sum(len(candidate.hits) * use[index] for index, candidate in enumerate(rows))
    )
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    status = solver.solve(model)
    assert status == cp_model.OPTIMAL
    return [
        candidate
        for index, candidate in enumerate(rows)
        if solver.boolean_value(use[index])
    ]


def solve_attempt(
    n: int,
    candidates: list[Candidate],
    compatible_seed: list[Candidate],
    keep_fraction: float,
    seconds: float,
    random_seed: int,
) -> dict:
    rng = random.Random(random_seed)
    keep_count = round(keep_fraction * len(compatible_seed))
    forced_pairs = {
        (candidate.residue, candidate.modulus)
        for candidate in rng.sample(compatible_seed, keep_count)
    }
    seed_pairs = {
        (candidate.residue, candidate.modulus) for candidate in compatible_seed
    }

    by_value: list[list[int]] = [[] for _ in range(n + 1)]
    by_modulus: dict[int, list[int]] = {}
    for index, candidate in enumerate(candidates):
        for value in candidate.hits:
            by_value[value].append(index)
        by_modulus.setdefault(candidate.modulus, []).append(index)

    model = cp_model.CpModel()
    use = [model.new_bool_var(f"c_{index}") for index in range(len(candidates))]
    for value in range(1, n + 1):
        model.add_exactly_one(use[index] for index in by_value[value])
    for indices in by_modulus.values():
        model.add_at_most_one(use[index] for index in indices)
    for index, candidate in enumerate(candidates):
        pair = (candidate.residue, candidate.modulus)
        if pair in forced_pairs:
            model.add(use[index] == 1)
        model.add_hint(use[index], pair in seed_pairs)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = random_seed
    solver.parameters.randomize_search = True
    status_code = solver.solve(model)
    result: dict = {
        "n": n,
        "status": solver.status_name(status_code),
        "keep_fraction": keep_fraction,
        "forced_count": keep_count,
        "seed": random_seed,
        "branches": solver.num_branches,
        "conflicts": solver.num_conflicts,
        "wall_time": solver.wall_time,
    }
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        certificate = [
            candidate
            for index, candidate in enumerate(candidates)
            if solver.boolean_value(use[index])
        ]
        certificate.sort(key=lambda candidate: min(candidate.hits))
        verify(n, certificate, 4)
        result.update(
            {
                "class_count": len(certificate),
                "compact": compact_notation(n, certificate),
                "certificate": [
                    {
                        "residue": candidate.residue,
                        "modulus": candidate.modulus,
                        "hits": list(candidate.hits),
                    }
                    for candidate in certificate
                ],
            }
        )
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--attempts", type=int, default=40)
    parser.add_argument("--seconds", type=float, default=15)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--fractions", default="0.35,0.45,0.55,0.65,0.75")
    parser.add_argument("--seed", type=int, default=20260721)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    fractions = [float(value) for value in args.fractions.split(",")]
    compatible_seed = maximum_compatible_seed(args.n)
    candidates = candidates_for(args.n, 4)
    print(
        json.dumps(
            {
                "event": "seed",
                "n": args.n,
                "seed_class_count": len(compatible_seed),
                "seed_covered": sum(len(candidate.hits) for candidate in compatible_seed),
                "candidate_count": len(candidates),
            },
            separators=(",", ":"),
        ),
        flush=True,
    )

    found: dict | None = None
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = []
        for attempt in range(args.attempts):
            fraction = fractions[attempt % len(fractions)]
            random_seed = args.seed + 104729 * attempt
            futures.append(
                executor.submit(
                    solve_attempt,
                    args.n,
                    candidates,
                    compatible_seed,
                    fraction,
                    args.seconds,
                    random_seed,
                )
            )
        for future in as_completed(futures):
            result = future.result()
            line = json.dumps(result, separators=(",", ":"))
            print(line, flush=True)
            if args.output:
                with args.output.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
            if "certificate" in result and found is None:
                found = result

    raise SystemExit(0 if found is not None else 1)


if __name__ == "__main__":
    main()
