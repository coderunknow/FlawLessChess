# §8.3 gate-completion runbook (written 2026-12-01, before any of the three runs finished)

## 0a. Operational recovery record — 2026-12-01 15:35–16:10 UTC (scheduling only)

The registered rev 71/72/73 dispatches were enqueued behind a wedged
heavy-benchmark retained queue: ten `rating-run` runs created between 11:24 and
15:32Z were `pending` — the rev 72 / rev 73 markers' own queued runs (both
created before the scheduling amendment, so executing at the pre-amendment
16-job matrix cap) plus eight no-op placeholders from docs/evidence pushes.
No pending run had ever started; none contained games or evidence. The
campaign token (an integration credential) cannot cancel runs (HTTP 403 on
`POST /actions/runs/{id}/cancel`), so the recovery used the repository's own
`cancel-stale-runs.yml` (fail-closed: exact run id + byte-verified head_sha
assertion, refuses `in_progress`, top-commit gated, verifies every
cancellation by re-reading the run). All ten listed runs were verified
`completed/cancelled` at ~16:07Z: 46636069617 (rev 73 old), 46636999827
(rev 72 old), 46638797439, 46640657497, 46641103787, 46643983099,
46648095732, 46652931892, 46679656648, 46680222812. The registered content
was then re-dispatched byte-identically under the 2026-12-01 HEAVY_BUDGET
amendment (16 → 64, docs/WORKFLOW_CONCURRENCY.md): **rev 74** = A/topple-0.2.1
recovery shards 5+9 (run `46686639799`) and **rev 75** = B/akimbo-0.1.1 full
set (run `46686668405`); both markers regenerate byte-identically from
`scripts/make_batch_dispatch.py` and no counted slot was re-run. Two pending
`Relative strength benchmark` screens created by the same pushes were added to
the marker and cancelled by commit `0f5fe2c`. The in-flight rev 71 run
(`46635890642`) was never touched; it completed and its evidence job promoted
A/akimbo-0.1.1 to canonical (240 counted, provenance-verified).

Mechanical completion steps for the ENGINE-4 rating gate after dispatches rev 71/72/73 land.
Registered basis: PREREGISTRATION.md §8.3 replacement amendment (2026-11-28 evening) + the
2026-11-29 operational amendment (scheduling-only) + the 2026-11-29/12-01 parallel-study
addendum (confirmatory stays SERIAL). No threshold, seed, suite, sample size or eligibility
rule may change in any step below.

## 0b. Operational note — shard job timeout 350 → 600 minutes (2026-12-01 22:44Z, supersedes §1.1's "never widen")

The §1.1 rule ("expect occasional timeouts and recover them, never widen the timeout") held until
2026-12-01 22:29Z, when dispatch rev 74's shard 5 (A/topple-0.2.1, schedule slots 20–23 — the
slowest 4-game set observed, 4 sequential games at 40/15) was killed by the 350-minute shard job
timeout with its four games NEVER counted, and the recovery re-queue of the same never-counted
slots faced the identical wall (`885078d`). The timeout was widened 350 → 600 minutes with the
following deliberate, dated rationale, recorded here so the runbook's absolute phrasing is not
left contradicting the tree: **the shard job timeout is scheduling mechanics, not measurement
identity** — it touches no seed, slot, suite, time control, frozen target, or game byte; no
counted slot was ever re-run (the four slots were never counted); and the alternative was a
guaranteed timeout loop on one registered shard. The 600-minute cap still bounds hangs (4 games ×
~2h worst-case wall-clock + headroom) and `time_budget_probe` remains the timing test. Any FUTURE
change to this value is a scheduling amendment and must land in this runbook the same way.

## 0. State at the time of writing

| set | committed confirmatory runs | missing | completing dispatch |
|---|---|---|---|
| A/akimbo-0.1.1 | run-46218811120 (228) + run-46573997411 (8) | shard 35 (slots 140–143, 4 games) | rev 71 → run 46635890642 |
| A/topple-0.2.1 | run-46216998860 (232) | shards 5+9 (slots 20–23/36–39, 8 games) | rev 72 → run 46636999827 |
| B/akimbo-0.1.1 | — | all 240 | rev 73 → run 46636069617 |

