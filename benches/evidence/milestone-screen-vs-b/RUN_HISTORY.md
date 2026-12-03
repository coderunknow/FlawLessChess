# Run history note (milestone-screen-vs-a / milestone-screen-vs-b)

Recorded 2026-12-03 before any result of the final runs was examined.

Run attempts before the final runs (all stopped for infrastructure reasons, no result examined,
no game of a final run was played on a superseded identity):

1. Refused: `--baseline-mode pinned` did not yet accept the milestone baselines. Fixed by
   extending the verified-baseline allowlist with the exact registered SHAs (commit c113160);
   unknown baselines are still refused; 4 added checks in scripts/test_relative_benchmark.py.
2. Refused: `rustc` not on PATH for the manifest's toolchain record. Fixed by running with the
   toolchain PATH exported.
3. Crashed before any game: `rustc` lookup (same cause as 2) had left partial evidence
   directories; they were removed (only the deterministic openings.used.txt was present).
4. Games played but DISCARDED: an identity audit found the candidate binary embedded a stale
   source SHA (`55c85a6-dirty`) because build.rs tracked `.git/HEAD`, which is a symbolic ref
   and does not change on commit. The runs were stopped mid-way (vs-a at 12/40, vs-b not
   started), the partial evidence removed unexamined, build.rs fixed to track the HEAD symref
   target (commit d9d0259), the candidate rebuilt from a clean committed tree and its embedded
   source SHA verified against `git rev-parse HEAD`.

Final runs: seeds 20261222 (vs A) and 20261223 (vs B), exactly as preregistered
(PREREGISTRATION.md 2026-12-03). The seeds fix the opening schedule; game results may vary
move-to-move through fixed-movetime timing noise, which is inherent to the profile and was
accepted in advance. Candidate identity (final runs): source `d9d025947a853d233ee04c8df18e91d46878df5b`,
binary SHA-256 `3e018e4beba380d03497ba733e700d31942e452a0c148b2ad77ea4011fb6ac8a`.

## Stage-1 result (vs baseline B `98e5cd985df6a04a674673ff92b8ca167996cbca`, seed 20261223)

Classification: NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE (valid run, no validation errors).
Score 14.0/40 = 35.0%, 95% cluster-bootstrap CI [25%, 45%]; descriptive relative Elo
−107.5 [−190.8, −34.9]. Per the preregistered rule the screen is NOT met and stage 2 is NOT
run for this baseline. Reported as-is: the current head is behind the historical reference
98e5cd9 at this profile — consistent with the previously registered campaign evidence for
PR #10-era heads against the same reference (candidate P composite: 37.9% of 120 ≈ −71 Elo,
PREREGISTRATION.md 2026-11-30). This milestone does not change that picture and makes no
strength claim against B.
