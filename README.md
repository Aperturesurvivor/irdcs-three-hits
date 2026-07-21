# Three-hit incongruent restricted disjoint covering systems

> **Status: preliminary computational artifact.** The recorded exhaustive
> searches report a lower bound, but the large UNSAT runs do not yet have
> independently checkable proof traces or an independent human replication.

This directory contains an exploratory search for an incongruent restricted
disjoint covering system (IRDCS) of an interval in which every selected
congruence class contains at least three interval points.

For a fixed `n`, a candidate row is the complete intersection

```text
{x in [1,n] : x = a (mod m)}
```

provided it has at least three members.  A solution selects at least two rows,
covers every point of `[1,n]` exactly once, and uses every modulus at most once.

## Current computational result

The recorded searches report no solution for `n <= 107`. Subject to correct
implementation and the structural reduction below, this implies that a
three-hit IRDCS, if one exists, has interval length at least 108.

This is a computational result from exhaustive Algorithm X / dancing-links
searches.  Complete-instance replication logs through `n=97` are in
`resolved-whole-n4-97.jsonl`, and the original complete runs for
`n=98,...,101` are recorded in `resolved-whole-n98-101.jsonl`.  For
`n=102,...,107`, each instance was partitioned by its exact least selected
modulus.  Every branch was exhausted.  The short first-pass records are in
`sweep-min-n*.jsonl`; the formerly timed-out branches and their completed
runs are in `resolved-hard-n102-107.jsonl`.

The result should be independently replicated before being presented as a
theorem or peer-reviewed lower bound. CP-SAT and SAT formulations in this
repository agree with the dancing-links solver on smaller test instances, but
the large unsatisfiability runs do not yet have independently checkable proof
traces.

## Why least modulus 4 is sufficient

Consider a solution of minimum interval length.

If it uses modulus 2, every other selected modulus is even: an arithmetic
progression of odd difference and at least two terms meets both parity classes
and would intersect the selected class modulo 2.  Delete the selected parity
class and divide the other parity lane by 2.  The remaining classes give a
smaller three-hit IRDCS, contradicting minimality.

If it uses modulus 3, every other selected modulus is divisible by 3: three
terms of an arithmetic progression whose difference is not divisible by 3
visit every residue modulo 3 and would intersect the selected class.  Delete
that class.  The classes in either remaining residue lane, divided by 3, give
a smaller three-hit IRDCS, again contradicting minimality.  (A lane cannot be
covered by one class of a distinct modulus, since after division that would
require modulus 1.)

Thus a minimum-length example, if one exists, has least modulus at least 4.
This justifies the exhaustive search range used for the lower bound.

## Solvers

- `search_dancing_links.cpp`: exhaustive Algorithm X with interval points as
  primary columns and moduli as secondary columns.  It also applies interval
  reversal symmetry at the two boundary points.  `--min-hits` defaults to 3;
  setting it to 2 provides a positive control against known ordinary IRDCS.
- `sweep_min_modulus.py`: partitions an instance by exact least modulus and
  runs independent exhaustive branches in parallel.
- `search_cp_sat.py`: independent OR-Tools CP-SAT formulation.
- `search_sat.py`: independent PySAT cardinality formulation.
- `search_compact.cpp`: randomized complete-order search intended to find
  witnesses at larger sizes; a timeout is reported only as `UNKNOWN`.

Build and run the exhaustive solver:

```sh
c++ -O3 -std=c++17 -Wall -Wextra -pedantic search_dancing_links.cpp -o search_dancing_links
./search_dancing_links --n 107 --seconds 300 --min-modulus 16 --require-modulus 16 --seed 20260726
```

The meaning of the output statuses is strict:

- `SAT`: a certificate was found and printed.
- `UNSAT`: that complete search branch was exhausted.
- `UNKNOWN`: the time limit expired; this is not evidence of impossibility.

Audit the coverage of all recorded branches with:

```sh
python audit_lower_bound.py
```

Expected output:

```text
AUDIT PASS: every primitive instance n=4..107 is covered by an exhaustive UNSAT result; the least-modulus branch partitions for n=102..107 are complete.
```

The audit checks completeness and status consistency of the recorded branch
partition. It does not independently prove that the solver implementation is
correct. A fresh build and a small CP-SAT cross-check can be run with:

```sh
c++ -O3 -std=c++17 -Wall -Wextra -pedantic search_dancing_links.cpp -o search_dancing_links
./search_dancing_links --n 60 --seconds 30 --min-modulus 4 --seed 20260721
python -m pip install -r requirements.txt
python search_cp_sat.py --n 60 --seconds 30 --workers 1 --seed 20260721 --min-modulus 4
```

Both solvers should report that the `n=60` instance is infeasible/UNSAT.

## Reproducibility data

The data needed to audit the claimed range are deliberately limited to:

- `resolved-whole-n4-97.jsonl` and `resolved-whole-n98-101.jsonl`;
- `sweep-min-n102.jsonl` through `sweep-min-n107.jsonl`; and
- `resolved-hard-n102-107.jsonl`.

Other exploratory and timeout logs are excluded from the public repository
because `UNKNOWN` is not evidence of impossibility.

## Prior problem statements

The question is problem (5) in Myerson, Poon, and Simpson,
[*Incongruent restricted disjoint covering systems*](https://doi.org/10.1016/j.disc.2009.02.002)
(*Discrete Mathematics* 309, 2009), and was included in a 2025
[MathOverflow list of open problems suited to computational experimentation](https://mathoverflow.net/questions/462981/open-problems-which-might-benefit-from-computational-experiments).

## Provenance and license

This search was prompted and directed by Josiah Wilson and carried out by
OpenAI Codex in July 2026. See [PROVENANCE.md](PROVENANCE.md) for the exact
division of work and limitations. Code and data are released under the MIT
License.
