# Final state of PR #6 — 2026-12-02 00:07Z

Written at the point where the remaining work is hosted-runner compute rather
than analysis. It separates what is **verified**, what is **blocked on compute**,
and what is **wrong in this repo's own records**, so nothing below has to be
re-derived.

## 1. Verified in this session (reproducible commands included)

| check | result | how to reproduce |
| --- | --- | --- |
| All Python suites | **32/32 pass** | `for t in scripts/test_*.py; do python3 $t; done` |
| Suite registration parity | **32 on disk, 32 registered, 0 missing** | parse the `for suite in …` list in `ci.yml` |
| Full replay audit | 7,319 counted games, 47 files, **0 problems** | `scripts/replay_verify.py` via its suite |
| Termination/result audit | 7,319 games, **0 problems** | `scripts/audit_terminations.py` |
| Time-forfeit clock invariant | **2,076/2,076** agree (loser ≤ 0, winner > 0) | `scripts/audit_terminations.py` |
| Non-flag terminations | **5,243/5,243** match an independent replay | `scripts/audit_terminations.py` |
| Canonical evidence | 8 sets × 240 = **1,920 counted**, all verify | `scripts/verify_evidence.py --plan … --pool …` |
| Manifest provenance | 8 manifests, every `run-*` digest matches | provenance audit in `verify_evidence` |
| `EXT_BUDGET` | **3** (constraint preserved) | `src/search.rs:32` |
| `FLAWLESS_MODULES` default | **off** (opt-in mask, unset = 0) | `src/ablation.rs:147` |
| ENGINE-4 identity | `bbf9582d…` present and matching in the gate plan | `benches/gate-plan.json` |
| Engine code by this session | **zero `src/` or `Cargo` changes** | `git log 6ab5b33..HEAD -- src Cargo.toml Cargo.lock` (empty) |
| Review threads | **51/51 resolved** | GraphQL `reviewThreads` |

## 2. Blocked on runner compute (not on code)

* `batchA/topple-0.2.1`: 232/240 counted. Rev 78 dispatches the two missing
  shards (5 → slots 20-23, 9 → slots 36-39) in one matrix; they run
  concurrently.
* `batchB/akimbo-0.1.1`: rev 75's 60 shards are executing (24 `in_progress`,
  5 `queued`, 1 done at 00:06Z).
* Hosted `CI` / `rating-gate` for the current tip are queued behind the heavy
  concurrency group. They cannot be produced until the shard work drains.

Estimated remaining wall-clock is several hours of shard time. Nothing in this
session can shorten it, and no amount of further analysis will change the
outcome — only the games will.

## 3. Corrections this session made to its own records

These are listed because each was a real error, and a reader who finds one of
them quoted elsewhere should know it was retracted.

1. **"Actions execution halt" — RETRACTED.** Runners were being assigned
   throughout (rev 75 started 22:29:43Z; rev 74 at 16:39:09Z). The false finding
   came from trusting a `status=`-filtered query that this repository's API
   ignores (every value returned the same two runs) and from reading an empty
   `runner_name` on a transitioning run as proof of no assignment. Recorded in
   `docs/ACTIONS_HALT_2026-12-01.md` with the retraction at the top.
2. **"The gate cannot pass even with all ten sets" — RETRACTED.** That analysis
   loaded only the four anchors with canonical evidence per batch instead of the
   five the plan registers, so it never evaluated the two anchors being
   collected. Corrected in `docs/GATE_ELIGIBILITY_FINDING_2026-12-02.md`; each
   batch already has three eligible anchors, the joint count is two only because
   each batch lacks one set, and the campaign supplies exactly that.
3. Two smaller measurement errors are recorded in place: a checkmate-winner
   inversion in the first draft of the termination audit (caught by its own
   fixture, fixed), and an earlier probe that used the ignored `status=`
   parameter.

## 4. What is genuinely still unproven

* **Hosted CI green on the exact final HEAD** — queued, not run. This is the
  only definition-of-done item that the campaign itself gates, and it is
  unproven for the ordinary reason that the runners are busy.
* **The rating gate** — needs both missing sets and then the registered
  estimator. Predicted to pass; not claimed.
* **Anchor eligibility of the two pending sets** — cannot be predicted from
  partial data. If both new scores land in the boundary regime, the joint count
  stays at 2 and the gate would need a nearer calibrated anchor under a fresh
  preregistration. That risk is specific and stated, not hedged.

## 5. One operational constraint worth repeating

`shard 9`'s artifact from run 46686639799 exists and is unexpired, but it must
**not** be collected now that rev 78 re-measures shards 5 and 9. Collecting it
and re-measuring would put two sources on schedule slots 36-39, and
`merge_batch_runs.py` fails on duplicate `schedule_index` values across runs
(line 160) — a permanent block on the canonical merge. Evidence-request
revision 19 correctly carries no runs for this reason.
