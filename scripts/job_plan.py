#!/usr/bin/env python3
"""Execution partition for rating-run shard jobs (review P2, 2026-12-02).

The hosted runner allows at most 360 minutes per job. The previous dispatch put
four sequential counted games into one job with `timeout-minutes: 600`, which is
not honoured on hosted runners, so a slow slot could be killed. This module
derives how many counted games fit in one job from the harness itself, so the
limit is a property of the code and not of a hand-tuned number.

Derivation (every constant below is pinned by scripts/test_job_plan.py against
scripts/match.py, so a harness change cannot silently invalidate the budget):

* Clock policy `add` (match.py ClockTC, default): each side starts with one
  period and is granted one more period at every `period_moves` boundary. A side
  makes at most `max_moves` moves (match.py stops when fullmove > max_moves), so
  its total granted time is `period_seconds * (1 + max_moves // period_moves)`.
* A counted game is bounded by both sides' full granted time, plus the runner's
  flag-response slack (match.py `response_timeout = left + 60 s`) and a margin
  for per-move overhead.

Observed timing (committed 40/15 evidence, 7,335 games): mean ~48 min, p95 ~90
min, longest 228.5 min. The worst-case bound above is about 246 min, so one
counted game per job is the only size that is guaranteed to fit.

A replay (match.py --max-replays-per-game, default 1) plays a second attempt in
the same job. A job killed mid-replay leaves `in_progress` metadata, which the
collectors never accept, so its slot is simply missing and recovered by a
recovery dispatch. Exact-once evidence is preserved; the cost is time, recorded
in the failure ledger.
"""
from __future__ import annotations

import math

# GitHub-hosted job execution limit (minutes). Shard jobs must not exceed it.
HOSTED_JOB_LIMIT_MINUTES = 360
# Time reserved per job for checkout, toolchain, build, anchor acquisition and
# evidence upload. Generous on purpose: an overrun is recoverable, a kill is not.
SETUP_OVERHEAD_MINUTES = 60
# Shard jobs run at this timeout (<= the hosted limit).
JOB_TIMEOUT_MINUTES = HOSTED_JOB_LIMIT_MINUTES
# A workflow matrix may hold at most this many jobs.
MATRIX_JOB_LIMIT = 256

# match.py defaults and the 40/15 clock (rating-run never overrides them).
HARNESS_MAX_MOVES = 300
CLOCK_PERIOD_MOVES = 40
CLOCK_PERIOD_SECONDS = 900
CLOCK_POLICY = "add"
FLAG_RESPONSE_SLACK_SECONDS = 60
GAME_MARGIN_SECONDS = 300


