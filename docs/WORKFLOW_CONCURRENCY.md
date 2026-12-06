# GitHub Actions concurrency policy — FlawLessChess

**Status:** in force since 2026-11-29. Scheduling-only: this policy never
changes shards, games, seeds, thresholds, evidence shape, or recovery
semantics. Enforced by `scripts/test_workflow_concurrency.py` (runs in CI).

## Why this exists

On 2026-11-29 two confirmatory campaigns (≈60 shard jobs each) dispatched
within hours of each other and held essentially the entire shared
GitHub-hosted runner pool; ordinary CI, gate, and probe runs sat queued behind
them for hours. Observed state at the peak: 40 concurrent `rating-run` shard
jobs in one run alone, plus anchor-verify/relative-benchmark/CI/rating-gate
runs all `queued`. The fix bounds concurrency without losing any work.

## The budget

| Family | Concurrent jobs (aggregate) | Members | Queue |
| --- | --- | --- | --- |
| **heavy-benchmark** | **64** (since 2026-12-01; was 16) | `rating-run.yml`, `relative-benchmark.yml` | shared `flawlesschess-heavy-benchmark-queue` |
| **medium-integration** | **8** | `anchor-verify.yml`, `engine-probe.yml` | shared `flawlesschess-medium-integration-queue` |
| **light-utility** | per-workflow | `evidence-bridge.yml`, `rating-gate.yml`, `anchor-research.yml`, `concurrency-smoke.yml` | private `flawlesschess-light-*` group each |
| **light-ci** | unbounded, independent | `ci.yml`, `cancel-stale-runs.yml` | none — stays responsive |

Budget rationale (2026-11-29, initial):

* **16 heavy** — the incident ran ~40 concurrent shard jobs per campaign and
  starved everything else. Each shard is one 4-game tournament leg at 40/15
  (up to ~2 h wall time, 1–2 CPU-bound engines per job). 16 concurrent legs
  keep one campaign productive while leaving headroom for CI on a shared
  account pool. The number is a deliberate initial budget, not a per-matrix
  default; raising it is a policy change (update this doc and the test's
  `HEAVY_BUDGET` together, on purpose).
* **8 medium** — anchor builds are full engine compiles (up to 11 anchors);
  engine probes are one build+probe job. 4 (anchor matrix cap) + 1 + 1 = 6
  worst-case concurrent leaves headroom without starving CI.
* CI stays out of both queues on purpose: lint/unit-test checks must never
  wait hours behind a campaign.

**2026-12-01 campaign-completion amendment (scheduling-only, HEAVY_BUDGET
16 → 64).** The registered §8.3 campaign completion (rev 71/72/73: 252
remaining counted games at the registered 40/15 wall-clock TC, observed mean
≈ 59 min/game from 236 committed games) cannot finish inside its completion
window under a 16-job cap: a 60-shard confirmatory set would need ≥ 4 serial
matrix waves (≈ 18–24 h) on top of the queued recovery sets. The 2026-11-29
incident itself observed ≥ 40 concurrent shard jobs sustained by the account
(the jobs ran; only downstream CI starved), so the hard constraint is the
account runner pool, not 16. Raising the matrix cap to 64 lets GitHub's
runner pool schedule whatever it can sustain (jobs beyond capacity queue at
the runner level and start as slots free; none are cancelled) while the
heavy-run QUEUE keeps serializing campaigns exactly as before. No shard,
game, seed, threshold, evidence shape or recovery semantics change; CI
contention during the overnight final window is accepted on purpose and the
budget review is recorded here rather than silently drifting.

**2026-12-01 run-amplification fix (scheduling-only).** The deliberate-screen
gate in `relative-benchmark.yml` and the deliberate-dispatch gate in
`rating-run.yml` both keyed on `HEAD~1..HEAD` instead of the commit
`actions/checkout` actually checked out (`github.event.pull_request.head.sha`).
`HEAD~1..HEAD` is only correct while HEAD is the PR tip; if the checkout is
ever detached, shallow or advanced the range degrades to an empty diff and
*every* push is classified as a non-dispatch. On 2026-12-01 that produced 10
pending `Relative strength benchmark` runs from the campaign's own dispatch
and evidence commits, each holding the shared heavy group ahead of the
confirmatory shards. Both gates now resolve the event head sha explicitly,
and the screen's skip list names the evidence/scheduling paths
(`benches/evidence/*`, `benches/dispatch.json`, `benches/cancel-stale-runs.json`,
`benches/gate-plan.json`) instead of relying on incidental `benches/*`
patterns. Verified against synthetic commit shapes for every class:
evidence, dispatch, cancel-marker, workflow-only and docs-only commits skip;
a `src/` change runs. Pinned by `scripts/test_workflow_concurrency.py`.
No games, seeds, thresholds, evidence shape or the heavy-queue serialization
change: this only stops runs that measure nothing from occupying the queue.

