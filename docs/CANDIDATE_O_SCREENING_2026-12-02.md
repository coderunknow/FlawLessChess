# Candidate O (`king_attack`) — stage-1 screening and the null control (2026-12-02)

This note records the **stage-1 screening** of Candidate O exactly as
`PREREGISTRATION.md` registers it, the **null control** the audit's own interpretation
rule requires, and the resulting classification. It is a screening record, not a
strength claim: the module ships **default OFF** and nothing in the default evaluation
path changed.

## What was run

Registered plan (PREREGISTRATION.md, "Candidate O — `king_attack` module", *Screening plan*):

> Stage 1 — local/hosted quick profile (`relative-benchmark`, quick protocol, 40 games,
> seed 20261204): candidate = the candidate commit with `FLAWLESS_MODULES=king_attack`,
> baseline = the SAME commit default-off. Proceed to stage 2 iff the point estimate
> >= 50%.

The run was executed **locally** (the registered plan allows "local/hosted"): the
heavy benchmark queue was occupied by the confirmatory §8.3 campaign, and a local run
does not consume a hosted runner slot.

| item | value |
|---|---|
| candidate commit | `3f4ee5366a67ef42a40701036cf3587424ef6299` (the commit that lands the Candidate O registration together with `src/king_attack.rs`, `src/ablation.rs`, `src/eval.rs`, `src/main.rs`) |
| candidate binary | SHA-256 `3106bf907ed59edd5edc62ba9c44be509a2d0c0ea8008edbddc9038f5f48cb53` (release build of that commit; re-built from the commit after the sandbox was recycled, and it reproduces this digest exactly) |
| baseline | **the same binary**, started a second time with an empty module mask (`baseline_mode = same-commit`) |
| profile | `quick` — `benches/openings-20.txt` (SHA-256 `97f991eb…`), 20 openings, 40 games (one AB and one BA game per opening) |
| seed | `20261204` (opening-order shuffle); bootstrap seed `1607993714` |
| time control | fixed UCI `movetime 100 ms`, hash 64 MB, threads 1, max 300 moves |
| machine | 2 vCPU Intel Xeon @ 2.60 GHz, Linux 6.1.158, rustc 1.99.0, python-chess 1.11.2 |
| raw evidence | `benches/diagnostics/candidate-o-stage1-2026-12-02/` (manifest, summary, seeded opening order, games.jsonl, games.pgn, match manifest, and the two module-off/module-on bench logs) |

The baseline is the candidate's own binary, so the two engine processes differ in
**exactly one thing**: the module mask each one was handed (`FLAWLESS_MODULES=king_attack`
for the candidate, empty for the baseline). The run manifest records
`baseline_mode = same-commit`, `candidate_commit = baseline_commit = baseline_reference =
3f4ee53…`, both module masks, both binary digests (identical) and the empty baseline
ablation mask.

## Result

| | value |
|---|---|
| games | 40 (20 openings x AB/BA), all counted and adjudicated, `valid: true`, no validation errors |
| W/D/L (candidate) | 11 / 5 / 24 |
| point score | **13.5 / 40 = 33.75 %** |
| 95 % CI (opening-cluster bootstrap) | 21.25 % … 47.50 % |
| relative Elo estimate | **−117.2** (95 % CI −227.6 … −17.4) — descriptive, not an official rating |
| harness classification | `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE` |

**The registered stage-1 continuation threshold (point estimate >= 50 %) was not met.**
The registered stage 2 was therefore **not** triggered and was not run; no acceptance is
possible for Candidate O.

## The null control (the same profile, an unchanged engine)

`docs/ABLATIONS.md` ("Measuring a term") states the audit's interpretation rule: a term's
contribution is only established when the measured difference is large compared with **the
profile's own run-to-run spread on an unchanged engine**. The quick profile's spread was
therefore measured directly: the *identical binary*, the *identical configuration* (the
module off on both sides), the *same 20 openings* and the *same seed* played against
itself, and scored with the same estimator (`scripts/null_control.py`).

| | stage-1 screen (module ON vs OFF) | null control (OFF vs OFF) |
|---|---|---|
| point score | 33.75 % (13.5/40) | **52.5 %** (21.0/40) |
| 95 % CI | 21.25 % … 47.50 % | 38.75 % … 65.00 % |
| relative Elo | −117.2 (−227.6 … −17.4) | **+17.4** (−79.5 … +107.5) |
| harness classification | `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE` | `INCONCLUSIVE` |
| seeded opening order | `236f7f48…` | `236f7f48…` (identical) |
| raw evidence | `benches/diagnostics/candidate-o-stage1-2026-12-02/` | `benches/diagnostics/candidate-o-null-control-2026-12-02/` |

