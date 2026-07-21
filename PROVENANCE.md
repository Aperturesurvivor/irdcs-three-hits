# Provenance and limitations

This repository records an AI-assisted mathematical computation from July
2026. It is published to make the claim inspectable and reproducible, not to
present an independently established theorem.

## Division of work

OpenAI Codex:

- selected the three-hit IRDCS problem within the research scope authorized by
  Josiah Wilson;
- formulated the exact-cover, CP-SAT, and SAT searches;
- implemented the solvers, orchestration, structural reduction, and audit;
- ran the recorded computations and interpreted their output; and
- drafted the documentation in this repository.

Josiah Wilson:

- originated the request to attempt another unsolved problem;
- directed and authorized the computational research and its publication;
- decided how the work would be verified, attributed, and released; and
- assumes responsibility for this public artifact and subsequent
  correspondence.

No claim is made that Josiah personally derived or manually checked every
algorithmic or mathematical detail.

## What has been checked

- `audit_lower_bound.py` verifies that the stored whole-instance results cover
  `n=4..101` and that the least-modulus branches for `n=102..107` are complete,
  with every recorded branch marked `UNSAT`.
- The dancing-links solver was rebuilt from source and reproduced the `n=60`
  UNSAT result on 21 July 2026.
- The independent CP-SAT formulation also reported `n=60` infeasible.
- A structural minimal-counterexample argument reduces the least-modulus range
  to moduli at least 4.

## What has not been checked

- No independent mathematician has yet replicated or reviewed the full lower
  bound.
- The large exhaustive searches do not emit independently checkable DRAT/LRAT
  or comparable proof certificates.
- Agreement between separately written formulations on smaller instances is a
  cross-check, not a proof that either large computation is bug-free.
- No three-hit construction has been found. The existence question remains
  open.

Corrections, replications, and reports of missed prior work are welcome.