## How serialization works

Every heavy benchmark workflow carries the same top-level block:

```yaml
concurrency:
  group: flawlesschess-heavy-benchmark-queue
  queue: max
  cancel-in-progress: false
```

* One heavy workflow **run** executes at a time (repository-wide group).
* Additional heavy runs **wait as pending** — `queue: max` retains up to
  **100 pending runs** per group (GitHub Actions `concurrency.queue`,
  added 2026-05-07), processed roughly FIFO by when each run started waiting.
* `cancel-in-progress: false` (required — `queue: max` + `cancel-in-progress:
  true` is rejected by GitHub as invalid): **no running campaign is ever
  cancelled**, and no pending campaign is ever replaced.
* Inside one run, `strategy.max-parallel` bounds the matrices (16 for the
  `rating-run` shard matrix; 8 each for `relative-benchmark` quick/extended —
  and `extended` sequences after `quick`, so even two concurrent matrices can
  never exceed the aggregate). `fail-fast: false` everywhere evidence matters.

Medium workflows share `flawlesschess-medium-integration-queue` the same way.
Light-utility workflows each get a private `flawlesschess-light-*` group with
`queue: max` so burst pushes cannot stack duplicates of themselves (and
evidence-bridge commits serialize instead of racing).

## Draining the queue (`cancel-stale-runs.yml`)

The retained queue keeps every request, which is the point — but on a
long-lived PR the requests that *measure nothing* accumulate and each holds
the shared group ahead of the campaign. `cancel-stale-runs.yml` is the only
instrument that removes them, and on 2026-12-01 it was found inert in two
independent ways while the queue filled to 58 unfinished runs:

* **It could not decide.** Its top-commit gate ranged over a bare
  `HEAD~1..HEAD`; in a detached, shallow or advanced checkout that range is
  empty, and empty output was read as "does not touch the marker — no-op".
  Every real cancellation therefore exited 0 having cancelled nothing, and the
  marker grew to 72 unactioned entries. This is the same defect class as the
  run-amplification gates above, surviving in the tool those gates rely on.
  The gate now resolves the checked-out commit and its parent explicitly and
  **fails closed** when either is unresolvable or the diff fails.
* **It was configured to queue behind its own queue.** It carried a
  `flawlesschess-light-*` group with `queue: max`, so a pending cleanup waited
  on the cleanup ahead of it. Combined with an every-push trigger (tried and
  reverted on 2026-12-02 within the hour) that accumulated **32 pending
  `cancel-stale-runs` runs**, each waiting on the run ahead of it while the
  group they were meant to drain sat untouched. A drainer must not be
  serialized behind the queue it drains: the workflow is now classified
  **light-ci and carries no concurrency group**, exactly like `ci.yml`. That is
  safe only because the job is idempotent and fail-closed — exact run ids, the
  run's `head_sha` must still match, `in_progress` is never touched, already
  cancelled runs are skipped, and every requested cancellation is re-read and
  required to have taken effect — so concurrent instances converge instead of
  racing. Its trigger stays **path-filtered** to the workflow and the marker:
  an every-push trigger turned into pure amplification.

Scheduling-only: no shard, game, seed, threshold, evidence shape or queue
serialization changes. Pinned by `scripts/test_workflow_concurrency.py`,
including a dynamic replay that reproduces the empty-range signature in a
shallow clone.

## Run-amplification gates (top-commit triggers)

On a long-lived PR, GitHub's `pull_request` paths filters match the *whole* PR
diff, so every docs/marker push used to re-fire the 40-game quick screen and
the 13-job anchor-verify with unchanged inputs (observed 2026-11-29: ~41 of 47
queued runs were such duplicates). `relative-benchmark.yml` (quick) and
`anchor-verify.yml` therefore run only when the **top commit** touches code,
`Cargo.*`, `benches/benchmark-request.json` or workflow files (the `rating-run`
deliberate-dispatch pattern); docs/markers/evidence-only pushes skip them.
This is scheduling-only: evidence dispatch triggers (`benches/dispatch.json`,
`benchmarks/diagnostics/*-request.json`) are unaffected. Details:
`docs/MATCH_PARALLEL.md`.

## Dispatching multiple campaigns safely

