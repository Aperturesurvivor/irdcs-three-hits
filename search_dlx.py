#!/usr/bin/env python3
"""Randomized Algorithm-X-style search for a three-hit IRDCS.

Congruence classes are primary rows over interval points.  A selected row must
be disjoint from earlier rows, and modulus labels act as secondary columns.
Python's arbitrary-precision integers provide compact, fast hit-set tests.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from search_cp_sat import Candidate, candidates_for, compact_notation, verify


class RestartSearch(Exception):
    pass


def search(
    n: int,
    seconds: float,
    seed: int,
    strategy: str,
    restart_nodes: int,
    order: str,
    min_modulus: int,
) -> dict:
    started = time.monotonic()
    deadline = started + seconds
    rng = random.Random(seed)
    candidates = candidates_for(n, min_modulus)
    masks = [sum(1 << (value - 1) for value in c.hits) for c in candidates]
    by_value: list[list[int]] = [[] for _ in range(n)]
    by_first: list[list[int]] = [[] for _ in range(n)]
    for index, candidate in enumerate(candidates):
        by_first[candidate.hits[0] - 1].append(index)
        for value in candidate.hits:
            by_value[value - 1].append(index)

    all_uncovered = (1 << n) - 1
    nodes = 0
    restarts = 0
    best_depth = 0
    best_covered = 0
    best_chosen: list[int] = []
    best_uncovered = all_uncovered
    restart_at = restart_nodes

    def recurse(uncovered: int, used_moduli: int, chosen: list[int]) -> bool:
        nonlocal nodes, best_depth, best_covered, best_chosen, best_uncovered, restart_at
        nodes += 1
        if nodes & 0x1FFF == 0 and time.monotonic() >= deadline:
            raise TimeoutError
        if nodes >= restart_at:
            raise RestartSearch
        if uncovered == 0:
            return len(chosen) >= 2
        if len(chosen) > best_depth:
            best_depth = len(chosen)
        covered = n - uncovered.bit_count()
        if covered > best_covered:
            best_covered = covered
            best_chosen = chosen.copy()
            best_uncovered = uncovered

        if strategy == "compact":
            # In compact notation, the next class must begin at the least
            # uncovered point.  Any class with an earlier interval hit would
            # overlap a previously selected class.
            point = (uncovered & -uncovered).bit_length() - 1
            valid = [
                index
                for index in by_first[point]
                if not (used_moduli >> candidates[index].modulus) & 1
                and masks[index] & uncovered == masks[index]
            ]
            if not valid:
                return False
            options = valid
        else:
            # Minimum-remaining-values choice among uncovered points.  Random
            # keys break ties differently on each restart.
            point_options: list[tuple[int, float, int, list[int]]] = []
            bits = uncovered
            while bits:
                low = bits & -bits
                point = low.bit_length() - 1
                valid = [
                    index
                    for index in by_value[point]
                    if not (used_moduli >> candidates[index].modulus) & 1
                    and masks[index] & uncovered == masks[index]
                ]
                if not valid:
                    return False
                point_options.append((len(valid), rng.random(), point, valid))
                bits ^= low
            _, _, _, options = min(point_options)

        # Different instances favor different density profiles, so expose the
        # row-order heuristic and retain random tie-breaking.
        if order == "large":
            options.sort(key=lambda i: (-len(candidates[i].hits), rng.random()))
        elif order == "small":
            options.sort(key=lambda i: (len(candidates[i].hits), rng.random()))
        else:
            rng.shuffle(options)
        for index in options:
            candidate = candidates[index]
            chosen.append(index)
            if recurse(
                uncovered ^ masks[index],
                used_moduli | (1 << candidate.modulus),
                chosen,
            ):
                return True
            chosen.pop()
        return False

    solution: list[int] | None = None
    while time.monotonic() < deadline:
        restarts += 1
        restart_at = nodes + restart_nodes
        chosen: list[int] = []
        try:
            if recurse(all_uncovered, 0, chosen):
                solution = chosen.copy()
                break
        except RestartSearch:
            continue
        except TimeoutError:
            break

    result: dict = {
        "n": n,
        "status": "SAT" if solution is not None else "UNKNOWN",
        "candidate_count": len(candidates),
        "nodes": nodes,
        "restarts": restarts,
        "best_depth": best_depth,
        "best_covered": best_covered,
        "best_partial_class_count": len(best_chosen),
        "best_remaining": [
            value
            for value in range(1, n + 1)
            if (best_uncovered >> (value - 1)) & 1
        ],
        "best_partial": [
            {
                "residue": candidates[index].residue,
                "modulus": candidates[index].modulus,
                "hits": list(candidates[index].hits),
            }
            for index in best_chosen
        ],
        "wall_time": time.monotonic() - started,
        "seed": seed,
        "strategy": strategy,
        "order": order,
    }
    if solution is not None:
        certificate = [candidates[index] for index in solution]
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
    parser.add_argument("--seconds", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--strategy", choices=("compact", "mrv"), default="compact")
    parser.add_argument("--restart-nodes", type=int, default=200_000)
    parser.add_argument("--order", choices=("large", "small", "random"), default="large")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--min-modulus", type=int, default=2)
    args = parser.parse_args()
    encoded = json.dumps(
        search(
            args.n,
            args.seconds,
            args.seed,
            args.strategy,
            args.restart_nodes,
            args.order,
            args.min_modulus,
        ),
        separators=(",", ":"),
    )
    print(encoded, flush=True)
    if args.output:
        args.output.write_text(encoded + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
