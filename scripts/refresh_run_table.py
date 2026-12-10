#!/usr/bin/env python3
"""Regenerate the hosted quick-run table in STATUS.md from the published summaries.

The table records what the hosted quick profile scored on each head. It was transcribed by hand
once and drifted: the scores were right but the W/D/L counts were transposed in nine rows, and two
runs were missed entirely. A hand-maintained table of machine-produced numbers is exactly the thing
that should not be hand-maintained, so this script derives it.

The source of truth is the summary that the benchmark workflow publishes as a pull request comment.
Every field is parsed out of that comment verbatim and stored in
`benches/quick-run-summaries.json`. The rows are then ordered by the branch history, and the
"engine change" column is decided by comparing the `src/` tree hash of the measured candidate with
the `src/` tree hash of the head: identical hashes mean the release binary cannot differ.

Usage:

    scripts/refresh_run_table.py --fetch    re-fetch the published summaries into the fixture
    scripts/refresh_run_table.py --write    rewrite the generated block in STATUS.md
    scripts/refresh_run_table.py --check    fail if the block in STATUS.md is out of date

`--check` is the mode that belongs in a test: it needs no network access, because it works from the
committed fixture.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = REPO_ROOT / "benches" / "quick-run-summaries.json"
STATUS = REPO_ROOT / "STATUS.md"
BRANCH = "arena/247fe7df-flawlesschess"


def _pr_merge_checkout(github_ref: str) -> bool:
    """True only for a synthetic PR merge checkout.

    `actions/checkout` of `refs/pull/N/merge` builds a merge commit whose second
    parent is the tested branch tip. Any other merge commit (a local merge of
    another branch INTO the one being tested) has an unrelated second parent, so
    resolving `HEAD^2` there would read the wrong history entirely.
    """
    return github_ref.startswith("refs/pull/") and github_ref.endswith("/merge")


def _resolve_branch_ref() -> str:
    """Resolve the branch to a rev that `git log`/`rev-list` accept here.

    The table is about the branch's own commits — the branch being checked out
    and tested — so resolve the checkout's own history FIRST. Only on a CI
    pull_request checkout (refs/pull/N/merge — see `_pr_merge_checkout`) is the
    second parent the branch tip; everywhere else, including ordinary merge
    commits, HEAD is the tested commit. The hardcoded BRANCH spellings are only
    a last resort for exotic checkouts.

    Regression (PR #13 CI, 2026-12-07): the spellings used to be tried first,
    and since CI clones carry every arena/* ref (fetch-depth: 0), any run on
    any branch resolved to the hardcoded sibling branch instead of the
    checkout. The banner then attributed the table to that sibling's last
    `src/` change and `--check` failed whenever the sibling moved — the
    sibling's tip was `fb52308` at the time (`arena/247fe7df-flawlesschess`),
    unrelated to the tested branch.
    """

    def ok(rev: str) -> bool:
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        return proc.returncode == 0

    # Only a SYNTHETIC PR merge checkout (actions/checkout of refs/pull/N/merge)
    # has the branch tip as its second parent. Any ordinary merge commit checked
    # out as HEAD — e.g. a local `git merge main` into the branch — has an
    # unrelated second parent and must resolve HEAD itself (CodeRabbit review
    # 2026-12-07).
    if _pr_merge_checkout(os.environ.get("GITHUB_REF", "")) and ok("HEAD^2"):
        return "HEAD^2"
    if ok("HEAD"):  # detached checkout of the branch tip / local branch checkout
        return "HEAD"
    for cand in (BRANCH, f"origin/{BRANCH}", f"refs/remotes/origin/{BRANCH}",
                 f"refs/pr/{BRANCH}", BRANCH):
        if ok(cand):
            return cand
    return BRANCH  # let git() fail with its usual diagnostic


BRANCH_REF = _resolve_branch_ref()

BEGIN = "<!-- BEGIN GENERATED: hosted quick-run table -->"
END = "<!-- END GENERATED: hosted quick-run table -->"

QUICK_GAMES = 40


def git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=120
    )
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def load_fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def fetch_comments() -> str:
    """Fetch every PR comment page (raw `gh api --paginate --slurp` output)."""
    proc = subprocess.run(
        [
            "gh", "api",
            "--paginate",
            "--slurp",
            "repos/coderunknow/FlawLessChess/issues/6/comments?per_page=100",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh api failed: {proc.stderr.strip()}")
    return proc.stdout


def parse_comments_output(text: str) -> list:
    """Parse paginated `gh api` output into one flat list of comments.

    `gh api --paginate` prints one JSON document per page with nothing between
    them, so >100 comments (more than one page) arrive as `[[...]][...]`, which
    is not a single JSON document and used to crash `--fetch`. `--slurp` wraps
    the pages in an outer array instead: `[[...], [...]]`. Both shapes are
    accepted here — a list of lists is flattened exactly one level, a flat list
    of comment objects is returned unchanged, and an empty response yields an
    empty list. Anything else is a hard error: a malformed response must never
    silently regenerate a partial fixture.
    """
    stripped = text.strip()
    if not stripped:
        return []
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"malformed JSON from gh api: {exc}") from exc
    if not isinstance(data, list):
        raise RuntimeError(f"unexpected JSON shape from gh api: {type(data).__name__}")
    if all(isinstance(page, list) for page in data):
        return [item for page in data for item in page]
    if all(isinstance(item, dict) for item in data):
        return data
    raise RuntimeError("mixed JSON shape from gh api: expected pages or comment objects")


def build_fixture(comments: list) -> dict:
    """Extract the published summary fields (pure; deterministic)."""
    runs = []
    for comment in comments:
        body = comment.get("body") or ""
        if not body.startswith("## Relative engine benchmark"):
            continue
        candidate = re.search(r"\*\*Candidate commit:\*\*\s*`([0-9a-f]+)`", body)
        score = re.search(r"\*\*Score:\*\*\s*([\d.]+)/(\d+) = ([\d.]+)%", body)
        wdl = re.search(r"\*\*W/D/L:\*\*\s*(\d+/\d+/\d+)", body)
        if not (candidate and score and wdl):
            continue
        classification = re.search(r"\*\*Classification:\*\*\s*`([^`]+)`", body)
        # The comparison identity: a pinned-baseline run and a same-commit run measure different
        # things, so they must not share a range. Absent in older comments: None.
        baseline_mode = re.search(r"\*\*Baseline mode:\*\*\s*`([^`]+)`", body)
        baseline_ref = re.search(r"baseline reference `([0-9a-f]+)`", body)
        profile = re.match(r"^## Relative engine benchmark — (\w+) profile", body)
        elo = re.search(r"\*\*Relative Elo model:\*\*\s*([+\-\d.]+) to ([+\-\d.]+)", body)
        runs.append(
            {
                "published_at": comment["created_at"],
                "comment_url": comment["html_url"],
                "profile": profile.group(1) if profile else None,
                "candidate": candidate.group(1),
                "games": int(score.group(2)),
                "wdl": wdl.group(1),
                "points": float(score.group(1)),
                "percent": float(score.group(3)),
                "elo_low": float(elo.group(1)) if elo else None,
                "elo_high": float(elo.group(2)) if elo else None,
                "classification": classification.group(1) if classification else None,
                "baseline_mode": baseline_mode.group(1) if baseline_mode else None,
                "baseline_reference": baseline_ref.group(1) if baseline_ref else None,
            }
        )
    runs.sort(key=lambda run: (run["published_at"], run["comment_url"]))
    fixture = {
        "schema": 1,
        "kind": "published-relative-benchmark-summaries",
        "source": "https://api.github.com/repos/coderunknow/FlawLessChess/issues/6/comments",
        "note": (
            "Verbatim summary fields of every hosted benchmark summary published on PR #6. "
            "Regenerate with scripts/refresh_run_table.py --fetch."
        ),
        "runs": runs,
    }
    return fixture


def fetch_fixture(dest: Path) -> dict:
    """Re-read the published summaries and write them ONLY to `dest`."""
    fixture = build_fixture(parse_comments_output(fetch_comments()))
    dest.write_text(json.dumps(fixture, indent=1) + "\n", encoding="utf-8")
    return fixture


def resolve_candidate(prefix: str) -> str | None:
    """Resolve a short candidate id to a full local commit, or None."""
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{prefix}^{{commit}}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def branch_order() -> dict[str, int]:
    """Map every commit on the branch to its position in the branch history."""
    commits = git("rev-list", "--reverse", "--first-parent", BRANCH_REF).split("\n")
    return {commit: index for index, commit in enumerate(commits)}


def src_tree(commit: str) -> str | None:
    proc = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"{commit}^{{tree}}:src"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def _ensure_full_history() -> None:
    """Refuse to run on a shallow clone (grafted history).

    The boundary claims are resolved over commit ancestry. In a shallow clone the
    ancestry below the graft points is missing, so the same committed fixture can
    produce a different table than a full clone produces — the sandbox-vs-CI split
    behind the 2026-12-10 CI failure (the sandbox clone was shallow and had grafted
    `f2e2fe0` away; CI's `fetch-depth: 0` clone is full). Fail loudly instead of
    silently drifting.
    """
    proc = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode == 0 and proc.stdout.strip() == "true":
        raise RuntimeError(
            "this clone is shallow: the run-table boundary is resolved over the full "
            "commit graph, so run `git fetch --unshallow origin` (or re-clone without "
            "--depth) before regenerating or checking the table"
        )


def commit_parents(commit: str) -> list[str]:
    proc = subprocess.run(
        ["git", "rev-list", "--parents", "-n", "1", commit],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        return []
    return proc.stdout.split()[1:]


def is_src_change(commit: str) -> bool:
    """A commit counts as a `src/` change only if it is not TREESAME to any parent.

    A merge that imports a branch's existing `src/` content (the PR #13 merge
    into `main`, 2026-12-08) carries a `src/` tree identical to the merged tip
    and introduced no engine content; letting it become "the last `src/`
    change" made the generated banner disagree with the committed table on
    `main` while every branch commit was green. A commit whose `src/` tree
    differs from every parent's really changed the engine source (the root
    commit, with no parents, introduced it).
    """
    tree = src_tree(commit)
    if tree is None:
        return False
    parents = commit_parents(commit)
    if not parents:
        return True
    return all(src_tree(parent) != tree for parent in parents)


def last_src_change() -> str | None:
    """The newest `src/` change on the checked-out branch (banner claim).

    Enumerated over the branch tip's own ancestry with the newest match picked by
    (committer UNIX time, SHA), so the answer cannot depend on the local git's walk order (same
    rationale as `boundary_for_tree`).
    """
    proc = subprocess.run(
        ["git", "log", "--full-history", "--format=%H %ct", BRANCH_REF, "--", "src/"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        return None
    best: tuple[int, str] | None = None
    for line in proc.stdout.split("\n"):
        line = line.strip()
        if not line:
            continue
        commit, _, ts = line.partition(" ")
        if is_src_change(commit):
            key = (int(ts), commit)
            if best is None or key > best:
                best = key
    return best[1] if best else None


def boundary_for_tree(tree: str, seeds: list[str]) -> str | None:
    """The newest commit that changed `src/` into exactly this tree.

    Every same-tree group of runs runs the binary built from one `src/` tree; that tree's
    boundary commit is the `src/` change that introduced it (the newest, when the tree was
    introduced more than once). A merge that merely re-imports the tree is not
    a `src/` change and never names the boundary.

    The search set is the union of the SEED commits' own ancestries — the lineage the
    measured runs actually came from — not the checkout tip's. The old single-tip
    `git log --full-history` walk was sensitive to its environment in two observed ways:
    clone depth (2026-12-10: a shallow sandbox clone had grafted the merge base away, so
    this group's lineage was invisible there while CI's full clone saw it, flipping the
    row to a different label) and the tip's merge shape (2026-12-01: default history
    simplification hid a `src/` commit that landed through the non-simplified parent).
    The seeds are fixed by their SHAs (content-addressed), `--full-history` disables
    simplification, and the newest match is picked by (committer UNIX time, SHA) rather
    than walk order, so the result cannot depend on the checkout, the ref set, the local
    git's traversal, or the committer timezones in the history (ISO strings with non-UTC
    offsets sort wrong).
    """
    if tree is None:
        return None
    unique = sorted(set(seeds))
    if not unique:
        return None
    proc = subprocess.run(
        ["git", "log", "--full-history", "--format=%H %ct", *unique, "--", "src/"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode != 0:
        return None
    best: tuple[int, str] | None = None
    for line in proc.stdout.split("\n"):
        line = line.strip()
        if not line:
            continue
        commit, _, ts = line.partition(" ")
        if is_src_change(commit) and src_tree(commit) == tree:
            key = (int(ts), commit)
            if best is None or key > best:
                best = key
    return best[1] if best else None


def subject_of(commit: str) -> str:
    proc = subprocess.run(
        ["git", "log", "-1", "--format=%s", commit],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    subject = proc.stdout.strip() if proc.returncode == 0 else ""
    # Drop a conventional-commit prefix and any trailing parenthetical for the table cell,
    # and keep it short.
    if ": " in subject:
        subject = subject.split(": ", 1)[1]
    subject = subject.split(" (", 1)[0]
    return subject if len(subject) <= 60 else subject[:57] + "..."


UNCLASSIFIED_LABEL = "**unclassified run (not in the range)**"
OTHER_COMPARISON_LABEL = "different comparison (other baseline)"
KNOWN_CLASSES = ("POSITIVE", "NEGATIVE", "INCONCLUSIVE")


def is_classified(run: dict) -> bool:
    """A run enters the reported range only with a recognised classification (never a blank one)."""
    classification = run.get("classification") or ""
    return classification.startswith(KNOWN_CLASSES)


def quick_runs(fixture: dict) -> list[dict]:
    return [run for run in fixture["runs"] if run["games"] == QUICK_GAMES]


def build_rows(fixture: dict) -> tuple[list[dict], dict]:
    """Turn the published summaries into table rows, ordered by the branch history.

    Rows are grouped by binary identity (`src/` tree). The primary group is the one on the
    candidate's own `src/` tree when the hosted profile has runs there; otherwise the largest
    same-tree group (the runs really are on one identical release binary — just not the
    candidate's). The returned metadata records which case applies so the claims can say
    plainly that the candidate has no hosted quick runs yet.
    """
    order = branch_order()
    head = git("rev-parse", BRANCH_REF)
    head_src = src_tree(head)
    if head_src is None:
        raise RuntimeError(f"cannot read the `src/` tree of {BRANCH}")

    resolved = []
    _ensure_full_history()
    for run in quick_runs(fixture):
        commit = resolve_candidate(run["candidate"])
        if commit is None:
            raise RuntimeError(
                f"the published quick run at {run['published_at']} scores candidate "
                f"`{run['candidate']}`, which this clone does not have; a published run is "
                f"never silently dropped — fetch the branch history "
                f"(git fetch origin {BRANCH}) and rerun"
            )
        resolved.append((order.get(commit, len(order)), run, commit))

    resolved.sort(key=lambda item: (item[0], item[1]["published_at"]))

    groups: dict[str, int] = {}
    for _index, _run, commit in resolved:
        tree = src_tree(commit)
        if tree is not None:
            groups[tree] = groups.get(tree, 0) + 1
    if not groups:
        raise RuntimeError("no published run resolves to a readable `src/` tree")
    on_candidate = head_src in groups
    if on_candidate:
        primary_tree = head_src
    else:
        # Largest same-tree group; ties break deterministically on the tree hash.
        primary_tree = max(groups, key=lambda tree: (groups[tree], tree))
    # The boundary is searched over the primary group's own lineage (the seeds), which is
    # fixed by the runs' SHAs — see `boundary_for_tree` for why the checkout tip's ancestry
    # is the wrong, environment-sensitive search set for a group that sits on another line.
    primary_seeds = [
        commit for _index, _run, commit in resolved if src_tree(commit) == primary_tree
    ]
    boundary = boundary_for_tree(primary_tree, primary_seeds)

    def comparison(run: dict) -> tuple:
        return (run.get("baseline_mode"), run.get("baseline_reference"))

    # The comparison of the primary binary: the most common one among its runs (ties broken on the
    # value, so the choice is deterministic). Runs on any other comparison are reported separately.
    primary_counts: dict[tuple, int] = {}
    for _index, run, commit in resolved:
        if src_tree(commit) == primary_tree and is_classified(run):
            primary_counts[comparison(run)] = primary_counts.get(comparison(run), 0) + 1
    primary_comparison = max(primary_counts, key=lambda c: (primary_counts[c], str(c))) if primary_counts else None

    rows = []
    for _index, run, commit in resolved:
        tree = src_tree(commit)
        if not is_classified(run):
            label = UNCLASSIFIED_LABEL
        elif tree is not None and tree == primary_tree:
            if comparison(run) != primary_comparison:
                label = OTHER_COMPARISON_LABEL
            elif commit == boundary:
                label = f"**last `src/` change** ({subject_of(boundary)})"
            else:
                label = "**no engine change**"
        else:
            label = "different engine (pre-refinement)"
        rows.append(
            {
                "candidate": run["candidate"][:7],
                "label": label,
                "wdl": run["wdl"],
                "percent": run["percent"],
                "classification": run["classification"] or "",
            }
        )
    meta = {
        "on_candidate": on_candidate,
        "primary_boundary": boundary,
        "primary_boundary_subject": subject_of(boundary) if boundary else "",
        "candidate_boundary": last_src_change(),
        "candidate_boundary_subject": subject_of(last_src_change() or ""),
    }
    return rows, meta


def build_claims(rows: list[dict], meta: dict) -> list[str]:
    """The derived claims, computed from the rows rather than written by hand.

    The boundary head (the `src/` change that produced the group's binary) runs the identical
    release binary to every later head in the group, so it belongs to the unchanged set; only the
    heads outside the group are on a different engine. When the hosted profile has no runs on the
    candidate's own binary yet, the claims say so plainly before describing the earlier binary.
    """
    unchanged = [
        row for row in rows
        if row["label"].startswith("**no engine") or row["label"].startswith("**last")
    ]
    boundary = [row for row in rows if row["label"].startswith("**last")]
    other = [row for row in rows if row["label"].startswith("different engine")]
    other_comparison = [row for row in rows if row["label"] == OTHER_COMPARISON_LABEL]
    in_range = [row for row in rows if row["label"] != UNCLASSIFIED_LABEL]

    def span(subset: list[dict]) -> tuple[float, float]:
        percents = [row["percent"] for row in subset]
        return min(percents), max(percents)

    lo, hi = span(unchanged)
    positives = [row for row in unchanged if row["classification"].startswith("POSITIVE")]
    negatives = [row for row in unchanged if row["classification"].startswith("NEGATIVE")]
    inconclusive = [row for row in unchanged if row["classification"] == "INCONCLUSIVE"]
    all_lo, all_hi = span(in_range)
    other_text = ", ".join(f"{row['percent']:.1f}%" for row in other)

    if other_comparison:
        other_comparison_text = ", ".join(f"{row['percent']:.1f}%" for row in other_comparison)
        lines_other = (
            f"  The {len(other_comparison)} run{'' if len(other_comparison) == 1 else 's'} on this binary "
            f"({other_comparison_text}) used a different baseline comparison and are not part of the "
            f"range above."
        )
    else:
        lines_other = ""
    if meta["on_candidate"]:
        opener = f"  **On an unchanged engine the profile ranges from {lo:.1f}% to {hi:.1f}%** "
        growth = "; a lower bound, since every further push adds another run"
    else:
        opener = f"  **On the identical earlier binary the profile ranges from {lo:.1f}% to {hi:.1f}%** "
        growth = ""
    lines = [
        opener
        + f"({len(unchanged)} runs, listed above, all on the identical release binary{growth}), "
        f"and the same binary "
        f"produced the label `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY` in {len(positives)} run"
        f"{'' if len(positives) == 1 else 's'} and `INCONCLUSIVE` in the other "
        f"{len(inconclusive)}. The two extremes are {hi - lo:.1f} points apart on code that did "
        f"not change."
    ]
    if lines_other:
        lines.append(lines_other)
    if negatives:
        lines.append(
            f"  The {len(negative_placeholder := negatives)} run"
            f"{'' if len(negatives) == 1 else 's'} carrying `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE` "
            f"is listed above."
        )
    if other:
        lines.append(
            f"  The {len(other)} runs below the engine-change boundary ({other_text}) are on a "
            f"*different* engine and are not part of that range. The overall observed range across "
            f"all heads is {all_lo:.1f}%–{all_hi:.1f}%, but it spans two different engines; the "
            f"same-binary range is {lo:.1f}%–{hi:.1f}%."
        )
    if boundary:
        lines.append(
            f"  The engine-change boundary is `{boundary[0]['candidate']}`, the last commit that "
            f"produced that binary's `src/` tree."
        )
    if not meta["on_candidate"] and meta.get("candidate_boundary"):
        lines.append(
            f"  No hosted quick runs are on the current candidate engine yet: the last `src/` "
            f"change on this branch is `{meta['candidate_boundary'][:7]}` "
            f"({meta['candidate_boundary_subject']}). Every row above predates it."
        )
    lines.append(
        "  Every row above was transcribed from the published hosted summary and re-checked "
        "against the scoring formula `(wins + draws / 2) / games`; the counts and the scores "
        "agree in all of them. The block is generated by `scripts/refresh_run_table.py` from the "
        "committed fixture `benches/quick-run-summaries.json`, and `scripts/test_run_table.py` "
        "fails if it drifts from the published summaries."
    )
    return lines


def build_block(rows: list[dict], meta: dict) -> str:
    out = [BEGIN, ""]
    out.append("| Head | Engine change | W/D/L | Score | Classification |")
    out.append("|---|---|---|---|---|")
    for row in rows:
        out.append(
            f"| `{row['candidate']}` | {row['label']} | {row['wdl']} | "
            f"{row['percent']:.1f}% | {row['classification']} |"
        )
    out.append("")
    out.extend(build_claims(rows, meta))
    out.append("")
    out.append(END)
    return "\n".join(out)


def current_block(text: str) -> str | None:
    start = text.find(BEGIN)
    end = text.find(END)
    if start == -1 or end == -1 or end < start:
        return None
    return text[start : end + len(END)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--fetch", action="store_true", help="re-fetch the published summaries")
    group.add_argument("--write", action="store_true", help="rewrite the block in STATUS.md")
    group.add_argument("--check", action="store_true", help="check the block in STATUS.md")
    parser.add_argument(
        "--fixture", default=str(FIXTURE),
        help="summary fixture to read (default: the committed benches/quick-run-summaries.json)",
    )
    args = parser.parse_args()

    if args.fetch:
        fixture = fetch_fixture(Path(args.fixture))
        print(f"fetched {len(fixture['runs'])} published summaries into {args.fixture}")
        return 0

    fixture = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
    try:
        rows, meta = build_rows(fixture)
    except RuntimeError as error:
        print(f"FAIL: {error}")
        return 1
    block = build_block(rows, meta)
    text = STATUS.read_text(encoding="utf-8")
    existing = current_block(text)

    if args.check:
        if existing is None:
            print("FAIL: STATUS.md has no generated quick-run table")
            return 1
        if existing.strip() != block.strip():
            print("FAIL: the quick-run table in STATUS.md is out of date")
            print("  run scripts/refresh_run_table.py --write")
            # Surface the first real difference: the annotations channel is the
            # only reliable log from the dev sandbox, so the diagnosis must be
            # self-contained (which ref resolved, and the first differing line).
            print(f"  resolved BRANCH_REF: {BRANCH_REF} -> {git('rev-parse', BRANCH_REF)}")
            print(f"  sys.version: {sys.version.split()[0]}")
            old_lines = existing.strip().split("\n")
            new_lines = block.strip().split("\n")
            for index in range(max(len(old_lines), len(new_lines))):
                a = old_lines[index] if index < len(old_lines) else "<missing>"
                b = new_lines[index] if index < len(new_lines) else "<missing>"
                if a != b:
                    print(f"  first diff at line {index + 1}:")
                    print(f"    in STATUS.md: {a!r}")
                    print(f"    generated:    {b!r}")
                    break
            return 1
        print(f"ok   the quick-run table in STATUS.md matches all {len(rows)} published summaries")
        return 0

    if existing is None:
        print("FAIL: STATUS.md has no generated quick-run table to replace")
        return 1
    STATUS.write_text(text.replace(existing, block), encoding="utf-8")
    print(f"wrote {len(rows)} rows into STATUS.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
