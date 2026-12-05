#!/usr/bin/env python3
"""Execution partition (review P2, 2026-12-02): counted games must fit the hosted job limit.

Pinned properties:

  1. The derivation constants equal the harness defaults in scripts/match.py, so a
     harness change that invalidates the budget fails here, not on a runner.
  2. The worst-case bound (both sides use their full granted clock, plus flag
     slack and margin) is at least every observed counted game in the committed
     confirmatory evidence. Observed timing supports the derivation, not replaces it.
  3. One counted game per job is the largest size guaranteed to fit the limit.
     A timeout above the hosted limit, or one that cannot hold a single game, is refused.
  4. The plan is exact-once: every schedule slot of every dispatched shard appears in
     exactly one job, jobs never exceed the derived size, and the matrix stays under
     the workflow limit. A recovery plan contains only the still-missing slots.
  5. The shipped generator emits the derived `games_per_job`/`job_count` and the
     rating-run workflow consumes them (timeout <= hosted limit, matrix from `jobs`).
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import job_plan  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, msg: str) -> bool:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {msg}")
    return cond


# ---------------------------------------------------------------------------
# 1. Derivation constants pinned to the harness.
# ---------------------------------------------------------------------------
match_src = (HERE / "match.py").read_text(encoding="utf-8")
m = re.search(r'"--max-moves", type=int, default=(\d+)', match_src)
check(m is not None and int(m.group(1)) == job_plan.HARNESS_MAX_MOVES,
      "HARNESS_MAX_MOVES equals match.py --max-moves default")
m = re.search(r'"--max-replays-per-game", type=int, default=(\d+)', match_src)
check(m is not None and int(m.group(1)) == 1,
      "replay count assumed by job_plan (1 extra attempt) equals match.py default")
check(re.search(r'"--tc-policy", choices=\("add", "reset"\), default="add"', match_src) is not None,
      "clock policy assumed by job_plan ('add') equals match.py default")
check(job_plan.CLOCK_POLICY == "add", "job_plan models the add policy")
check(re.search(r"def response_timeout.*?return .*?\+ 60\.0", match_src, re.S) is not None,
      "flag-response slack equals match.py response_timeout (+60 s)")
check(job_plan.FLAG_RESPONSE_SLACK_SECONDS == 60, "job_plan flag slack is 60 s")
check(re.search(r"ClockTC\(moves, seconds", match_src) is not None,
      "parse_tc still builds ClockTC(moves, seconds, ...) as assumed")
check(job_plan.CLOCK_PERIOD_MOVES == 40 and job_plan.CLOCK_PERIOD_SECONDS == 900,
      "job_plan models the registered 40/15 clock")
gen_src = (HERE / "make_batch_dispatch.py").read_text(encoding="utf-8")
check('TIME_CONTROL = {"mode": "clock", "period_moves": 40, "period_seconds": 900.0}' in gen_src,
      "generator time control equals the 40/15 constants in job_plan")

# ---------------------------------------------------------------------------
# 2. Derived bounds.
# ---------------------------------------------------------------------------
check(job_plan.side_budget_seconds() == 7200, "side budget = 900 * (1 + 300 // 40) = 7200 s")
check(job_plan.worst_case_game_seconds() == 14760, "worst case game = 2*7200 + 60 + 300 s")
check(math.isclose(job_plan.worst_case_game_minutes(), 246.0), "worst case game is 246 minutes")
check(job_plan.games_per_job() == 1, "derived games per job is exactly 1")
check(job_plan.games_per_job() * job_plan.worst_case_game_minutes() + job_plan.SETUP_OVERHEAD_MINUTES
      <= job_plan.JOB_TIMEOUT_MINUTES <= job_plan.HOSTED_JOB_LIMIT_MINUTES,
      "one game per job, plus setup, fits the job timeout and the hosted limit")
check(job_plan.JOB_TIMEOUT_MINUTES <= 360, "shard job timeout is at most the 360-minute hosted limit")

try:
    job_plan.games_per_job(job_timeout_minutes=600)
    check(False, "a 600-minute timeout must be refused")
except ValueError:
    check(True, "a 600-minute timeout is refused (exceeds the hosted limit)")
try:
    job_plan.games_per_job(job_timeout_minutes=300)  # 240 usable < 246 per game
    check(False, "a timeout that cannot hold one worst-case game must be refused")
except ValueError:
    check(True, "a timeout that cannot hold one worst-case game is refused")

# ---------------------------------------------------------------------------
# 2b. Observed timing supports the bound (committed confirmatory evidence).
# ---------------------------------------------------------------------------
bound = job_plan.worst_case_game_seconds()
observed_max = 0.0
observed_n = 0
for path in sorted((ROOT / "benches" / "evidence" / "confirmatory").rglob("games.jsonl")):
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        game = json.loads(line)
        wall = game.get("wall_seconds")
        if isinstance(wall, (int, float)):
            observed_n += 1
            observed_max = max(observed_max, float(wall))
check(observed_n > 0, "committed confirmatory evidence carries wall_seconds")
check(observed_max <= bound,
      f"every observed counted game ({observed_max / 60:.1f} min) is within the worst-case bound "
      f"({bound / 60:.1f} min)")

# ---------------------------------------------------------------------------
# 3. Plan properties.
# ---------------------------------------------------------------------------
rev81 = {"shard_count": 60, "shard_indices": [5], "schedule_indices_by_shard": {"5": [20, 21, 22, 23]}}
plan81 = job_plan.plan_for_dispatch(rev81, schedule_len=240, per_job=1)
check([j["schedule_indices"] for j in plan81] == [[20], [21], [22], [23]],
      "revision-81 slots 20-23 become four single-game jobs in order")
check(all(j["shard_index"] == 5 for j in plan81), "all four jobs keep shard 5")
check([j["job"] for j in plan81] == [0, 1, 2, 3], "job sequence is contiguous from 0")

full = {s: job_plan.slice_for_shard(240, 60, s) for s in range(60)}
full_jobs = job_plan.plan_jobs(full, 1)
slots_all = [slot for j in full_jobs for slot in j["schedule_indices"]]
check(len(full_jobs) == 240, "the rating-240-v1 design plans 240 single-game jobs")
check(sorted(slots_all) == list(range(240)), "every schedule slot 0..239 appears exactly once")
check(len(full_jobs) <= job_plan.MATRIX_JOB_LIMIT, "240 jobs fit the 256-job matrix limit")
check(job_plan.plan_jobs(full, 1) == full_jobs, "plans are deterministic")

chunked = job_plan.plan_jobs({0: [0, 1, 2, 3, 4]}, 2)
check([j["schedule_indices"] for j in chunked] == [[0, 1], [2, 3], [4]],
      "chunking never exceeds per_job and keeps the tail")

try:
    job_plan.plan_jobs({0: [0, 1], 1: [1, 2]}, 1)
    check(False, "a slot planned in two shards must be refused")
except ValueError:
    check(True, "a slot planned in two shards is refused")
try:
    job_plan.plan_jobs({s: [s] for s in range(job_plan.MATRIX_JOB_LIMIT + 1)}, 1)
    check(False, "more jobs than the matrix limit must be refused")
except ValueError:
    check(True, "more jobs than the matrix limit is refused")
try:
    job_plan.plan_for_dispatch({"shard_count": 60, "shard_indices": [5],
                                "schedule_indices_by_shard": {"6": [20]}},
                               schedule_len=240, per_job=1)
    check(False, "a map whose keys differ from shard_indices must be refused")
except ValueError:
    check(True, "a map whose keys differ from shard_indices is refused")

for n, c in ((120, 50), (240, 60), (2040, 60)):
    cover = [s for k in range(c) for s in job_plan.slice_for_shard(n, c, k)]
    check(cover == list(range(n)), f"shard slices tile 0..{n - 1} exactly for {c} shards")

# Recovery shape: only still-missing slots, never a shard that is already counted.
recovery = job_plan.plan_jobs({9: [36, 37, 38, 39]}, 1)
check([j["schedule_indices"] for j in recovery] == [[36], [37], [38], [39]],
      "a recovery plan contains only the missing slots of the shard")

# ---------------------------------------------------------------------------
# 4. Generator emits the derived execution plan and refuses a bad one.
# ---------------------------------------------------------------------------
dispatch = json.loads((ROOT / "benches" / "dispatch.json").read_text(encoding="utf-8"))
if "games_per_job" in dispatch:
    check(dispatch["games_per_job"] == job_plan.games_per_job(),
          "committed dispatch games_per_job equals the derived value")
else:
    # The committed dispatch predates the execution partition (revision-81
    # marker). The confirmatory gate — the exact function rating-run executes
    # (job_plan.confirmatory_jobs_or_refuse) — must refuse it, never silently
    # run it: this is the regression test for the vacuous pre-fix assertion
    # that only *claimed* the gate would refuse.
    try:
        job_plan.confirmatory_jobs_or_refuse(dispatch, schedule_len=240)
        check(False, "the committed revision-81 dispatch must be refused (no games_per_job)")
    except ValueError:
        check(True, "the committed revision-81 dispatch is refused by the confirmatory gate")

# The gate accepts exactly the derived partition and refuses every mismatch.
good = {"shard_count": 1, "shard_indices": [0],
        "games_per_job": job_plan.games_per_job(),
        "job_timeout_minutes": job_plan.JOB_TIMEOUT_MINUTES,
        "job_count": 2}
check(len(job_plan.confirmatory_jobs_or_refuse(good, schedule_len=2)) == 2,
      "a dispatch carrying exactly the derived partition is planned")
for key, value, why in (
        ("games_per_job", 99, "a wrong games_per_job"),
        ("job_timeout_minutes", 99, "a wrong job_timeout_minutes"),
        ("job_count", 5, "a wrong job_count"),
):
    bad = dict(good, **{key: value})
    try:
        job_plan.confirmatory_jobs_or_refuse(bad, schedule_len=2)
        check(False, f"{why} must be refused by the confirmatory gate")
    except ValueError:
        check(True, f"{why} is refused by the confirmatory gate")

with tempfile.TemporaryDirectory() as tmp:
    out = os.path.join(tmp, "dispatch.json")
    cmd = [sys.executable, str(HERE / "make_batch_dispatch.py"),
           "--hash", dispatch["engine_sha256"],
           "--design", "rating-240-v1",
           "--target-commit", dispatch["target_commit"],
           "--batch", "A",
           "--seed", str(dispatch["seed"]),
           "--anchor", dispatch["anchor_id"],
           "--revision", str(dispatch["revision"] + 1000),
           "--recovery",
           "--power-assessment", dispatch["power_assessment"],
           "--out", out]
    done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    check(done.returncode == 0, f"generator recovery dispatch runs on live evidence: {done.stderr.strip()[:300]}")
    if done.returncode == 0:
        generated = json.loads(Path(out).read_text(encoding="utf-8"))
        check(generated.get("games_per_job") == 1, "generator writes games_per_job = 1")
        check(generated.get("job_timeout_minutes") == 360, "generator writes the 360-minute job timeout")
        expected_jobs = sum(len(v) for v in generated["schedule_indices_by_shard"].values())
        check(generated.get("job_count") == expected_jobs,
              "generator job_count equals the number of planned single-game jobs")

# ---------------------------------------------------------------------------
# 5. Workflow wiring.
# ---------------------------------------------------------------------------
import yaml  # noqa: E402

rating = yaml.safe_load((ROOT / ".github" / "workflows" / "rating-run.yml").read_text(encoding="utf-8"))
shard = rating["jobs"]["shard"]
check(shard["timeout-minutes"] == 360, "rating-run shard timeout is 360 minutes")
check(shard["timeout-minutes"] <= job_plan.HOSTED_JOB_LIMIT_MINUTES,
      "rating-run shard timeout is within the hosted limit")
check("include" in shard["strategy"]["matrix"]
      and "fromJson(needs.resolve.outputs.jobs)" in shard["strategy"]["matrix"]["include"],
      "shard matrix is built from the planned jobs")
check(shard["strategy"]["max-parallel"] == 64, "shard max-parallel stays at the 64 heavy budget")
check(set(rating[True] if True in rating else rating["on"]) == {"workflow_dispatch"},
      "rating-run is triggered by workflow_dispatch only")
text = (ROOT / ".github" / "workflows" / "rating-run.yml").read_text(encoding="utf-8")
check("timeout-minutes: 600" not in text, "no 600-minute job timeout remains")
check("HEAVY_BUDGET (16)" not in text, "header no longer documents the superseded 16-job budget")

print(f"\n{PASS} checks passed, {FAIL} failed")
raise SystemExit(1 if FAIL else 0)
