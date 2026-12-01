# Actions execution halt observed on 2026-12-01 (external blocker)

Status: **recorded, not resolved in-repo.** This note exists so no later reader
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

## Evidence captured, and what it is worth

* `gh api .../runs/<id>/jobs` for 46761083245, 46762991522, 46764216414:
  all jobs `queued` with empty `runner_name` (queried 22:52Z-22:56Z).
* `gh api repos/.../actions/permissions` returns **403 Resource not
  accessible by integration** for this token, so the Actions policy and the
  billing/spending state **could not be read from here**. That is a limit of
  this session's credential, not evidence that the setting is correct.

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

Renewing the observation is cheap: the query is
`gh api "repos/<owner>/<repo>/actions/runs?status=in_progress&per_page=100"`
— an empty list across all workflows, combined with queued jobs that carry an
empty `runner_name`, reproduces the finding.
