#!/usr/bin/env python3
"""Deliberate-screen gate: does this commit need the relative-benchmark screen?

The `Relative strength benchmark` workflow runs a ~1 hour paired-engine screen
in a repository-wide serialized concurrency group. That group is also what the
confirmatory rating campaign dispatches through, so a screen that cannot
possibly measure a change does not merely waste a runner: it delays the
evidence the rating gate is waiting for, one run at a time.

The screen compares the engine built from a commit against a fixed baseline
binary. Only a change that can alter that build can change what it measures.
This module is the single definition of "can alter that build":

  * `src/**`, `Cargo.toml`, `Cargo.lock`, `build.rs`, `tests/**`, `benches/*.rs`
    and `rust-toolchain*` => RUN, because the screen is measuring them;
  * `benches/benchmark-request.json` => RUN, because a marker push is an
    explicit request for a run;
  * everything else (docs, the PR log files, committed evidence, scheduling
    markers, the other workflows, python scripts that do not build the engine)
    => SKIP, because the screen would measure the same binary as the previous
    run of the same workflow.

Both workflows and the cancel-stale cleanup import this, so the "what counts
as code" list cannot drift between the gate that skips a screen and the tool
that cancels a superseded one. An unreadable parent is NOT treated as a skip:
`classify` raises, and every caller decides explicitly (the gate refuses to
run, the cleanup leaves the run alone, and both say so in the log).
"""
from __future__ import annotations

import argparse
import subprocess
import sys

# Paths that can change the binary the screen measures.
CODE_PREFIXES = ("src/", "tests/", "benches/api/")
CODE_EXACT = (
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "rust-toolchain.toml",
    "rust-toolchain",
)

# A marker push is an explicit request, whatever else it touches.
REQUEST_MARKER = "benches/benchmark-request.json"


class Unreadable(Exception):
    """The commit's diff cannot be read, so the gate cannot be decided."""


def classify(paths) -> bool:
    """True when the screen must run for a commit touching exactly `paths`."""
    for path in paths:
        if not path:
            continue
        if path == REQUEST_MARKER:
            return True
        if path in CODE_EXACT or path.startswith(CODE_PREFIXES):
            return True
        if path.endswith(".rs"):
            return True
    return False


def changed_paths(sha: str) -> list[str]:
    """Paths touched by `sha` relative to its parent, or raise Unreadable."""
    diff = subprocess.run(
        ["git", "diff", "--name-only", f"{sha}~1", sha],
        capture_output=True,
        text=True,
    )
    if diff.returncode != 0:
        raise Unreadable(diff.stderr.strip()[:200] or f"cannot resolve {sha}~1")
    return [p for p in diff.stdout.split() if p]


def decide(sha: str) -> bool:
    """True when the screen must run for commit `sha`. Raises Unreadable."""
    return classify(changed_paths(sha))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sha", help="commit to classify (diffed against its parent)")
    ap.add_argument(
        "--github-output",
        metavar="FILE",
        help="append 'run=true|false' to this file (pass $GITHUB_OUTPUT)",
    )
    ap.add_argument(
        "--on-unreadable",
        choices=("skip", "fail"),
        default="skip",
        help="what to do when the parent cannot be resolved (default: skip)",
    )
    args = ap.parse_args(argv)

    try:
        run = decide(args.sha)
        note = ""
    except Unreadable as exc:
        if args.on_unreadable == "fail":
            print(f"::error::screen gate: {exc}", file=sys.stderr)
            return 1
        run = False
        note = f"::notice::screen gate: {exc} — refusing to run the screen"
        print(note)

    print(f"changed paths: {' '.join(changed_paths(args.sha)) if not note else '<unknown>'}")
    print(f"run={'true' if run else 'false'}")
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as fh:
            fh.write(f"run={'true' if run else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
