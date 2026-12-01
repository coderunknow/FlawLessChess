# Independent verification record — 2026-12-01 (fresh session, PR #6)

This is an independent verification pass performed by a fresh agent session on the
PR branch (starting from `origin/arena/247fe7df-flawlesschess` = `fc78670`, later
rebased onto the 2026-12-01 recovery commits). Its purpose is to cross-check, with
no reliance on prior session claims, the merge-readiness evidence that the gate and
the PR description assert. Every number below was computed in the session sandbox
from committed bytes, not copied from another document.

## 1. Evidence integrity (independent recomputation)

* **Canonical sets:** all 8 currently canonical (batch, anchor) sets were verified
  with `verify_evidence.verify_merged_evidence(...)` at the strict registered
  parameters (`exact_counted_games=240`, `required_openings=60`,
  `games_per_opening=4`, suite/engine hashes from `benches/gate-plan.json` and
  `benches/anchor-pool.json`) **plus the new provenance audit**
  (`verify_provenance`, runs_root = `benches/evidence/confirmatory/batch<Y>/<anchor>/`):
  A/akimbo-0.1.1, A/topple-0.1.1, A/wowl-1.3.7, A/wyldchess-1.1, B/topple-0.1.1,
  B/topple-0.2.1, B/wowl-1.3.7, B/wyldchess-1.1 — **8 × 240 = 1,920 counted games,
  all pass** (replay, provenance, schedule coverage, identity hashes).
  A/topple-0.2.1 and B/akimbo-0.1.1 are genuinely absent (in-flight dispatches
  rev 74 / rev 75) — the hosted gate fails closed on exactly this, as registered.
* **Full replay audit:** every committed evidence file
  (`benches/evidence/**/games.jsonl`, 47 files at verification time) replayed with
  `replay_verify.verify_evidence_file`: **7,319 counted games, 0 problems,
  0 clock anomalies** — independently reproducing the number recorded in
  `docs/REVIEW_DISPOSITION_2026-12-01.md`.
* **Gate plan:** `benches/gate-plan.json` pins `engine_sha256 = bbf9582db58b1fe8…`
  (the frozen ENGINE-4 identity), `exact_counted_games=240`,
  `required_openings=60`, `games_per_opening=4`, and the frozen five-anchor set
  for both batches; `scripts/make_gate_plan.py` refuses any other anchor set in
  the §8.3 replacement mode (10-check suite passes).

## 2. Validation battery (local, this session)

* All **26 registered Python suites** (the exact list from `ci.yml`) pass in
  order, including `test_replay_verify`, `test_collect_completed_shards`,
  `test_rating_estimator` (100 checks), `test_run_table` (121 checks),
  `test_workflow_concurrency` (76 checks), `test_match` (119 checks).
* `python3 scripts/verify_evidence.py --plan benches/gate-plan.json --pool
  benches/anchor-pool.json` reproduces the hosted `rating-gate` failure byte-identically
  (FAIL on the first still-missing canonical set) — the registered incomplete-evidence
  state, not a tool defect.
* `cargo` is not available in this sandbox (no Rust toolchain, no
  `static.rust-lang.org` egress); Rust validation is delegated to the hosted CI,
  which runs fmt/clippy/test/build on every push. No `src/` change was made by
  this session (last `src/` commit remains the ENGINE-7 identity commit
  `1451d8a`; bench signature `4ba9e3cc338dcba7` verified green by the hosted
  `anchor-verify` workflow).

## 3. Independent source audit (read-only, no new findings)

A targeted independent pass over the engine core confirmed the constraint-protected
mechanisms are intact and found **no new defect** to report:

* `src/search.rs`: `EXT_BUDGET = 3` (constraint preserved); repetition draw scored
  only below root and suppressed under null-move search; fifty-move handled as a
  claim with mate precedence and TT-cutoff/pruning suppression at the claim
  horizon; null-move guarded (in-check, PV, low material, mate-bound beta);
  LMR/PVS re-search ladder with quiet-check and sparse-position guards; killers,
  counter moves and history updated at beta cutoff; `searchmoves` restricted roots
  never store TT bounds; bounded queen-flight/quiet-threat qsearch layers retained.
* `src/tt.rs`: mate scores stored ply-relative both directions, with regression
  tests through MAX_PLY; clock-contextual keys prevent cross-clock reuse.
* `src/uci.rs`: bounded line reads; exactly-once `bestmove`; `go ponder`/`infinite`
  hold until `stop`/`ponderhit`; node-cap rebase on `ponderhit`; missing opponent
  clock falls back to the side-to-move clock; malformed `searchmoves` tokens are
  reported and dropped, never widen the search.
* `scripts/match.py`: pre-move flag check (`left_ms <= 0` → loss on time for the
  side to move), actual-wall-time charging, engine-error attempts uncounted,
  move-cap unadjudicated — exactly the semantics the replay audit now pins.
* `scripts/try_merge_confirmatory.py` / `merge_batch_runs.py`: refuse to overwrite
  canonical evidence; merge only at exact schedule coverage; INCOMPLETE is a
  preserved, explicit state.

