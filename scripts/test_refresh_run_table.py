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


def test_branch_ref_resolves_on_any_checkout_of_the_history() -> None:
    """The resolver must find the campaign history on every checkout, not only
    one named exactly like the registered PR branch.

    Regression: `_resolve_branch_ref` fell through to the raw registered name on
    a session/feature branch (and would on `main` after the PR merges), where
    neither `arena/247fe7df-flawlesschess` nor `origin/...` exists — `--check`
    then died with `unknown revision` before it could validate anything. The
    resolver must fall back to `HEAD` so the table is reproducible on any
    checkout of the same history. Stability pin (a9edb19): the checkout itself
    (`HEAD^2` of a merge, else `HEAD`) wins over named spellings whenever its
    `src/` tree matches, so the claim cannot flip when another branch carrying
    the same `src/` tree moves underneath.
    """
    import subprocess

    mod = load_tool()

    def verifiable(rev: str) -> bool:
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        return proc.returncode == 0

    resolved = mod._resolve_branch_ref()
    check(verifiable(resolved), f"the default resolution is a real commit ({resolved!r})")

    def src_of(rev: str):
        proc = subprocess.run(
            ["git", "rev-parse", "--verify", "--quiet", f"{rev}^{{tree}}:src"],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=120,
        )
        return proc.stdout.strip() if proc.returncode == 0 else None

    # Self-consistency pin (run 46693156405): the claims must describe the
    # `src/` tree of THIS checkout — never of another branch that happens to
    # resolve in a full clone (e.g. the live PR branch on a session-branch CI).
    if src_of("HEAD") is not None:
        check(src_of(resolved) == src_of("HEAD"),
              f"the resolved ref describes this checkout's src/ tree ({resolved!r})")

    mod.BRANCH = "arena/this-branch-does-not-exist-anywhere"
    try:
        fallback = mod._resolve_branch_ref()
    finally:
        mod.BRANCH = "arena/247fe7df-flawlesschess"
    check(
        fallback != "arena/this-branch-does-not-exist-anywhere",
        "an unresolvable registered name falls back instead of being returned raw",
    )
    check(verifiable(fallback), f"the fallback is a real commit ({fallback!r})")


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
            got_b = mod.boundary_for_tree(git("rev-parse", f"{right}^{{tree}}:src"))
            check(got_b == right,
                  f"boundary_for_tree() agrees under merge parent order ({name})")


def main() -> int:
    test_two_pages_flatten()
    test_empty_response()
    test_malformed_response_refused()
    test_deterministic_fixture_generation()
    test_fetch_writes_only_the_selected_fixture()
    test_branch_ref_resolves_on_any_checkout_of_the_history()
    test_last_src_change_is_merge_shape_stable()
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
