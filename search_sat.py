#!/usr/bin/env python3
"""SAT formulation of the three-hit IRDCS search.

Point columns are primary exact-cover constraints; modulus columns are
secondary (at most one).  Sequential counters avoid quadratic pairwise
encodings for large columns.
"""

from __future__ import annotations

import argparse
import json
import time

from pysat.card import CardEnc, EncType
from pysat.formula import CNF, IDPool
from pysat.solvers import Solver

from search_cp_sat import candidates_for, compact_notation, verify


def solve(n: int, solver_name: str, min_modulus: int) -> dict:
    started = time.monotonic()
    candidates = candidates_for(n, min_modulus)
    by_value: list[list[int]] = [[] for _ in range(n + 1)]
    by_modulus: dict[int, list[int]] = {}
    for index, candidate in enumerate(candidates, start=1):
        for value in candidate.hits:
            by_value[value].append(index)
        by_modulus.setdefault(candidate.modulus, []).append(index)

    pool = IDPool(start_from=len(candidates) + 1)
    cnf = CNF()
    for value in range(1, n + 1):
        encoded = CardEnc.equals(
            lits=by_value[value], bound=1, vpool=pool, encoding=EncType.seqcounter
        )
        cnf.extend(encoded.clauses)
    for indices in by_modulus.values():
        encoded = CardEnc.atmost(
            lits=indices, bound=1, vpool=pool, encoding=EncType.seqcounter
        )
        cnf.extend(encoded.clauses)

    with Solver(name=solver_name, bootstrap_with=cnf) as solver:
        satisfiable = solver.solve()
        stats = solver.accum_stats()
        model = solver.get_model() if satisfiable else None

    result: dict = {
        "n": n,
        "status": "SAT" if satisfiable else "UNSAT",
        "solver": solver_name,
        "candidate_count": len(candidates),
        "variable_count": pool.top,
        "clause_count": len(cnf.clauses),
        "wall_time": time.monotonic() - started,
        "stats": stats,
    }
    if model is not None:
        true_variables = {literal for literal in model if literal > 0}
        certificate = [
            candidate
            for index, candidate in enumerate(candidates, start=1)
            if index in true_variables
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
    parser.add_argument("--n", type=int, required=True)
    parser.add_argument("--solver", default="cadical195")
    parser.add_argument("--min-modulus", type=int, default=2)
    args = parser.parse_args()
    print(
        json.dumps(
            solve(args.n, args.solver, args.min_modulus), separators=(",", ":")
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