## 3b. Later-session additions re-verified (same independent pass, updated)

* **`king_danger` module (candidate N, commit `51d06ae`) audited:** preregistered
  append-only in `PREREGISTRATION.md` BEFORE any screening; classical king-attack
  unit weights `[1,2,2,3,5]` (the same weights the existing `king_safety` term
  uses — no new fitted constants), priced at the in-tree `TEMPO`, 3×3 king zone,
  block-aware sliders, defenders subtracted at the same scale, floored at zero,
  mg-full/eg-quarter taper. **Default OFF** — the hosted `anchor-verify` run at a
  head containing the module (run `46698251118`, head `79c61dd`) is **green**,
  i.e. the pinned ENGINE-7 bench signature `4ba9e3cc338dcba7` is preserved. No
  strength claim is attached (classification: INCONCLUSIVE — screening pending).
* **Suite battery grew to 29 registered suites** (new: `test_evidence_bytes` 104
  checks, `test_merge_identity` 34 checks, `test_verify_seating`,
  `test_workflow_concurrency` grown to 401 checks) — **all 29 pass locally** in
  CI order at the head under review.
* **Digest-convention unification (CRLF-safe `sha256_file`) re-verified:** the
  committed evidence still verifies under the unified convention (Linux LF bytes
  hash identically); the full replay audit re-run at the updated head:
  7,319 counted games, 0 problems.
* The hosted CI red state observed 16:35–17:25 UTC was confined to the
  Windows-CRLF digest convention chase and the STATUS.md "last src/ change"
  consistency check during the concurrent recovery work; each was fixed by the
  corresponding session commits (`0fc24a7`, `cf0ab3c`, `1446bba`, `1d3373b`).

## 4. Campaign supervision (2026-12-01)

* Recovery run 46635890642 (A/akimbo-0.1.1 shard 35) landed as run
  `run-46635890642` and the set was promoted canonical (provenance now three
  runs: 46218811120 + 46573997411 + 46635890642) — verified independently above.
* The superseded pending dispatch runs (rev 72/73 and the no-op queue placeholders)
  were cancelled by the fail-closed `cancel-stale-runs` automation after its
  `pending` vs `queued` fix (`759ab13`); rev 74 (A/topple-0.2.1 shards 5+9) and
  rev 75 (B/akimbo-0.1.1 full set, 60 shards) were re-dispatched byte-identically
  under the documented scheduling-only amendment (HEAVY_BUDGET 16 → 64,
  `docs/WORKFLOW_CONCURRENCY.md`). Games, seeds, thresholds, suites and evidence
  shape are unchanged; no counted slot was re-run.
* Rev 74 execution: shard 9 completed (4 games, 3 h 48 m); shard 5 was killed by
  the shard job's 350-minute job timeout at 22:29:36Z with its four games NOT
  counted (run 46686639799, conclusion `cancelled`, evidence job skipped). The
  concurrent session recovered exactly per the runbook: completed shard 9 was
  bridge-collected (evidence-request rev 18, commit `e8d2b73`, no counted slot
  re-run), shard 5 was re-dispatched (rev 77, commit `77991dd`, superseding the
  same-content rev 76), and the shard job timeout was widened 350 → 600 minutes
  (commit `885078d`) — a scheduling-mechanics change only (jobs, games, seeds,
  suites, frozen target and evidence shape unchanged; the never-counted slots
  are re-queued, nothing else re-runs).
* Rev 75 (B/akimbo-0.1.1, 60 shards) began executing at 22:29:54Z with 40
  concurrent shard jobs and 20 queued behind them (the repository's observed
  hosted-runner ceiling of 40).
* This session's own lane stayed strictly complementary: independent verification
  (this file), read-only source audit, and campaign supervision. No dispatch
  marker, cancel marker, or evidence path was touched by this session.

## 5. Expected completion mechanics (registered, automatic)

1. Rev 75 completes (~4 h/shard wave; 40-way → two waves), its evidence job
   aggregates the 60 shard artifacts, `try_merge_confirmatory.py` merges the
   canonical B/akimbo-0.1.1 set at exact 240/60×4 coverage, and the evidence-bot
   commit lands on this branch.
2. Rev 77 (shard 5) completes afterwards, bridge/run evidence adds its 4 games,
   and `try_merge_confirmatory.py` promotes A/topple-0.2.1 to canonical (240).
3. Every evidence push re-runs `rating-gate.yml` automatically: `verify_evidence.py`
   (fail-closed, incl. provenance/replay/seating/schedule-identity) then the
   registered estimator (threshold 2000, both null controls, ≥ 3 eligible
   anchors). With both sets canonical the jointly eligible anchors become
   topple-0.1.1, wyldchess-1.1, topple-0.2.1, akimbo-0.1.1 (4 ≥ 3) under the
   unchanged rule.
4. Hosted CI (ubuntu/windows/msrv/windows-artifact, anchor-verify, evidence-bridge,
   concurrency-smoke) re-runs on each push; the final head's runs decide the last
   merge-readiness condition.
