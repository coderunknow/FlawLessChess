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
      * the OLDEST pending `rating-run` of EACH distinct dispatch record (a
        push whose top commit touches benches/dispatch.json) — one survivor
        per request, its fail-closed backup if an in-flight attempt dies;
        distinct records (different batch/anchor/shards/schedule) are
        distinct requests and never cancel one another;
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


def dispatch_record(sha: str) -> tuple:
    """Identity of the dispatch record a dispatch-shaped run would play.

    Two dispatch-shaped runs are COPIES of one another only when the
    benches/dispatch.json they carry is the same request: same purpose, batch,
    anchor, shard set, per-shard schedule slots, engine hash, suite hash and
    seed. The revision number is deliberately excluded (re-issues of the same
    recovery bump the revision without changing the request). Distinct records
    are distinct requests and must never cancel one another.
    """
    shown = subprocess.run(["git", "show", f"{sha}:{DISPATCH_MARKER}"],
                           capture_output=True, text=True)
    if shown.returncode != 0:
        raise SystemExit(f"cannot read {DISPATCH_MARKER} at {sha[:12]}; refusing to classify it "
                         f"(an unverifiable run must not be swept up)")
    d = json.loads(shown.stdout)
    schedule = tuple(sorted((str(k), tuple(v)) for k, v in (d.get("schedule_indices_by_shard") or {}).items()))
    return (d.get("purpose"), d.get("batch"), d.get("anchor_id"),
            tuple(d.get("shard_indices") or []), schedule,
            d.get("engine_sha256"), d.get("opening_suite_sha256"), d.get("seed"))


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

    # Keep the OLDEST pending dispatch-shaped rating-run OF EACH DISTINCT
    # DISPATCH RECORD: the queue is FIFO, so the oldest copy of a record is the
    # one that runs next for that request. Sorted by created_at, never by list
    # position.
    #
    # Copy semantics: every push after a dispatch adds another `rating-run`
    # whose top commit carries the SAME dispatch record (GitHub matches the
    # whole PR diff), so one request can accumulate many pending copies. Later
    # copies are duplicates of a request already queued (or already in flight);
    # the oldest copy is kept as the fail-closed backup — if the in-flight
    # attempt dies before counting anything, the backup legitimately plays the
    # still-missing slots, and if the attempt lands, the resolve gate refuses
    # the backup at the door (slots already counted are never re-run).
    #
    # Distinct records are distinct requests (e.g. 2026-12-02: the A/topple
    # shard-5 recovery and the B/akimbo shard-29 recovery). Keeping only one
    # dispatch-shaped run overall — the rule until the second request arrived —
    # cancelled the second request outright. One survivor per record.
    dispatch_runs = sorted(
        (r for r in candidates if r["name"] == "rating-run" and is_dispatch(r["head_sha"])),
        key=lambda r: (r["created_at"], r["id"]))
    if not dispatch_runs:
        raise SystemExit("no dispatch-shaped pending rating-run found; refusing to build a "
                         "marker that would cancel every request")
    by_record: dict[tuple, list[dict]] = {}
    for r in dispatch_runs:
        by_record.setdefault(dispatch_record(r["head_sha"]), []).append(r)
    live = [group[0] for group in by_record.values()]
    live_ids = {r["id"] for r in live}
    keep.extend({**r, "why": "oldest pending run of its dispatch record — next in line for that request"}
                for r in live)

    cancel = [r for r in candidates if r["id"] not in live_ids]
    for run in candidates:
        if run["id"] in live_ids:
            continue
        if run["name"] == "rating-run" and is_dispatch(run["head_sha"]):
            run["why"] = ("duplicate: a later copy of a dispatch record that is already queued "
                          "or in flight (the resolve gate re-verifies the schedule, so a kept "
                          "copy can never double-count)")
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
