#!/usr/bin/env python3
"""Report GitHub Actions concurrency-queue depth for FlawLessChess.

Runbook helper for docs/WORKFLOW_CONCURRENCY.md. Uses `gh api` (no extra deps):

    python3 scripts/check_workflow_queue.py [--repo coderunknow/FlawLessChess]

Reports, per workflow family, how many runs are running or pending (the
concurrency-group states) versus merely queued (waiting for a runner), and
exits 1 when any group approaches the documented `queue: max` capacity
(100 pending per group) so automation and humans both notice before GitHub
starts rejecting new runs.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys

# Workflow-name -> concurrency family (mirrors docs/WORKFLOW_CONCURRENCY.md).
FAMILIES = {
    "rating-run": "heavy-benchmark",
    "Relative strength benchmark": "heavy-benchmark",
    "anchor-verify": "medium-integration",
    "engine-probe": "medium-integration",
    "evidence-bridge": "light-evidence-bridge",
    "rating-gate": "light-rating-gate",
    "anchor-research": "light-anchor-research",
    "concurrency-smoke": "light-concurrency-smoke",
}
QUEUE_CAPACITY = 100  # GitHub Actions: queue: max retains <= 100 pending per group
WARN_AT = 80


def fetch_runs(repo: str) -> list[dict]:
    out = subprocess.run(
        [
            "gh", "api",
            f"repos/{repo}/actions/runs?per_page=100&status=in_progress",
        ],
        capture_output=True, text=True, check=True,
    )
    runs = json.loads(out.stdout).get("workflow_runs", [])
    out = subprocess.run(
        [
            "gh", "api",
            f"repos/{repo}/actions/runs?per_page=100&status=pending",
        ],
        capture_output=True, text=True, check=True,
    )
    runs += json.loads(out.stdout).get("workflow_runs", [])
    return runs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default="coderunknow/FlawLessChess")
    args = ap.parse_args()

    try:
        runs = fetch_runs(args.repo)
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        print(f"cannot query the GitHub API ({exc}); is `gh` authenticated?")
        return 2

    by_family: dict[str, dict[str, int]] = {}
    unknown: list[str] = []
    for r in runs:
        fam = FAMILIES.get(r.get("name", ""))
        if fam is None:
            unknown.append(r.get("name", "?"))
            continue
        state = "running" if r.get("status") == "in_progress" else "pending"
        by_family.setdefault(fam, {"running": 0, "pending": 0})[state] += 1

    print(f"FlawLessChess workflow queue depth ({args.repo}):")
    rc = 0
    for fam in sorted(by_family):
        counts = by_family[fam]
        line = f"  {fam:26s} running={counts['running']} pending={counts['pending']}"
        if counts["pending"] >= WARN_AT:
            line += f"  ** PENDING QUEUE NEAR CAPACITY ({QUEUE_CAPACITY}) — GitHub will start rejecting new runs **"
            rc = 1
        print(line)
    for fam in FAMILIES.values():
        if fam not in by_family:
            print(f"  {fam:26s} running=0 pending=0")
    if unknown:
        print(f"  (unclassified workflows seen in flight: {sorted(set(unknown))})")
    if rc == 0:
        print("all groups within capacity")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
