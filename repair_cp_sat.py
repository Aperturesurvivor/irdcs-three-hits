#!/usr/bin/env python3
"""Try to repair a near-cover by maximizing retained classes under exact cover."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from ortools.sat.python import cp_model

from search_cp_sat import candidates_for, compact_notation, verify


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--seconds", type=float, default=300)
    parser.add_argument("--min-modulus", type=int, default=3)
    parser.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 1))
    args = parser.parse_args()

    rows = [json.loads(line) for line in args.input.read_text().splitlines()]
    near = next(row for row in rows if row["n"] == args.n)
    partial = near.get("certificate", near.get("best_partial"))
    if partial is None:
        raise ValueError("input row has neither certificate nor best_partial")
    retained_pairs = {(item["residue"], item["modulus"]) for item in partial}

    candidates = candidates_for(args.n, args.min_modulus)
    by_value: list[list[int]] = [[] for _ in range(args.n + 1)]
    by_modulus: dict[int, list[int]] = {}
    for index, candidate in enumerate(candidates):
        for value in candidate.hits:
            by_value[value].append(index)
        by_modulus.setdefault(candidate.modulus, []).append(index)

    model = cp_model.CpModel()
    use = [model.new_bool_var(f"c_{index}") for index in range(len(candidates))]
    for value in range(1, args.n + 1):
        model.add_exactly_one(use[index] for index in by_value[value])
    for indices in by_modulus.values():
        model.add_at_most_one(use[index] for index in indices)
    model.add(sum(use) >= 2)

    retained_indices = [
        index
        for index, candidate in enumerate(candidates)
        if (candidate.residue, candidate.modulus) in retained_pairs
    ]
    model.maximize(sum(use[index] for index in retained_indices))
    for index, variable in enumerate(use):
        model.add_hint(variable, index in retained_indices)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = args.seconds
    solver.parameters.num_search_workers = args.workers
    solver.parameters.random_seed = 20260720 + args.n
    solver.parameters.log_search_progress = False
    status_code = solver.solve(model)
    status = solver.status_name(status_code)
    result: dict = {
        "n": args.n,
        "status": status,
        "near_class_count": len(retained_indices),
        "wall_time": solver.wall_time,
        "branches": solver.num_branches,
        "conflicts": solver.num_conflicts,
    }
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        certificate = [
            candidate
            for index, candidate in enumerate(candidates)
            if solver.boolean_value(use[index])
        ]
        certificate.sort(key=lambda candidate: min(candidate.hits))
        verify(args.n, certificate, args.min_modulus)
        result.update(
            {
                "retained": sum(
                    solver.boolean_value(use[index]) for index in retained_indices
                ),
                "class_count": len(certificate),
                "compact": compact_notation(args.n, certificate),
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
    print(json.dumps(result, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
