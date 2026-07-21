#!/usr/bin/env python3
"""Search for an IRDCS whose every class has at least three interval hits.

For a fixed N, every candidate is the complete intersection of one congruence
class a (mod m) with [1, N].  We retain candidates with at least MIN_HITS
members, require every interval point to lie in exactly one selected candidate,
and permit at most one selected residue for each modulus.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from ortools.sat.python import cp_model


MIN_HITS = 3


@dataclass(frozen=True)
class Candidate:
    residue: int
    modulus: int
    hits: tuple[int, ...]


def candidates_for(n: int, min_modulus: int = 2) -> list[Candidate]:
    candidates: list[Candidate] = []
    # No residue class modulo m can hit three interval points if 2m >= n.
    for modulus in range(min_modulus, (n - 1) // (MIN_HITS - 1) + 1):
        buckets: dict[int, list[int]] = {}
        for value in range(1, n + 1):
            buckets.setdefault(value % modulus, []).append(value)
        for residue, hits in buckets.items():
            if len(hits) >= MIN_HITS:
                candidates.append(Candidate(residue, modulus, tuple(hits)))
    return candidates


def verify(n: int, certificate: list[Candidate], min_modulus: int = 2) -> None:
    assert len(certificate) >= 2
    moduli = [candidate.modulus for candidate in certificate]
    assert len(moduli) == len(set(moduli))
    assert all(modulus >= min_modulus for modulus in moduli)

    counts = [0] * (n + 1)
    for candidate in certificate:
        recomputed = tuple(
            value
            for value in range(1, n + 1)
            if value % candidate.modulus == candidate.residue
        )
        assert recomputed == candidate.hits
        assert len(recomputed) >= MIN_HITS
        for value in recomputed:
            counts[value] += 1
    assert all(counts[value] == 1 for value in range(1, n + 1))


def compact_notation(n: int, certificate: list[Candidate]) -> list[int]:
    by_value: dict[int, Candidate] = {}
    for candidate in certificate:
        for value in candidate.hits:
            by_value[value] = candidate
    seen: set[int] = set()
    compact: list[int] = []
    for value in range(1, n + 1):
        modulus = by_value[value].modulus
        if modulus not in seen:
            seen.add(modulus)
            compact.append(modulus)
    return compact


def solve(
    n: int,
    seconds: float,
    workers: int,
    seed: int,
    minimize: bool,
    min_modulus: int,
) -> dict:
    started = time.monotonic()
    candidates = candidates_for(n, min_modulus)
    by_value: list[list[int]] = [[] for _ in range(n + 1)]
    by_modulus: dict[int, list[int]] = {}
    for index, candidate in enumerate(candidates):
        for value in candidate.hits:
            by_value[value].append(index)
        by_modulus.setdefault(candidate.modulus, []).append(index)

    if any(not by_value[value] for value in range(1, n + 1)):
        return {
            "n": n,
            "status": "INFEASIBLE_BY_EMPTY_COLUMN",
            "candidate_count": len(candidates),
            "wall_time": time.monotonic() - started,
        }

    model = cp_model.CpModel()
    use = [model.new_bool_var(f"c_{i}") for i in range(len(candidates))]
    for value in range(1, n + 1):
        model.add_exactly_one(use[index] for index in by_value[value])
    for indices in by_modulus.values():
        model.add_at_most_one(use[index] for index in indices)
    model.add(sum(use) >= 2)

    if minimize:
        # Prefer short certificates when requested.  For broad feasibility
        # scouting it is faster to omit the objective.
        model.minimize(sum(use))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_search_workers = workers
    solver.parameters.random_seed = seed
    solver.parameters.log_search_progress = False
    status_code = solver.solve(model)
    status = solver.status_name(status_code)

    result: dict = {
        "n": n,
        "status": status,
        "candidate_count": len(candidates),
        "wall_time": time.monotonic() - started,
        "conflicts": solver.num_conflicts,
        "branches": solver.num_branches,
    }
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        certificate = [
            candidate
            for index, candidate in enumerate(candidates)
            if solver.boolean_value(use[index])
        ]
        certificate.sort(key=lambda candidate: min(candidate.hits))
        verify(n, certificate, min_modulus)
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
    parser.add_argument("--n", type=int)
    parser.add_argument("--start", type=int, default=9)
    parser.add_argument("--stop", type=int, default=200)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 1))
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--minimize", action="store_true")
    parser.add_argument("--min-modulus", type=int, default=2)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    ns = [args.n] if args.n is not None else range(args.start, args.stop + 1)
    for n in ns:
        result = solve(
            n,
            args.seconds,
            args.workers,
            args.seed,
            args.minimize,
            args.min_modulus,
        )
        line = json.dumps(result, separators=(",", ":"))
        print(line, flush=True)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")
        if "certificate" in result:
            break


if __name__ == "__main__":
    main()