Each rating-run collects its own shard artifacts (`collect_completed_shards.py`, fail-closed on
partial uploads), commits `benches/evidence/confirmatory/batch<Y>/<anchor>/run-<id>/`, and runs
`try_merge_confirmatory.py`, which merges the committed run dirs + the new shards into canonical
`benches/evidence/batch<Y>/<anchor>/` ONLY when the schedule 0..59 is covered exactly once
(240 games) — otherwise it prints INCOMPLETE and commits nothing canonical.

## 1. After each run completes

1. Check the run's jobs: `resolve` success; every shard job `success` (a `failure`/`cancelled`
   shard job means recovery: identify missing indices with
   `scripts/collect_completed_shards.py` semantics — genuinely missing slots only — and dispatch
   a recovery revision via `scripts/make_batch_dispatch.py --recovery`; ONE deliberate dispatch
   per push; never re-run counted slots; the shard timeout is 350 min — 4-game serial shards
   average ~348 min, so expect occasional timeouts and recover them, never widen the timeout).
2. Confirm the evidence-bot commit on the PR branch contains the new run dir (+ canonical dir
   when the set completed). Verify locally after fetching:
   `python3 scripts/verify_evidence.py --plan benches/gate-plan.json --pool benches/anchor-pool.json`
   (passes whenever every planned anchor has canonical evidence; until step 2 lands the §8.3
   plan, the committed plan still names the original three anchors).
3. ENGINE-7 identity unaffected: these runs build the frozen ENGINE-4 target `cb7242c` and check
   binary SHA-256 `bbf9582…`; no `src/` change is involved or allowed.

## 2. When all four §8.3 sets are canonical

1. ~~Generate the registered §8.3 plan~~ **Done early (2026-12-01, commit following the
   runbook): the §8.3 plan is already committed** — the transform is deterministic (carried
   verbatim from the verified original plan; the tool refuses any other set), independent of
   the pending evidence, so the hosted gate re-runs (triggered by every evidence commit and by
   the rating-run completion) and flips GREEN automatically as soon as the last canonical set
   verifies. `verify_evidence.py` fails closed on the still-missing canonical evidence until
   then, which is the registered incomplete-evidence state.
2. Validate at completion: `python3 scripts/verify_evidence.py --plan benches/gate-plan.json --pool benches/anchor-pool.json`
   must print OK (all five anchors × both batches canonical, 240 counted games each, hashes ok).
3. Dry-run the estimator exactly as rating-gate.yml does (build /tmp/gate-args.txt from the plan
   with the workflow's heredoc, then `python3 scripts/rating_estimator.py gate $(tr '\n' ' ' < /tmp/gate-args.txt)`).
   Expect the sole previously-failing check (anchor eligibility) to flip to PASS with 4 jointly
   eligible anchors, and the gate verdict to be decided by the registered rule:
   unrounded `ci95_calibrated[0] > 2000` for Batch A, Batch B and combined + both null controls.
4. Commit `benches/gate-plan.json` (one commit, message citing the §8.3 amendment), push to the
   PR branch (+ session branch). The push triggers rating-gate (paths include benches/gate-plan.json).
5. Hosted gate must be GREEN on the final head. If it is red, read the fail-closed reason and fix
   mechanics only (never the rule).

## 3. Final closure (Phases G/I/J/K)

1. Fresh full-diff review of the final head (Phase G) — at minimum the diff since the last
   reviewed checkpoint, all workflows and scripts touched this session.
2. Full hosted CI green on the exact final head (Phase I): ubuntu/windows/msrv/windows-artifact,
   anchor-verify (incl. bench signature `4ba9e3cc338dcba7`), evidence-bridge, concurrency-smoke;
   rating-gate green after step 2.4; Kilo Code Review's external-billing failure documented as
   not content-related.
3. Docs reconciliation (Phase J): PREREGISTRATION (no new entries needed unless a recovery
   deviates), MERGE_READINESS.md + STATUS.md final checkpoints, PR description rewritten to the
   final state (gate result table, final verdict).
4. Gate checklist + final report with the verdict (Phase K). PR stays OPEN and unmerged; no tag,
   release, or package.


## 0c. Superseding addendum (2026-12-02): shard job timeout and partition

Section 0b widened the shard job timeout to 600 minutes. That is superseded: hosted jobs are limited to 360 minutes,
so a 600-minute setting is not honoured. Each job now plays one counted game under the derived plan in
`scripts/job_plan.py` (`games_per_job = 1`, 360-minute timeout). Seeds, slots, suites and game bytes are unchanged.
The revision-81 marker lacks `games_per_job`, so the rating-run gate refuses it. A new dispatch needs owner
direction and a new marker.
