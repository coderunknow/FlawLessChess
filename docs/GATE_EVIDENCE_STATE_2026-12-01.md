# §8.3 gate evidence state — exact slot-level audit, 2026-12-01 (head `7dabdaa`)

Every number below was computed from the committed evidence bytes at this
head (not copied from a status report). Script form:

```python
# counted schedule_index coverage per (batch, anchor) across committed run-* dirs
for d in sorted(glob.glob("benches/evidence/confirmatory/<batch>/<anchor>/run-*")):
    counted = [json.loads(l) for l in open(d + "/games.jsonl")]
    ...
missing = [i for i in range(240) if i not in counted_indices]
```

Registered design (unchanged): `rating-240-v1`, 60 opening clusters x 2
repetitions x AB/BA = 240 counted games per (batch, anchor), 40/15 wall-clock,
ENGINE-4 binary `bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329`
(source `cb7242cbb9a88a17e9c1a2b11437a507733e46eb`), Batch A seed `20261121`,
Batch B seed `20261122`.

## Canonical state

| (batch, anchor) | counted | committed runs | canonical dir | missing schedule_indices | missing shards |
|---|---|---|---|---|---|
| A/akimbo-0.1.1 | **240** | `run-46218811120` (228), `run-46573997411` (8), `run-46635890642` (4) | **yes** (completed during the session) | — | — |
| A/topple-0.2.1 | 232 | `run-46216998860` (232) | **NO** | 20-23, 36-39 | 5, 9 |
| A/topple-0.1.1 | 240 | `run-45999016751` (232), `run-46158086975` (8) | yes | — | — |
| A/wyldchess-1.1 | 240 | `run-45999052791` (236), `run-46158294582` (4) | yes | — | — |
| A/wowl-1.3.7 | 240 | `run-45998977117` (236), `run-46111280732` (4) | yes | — | — |
| B/akimbo-0.1.1 | 0 | — | **NO** | 0-239 | 0-59 |
| B/topple-0.1.1 | 240 | `run-45999142482` (236), `run-46158499536` (4) | yes | — | — |
| B/topple-0.2.1 | 240 | `run-46218236268` (240) | yes | — | — |
| B/wyldchess-1.1 | 240 | `run-45999195004` (240) | yes | — | — |
| B/wowl-1.3.7 | 240 | `run-45999096409` (240) | yes | — | — |

So: **8 canonical (batch, anchor) sets**, two genuinely incomplete:

* A/akimbo-0.1.1 — **completed during this session.** Recovery run `46635890642`
  (shard 35, slots 140-143) finished and its evidence-bot commit promoted the set
  to canonical: `benches/evidence/batchA/akimbo-0.1.1/` now verifies at exactly
  240 counted games with provenance `run-46218811120 + run-46573997411 +
  run-46635890642`, and all 240 records replay legally.
* A/topple-0.2.1 — needs **8 games** (shards 5 and 9, slots 20-23 / 36-39).
  Dispatch rev 72 → run `46636999827` (`pending` behind the heavy queue).
* B/akimbo-0.1.1 — needs **240 games**. Dispatch rev 73 → run `46636069617`
  (`pending`, 60 serial shards, ~5.8 h of engine time at the registered
  40/15 control, last in the queue).

## What the gate says with exactly the committed evidence

Reproducing the hosted check locally at this head:

```
$ python3 scripts/verify_evidence.py --plan benches/gate-plan.json --pool benches/anchor-pool.json
verify_evidence: FAIL — batch-A/topple-0.2.1: missing benches/evidence/batchA/topple-0.2.1/games.jsonl
```

(Before `A/akimbo-0.1.1` completed the same command failed on that anchor first.)

This is byte-identical to the hosted `rating-gate` failure at this head (job
step "Verify committed evidence against the preregistered plan (fail closed)"
failed; reproduced locally, not inferred from logs). The gate is therefore red
for exactly one reason: missing canonical execution, not a verification defect
and not a rule change.

## Eligibility after completion (registered rule, unchanged)

The estimator was run locally over the currently canonical sets with the
registered parameters (`--exact-games 240 --required-openings 60
--games-per-opening 4`, threshold 2000, seed 20261121):

```
PASS batch_a: calibrated 95% CI lower bound 2365.43 > 2000.0 (strict, unrounded)
PASS batch_b: calibrated 95% CI lower bound 2267.70 > 2000.0 (strict, unrounded)
PASS combined: calibrated 95% CI lower bound 2332.28 > 2000.0 (strict, unrounded)
PASS null control anchor-vs-anchor within +/-75 (err=-10.32)
PASS null control self-match consistent with 0.5 (CI=[0.4396, 0.5167])
FAIL >= 3 gate-eligible anchors: jointly eligible ['topple-0.1.1', 'wyldchess-1.1']
```

Measured again after `A/akimbo-0.1.1` became canonical, so the eligible set at this
head is 3 if `A/topple-0.2.1` completes, and 4 once `B/akimbo-0.1.1` completes.

`wowl-1.3.7` is correctly excluded by the frozen rule (Batch A boundary
`s=1.000`, Batch B saturated `|d|=880.6`), which is why the §8.3 replacement
amendment added `topple-0.2.1` and `akimbo-0.1.1`. Completing the three sets
above makes the jointly eligible anchors `topple-0.1.1`, `wyldchess-1.1`,
`topple-0.2.1`, `akimbo-0.1.1` = 4 >= 3 under the unchanged rule.

**Every remaining gate condition is already satisfied by evidence in this
repository or is satisfied automatically when the three sets complete; no
threshold, seed, suite, sample size or eligibility rule changes.**

## Why this is not closable from inside this branch

The missing games are produced only by `.github/workflows/rating-run.yml`
executing on GitHub-hosted runners: each shard builds the frozen ENGINE-4
commit, plays 4 games at 40/15 wall-clock, uploads an artifact, the collecting
job commits `run-<id>/` evidence, and `try_merge_confirmatory.py` promotes the
set to canonical only when slots 0..59 are covered exactly once. Nothing in the
repository can manufacture those games without fabricating evidence, which the
mission forbids outright. The three dispatches are ordinary unblocked workflow
executions; they were dispatched, validated by `resolve`, and are running or
queued.
