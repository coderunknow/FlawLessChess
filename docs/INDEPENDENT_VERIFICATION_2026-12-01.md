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

## 6. Addendum — independent pass on `315cd93` (2026-12-02T00:0xZ)

Second fresh-session pass, run against `315cd93` (the tip after this session's
`fix(ci): run the Python suites in UTF-8 mode`). Everything below was recomputed
from committed bytes in the session sandbox; nothing is copied from §1-§5.

**Correction to §2 of this record.** §2 says "26 registered Python suites". The
count at `315cd93` is **32**, and `ci.yml` and `scripts/` now agree exactly
(32 referenced / 32 on disk, no drift in either direction, including the two
suites added upstream during this pass, `test_audit_terminations.py` and
`test_evidence_bytes.py`). The 26 figure was accurate when §2 was written; it is
recorded here rather than edited there so the earlier claim keeps its date.

Validation battery, repeated on `315cd93`:

* **32/32 suites pass** in the default locale.
* **31/31 suites pass** under `LC_ALL=C LANG=C PYTHONUTF8=1` (an ASCII locale —
  the worst case a runner can present). Without `PYTHONUTF8=1` the same locale
  fails 7 of them, all on decoding/encoding of `—`, `§`, `…`.
* **47/47** committed `games.jsonl` files replay with `replay_verify.py
  --evidence`, 0 problems.
* `derive_canonical_environment.py` reports all **8** canonical sets
  `OK (unchanged)` — idempotent, and no canonical manifest drifted.
* `verify_evidence.py --plan … --pool …` passes all 7 complete canonical sets
  and stops exactly at `batch-A/topple-0.2.1`, the one genuinely incomplete set.

Evidence gap, recomputed independently from
`benches/evidence/confirmatory/batchA/topple-0.2.1/run-46216998860/`:

* **232 of 240** counted games; the run declares **58 of the 60** shards;
  the counted `schedule_index` set has exactly **8 gaps: 20-23 and 36-39**
  (shard 5 and shard 9, 4 games each). Engine SHA-256 `bbf9582d…` (ENGINE-4),
  matching the registered identity. So the campaign gap is 8 games from two
  already-determined shards — not an unknown or unbounded amount of work.

