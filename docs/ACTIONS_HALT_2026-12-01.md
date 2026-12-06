# Actions execution halt observed on 2026-12-01 (external blocker)

> ## RETRACTION — 2026-12-02 00:02Z
>
> **This note's headline claim was wrong and is retracted.** Runners were being
> assigned throughout; what was wrong was the observation method.
>
> * Rev 75 (run `46686668405`, B/akimbo-0.1.1, 60 shards) started at
>   **22:29:43Z** and at 00:02Z reports **24 shards `in_progress`**, 5 `queued`,
>   1 `completed`, every one on a named runner.
> * Rev 74 (run `46686639799`) ran at **16:39:09Z**: shard 9
>   `completed/success`, shard 5 `completed/cancelled` (the 350-minute timeout),
>   and the aggregate step was skipped as designed.
> * The `CI` jobs I called "never assigned" were likewise served; I was reading
>   stale or filtered views and treating an empty field as proof.
>
> Two method errors produced the false finding, both now recorded below so they
> are not repeated: the `status=` query parameter is ignored by this repository's
> API (every value returns the same two runs), and `runner_name` is not populated
> in the jobs list for runs whose *run* object is still transitioning. A job list
> is only meaningful when fetched for a run whose status is `in_progress`.
>
> What survives from this note: the concurrency-group queue mechanics, and the
> fact that pending runs carry zero jobs. What does not survive: any claim that
> the campaign was blocked, or that hosted CI could not be produced.
>
> The lesson is recorded rather than deleted because the same reasoning ("empty
> field therefore nothing is happening") is exactly what a reader would otherwise
> repeat.

Status: **superseded by the retraction above.** This note exists so no later reader
mistakes the current red checks for a code regression, and so nobody spends
time looking for a repository-side cause that does not exist.

## What was observed

At 22:52Z on 2026-12-01 the repository had **zero** in-progress workflow runs
and **several dozen** queued ones, spanning every workflow:

| workflow | sample queued run | created |
| --- | --- | --- |
| `CI` | 46695102201 | 16:45:47Z |
| `CI` | 46761083245 | 22:34:02Z |
| `rating-gate` | 46761083220 | 22:34:02Z |
| `relative-benchmark` | 46764216460 | 22:52:18Z |
| `rating-run` | 46686668405 | 16:04:02Z |
| `cancel-stale-runs` | 46761083315 | 22:34:02Z |
| `evidence-bridge`, `anchor-verify`, `anchor-research`, `concurrency-smoke` | 46761083xxx | 22:34:02Z |

Every one of those runs reports its jobs as:

```
status=queued   started_at=<run created>   runner_name=   labels=ubuntu-latest
```

`runner_name` is empty for each job: **no runner was ever assigned**. The last
job in the repository to actually execute started at **18:22:57Z**
(`Agent Merge on PR #6`, `dynamic` event). Between 18:22Z and 22:52Z the
repository produced runs, but not one job on any runner label — `ubuntu-latest`,
`windows-latest`, or otherwise — was picked up.

## Why this is not a repository defect

* The halt is not workflow-specific: it affects plain `ubuntu-latest` CI jobs
  that have no concurrency group, no matrix expansion and no dependency on the
  campaign. A concurrency group serializes runs; it does not leave a job with
  an empty `runner_name` for four and a half hours.
* The halt is not caused by the deliberate-screen gate. That gate controls
  whether `relative-benchmark`'s quick job runs *at all*; it cannot stop a
  `CI` run's `ubuntu-latest` job from being scheduled.
* The halt begins abruptly and affects every label at once, which is the
  signature of an account- or platform-level execution limit (spending limit,
  billing or abuse hold, or a GitHub Actions incident), not of repository
  configuration.

## The decisive check: `runner_name` is empty and `started_at` is set

The clearest single probe is a job object, not a run object:

```
gh api repos/<owner>/<repo>/actions/runs/46761083245/jobs \
  --jq '.jobs[] | "\(.name) \(.status) started=\(.started_at//"NEVER")
          runner=\(.runner_name//"NONE") labels=\(.labels|join(","))"'
```

Result at 23:57Z, for the `CI` run created 22:34:02Z:

```
msrv (rust 1.80)              queued started=2026-12-01T22:34:02Z runner= labels=ubuntu-latest
windows-latest                queued started=2026-12-01T22:34:02Z runner= labels=windows-latest
ubuntu-latest                 queued started=2026-12-01T22:34:02Z runner= labels=ubuntu-latest
windows x64 release artifact  queued started=2026-12-01T22:34:02Z runner= labels=windows-latest
```

`started_at` equals the job's creation time and `runner_name` is the empty
string: the job was accepted into the queue and never picked up. Ninety
minutes later the same four jobs reported the same state. This is a queue that
is not being served, on both Linux and Windows labels, for a workflow with no
concurrency group at all.

For contrast, the concurrency group reported by `running` work is a *queue*
state: `pending` runs with `total_count: 0` jobs. 46695102268 (16:45:47Z) had
seven hours of `pending` status and zero job objects at 23:57Z. Both symptoms
are consistent with the same cause: nothing new was dispatched to a runner.

## Evidence captured, and what it is worth

* `gh api .../runs/<id>/jobs` for 46761083245, 46762991522, 46764216414:
  all jobs `queued` with empty `runner_name` (queried 22:52Z-22:56Z).
* `gh api repos/.../actions/permissions` returns **403 Resource not
  accessible by integration** for this token, so the Actions policy and the
  billing/spending state **could not be read from here**. That is a limit of
  this session's credential, not evidence that the setting is correct.

## Exact campaign state at the halt (23:57Z)

The evidence gap is small and precisely known, which matters because it means
the halt is the only thing between the campaign and a complete gate:

* `benches/evidence/confirmatory/batchA/topple-0.2.1/run-46216998860/` holds
  **232 of 240** counted games, engine SHA-256 `bbf9582d…` (ENGINE-4, verified
  from the manifest), 0 engine errors, 0 unadjudicated.
* Its manifest declares all **60** shards and is missing exactly
  `confirmatory-A-topple-0.2.1-5` and `-9`.
* In schedule terms the absent slots are exactly **20-23** (shard 5) and
  **36-39** (shard 9) — the two holes the campaign has been chasing.
* Merging 232 + 4 + 4 = 240 is the registered completion condition, and the
  merge machinery (`merge_batch_runs.py`) is built for it: it requires the 60
  declared shards to be claimed across the `run-*` directories, so the
  recovery run supplies 8 games and the base run supplies 232.
* Rev 77 retries shard 5 (the 350-minute shard timeout killed it twice; the
  timeout is now 600 minutes and no game, seed or slot changed), and evidence
  request rev 18 collects shard 9 from the completed rev-74 run.
* Both of those are Actions runs. Both are queued behind a queue that is not
  being served.

So: 8 games of evidence, from two already-determined shards, are the entire
remaining campaign gap, and the only thing blocking them is runner assignment.

## Consequence for merge readiness

`rating-gate`, `CI`, `ubuntu-latest`, `windows-latest/x64` and `artifact`
checks on the exact final HEAD **cannot** be shown green while execution is
halted, and the confirmatory campaign cannot produce the missing
`batchA/topple-0.2.1` evidence. Both are blocked on the same external cause.

This note does not change any verdict by itself. It records that, at the time
of writing, the remaining red checks had an external cause with a reproducible
signature, and it names the two things that would falsify that reading:

1. a job on any label starting to run again (execution resumed), or
2. a repository-side setting change that stops *runs* (not jobs) from being
   created, which would look different — runs would be absent or rejected at
   creation, rather than present with unassigned jobs.

Renewing the observation is cheap, but **do not use the `status=` query
parameter**: on this repository it returns the same two runs for every value
(`requested`, `in_progress`, `queued`, `pending`, `completed`, `waiting` all
returned `2`), so a filter-based probe reports "2 in progress" whether or not
anything is running. The unfiltered list is trustworthy:

```
gh api "repos/<owner>/<repo>/actions/runs?per_page=100" \
  --jq '[.workflow_runs[]|select(.status=="in_progress")]|length'
```

At 23:54Z that returned **0**, with **100 of 100** runs in the newest page
`queued` or `pending`. Together with queued jobs that carry an empty
`runner_name`, that reproduces the finding. (This note originally used the
`status=` filter and briefly reported "2 in progress"; that reading was an
artifact of the ignored parameter, not evidence that execution had resumed.)