def side_budget_seconds(max_moves: int = HARNESS_MAX_MOVES,
                        period_moves: int = CLOCK_PERIOD_MOVES,
                        period_seconds: int = CLOCK_PERIOD_SECONDS) -> int:
    """Total clock a single side can be granted under the `add` policy."""
    if max_moves < 1 or period_moves < 1 or period_seconds < 1:
        raise ValueError("harness constants must be positive")
    return period_seconds * (1 + max_moves // period_moves)


def worst_case_game_seconds(max_moves: int = HARNESS_MAX_MOVES) -> int:
    """Upper bound on one counted game's wall-clock (both sides use full time)."""
    return (2 * side_budget_seconds(max_moves) + FLAG_RESPONSE_SLACK_SECONDS
            + GAME_MARGIN_SECONDS)


def worst_case_game_minutes(max_moves: int = HARNESS_MAX_MOVES) -> float:
    return worst_case_game_seconds(max_moves) / 60.0


def games_per_job(job_timeout_minutes: int = JOB_TIMEOUT_MINUTES,
                  setup_minutes: int = SETUP_OVERHEAD_MINUTES,
                  max_moves: int = HARNESS_MAX_MOVES) -> int:
    """Largest number of counted games whose worst case fits in one job.

    Raises when even a single game cannot fit, so an impossible timeout fails
    closed instead of producing a partition that is silently killed.
    """
    if job_timeout_minutes > HOSTED_JOB_LIMIT_MINUTES:
        raise ValueError(f"job timeout {job_timeout_minutes} min exceeds the hosted limit "
                         f"{HOSTED_JOB_LIMIT_MINUTES} min")
    usable = job_timeout_minutes - setup_minutes
    per_game = worst_case_game_minutes(max_moves)
    n = math.floor(usable / per_game)
    if n < 1:
        raise ValueError(f"one counted game needs up to {per_game:.1f} min; usable job time is "
                         f"{usable} min")
    return n


def plan_jobs(slots_by_shard: dict[int, list[int]], per_job: int) -> list[dict]:
    """Split each shard's frozen schedule slots into jobs of at most `per_job` games.

    Deterministic: shards ascending, slots ascending, job sequence = position.
    Every slot appears in exactly one job; duplicates are rejected.
    Single-wave: refuses a plan that exceeds the hosted workflow-matrix cap.
    """
    jobs = plan_all_jobs(slots_by_shard, per_job)
    if len(jobs) > MATRIX_JOB_LIMIT:
        raise ValueError(f"{len(jobs)} jobs exceed the workflow matrix limit {MATRIX_JOB_LIMIT}; "
                         "split the campaign across dispatches")
    return jobs


def plan_all_jobs(slots_by_shard: dict[int, list[int]], per_job: int) -> list[dict]:
    """The deterministic job list without the single-wave matrix cap.

    Every slot appears in exactly one job, duplicates are rejected, and the
    ordering is fixed: shards ascending, slots ascending, job sequence =
    position. Multi-wave planning slices THIS list, so one schedule yields one
    job list no matter how it is executed (review 2026-12-05, F10).
    """
    if per_job < 1:
        raise ValueError("games per job must be >= 1")
    jobs: list[dict] = []
    seen: set[int] = set()
    for shard in sorted(slots_by_shard):
        slots = sorted(slots_by_shard[shard])
        if len(set(slots)) != len(slots):
            raise ValueError(f"shard {shard} lists a schedule slot twice")
        for slot in slots:
            if slot in seen:
                raise ValueError(f"schedule slot {slot} is planned twice")
            seen.add(slot)
        for start in range(0, len(slots), per_job):
            chunk = slots[start:start + per_job]
            jobs.append({"job": len(jobs), "shard_index": shard, "schedule_indices": chunk})
    return jobs


# A multi-wave campaign refuses to plan more than this many waves (fail closed
# on an absurd schedule long before it reaches hosted runners).
MAX_WAVES = 64


def plan_waves(slots_by_shard: dict[int, list[int]], per_job: int) -> list[dict]:
    """Deterministic multi-wave partition of the execution plan (F10, 2026-12-05).

    The plan itself is unchanged — `plan_all_jobs` over the frozen schedule —
    and the waves are consecutive slices of that ONE deterministic job list,
    each holding at most MATRIX_JOB_LIMIT jobs (the hosted matrix cap). Every
    job lands in exactly one wave and every schedule slot stays in exactly one
    job, so any wave ORDER executes the same schedule and the merged evidence
    is the same complete set (waves partition job execution only, never the
    schedule). The wave table is derived from the schedule alone and is
    therefore reproducible byte for byte; a wave count above MAX_WAVES is
    refused.
    """
    jobs = plan_all_jobs(slots_by_shard, per_job)
    if not jobs:
        raise ValueError("no jobs to plan")
    waves = []
    for start in range(0, len(jobs), MATRIX_JOB_LIMIT):
        chunk = jobs[start:start + MATRIX_JOB_LIMIT]
        waves.append({
            "wave": len(waves),
            "job_start": start,
            "job_end": start + len(chunk),
            "jobs": chunk,
        })
    if len(waves) > MAX_WAVES:
        raise ValueError(
            f"{len(waves)} waves exceed the multi-wave limit {MAX_WAVES}; "
            "refusing the campaign plan")
    return waves


def slice_for_shard(schedule_len: int, shard_count: int, shard_index: int) -> list[int]:
    """The harness's own shard slice (match.py: lo = i*n//C, hi = (i+1)*n//C)."""
    lo = shard_index * schedule_len // shard_count
    hi = (shard_index + 1) * schedule_len // shard_count
    return list(range(lo, hi))


def count_openings(path: str) -> int:
    """Count opening lines exactly as match.py load_openings does."""
    count = 0
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            raw = raw.strip()
            if not raw or raw.startswith("#"):
                continue
            count += 1
    return count


def plan_for_dispatch(cfg: dict, *, schedule_len: int, per_job: int) -> list[dict]:
    """Jobs for a dispatch: the explicit recovery map when present, else the full slices."""
    return plan_jobs(_slots_for_dispatch(cfg, schedule_len=schedule_len), per_job)


def confirmatory_jobs_or_refuse(cfg: dict, *, schedule_len: int) -> list[dict]:
    """Confirmatory execution gate: plan the job list and refuse unless the
    dispatch carries exactly the derived execution partition.

    Fails closed with ValueError on every mismatch, including a dispatch that
    predates the partition fields (the revision-81 marker): those must be
    regenerated, never silently run. The rating-run workflow and
    scripts/test_job_plan.py both call this exact function, so the gate cannot
    drift from the tests that claim to exercise it.

    Multi-wave (schema 2, F10 2026-12-05): a dispatch may partition the plan
    into waves, and then must carry the EXACT derived wave table — same job
    list, same boundaries. Schema 1 keeps its single-wave meaning unchanged."""
    if JOB_TIMEOUT_MINUTES > HOSTED_JOB_LIMIT_MINUTES:
        raise ValueError("shard job timeout exceeds the hosted 360-minute limit")
    per_job = games_per_job()
    if cfg.get("games_per_job") != per_job:
        raise ValueError(
            f"games_per_job {cfg.get('games_per_job')!r} != derived {per_job}; "
            "regenerate the dispatch")
    if cfg.get("job_timeout_minutes") != JOB_TIMEOUT_MINUTES:
        raise ValueError("job_timeout_minutes differs from the derived shard timeout")
    try:
        slots = _slots_for_dispatch(cfg, schedule_len=schedule_len)
    except ValueError as exc:
        raise ValueError(f"execution plan refused: {exc}") from exc
    multi_wave = cfg.get("schema") == 2 or "waves" in cfg or "wave_count" in cfg
    try:
        if multi_wave:
            if cfg.get("schema") != 2:
                raise ValueError("a wave table requires schema 2")
            waves = plan_waves(slots, per_job)
            jobs = [j for w in waves for j in w["jobs"]]
            table = [{"wave": w["wave"], "job_start": w["job_start"],
                      "job_end": w["job_end"], "job_count": len(w["jobs"])}
                     for w in waves]
            if cfg.get("wave_count") != len(waves):
                raise ValueError(
                    f"wave_count {cfg.get('wave_count')!r} != derived {len(waves)}")
            if cfg.get("waves") != table:
                raise ValueError(
                    "dispatch wave table differs from the derived multi-wave "
                    "partition; regenerate the dispatch")
        else:
            jobs = plan_jobs(slots, per_job)
    except ValueError as exc:
        raise ValueError(f"execution plan refused: {exc}") from exc
    if cfg.get("job_count") != len(jobs):
        raise ValueError(f"job_count {cfg.get('job_count')!r} != planned {len(jobs)}")
    return jobs


def _slots_for_dispatch(cfg: dict, *, schedule_len: int) -> dict[int, list[int]]:
    """The dispatch's slot map in the shape plan_waves consumes."""
    shards = cfg.get("shard_indices") or []
    count = cfg.get("shard_count")
    explicit = cfg.get("schedule_indices_by_shard")
    if explicit is not None:
        slots = {int(k): list(v) for k, v in explicit.items()}
        if set(slots) != set(shards):
            raise ValueError("schedule_indices_by_shard keys must equal shard_indices")
        return slots
    if not isinstance(count, int) or count <= 0:
        raise ValueError("shard_count is required to derive shard slices")
    return {int(s): slice_for_shard(schedule_len, count, int(s)) for s in shards}