New defect found and fixed by this pass (commit `315cd93`): the Python harness
step ran without UTF-8 mode, so windows-latest decoded with cp1252 and printed
with the console codec. `scripts/test_ci_encoding.py` now fails if any
ci.yml job that runs a suite drops `PYTHONUTF8=1`, and proves the flag is
load-bearing by running four encoding-sensitive suites both ways under
`LC_ALL=C`. This is the same class as `4eb0c6e` / `3437320` ("read workflow text
as utf-8 — locale decoding failed … windows-latest"), fixed at the root instead
of one call site at a time.

**Correction to this addendum's own first draft (2026-12-02 00:25Z).** The
draft above claimed "no hosted run executed this session" and reproduced an
"empty `runner_name` therefore nothing is running" reading. **That was wrong**,
the same way `docs/ACTIONS_HALT_2026-12-01.md` was wrong, and for the same two
reasons that note now records a retraction for:

* the `status=` query parameter is ignored by this repository's API — every
  value returns the same two runs — so a filtered "0 in progress" is not a
  measurement; and
* `runner_name` is not populated in the jobs list for a run whose *run* object
  is still transitioning. A job list is only meaningful when fetched for a run
  whose status is `in_progress`.

Re-measured correctly at 00:2xZ by fetching jobs for an `in_progress` run:

```
gh api 'repos/.../actions/runs/46686668405/jobs?per_page=100'
  total=61   completed=1   in_progress=40   queued=20
  confirmatory-B-akimbo-0.1.1-shard0  runner=[GitHub Actions 1000031219] started=22:29:54Z
```

Forty shard jobs have been running on named runners since 22:29:54Z. **There
is no execution halt and no absence of compute.**

The mechanism for CI's wait is *runner-pool capacity*, not the concurrency
group — a distinction worth stating because the group is the tempting
explanation and it does not fit here. `ci.yml` deliberately carries **no
`concurrency:` key at all** (it is the `light-ci` family,
`docs/WORKFLOW_CONCURRENCY.md`, so lint/unit checks can never sit behind a
campaign), yet run 46764216414 is `status=queued` with zero job objects. A
concurrency group cannot serialise a workflow that declares none; what can is
the shared account runner pool being fully subscribed by 40 concurrent
heavy-leg jobs. The `.github/workflows/ci.yml` header's own words are
"deliberately no repository-wide concurrency group here". So CI is waiting for a
*free runner*, and the campaign is holding them legitimately.

**What survives, stated precisely.** For the tips pushed while the campaign
holds the heavy queue, the `CI` and `rating-gate` checks have not yet been
produced; the last four-job green CI (`46687988364`) describes `43353b3`, and
the Windows fixes landed after it (`da40f0e`, `c4b1f34`, `cd80bc7`, `77b5266`,
`40d2c0f`, `0fc24a7`, `8a3d210`, `3437320`, `4eb0c6e`) are therefore
*locally reproducible but not yet executed on windows-latest*. That is a
statement about position in the queue, not about whether runners exist. This
record does not upgrade those fixes to verified; it only stops claiming they
were untestable.

## 7. Re-deriving the `king_danger` formula pins without a Rust toolchain

`51d06ae` added the `king_danger` eval module (default OFF). Its correctness is
asserted by five `#[test]` fns in `src/eval.rs` that pin exact centipawn values.
This sandbox cannot run them (`cargo` unavailable), so they were re-derived
independently instead: the rule documented in the code comment was implemented
from scratch with python-chess — 3x3 zone around the king, `KING_ATTACK_UNIT`
weights `[P,N,B,R,Q,K] = [1,2,2,3,5,1]` per zone square covered, enemy attackers
minus friendly defenders floored at zero, times `KING_DANGER_UNIT_CP = TEMPO =
12` — and compared to what the tests assert.

| pin | test asserts | independently re-derived |
| --- | --- | --- |
| `king_danger_counts_attackers_monotonically` (Q only) | `-5*TEMPO` | `-60` = `-5*12` |
| … (Q+R) | `-11*TEMPO` | `-132` = `-11*12` |
| `king_danger_defense_relief_at_same_scale` (Q+R, R defends) | `-5*TEMPO` | `-60` |
| `king_danger_heavy_assault_formula_pin` | `-27*TEMPO` | `-324` = `-27*12` |
| `king_danger_is_zero_in_the_start_position` | `0` | `0` |
| `king_danger_is_mirror_symmetric` | `bw == -bb` | `-60 == -(-60)` |

6/6 reproduce. This checks the *arithmetic and the documented rule*; it does not
execute the Rust, so it cannot catch a code/comment divergence inside
`eval_color` (a term computed but never added to `mg`, a wrong `ubase`,
`king_found` mishandled). Those remain covered only by hosted CI, which is
queued. Two errors made while doing this are recorded because they are easy to
repeat: comparing units to a negated cp count (a sign slip that reads as five
mismatches), and computing `eval_color(WHITE).king_danger` when the test pins
`breakdown().king_danger = w.king_danger - b.king_danger`. Both were caught by
re-reading the code under test, which is exactly what the hosted tests do.

## 8. Session close — exact state at `af858c2` (2026-12-02 00:2xZ)

Four commits from this session are on the branch and pushed:

| commit | what it changes |
| --- | --- |
| `315cd93` | `PYTHONUTF8`/`PYTHONIOENCODING` on both Python-running CI jobs + `scripts/test_ci_encoding.py` (static registration check + empirical ASCII-locale proof) |
| `5d63712` | `rating_estimator.py load_batch` accepts the `anchor:path` form its own `--games` help text advertised; help text corrected; regression test |
| `570dad0`, `32232ae` | retraction of this session's own wrong "no hosted run" reading, and correction of the mechanism (runner-pool capacity, not the concurrency group — `ci.yml` has no `concurrency:` key at all) |
| `af858c2` | independent re-derivation of the six `king_danger` formula pins |

Verified locally on `af858c2`: **33/33** Python suites pass in the default
locale and under `LC_ALL=C` with UTF-8 mode; **47/47** committed `games.jsonl`
files replay clean; `derive_canonical_environment.py` reports all **8** canonical
sets unchanged; `verify_evidence.py` passes every complete canonical set and
stops exactly at `batchA/topple-0.2.1`; the registered gate fails closed on that
same missing file (no estimate produced, nothing published).

Still unverified, and not claimed:

* **Hosted CI on any tip since `43353b3`.** Every `CI` run for a newer commit is
  `status=queued` with zero job objects — waiting for a free runner while 40
  heavy shard legs hold the account pool. Nothing has executed for CI since
  16:12Z. Consequently fmt/clippy/`cargo test`/`cargo build`, the Windows matrix
  job, and `rating-gate` are unverified for the current tree, and nine Windows
  fixes landed after the last executed run.
* **The rating gate result.** Blocked on 8 games (`batchA/topple-0.2.1` slots
  20-23, 36-39) plus `batchB/akimbo-0.1.1`. Rev 78 dispatches exactly those two
  shards; rev 75 is running the batch-B set.
* **Whether the gate will pass when complete.** Each batch already has exactly
  three eligible anchors (independently recomputed: θ_A = 2349.85, θ_B =
  2267.67, `wowl-1.3.7` boundary-excluded in both); the joint set is two only
  because each batch lacks one set. If either pending anchor lands in the
  boundary regime the joint count stays at 2 and the gate would need a nearer
  calibrated anchor under a fresh preregistration. Stated as a specific risk,
  not hedged.
