"""Compare the C++ solver with a small set-based exact search. Uses Python 3.8+."""

import argparse
import json
import subprocess
from pathlib import Path


def reference(n, hits, min_jump):
    patterns = []
    for jump in range(min_jump, n):
        for first in range(jump):
            sites = set(range(first, n, jump))
            if len(sites) >= hits:
                patterns.append((jump, sites))

    def search(holes, used):
        if not holes:
            return True
        first_hole = min(holes)
        for jump, sites in patterns:
            if jump not in used and first_hole in sites and sites <= holes:
                if search(holes - sites, used | {jump}):
                    return True
        return False

    return search(set(range(n)), set())


def valid_witness(pairs, n, hits, min_jump):
    used, covered = set(), set()
    for first, jump in pairs:
        if not (0 <= first < jump and min_jump <= jump < n) or jump in used:
            return False
        sites = set(range(first, n, jump))
        if len(sites) < hits or covered & sites:
            return False
        covered.update(sites)
        used.add(jump)
    return len(used) >= 2 and covered == set(range(n))


def check(executable, workers, n, hits, min_jump, seconds, expected):
    args = [str(executable), str(n), str(hits), str(min_jump), str(seconds), str(workers)]
    result = subprocess.run(args, capture_output=True, text=True, timeout=10)
    output = json.loads(result.stdout)
    if (output["n"], output["status"], result.returncode) != (
        n, expected, {"SAT": 0, "UNSAT": 1, "UNKNOWN": 2}[expected]
    ):
        raise RuntimeError(f"Unexpected result for {args[1:]}: {output}, exit {result.returncode}")
    pairs = output["first_jump_pairs"]
    if expected == "SAT":
        if not valid_witness(pairs, n, hits, min_jump):
            raise RuntimeError(f"Invalid witness for {args[1:]}: {pairs}")
    elif pairs:
        raise RuntimeError(f"Unexpected witness for {args[1:]}: {pairs}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solver", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 15), default=1)
    args = parser.parse_args()
    executable = args.solver.resolve(strict=True)
    counts = {"SAT": 0, "UNSAT": 0}
    for n in range(1, 25):
        for hits in (2, 3):
            for min_jump in (2, 3):
                expected = "SAT" if reference(n, hits, min_jump) else "UNSAT"
                check(executable, args.workers, n, hits, min_jump, 3, expected)
                counts[expected] += 1
    if not all(counts.values()):
        raise RuntimeError("The sample must exercise both witness and exclusion paths.")
    # The tiny deadline expires during setup. A timeout must never count as an exclusion.
    check(executable, args.workers, 107, 3, 2, 0.0000001, "UNKNOWN")
    print(f"Passed 96 small cases ({counts['SAT']} SAT, {counts['UNSAT']} UNSAT) and one timeout.")


if __name__ == "__main__":
    main()
