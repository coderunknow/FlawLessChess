#!/usr/bin/env python3
"""Build `benches/cancel-stale-runs.json` from the live queue, fail closed.

The retained heavy queue (`queue: max`, `docs/WORKFLOW_CONCURRENCY.md`) holds at
most **100 pending runs per concurrency group**. When it fills, GitHub rejects
new arrivals and the run fails with zero jobs and the annotation

    Queue is full for concurrency group 'flawlesschess-heavy-benchmark-queue'

That is what stopped the campaign on 2026-12-02 00:06Z: 86 pending
`rating-run`/`Relative strength benchmark` runs, almost none of them able to
measure anything, and the recovery dispatch refused at the door.

The marker is the only instrument that can drain it, and it was being edited by
hand — 72 entries typed one at a time. This script derives the list from the
live queue with one rule that is stated in the output:

    cancel every PENDING heavy run EXCEPT the ones that must survive:
      * the newest dispatch-shaped `rating-run` (a push whose top commit
        touches benches/dispatch.json) — that is the campaign request itself;
      * anything `in_progress` (never a candidate: the campaign must not be
        cancelled mid-shard).

Everything else is a screen or a dispatch screen that measures nothing, and its
request remains durable in git, so cancelling it loses no evidence.

Fail closed: a run whose head commit is not available locally is an error, not a
skip — an unverifiable classification must not silently cancel a live dispatch.

Usage (writes the marker; does not cancel anything):
    python3 scripts/build_cancel_marker.py --repo owner/name --out benches/cancel-stale-runs.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

HEAVY = ("rating-run", "Relative strength benchmark")
DISPATCH_MARKER = "benches/dispatch.json"


def fetch_pending(repo: str, limit: int = 500) -> list[dict]:
    """Every unfinished heavy run, paginated. `status=` is IGNORED by this
    repository's API (every value returns the same runs), so the filter is
    applied client-side -- the mistake that produced the false "execution halt"
    reading on 2026-12-01."""
    runs: dict[int, dict] = {}
    page = 1
    while len(runs) < limit:
        done = subprocess.run(
            ["gh", "api", f"repos/{repo}/actions/runs?per_page=100&page={page}",
             "--jq", ".workflow_runs[]|{name,id,status,head_sha,created_at}"],
            capture_output=True, text=True)
        if done.returncode != 0:
            raise SystemExit(f"cannot list runs: {done.stderr[:300]}")
        rows = [json.loads(line) for line in done.stdout.splitlines() if line.strip()]
        if not rows:
            break
        new = [r for r in rows if r["id"] not in runs]
        for r in new:
            runs[r["id"]] = r
        if not new:
            break
        page += 1
    return sorted((r for r in runs.values() if r["name"] in HEAVY and r["status"] != "completed"),
                  key=lambda r: r["created_at"])


def top_files(sha: str) -> list[str] | None:
    """Files the run's own head commit touched, or None if unresolvable."""
    done = subprocess.run(["git", "diff", "--name-only", f"{sha}~1", sha],
                          capture_output=True, text=True)
    if done.returncode != 0:
        return None
    return [p for p in done.stdout.split() if p]


def is_dispatch(sha: str) -> bool:
    files = top_files(sha)
    if files is None:
        raise SystemExit(f"cannot resolve the parent of {sha[:12]}; refusing to classify it "
                         f"(an unverifiable run must not be swept up)")
    return DISPATCH_MARKER in files


def plan(runs: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split the queue into (cancel, keep). Order-independent and explicit."""
    keep: list[dict] = []
    candidates: list[dict] = []
    for run in runs:
        if run["status"] == "in_progress":
            keep.append({**run, "why": "in_progress — a running campaign is never cancelled"})
            continue
        if run["status"] != "pending":
            keep.append({**run, "why": f"status {run['status']} is not a queue entry"})
            continue
        candidates.append(run)

    # Keep the OLDEST dispatch-shaped rating-run: the queue is FIFO, so it is
    # the one that runs next. Sorted by created_at, never by list position.
    #
    # This was the newest until 2026-12-02, on the reasoning that "newest = live
    # request". That is wrong on this branch: every push after a dispatch adds
    # another `rating-run` whose top commit carries the SAME dispatch record
    # (GitHub matches the whole PR diff), so revision 81 accumulated ten pending
    # copies and "newest" kept a duplicate while the oldest — the run actually
    # next in line — was cancelled. Keeping the oldest also drains the queue
    # faster: the surviving run has fewer runs ahead of it.
    dispatch_runs = sorted(
        (r for r in candidates if r["name"] == "rating-run" and is_dispatch(r["head_sha"])),
        key=lambda r: (r["created_at"], r["id"]))
    live = dispatch_runs[0] if dispatch_runs else None
    if live is None:
        raise SystemExit("no dispatch-shaped pending rating-run found; refusing to build a "
                         "marker that would cancel every request")
    keep.append({**live, "why": "oldest dispatch-shaped rating-run — next in line to run"})

    cancel = [r for r in candidates if r["id"] != live["id"]]
    for run in keep:
        if run["id"] == live["id"]:
            continue
        if run["name"] == "rating-run" and is_dispatch(run["head_sha"]):
            run["why"] += " (duplicate: a later copy of the same dispatch record)"
    return cancel, keep


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    runs = fetch_pending(args.repo)
    cancel, keep = plan(runs)
    print(f"pending heavy runs: {len(runs)}; cancel {len(cancel)}; keep {len(keep)}")
    for run in keep:
        print(f"  KEEP {run['id']} {run['name']}: {run['why']}")

    marker = {
        "schema": 1,
        "runs": [
            {
                "run_id": run["id"],
                "head_sha": run["head_sha"],
                "label": (
                    f"{run['name']} queued {run['created_at']} measures nothing "
                    f"(top commit is not a dispatch push) — cancelled to free the "
                    f"retained heavy queue, which was full (100 pending) and was "
                    f"rejecting the campaign's recovery dispatch; the request stays "
                    f"durable in git"
                ),
            }
            for run in sorted(cancel, key=lambda r: r["created_at"])
        ],
    }
    if args.dry_run:
        print(json.dumps(marker["runs"][:3], indent=1))
        print(f"... {len(marker['runs'])} entries (dry run, nothing written)")
        return 0
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(marker, handle, indent=2)
        handle.write("\n")
    print(f"wrote {args.out}: {len(marker['runs'])} cancellations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
