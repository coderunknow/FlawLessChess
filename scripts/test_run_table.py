#!/usr/bin/env python3
"""The hosted quick-run table in STATUS.md must match the published summaries.

The table was transcribed by hand once and drifted: the scores were right but the W/D/L counts were
transposed in nine rows, and two runs were missed entirely, because the extraction queried the pull
request comments without pagination. `scripts/refresh_run_table.py` now derives the table from the
committed fixture `benches/quick-run-summaries.json`, and this suite makes sure that

1. the fixture is internally consistent with the scoring formula,
2. the table in STATUS.md is exactly what the tool generates, and
3. the tool really would notice a drifted row.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = REPO_ROOT / "benches" / "quick-run-summaries.json"
STATUS = REPO_ROOT / "STATUS.md"
TOOL = REPO_ROOT / "scripts" / "refresh_run_table.py"

PASS = 0
FAIL = 0


def check(condition: bool, message: str) -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"ok   {message}")
    else:
        FAIL += 1
        print(f"FAIL {message}")


def test_the_fixture_agrees_with_the_scoring_formula() -> None:
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    runs = fixture["runs"]
    check(len(runs) > 0, "the fixture holds published summaries")
    for run in runs:
        wins, draws, losses = (int(part) for part in run["wdl"].split("/"))
        check(
            wins + draws + losses == run["games"],
            f"{run['candidate'][:7]}: the counts add up to the number of games",
        )
        percent = 100.0 * (wins + draws / 2) / run["games"]
        check(
            abs(percent - run["percent"]) <= 0.05,
            f"{run['candidate'][:7]}: the score matches (wins + draws / 2) / games",
        )
        check(
            abs(run["points"] - (wins + draws / 2)) <= 0.05,
            f"{run['candidate'][:7]}: the points match (wins + draws / 2)",
        )


def test_the_table_matches_the_tool() -> None:
    proc = subprocess.run(
        [sys.executable, str(TOOL), "--check"],
        capture_output=True,
        text=True,
        timeout=300,
    )
    check(
        proc.returncode == 0,
        f"the table in STATUS.md matches the published summaries ({proc.stdout.strip()})",
    )


def test_an_unresolved_candidate_fails_loudly() -> None:
    """A published run whose commit the clone does not have must fail, not vanish.

    The first version of the tool skipped such a run and `--check` could then pass over a
    table that was quietly missing a published row (CodeRabbit finding 4694162752). The tool
    now fails with a message that names the run and the candidate.
    """
    import tempfile

    fixture = {
        "schema": 1,
        "kind": "published-relative-benchmark-summaries",
        "runs": [
            {
                "published_at": "2026-11-25T00:00:00Z",
                "comment_url": "https://example.invalid/",
                "profile": "quick",
                "candidate": "0123456789abcdef",
                "games": 40,
                "wdl": "13/13/14",
                "points": 20.0,
                "percent": 48.8,
                "elo_low": -10.0,
                "elo_high": 10.0,
                "classification": "INCONCLUSIVE",
            }
        ],
    }
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "fixture.json"
        path.write_text(json.dumps(fixture), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(TOOL), "--check", "--fixture", str(path)],
            capture_output=True,
            text=True,
            timeout=300,
        )
        output = proc.stdout + proc.stderr
        check(proc.returncode != 0, "an unresolved candidate fails the check")
        check("0123456789abcdef" in output, "the failure names the unresolved candidate")
        check("never silently dropped" in output, "the failure says a published run is never dropped")


def test_a_drifted_row_is_detected() -> None:
    """The check has to fail when the table and the fixture disagree."""
    original = STATUS.read_text(encoding="utf-8")
    try:
        broken = original.replace("| `98e5cd9` |", "| `98e5cd9` | x |", 1)
        # Change a count so that the row no longer agrees with the fixture.
        broken = re.sub(
            r"\| `98e5cd9` \| [^|]* \| (\d+)/(\d+)/(\d+) \|",
            lambda m: f"| `98e5cd9` | x | {m.group(1)}/{m.group(2)}/{int(m.group(3)) + 1} |",
            broken,
            count=1,
        )
        if broken == original:
            check(False, "the drifted-row fixture could not be built")
            return
        STATUS.write_text(broken, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(TOOL), "--check"],
            capture_output=True,
            text=True,
            timeout=300,
        )
        check(proc.returncode != 0, "a drifted row is detected by the check")
    finally:
        STATUS.write_text(original, encoding="utf-8")


def test_claims_name_the_candidate_when_it_has_no_runs() -> None:
    # Regression: after an engine `src/` change, no hosted quick run is on the candidate's
    # binary any more. The claims must not crash on the empty current set and must say
    # plainly that the candidate has no runs yet (the earlier binary's range still shows).
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refresh_run_table as tool

    rows = [
        {"candidate": "aaaaaaa", "label": "**no engine change**", "wdl": "10/10/20",
         "percent": 37.5, "classification": "INCONCLUSIVE"},
        {"candidate": "bbbbbbb", "label": "**last `src/` change** (fixture boundary)", "wdl": "10/10/20",
         "percent": 37.5, "classification": "INCONCLUSIVE"},
        {"candidate": "ccccccc", "label": "different engine (pre-refinement)", "wdl": "10/10/20",
         "percent": 37.5, "classification": "INCONCLUSIVE"},
    ]
    meta = {
        "on_candidate": False,
        "primary_boundary": "b" * 40,
        "primary_boundary_subject": "fixture boundary",
        "candidate_boundary": "d" * 40,
        "candidate_boundary_subject": "a fresh engine change",
    }
    claims = tool.build_claims(rows, meta)
    text = "\n".join(claims)
    check("No hosted quick runs are on the current candidate engine yet" in text,
          "the no-runs-on-candidate claim is emitted")
    check("ddddddd" in text, "the claim names the candidate's last `src/` change")
    check("identical earlier binary" in text, "the range is attributed to the earlier binary")
    meta_on = dict(meta, on_candidate=True)
    claims_on = tool.build_claims(rows, meta_on)
    check(
        "on-candidate claims keep the original wording",
        "On an unchanged engine the profile ranges" in "\n".join(claims_on),
    )


def test_the_resolved_branch_is_the_checkouts_own_history() -> None:
    """The banner must attribute the table to the checkout's own branch.

    Regression (PR #13 CI): `_resolve_branch_ref` preferred hardcoded
    spellings of a registered arena/* branch name over the checkout itself, so
    CI runs on any other branch generated the banner for that sibling branch
    and failed the table check whenever the sibling's `src/` moved. The
    resolved rev must be an ancestor of HEAD — the checkout's own commits —
    everywhere the tool runs.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refresh_run_table as tool

    proc = subprocess.run(
        ["git", "merge-base", "--is-ancestor", tool.BRANCH_REF, "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    check(
        proc.returncode == 0,
        "the resolved branch rev belongs to the checkout's own history (HEAD)",
    )


def test_only_a_synthetic_pr_merge_checkout_resolves_head_second_parent() -> None:
    """CodeRabbit review 2026-12-07: `HEAD^2` is the branch tip only for the
    synthetic merge of `refs/pull/N/merge`. An ordinary merge commit checked out
    as HEAD (a local `git merge main` into the branch) has an unrelated second
    parent; resolving it would read the wrong history entirely.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refresh_run_table as tool

    check(tool._pr_merge_checkout("refs/pull/13/merge"),
          "the synthetic PR merge checkout resolves the second parent")
    check(not tool._pr_merge_checkout(""),
          "a local checkout (no GITHUB_REF) never resolves the second parent")
    check(not tool._pr_merge_checkout("refs/heads/arena/0bf5075e-flawlesschess"),
          "a branch checkout (push event) never resolves the second parent")
    check(not tool._pr_merge_checkout("refs/pull/13/head"),
          "the PR head ref names the branch tip directly, not a merge")


def test_the_resolver_selects_head_second_parent_only_for_the_pr_merge_checkout() -> None:
    """Exercise `_resolve_branch_ref` itself, not just its predicate.

    If the resolver ever goes back to preferring HEAD^2 unconditionally, the
    predicate tests above would still pass — the controlled cases below make
    HEAD^2 resolvable in BOTH checkout shapes and pin which one wins.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refresh_run_table as tool

    real_run = subprocess.run
    real_ref = os.environ.get("GITHUB_REF")

    def fake_run(cmd, **_kw):
        # Every rev resolves, including HEAD^2 — the exact ambiguity under test.
        return subprocess.CompletedProcess(cmd, 0, "0" * 40 + "\n", "")

    def resolved(github_ref: str) -> str:
        if github_ref is None:
            os.environ.pop("GITHUB_REF", None)
        else:
            os.environ["GITHUB_REF"] = github_ref
        tool.subprocess.run = fake_run
        try:
            return tool._resolve_branch_ref()
        finally:
            tool.subprocess.run = real_run

    try:
        check(resolved("refs/pull/13/merge") == "HEAD^2",
              "the synthetic PR merge checkout resolves its second parent")
        check(resolved("refs/heads/arena/0bf5075e-flawlesschess") == "HEAD",
              "an ordinary merge commit checked out as HEAD resolves HEAD itself")
        check(resolved(None) == "HEAD",
              "a local checkout with no GITHUB_REF resolves HEAD itself")
    finally:
        if real_ref is None:
            os.environ.pop("GITHUB_REF", None)
        else:
            os.environ["GITHUB_REF"] = real_ref


def test_unclassified_and_other_comparison_runs_stay_out_of_the_range() -> None:
    # CodeRabbit (Major): the reported range must not include a run whose classification is
    # missing, nor a run measured against another baseline comparison. Both stay listed.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import refresh_run_table as tool

    base = {"wdl": "10/10/20", "classification": "INCONCLUSIVE"}
    rows = [
        dict(base, candidate="aaaaaaa", label="**no engine change**", percent=40.0),
        dict(base, candidate="bbbbbbb", label="**last `src/` change** (x)", percent=50.0),
        dict(base, candidate="ccccccc", label=tool.UNCLASSIFIED_LABEL, percent=99.0, classification=""),
        dict(base, candidate="ddddddd", label=tool.OTHER_COMPARISON_LABEL, percent=5.0),
    ]
    meta = {
        "on_candidate": True,
        "primary_boundary": "b" * 40,
        "primary_boundary_subject": "x",
        "candidate_boundary": None,
        "candidate_boundary_subject": "",
    }
    text = "\n".join(tool.build_claims(rows, meta))
    check("ranges from 40.0% to 50.0%" in text,
          "the range is taken from classified same-comparison runs only")
    check("99.0%" not in text.split("ranges from")[1].split("\n")[0] if "ranges from" in text else False,
          "an unclassified run does not widen the range")
    check("5.0%" not in text.split("ranges from")[1].split("\n")[0] if "ranges from" in text else False,
          "a run on another baseline comparison does not widen the range")
    check("different baseline comparison" in text,
          "the other-comparison run is reported in its own sentence")
    check(tool.is_classified({"classification": "POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY"}),
          "a POSITIVE classification counts as classified")
    check(not tool.is_classified({"classification": None}) and not tool.is_classified({"classification": ""}),
          "a missing classification does not count")


def main() -> int:
    test_the_fixture_agrees_with_the_scoring_formula()
    test_the_table_matches_the_tool()
    test_an_unresolved_candidate_fails_loudly()
    test_a_drifted_row_is_detected()
    test_claims_name_the_candidate_when_it_has_no_runs()
    test_the_resolved_branch_is_the_checkouts_own_history()
    test_only_a_synthetic_pr_merge_checkout_resolves_head_second_parent()
    test_the_resolver_selects_head_second_parent_only_for_the_pr_merge_checkout()
    test_unclassified_and_other_comparison_runs_stay_out_of_the_range()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
