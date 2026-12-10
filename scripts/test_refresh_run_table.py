#!/usr/bin/env python3
"""Regression suite for scripts/refresh_run_table.py pagination and fixture safety.

The old `--fetch` path called `json.loads` on `gh api --paginate` output as if it
were a single JSON document: with more than one page the documents run together
and the fetch crashed; and the fetch wrote the committed default fixture before
honouring `--fixture`, so an alternate destination could not be used without
corrupting `benches/quick-run-summaries.json`. This suite pins the fixed
behaviour: multi-page parsing, empty responses, malformed-response refusal,
deterministic ordering/fixture generation, and destination-only writes.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOL = REPO_ROOT / "scripts" / "refresh_run_table.py"
FIXTURE = REPO_ROOT / "benches" / "quick-run-summaries.json"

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


def load_tool():
    spec = importlib.util.spec_from_file_location("refresh_run_table", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def summary_comment(url: str, created: str, body: str) -> dict:
    return {"body": body, "created_at": created, "html_url": url}


SUMMARY_BODY = (
    "## Relative engine benchmark — quick profile\n"
    "**Candidate commit:** `0123456789abcdef0123456789abcdef01234567`\n"
    "**Score:** 21.5/40 = 53.75%\n"
    "**W/D/L:** 17/9/14\n"
    "**Classification:** `candidate-clearly-better`\n"
    "**Relative Elo model:** +12.5 to +25.0\n"
)


def test_two_pages_flatten() -> None:
    mod = load_tool()
    page1 = [{"id": 1, "created_at": "2026-01-01T00:00:00Z", "html_url": "u1", "body": "x"}]
    page2 = [
        {"id": 2, "created_at": "2026-01-02T00:00:00Z", "html_url": "u2", "body": "y"},
        {"id": 3, "created_at": "2026-01-03T00:00:00Z", "html_url": "u3", "body": "z"},
    ]
    slurped = json.dumps([page1, page2])
    items = mod.parse_comments_output(slurped)
    check(len(items) == 3, "two slurped pages flatten to three comments")
    check(items[0]["id"] == 1 and items[2]["id"] == 3, "page order is preserved")
    flat = json.dumps(page1 + page2)
    check(len(mod.parse_comments_output(flat)) == 3, "a flat single-page list still parses")


def test_empty_response() -> None:
    mod = load_tool()
    check(mod.parse_comments_output("") == [], "empty stdout yields an empty list")
    check(mod.parse_comments_output("[]") == [], "an empty JSON list yields an empty list")
    check(mod.parse_comments_output("[[], []]") == [], "empty pages yield an empty list")


def test_malformed_response_refused() -> None:
    mod = load_tool()
    for bad, label in [
        ("not json at all", "garbage"),
        ("[[{\"id\": 1}]", "truncated JSON"),
        ("{\"comments\": []}", "a JSON object instead of a list"),
        ("[[], {\"id\": 1}]", "mixed page/object shapes"),
    ]:
        try:
            mod.parse_comments_output(bad)
            check(False, f"malformed response refused: {label}")
        except RuntimeError:
            check(True, f"malformed response refused: {label}")


def test_deterministic_fixture_generation() -> None:
    mod = load_tool()
    comments = [
        summary_comment("u2", "2026-01-02T00:00:00Z", SUMMARY_BODY),
        summary_comment("u1", "2026-01-01T00:00:00Z", SUMMARY_BODY),
        summary_comment("u3", "2026-01-01T00:00:00Z", SUMMARY_BODY),
    ]
    first = mod.build_fixture(list(comments))
    second = mod.build_fixture(list(reversed(comments)))
    check(first == second, "fixture generation is order-independent")
    urls = [run["comment_url"] for run in first["runs"]]
    check(urls == ["u1", "u3", "u2"], "runs are ordered by (published_at, url) deterministically")
    check(
        json.dumps(first, indent=1) == json.dumps(second, indent=1),
        "the serialized fixture is byte-stable",
    )


def test_fetch_writes_only_the_selected_fixture() -> None:
    mod = load_tool()
    original = FIXTURE.read_text(encoding="utf-8")
    mod.fetch_comments = lambda: json.dumps([[summary_comment("u1", "2026-01-01T00:00:00Z", SUMMARY_BODY)]])
    with tempfile.TemporaryDirectory() as td:
        dest = Path(td) / "alternate.json"
        fixture = mod.fetch_fixture(dest)
        check(dest.exists(), "the selected fixture is written")
        check(len(fixture["runs"]) == 1, "the fetched fixture holds the parsed summaries")
        check(
            json.loads(dest.read_text(encoding="utf-8"))["runs"][0]["comment_url"] == "u1",
            "the alternate fixture holds the fetched data",
        )
    check(
        FIXTURE.read_text(encoding="utf-8") == original,
        "the committed default fixture is untouched by an alternate fetch",
    )


def test_last_src_change_is_merge_shape_stable() -> None:
    """`last_src_change()` must not flip with git's path-limited merge simplification.

    A path-limited `git log <ref> -- src/` simplifies merges: when both parents
    carry the SAME `src/` tree, git keeps only one TREESAME parent's chain, so a
    newer `src/` commit that landed through the other parent becomes invisible.
    Live symptom (2026-12-01): the same history reported `389f199` from one tip
    and `fb52308` from another, and `test_run_table.py` failed on whichever tip
    disagreed with the committed note. The tool must walk `--full-history` and
    return the newest `src/` commit regardless of merge parent order.
    """

    def git(*args: str, env: dict | None = None) -> str:
        merged = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull,
                  "GIT_CONFIG_SYSTEM": os.devnull,
                  "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                  "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        if env:
            merged.update(env)
        out = subprocess.run(["git", *args], cwd=td, capture_output=True,
                             text=True, check=True, env=merged)
        return out.stdout.strip()

    mod = load_tool()
    with tempfile.TemporaryDirectory() as tmp:
        td = tmp
        git("init", "-q", "-b", "main")
        (Path(td) / "src").mkdir()
        (Path(td) / "src" / "lib.rs").write_text("v1\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "root",
            env={"GIT_AUTHOR_DATE": "2026-12-01T10:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-01T10:00:00Z"})
        root = git("rev-parse", "HEAD")
        # Left: one way to change src/ to v2.
        (Path(td) / "src" / "lib.rs").write_text("v2\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "left",
            env={"GIT_AUTHOR_DATE": "2026-12-01T11:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-01T11:00:00Z"})
        left = git("rev-parse", "HEAD")
        # Right: the SAME src/ tree arrived through another branch, later.
        git("checkout", "-q", "-b", "side", root)
        (Path(td) / "src" / "lib.rs").write_text("v2\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "right",
            env={"GIT_AUTHOR_DATE": "2026-12-01T12:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-01T12:00:00Z"})
        right = git("rev-parse", "HEAD")
        check(git("rev-parse", f"{left}^{{tree}}:src")
              == git("rev-parse", f"{right}^{{tree}}:src"),
              "both sides carry the identical src/ tree (the simplification trap)")
        # Merge both orders; the answer must not depend on which parent is first.
        for first, second, name in ((left, right, "L-R"), (right, left, "R-L")):
            git("checkout", "-q", "-B", "m", first)
            git("merge", "-q", "--no-ff", "-m", f"merge {name}", second)
            tip = git("rev-parse", "HEAD")
            mod.REPO_ROOT = Path(td)
            mod.BRANCH_REF = tip
            got = mod.last_src_change()
            check(got == right,
                  f"last_src_change() finds the newest src/ commit ({name}): "
                  f"got {got and got[:8]} want {right[:8]}")
            got_b = mod.boundary_for_tree(
                git("rev-parse", f"{right}^{{tree}}:src"), [left, right]
            )
            check(got_b == right,
                  f"boundary_for_tree() agrees under merge parent order ({name})")


def test_merge_importing_existing_src_is_not_a_src_change() -> None:
    """A merge that imports a branch's existing `src/` content is not itself a `src/` change.

    Live symptom (2026-12-08): merging PR #13 into `main` made the merge commit
    `294cec7` the newest commit in `git log --full-history HEAD -- src/` (its
    `src/` tree differs from `main`'s first parent), even though the tree is
    byte-identical to the merged branch tip's — the content was last changed by
    `6e3a9b0`. The generated banner then named `294cec7` as "the last `src/`
    change", disagreed with the committed STATUS table, and
    `test_run_table.py` failed on `main` (run 47992198415) although every
    commit on the merged branch was green. A commit counts as a `src/` change
    only if its `src/` tree differs from EVERY parent's; a merge that is
    TREESAME to any parent in `src/` introduced no engine content and must not
    become the boundary, exactly like the path-limited simplification trap the
    neighbouring test pins.
    """

    def git(*args: str, env: dict | None = None) -> str:
        merged = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull,
                  "GIT_CONFIG_SYSTEM": os.devnull,
                  "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                  "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        if env:
            merged.update(env)
        out = subprocess.run(["git", *args], cwd=td, capture_output=True,
                             text=True, check=True, env=merged)
        return out.stdout.strip()

    mod = load_tool()
    with tempfile.TemporaryDirectory() as tmp:
        td = tmp
        git("init", "-q", "-b", "main")
        (Path(td) / "src").mkdir()
        (Path(td) / "src" / "lib.rs").write_text("v1\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "root",
            env={"GIT_AUTHOR_DATE": "2026-12-08T10:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-08T10:00:00Z"})
        root = git("rev-parse", "HEAD")
        # side: the branch that really changes src/ to v2.
        git("checkout", "-q", "-b", "side", root)
        (Path(td) / "src" / "lib.rs").write_text("v2\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "side fix",
            env={"GIT_AUTHOR_DATE": "2026-12-08T11:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-08T11:00:00Z"})
        side = git("rev-parse", "HEAD")
        # main: a docs-only commit (no src/ change), then the merge of side.
        git("checkout", "-q", "main")
        (Path(td) / "README.md").write_text("docs\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "docs",
            env={"GIT_AUTHOR_DATE": "2026-12-08T11:30:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-08T11:30:00Z"})
        git("merge", "-q", "--no-ff", "-m", "Merge branch 'side'", side)
        tip = git("rev-parse", "HEAD")
        # The merge is TREESAME to the side parent in src/ but not to main's:
        # it is exactly the PR #13 merge shape.
        check(git("rev-parse", f"{tip}^{{tree}}:src")
              == git("rev-parse", f"{side}^{{tree}}:src"),
              "the merge carries the side branch's src/ tree (PR #13 shape)")
        check(git("rev-parse", f"{tip}^{{tree}}:src")
              != git("rev-parse", f"{tip}^1^{{tree}}:src"),
              "the merge differs from its first parent in src/ (so git lists it)")
        mod.REPO_ROOT = Path(td)
        mod.BRANCH_REF = tip
        got = mod.last_src_change()
        check(got == side,
              f"last_src_change() skips the tree-importing merge: "
              f"got {got and got[:8]} want {side[:8]}")
        got_b = mod.boundary_for_tree(
            git("rev-parse", f"{side}^{{tree}}:src"), [side, tip]
        )
        check(got_b == side,
              f"boundary_for_tree() skips the tree-importing merge: "
              f"got {got_b and got_b[:8]} want {side[:8]}")
        got_r = mod.boundary_for_tree(
            git("rev-parse", f"{root}^{{tree}}:src"), [root, tip]
        )
        check(got_r == root,
              f"boundary_for_tree() still finds the original introducer: "
              f"got {got_r and got_r[:8]} want {root[:8]}")


def test_boundary_is_found_through_seed_lineage_not_the_tip() -> None:
    """The boundary search must follow the run's lineage, not the checkout tip's.

    Live symptom (2026-12-10, PR #22 CI): the primary group's introducer
    (`98e5cd9`, 2026-11-25) sat on an arena branch that the tested tip did not
    contain, and the sandbox clone was SHALLOW on top of that (the merge base
    grafted away), so a tip-rooted walk saw no such commit at all and produced a
    different row than CI's full clone. The seeds (the runs' own SHAs) fix the
    search set by content, so the answer is the same in every clone and at every
    tip. Pinned here with a tip whose ancestry does NOT contain the introducer.
    """

    def git(*args: str, env: dict | None = None) -> str:
        merged = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull,
                  "GIT_CONFIG_SYSTEM": os.devnull,
                  "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                  "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        if env:
            merged.update(env)
        out = subprocess.run(["git", *args], cwd=td, capture_output=True,
                             text=True, check=True, env=merged)
        return out.stdout.strip()

    mod = load_tool()
    with tempfile.TemporaryDirectory() as tmp:
        td = tmp
        git("init", "-q", "-b", "main")
        (Path(td) / "src").mkdir()
        (Path(td) / "src" / "lib.rs").write_text("v1\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "root",
            env={"GIT_AUTHOR_DATE": "2026-11-20T10:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-11-20T10:00:00Z"})
        root = git("rev-parse", "HEAD")
        # The measured lineage: introduces v2 five days before the tip exists.
        git("checkout", "-q", "-b", "arena", root)
        (Path(td) / "src" / "lib.rs").write_text("v2\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "engine change",
            env={"GIT_AUTHOR_DATE": "2026-11-25T10:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-11-25T10:00:00Z"})
        introducer = git("rev-parse", "HEAD")
        # The checked-out tip diverges and never merges the measured lineage.
        git("checkout", "-q", "-B", "main", root)
        (Path(td) / "src" / "lib.rs").write_text("v3\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "unrelated tip change",
            env={"GIT_AUTHOR_DATE": "2026-12-10T10:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-10T10:00:00Z"})
        tip = git("rev-parse", "HEAD")
        mod.REPO_ROOT = Path(td)
        mod.BRANCH_REF = tip
        v2_tree = git("rev-parse", f"{introducer}^{{tree}}:src")
        got = mod.boundary_for_tree(v2_tree, [introducer])
        check(got == introducer,
              f"boundary_for_tree() resolves through the seed's lineage: "
              f"got {got and got[:8]} want {introducer[:8]}")
        # The old tip-rooted walk would have returned nothing here; the new one
        # still returns None when NO seed's lineage holds the tree.
        got_none = mod.boundary_for_tree(git("rev-parse", f"{tip}^{{tree}}:src"),
                                         [introducer])
        check(got_none is None,
              f"boundary_for_tree() returns None for a tree outside every seed: "
              f"got {got_none}")


def test_shallow_clone_is_refused_loudly() -> None:
    """A shallow clone must fail loudly, not silently drift (2026-12-10 CI split).

    The sandbox clone had grafted the merge base away; the same fixture produced a
    different table than CI's full clone. `_ensure_full_history()` is the tripwire.
    """

    def git(*args: str, env: dict | None = None) -> str:
        merged = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull,
                  "GIT_CONFIG_SYSTEM": os.devnull,
                  "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                  "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        if env:
            merged.update(env)
        out = subprocess.run(["git", *args], cwd=td, capture_output=True,
                             text=True, check=True, env=merged)
        return out.stdout.strip()

    mod = load_tool()
    with tempfile.TemporaryDirectory() as tmp:
        td = tmp
        git("init", "-q", "-b", "main")
        (Path(td) / "src").mkdir()
        (Path(td) / "src" / "lib.rs").write_text("v1\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "root",
            env={"GIT_AUTHOR_DATE": "2026-12-10T10:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-10T10:00:00Z"})
        source = git("rev-parse", "HEAD")
        mod.REPO_ROOT = Path(td)
        check(mod._ensure_full_history() is None,
              "_ensure_full_history() passes on a full clone")
        # A second commit, then a depth-1 clone of the tip (the sandbox shape).
        (Path(td) / "src" / "lib.rs").write_text("v2\n", encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", "second",
            env={"GIT_AUTHOR_DATE": "2026-12-10T11:00:00Z",
                 "GIT_COMMITTER_DATE": "2026-12-10T11:00:00Z"})
        with tempfile.TemporaryDirectory() as shallow_dir:
            # `--depth` is ignored for local-path clones; file:// forces the
            # transport that actually grafts history (the sandbox-clone shape).
            subprocess.run(
                ["git", "clone", "-q", "--depth", "1", Path(td).as_uri(), shallow_dir],
                capture_output=True, text=True, check=True,
                env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull,
                     "GIT_CONFIG_SYSTEM": os.devnull},
            )
            mod.REPO_ROOT = Path(shallow_dir)
            is_shallow = subprocess.run(
                ["git", "rev-parse", "--is-shallow-repository"],
                cwd=shallow_dir, capture_output=True, text=True, check=True,
            ).stdout.strip()
            check(is_shallow == "true",
                  "the file:// depth-1 clone is really shallow (guard precondition)")
            raised = None
            try:
                mod._ensure_full_history()
            except RuntimeError as exc:
                raised = str(exc)
            check(raised is not None and "shallow" in raised,
                  f"_ensure_full_history() refuses a shallow clone: {raised and raised[:60]}")
        mod.REPO_ROOT = Path(td)
        _ = source


def main() -> int:
    test_two_pages_flatten()
    test_empty_response()
    test_malformed_response_refused()
    test_deterministic_fixture_generation()
    test_fetch_writes_only_the_selected_fixture()
    test_last_src_change_is_merge_shape_stable()
    test_merge_importing_existing_src_is_not_a_src_change()
    test_boundary_is_found_through_seed_lineage_not_the_tip()
    test_shallow_clone_is_refused_loudly()
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
