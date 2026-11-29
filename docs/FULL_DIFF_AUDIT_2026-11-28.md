# Full-diff audit (fresh, 2026-11-28) — PR #6 final-state changeset vs base 6ab5b33

Scope: the complete PR diff (192 files, +26232/−540 at audit time; further
commits land during the replacement campaign + ENGINE-5 chain — the audit is
re-run at the final head before the VERDICT). Areas per mission §condition 8:
search, eval, TT, qsearch, movegen+legality, UCI lifecycle, engine failure,
adjudication, manifests, recovery, tests, workflows, permissions, artifact
provenance, docs.

## Findings (demonstrated → fixed)

1. **Estimator protocol divergence (CRITICAL, fixed `59850b2`).**
   `joint_bootstrap` raised `EvidenceError` on the first non-finite bootstrap
   replicate ("bootstrap replicate 0 hit a boundary score"), crashing the gate
   on a registered outcome (boundary s=0/1) instead of applying the registered
   §8.2/§8.3/§9.4 treatment (exclude + report + replace; never clamp).
   Demonstrated on the real confirmatory evidence (gate crash, 2026-11-28).
   Fixed with exclusion semantics end-to-end (batch_estimate, gate ≥3 jointly
   eligible, combine_batches eligible-set weights); 5 new regression tests
   reproduce the original crash and cover both boundary faces + gate fail-closed
   (`test_rating_estimator.py` 65 → 95 checks). `test_boundaries_rejected`
   renamed to `test_boundaries_excluded_and_reported` — its old fail-closed
   crash contract asserted the divergent behavior; the not-silently-passing
   intent is preserved and strengthened.
2. **Queen-trap fix v2 unbounded qsearch recursion (CRITICAL, fixed `f32c070`,
   patch-only).** v2 of `benches/diagnostics/queen-trap-fix.patch` kept the FULL
   legal move list at attacked-queen qsearch nodes with stand pat disabled and
   no recursion bound — probe v8 (run 46156594226, committed `af47dc3`) died
   with a stack overflow (`in_check_attacked_queen_stays_legal`) and an
   assertion failure on `multiple_queens_scanned` (whose h4-queen fixture
   allows Qd6xd8 Rxd8 Qh4xd8 = two rooks for the queen, correctly defeating the
   fixture's loss-margin assertion — fixture wrong, not the scan). v3: captures
   ∪ attacked-queen flights under `QUEEN_FLIGHT_BUDGET = 2` (each flight
   consumes budget; the only other extensions are captures — finite), provably
   bounded; fixtures redesigned with inert safe queens (c1/h2) that precede d6
   in scan order; + flight-chain termination test (14 tests). `git apply --check`
   clean vs cb7242c; probe v9 dispatched (run 46217872984).
3. **`anchor-research.yml` missing least-privilege `permissions:` block
   (MEDIUM, fixed in this audit).** The workflow declares no permissions and
   inherits repository-default token scope while only fetching public pages and
   uploading artifacts. Added `permissions: contents: read`.

## Reviewed, no action (with reasons)

- **eval space term, king-on-a1 skip** (`if king_sq != 0`): square 0 (a1) is
  indistinguishable from "unset"; a king on a1 skips its space contribution.
  All squares the a1 king attacks (a2/b1/b2) carry SPACE_WEIGHT 0, so the skip
  is numerically inert. Not fixed (a sentinel change would churn the eval
  without changing any score).
- **eval outpost blocker check** counts only own pieces as blocking an enemy
  pawn push (an enemy-occupied block square is treated as unblocked). The error
  direction is a conservative undercount of outposts; no safety/protocol
  impact.
- **ablation.rs** (`FLAWLESS_ABLATE` env): diagnostic-only eval/search-term
  switch — read-once per process, default disables nothing, unknown names
  ignored, hot-path cost one bit test. Rating runs never set the variable; the
  harness passes no ablation env. Documented as diagnostic-only in its module
  docs. Acceptable.
- **Workflow script-injection scan** (all 7 changed workflows + anchor-research):
  every `${{ }}` in `run:` blocks is either a static matrix value,
  `github.sha`/`run_id`, `hashFiles`, `secrets`/`github.token`, or a
  `steps.*` output; untrusted contexts (`inputs.*`, `github.event.*`) are only
  assigned to `env:` and used quoted. No injection surface.
- **Permissions blocks**: ci/rating-gate/anchor-verify = `contents: read`;
  rating-run = `contents: read` + `actions: read`; relative-benchmark adds
  `pull-requests: write` (comment posting, used); engine-probe/evidence-bridge
  = `contents: write` (+`actions: read` for bridge) — required by their commit
  steps (probe cherry-pick results; bridge commits evidence). All justified.
- **Adjudication (`scripts/match.py`)**: result = python-chess `outcome()`
  (mate/draw) or flag fall ("flag", mover loses — 13-case
  `test_adjudicate_traps.py`) or engine-error (uncounted attempt + replay per
  policy). Matches the registered contract; flag results are counted results
  (the wowl/wyld flag-rate pathology is recorded as a validity finding in
  PREREGISTRATION 2026-11-28, not an adjudication defect).
- **Manifests/dispatch**: `make_batch_dispatch.py` fail-closed guards (identity
  drift, duplicate counted slots, pre-existing canonical result fatal);
  deliberate-dispatch gate in rating-run.yml (top commit must touch
  `benches/dispatch.json`); recovery = `--recovery` recomputes missing indices
  only. Covered by `test_make_batch_dispatch.py` + the 2026-11-28 recovery
  ladder (all resolves + aggregates succeeded).
- **Artifact provenance**: engine probe commits `-build.txt` (binary sha) +
  test output via cherry-pick even after failure (fixed `0223a57`; v8's failing
  output was preserved by exactly this mechanism); rating-run records
  engine/suite/seed/schedule hashes per run; the bridge mirrors run artifacts.
- **Scripts hazard scan** (25 changed): no `shell=True`, `os.system`, `pickle`,
  `eval`/`exec`, `verify=False`, or plaintext-http endpoints (the single
  `board_eval(` hit is a local function name). All 18 test suites green
  (95-check estimator suite included).
- **CI suite coverage**: the ci.yml 18-suite list matches `scripts/test_*.py`
  exactly (incl. `test_aggregate_60.py`).
- **docs**: PREREGISTRATION amendments are append-only and dated before their
  dispatches; RATING_PROTOCOL §8.2/§8.3/§9.4 semantics now match the
  implementation; AGENTS_LOG carries the full decision trail.

## Re-run requirement

This audit is re-run against the exact final head (post replacement-campaign
commits + ENGINE-5 chain) before the merge-readiness VERDICT; any new findings
follow the same demonstrated-fix loop.