1. Push each dispatch as its own commit (the existing rule: one commit whose
   diff touches `benches/dispatch.json`, or the registered recovery shape).
2. Nothing else to do. Each push creates a `rating-run` run; all of them enter
   the heavy queue and execute one after another. **Queued work is never
   dropped.**
3. Non-dispatch pushes still create cheap no-op `rating-run` runs (the
   deliberate-dispatch gate skips them in seconds); they also queue and cost
   nothing.

## Recovery shards and retries

Recovery dispatches are ordinary dispatches — they enter the same heavy queue
behind whatever is running, with the same 16-job fan-out cap. Recovery
semantics (fresh run directories, never re-running counted slots) are
untouched; only when the work runs is bounded.

## How to tell a run is waiting for the benchmark lock

A run held by the concurrency group shows status **`pending`** (not `queued` —
`queued` means it is waiting for a runner). List them with:

```bash
gh api "repos/coderunknow/FlawLessChess/actions/runs?per_page=100" \
  --jq '.workflow_runs[] | select(.status == "pending") | {name, id, created_at}'
```

or run `python3 scripts/check_workflow_queue.py`, which reports per-group
depth and warns as the pending queue fills.

## When the pending queue reaches capacity

`queue: max` holds **100 pending runs per group**. Beyond that GitHub rejects
(cancels) the new arrival — visibly, in the run list. Because the request
itself is durable (the dispatch commit in git, or the marker file), **no
evidence requirement is lost**: re-dispatch later using the registered
recovery procedure (a fresh dispatch commit/revision; never re-run counted
slots). The runbook:

1. `scripts/check_workflow_queue.py` shows depth ≥ 100 (or a run shows
   `cancelled` at creation with a concurrency rejection).
2. Do not fight the queue — let the backlog drain (each run is hours; the
   backlog drains at one campaign per ~campaign length).
3. When depth < 100, re-dispatch the rejected request with a fresh revision
   and record the substitution in the PR discussion.

## Scope limitation (important)

GitHub concurrency groups are **repository-scoped, not account-wide**. This
policy protects FlawLessChess from consuming too much of the shared account
runner capacity and keeps this repository's CI responsive. It **cannot**
guarantee a global limit across unrelated repositories on the same account.

## Invariants enforced by `scripts/test_workflow_concurrency.py`

1. Every workflow declares `# concurrency-policy: <class>` exactly once —
   a new workflow cannot silently bypass the policy (fail closed).
2. Heavy workflows use the shared retained queue (`queue: max`, never
   `cancel-in-progress: true`).
3. Every heavy/medium matrix sets `strategy.max-parallel` within budget and
   `fail-fast: false`.
4. The aggregate concurrent-job limit is computed from the `needs` graph
   (max-weight antichain of matrix caps + singleton jobs) — independent heavy
   matrices can never jointly exceed 16 (medium: 8).
5. Benchmark-shaped work (shard/replicate/variant matrices, `match.py` /
   `relative_benchmark.py` execution, long-running matrices) must be
   classified heavy-benchmark or medium-integration — it cannot be downgraded
   to light to dodge the queue.
6. Any queue configuration that could silently replace pending runs
   (missing `queue: max`) fails the suite.
7. The `concurrency-smoke.yml` canary can never grow campaign machinery.

## Live canary

`.github/workflows/concurrency-smoke.yml` runs only when that file changes,
holds its private group for 60 s, and exists purely to demonstrate the queue
behavior with two rapid pushes: the second run must sit `pending`, then
complete — both runs `success`, neither cancelled. It cannot dispatch games.

## 2026-12-02 partition amendment (execution scheduling only; supersedes the per-job game count above)

* Each shard job plays ONE counted game (`games_per_job = 1`, `scripts/job_plan.py`), not four. The job timeout is
  360 minutes, the hosted limit (previously 600, which hosted runners do not honour). The worst case of one counted
  game is 246 minutes (both sides' full granted 40/15 clock under the 300-move cap, plus flag slack and margin); four
  games cannot be guaranteed inside 360 minutes.
* The matrix is built from planned jobs (`jobs` output), capped at the 256-job workflow limit. The registered
  rating-240-v1 design plans 240 jobs. With `max-parallel: 64` it runs in about four waves.
* The 64-job heavy budget is unchanged and is the value documented above, in `rating-run.yml` and in
  `scripts/test_workflow_concurrency.py` (HEAVY_BUDGET = 64).
* Seeds, openings, colour pairs, slot identities and the exact-once merge are unchanged; the registered schedule is
  reused, not re-drawn.
