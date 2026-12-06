#!/usr/bin/env python3
"""Deliberate-verify gate decisions for anchor-verify.yml (review 2026-12-05).

The gate decides whether a pull_request update must run the deep verification
(anchor builds + WANT_SIG) or may skip it as docs/marker-only. Two pure
decisions live here so they can be tested directly:

* `select-prev` picks the PREVIOUS anchor-verify head on the branch: the newest
  run CREATED BEFORE the current run. Excluding only the current run id is not
  enough: a LATER queued run (e.g. a docs-only update pushed after a code
  update) would become the base of the earlier run's diff and make BOTH runs
  skip verification (review finding 2026-12-05). Falls back to empty output
  when nothing qualifies — the workflow then diffs the merge base.

* `requires-verification` classifies the touched-file list: docs/marker-only
  updates may skip; any other file (code, Cargo, anchor inputs, workflows)
  requires verification. An unparseable diff (`unknown`) fails open.

Both subcommands read plain data on argv/stdin and never touch the network.
"""
from __future__ import annotations

import argparse
import json
import sys

# Files that never change what verification verifies: documentation, markers
# and committed evidence artifacts. Keep in sync with the workflow's echo line.
IGNORE_PREFIXES = (
    "docs/",
    ".arena-drafts/",
    "benches/evidence/",
    "benches/diagnostics/",
)
IGNORE_EXACT = {
    "PREREGISTRATION.md",
    "AGENTS_LOG.md",
    "benches/evidence-request.json",
    "benches/dispatch.json",
}


def is_ignorable(path: str) -> bool:
    path = path.strip()
    if not path:
        return True
    if path in IGNORE_EXACT:
        return True
    if path.endswith(".md") or path.startswith("MERGE_REPORT"):
        return True
    return path.startswith(IGNORE_PREFIXES)


def requires_verification(touched: list[str]) -> bool:
    """True unless EVERY touched path is a docs/marker/evidence file.

    Unknown or unparsable diff entries are not valid file paths and fail open.
    """
    lines = [line.strip() for line in touched if line.strip()]
    if not lines:
        return False
    return any(not is_ignorable(line) for line in lines)


def select_previous_head(runs: list[dict], run_id: int, created_at: str,
                         head_branch: str, head_sha: str) -> str:
    """Return the head_sha of the newest same-branch run created BEFORE this one.

    A candidate must be a different run, on the same head branch, with a
    different head SHA, and created strictly before `created_at` (ISO-8601
    UTC, e.g. 2026-12-05T15:40:31Z — lexicographic order is chronological).
    Ties on created_at break on the larger run id. Returns "" when nothing
    qualifies; the caller then diffs the merge base.
    """
    best: tuple[str, str] | None = None
    best_sha = ""
    for run in runs:
        try:
            rid = int(run.get("id"))
        except (TypeError, ValueError):
            continue
        if rid == run_id:
            continue
        if run.get("head_branch") != head_branch:
            continue
        sha = run.get("head_sha") or ""
        if not sha or sha == head_sha:
            continue
        created = run.get("created_at") or ""
        if not created or not created_at or created >= created_at:
            # Not created before the current run: a newer (possibly queued)
            # run must never become this run's diff base.
            continue
        key = (created, f"{rid:020d}")
        if best is None or key > best:
            best = key
            best_sha = sha
    return best_sha


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("select-prev", help="print the previous run's head SHA, or nothing")
    sp.add_argument("--runs-file", required=True,
                    help="JSON file: the workflow runs API response "
                         "({\"workflow_runs\": [...]} or a bare list)")
    sp.add_argument("--run-id", required=True, type=int)
    sp.add_argument("--created-at", required=True)
    sp.add_argument("--head-branch", required=True)
    sp.add_argument("--head-sha", required=True)
    rp = sub.add_parser("requires-verification",
                        help="print true/false for the touched-file list on stdin")
    args = ap.parse_args(argv)
    if args.cmd == "select-prev":
        try:
            data = json.load(open(args.runs_file, encoding="utf-8"))
        except (OSError, ValueError):
            print("")  # fail open: the caller falls back to the merge base
            return 0
        runs = data.get("workflow_runs") if isinstance(data, dict) else data
        if not isinstance(runs, list):
            print("")
            return 0
        print(select_previous_head(runs, args.run_id, args.created_at,
                                   args.head_branch, args.head_sha))
        return 0
    touched = [line for line in sys.stdin.read().splitlines()]
    print("true" if requires_verification(touched) else "false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