The null control's interval is **±~90 Elo wide on an engine that did not change**. The
screen's point estimate (−117 Elo) is larger in magnitude than that spread, but the two
intervals still overlap (the control's lower bound, −79.5 Elo, lies inside the screen's
interval). So:

* the screen does **not** support the module being an improvement (it is clearly not
  better than the identical default-off binary on this sample), and
* the screen does **not** establish a calibrated negative contribution either — a single
  40-game screen cannot separate −117 Elo from the profile's own noise.

This is the same situation the audit recorded for candidate P (REJECTED at ≈ −71 Elo over
3 × 40 games, with the explicit note that the effect sizes were "sub-noise apart at 120
games").

### The fixed-movetime caveat

The quick profile plays **fixed UCI movetime**, so the two sides are not equally
well-searched engines: the module adds work to every leaf evaluation, and it also changes
the tree the search builds. Both were measured with the **same binary** (SHA-256
`3106bf90…`, rebuilt at the candidate commit) on the same machine, back to back
(`flawless bench`, 12 positions, depth 10):

| configuration | nodes | wall clock | NPS | bench signature |
|---|---|---|---|---|
| module OFF (default identity) | 52,972,222 | 146.60 s | 361,346 | `4ba9e3cc338dcba7` (the ENGINE-7 identity) |
| module ON (`FLAWLESS_MODULES=king_attack`) | 68,712,944 | 203.56 s | 337,548 | `7bbe088eb39b06e8` |

Two things follow, and both belong in the reading of the screen:

* the module is **≈ 6.6 % slower per node** (337,548 vs 361,346 NPS) — the trees are not
  identical (the module changes the evaluated scores, hence the ordering and the pruning),
  so this ratio is indicative of the per-node evaluation cost, not an exact speed ratio;
* the module changes the **tree** as well: at depth 10 it searches 68.7 M nodes instead of
  53.0 M (+29.7 %), and the bench signature differs, because the evaluated scores differ.

At a fixed 100 ms movetime the module-ON side therefore plays a *differently searching*
engine, not merely a differently-scoring one. The screen measures "the module as the engine
plays it at fixed movetime" — which is exactly what the registered plan asks — but the
deficit is not attributable to the module's *evaluation quality* alone: part of it is the
speed handicap and part of it is the changed tree.

## Classification

**Candidate O is REJECTED at stage 1.**

* The registered stage-1 gate — proceed to stage 2 iff the point estimate >= 50 % — was
  not met (33.75 %). The registered stage 2 was not run, and it is the only route to an
  acceptance, so no acceptance is possible.
* The point estimate (−117 Elo) is in the range the audit has used before to reject a
  candidate at screening (candidate P, ≈ −71 Elo over 3 × 40 games).
* The null control on the same profile, the same engine and the same openings shows that
  the quick profile's own run-to-run spread is ±~90 Elo, so this verdict is a **screening
  verdict on the candidate**, not a calibrated measurement of the term's contribution, and
  it is **not** a claim that the module makes the engine weaker.

Nothing about the module's design is changed by this verdict: it stays in the tree,
default OFF, with its registered scale and its unit tests. A different registration (a
larger sample, a fixed-node time control instead of fixed movetime, or a host-side
referee) would be a **new** candidate with its own preregistration, not a re-run of this
one.

## A note on the evidence paths

The manifests inside `benches/diagnostics/candidate-o-*` record the absolute paths of
the sandbox where the runs happened (`/tmp/candO/...`, `/home/user/...`). Those paths are
not reproducible on another machine and are not meant to be: they are the raw record of
where the binary was. The **identity** fields in the same manifests — the binary SHA-256,
the candidate/baseline commit, the opening-suite SHA-256 and the seeded opening-order
SHA-256 — are the reproducible part, and they are what the digests above refer to.

## Reproducing

```bash
# the screen (candidate = baseline = the same binary, two module masks)
python scripts/relative_benchmark.py run --profile quick \
  --candidate ./target/release/flawless --baseline ./target/release/flawless \
  --opening-suite benches/openings-20.txt --seed 20261204 \
  --candidate-sha "$CANDIDATE_SHA" --baseline-sha "$CANDIDATE_SHA" \
  --baseline-mode same-commit \
  --candidate-modules king_attack --baseline-modules "" \
  --out bench/candidate-o-stage1

# the null control (identical binary, identical configuration, same openings, same seed)
python scripts/null_control.py --binary ./target/release/flawless \
  --opening-suite benches/openings-20.txt --seed 20261204 --out bench/candidate-o-null
```
