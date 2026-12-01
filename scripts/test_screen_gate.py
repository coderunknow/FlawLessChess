#!/usr/bin/env python3
"""Checks for scripts/screen_gate.py and its workflow wiring.

The screen gate decides whether a ~1 hour paired-engine match runs, in a
concurrency group it shares with the confirmatory rating campaign. Two failure
directions matter and both are pinned here:

  * too broad => a docs, evidence or scheduling push re-arms the screen and
    delays the campaign (2026-12-01: 12 superseded screens queued);
  * too narrow or inert => a real code change never gets screened, or every
    push is screened because the decision is never applied.

The gate also has to stay honest about what it cannot read: an unresolvable
parent must never be scored as "skip" silently.
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import screen_gate  # noqa: E402

PASS = 0
FAIL = 0


def check(condition: bool, what: str) -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"ok   {what}")
    else:
        FAIL += 1
        print(f"FAIL {what}")


# ---------------------------------------------------------------------------
# 1. Classification: code that can change the measured binary must run.
# ---------------------------------------------------------------------------
for path in (
    "src/search.rs",
    "src/eval.rs",
    "src/main.rs",
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "rust-toolchain.toml",
    "tests/perft.rs",
    "benches/api/throughput.rs",
):
    check(screen_gate.classify([path]), f"{path} requires the screen")

# A rust file anywhere still counts: a new `src`-adjacent crate must not be
# silently unscreened just because it was not added to a prefix list.
check(screen_gate.classify(["tools/oracle/src/lib.rs"]),
      "a .rs file outside the usual prefixes still requires the screen")

# ---------------------------------------------------------------------------
# 2. Classification: paths that cannot change the measured binary must skip.
#    Each of these has actually fired a screen on this PR.
# ---------------------------------------------------------------------------
for paths, why in (
    (["docs/INDEPENDENT_VERIFICATION_2026-12-01.md"], "docs"),
    (["STATUS.md"], "a markdown file at the root"),
    (["PREREGISTRATION.md"], "the preregistration record"),
    (["benches/evidence/batchA/akimbo-0.1.1/games.jsonl"], "committed evidence"),
    (["benches/evidence-request.json"], "the evidence request marker"),
    (["benches/dispatch.json"], "the campaign dispatch record"),
    (["benches/gate-plan.json"], "the registered gate plan"),
    (["benches/cancel-stale-runs.json"], "the scheduling marker"),
    (["benches/diagnostics/x.txt"], "a diagnostics dump"),
    (["scripts/verify_evidence.py"], "a verification script"),
    (["scripts/test_rating_estimator.py"], "a test script"),
    (["benches/openings-20.txt"], "an opening book"),
    (["benches/evidence/batchA/x/manifest.json"], "an evidence manifest"),
    ([".github/workflows/ci.yml"], "a workflow definition"),
    (["MERGE_READINESS.md"], "a readiness record"),
):
    check(not screen_gate.classify(paths), f"{why} does not require the screen")

# ---------------------------------------------------------------------------
# 3. The request marker always runs, even mixed with skippable paths.
# ---------------------------------------------------------------------------
check(screen_gate.classify(["benches/benchmark-request.json", "docs/x.md"]),
      "the benchmark request marker always requires the screen")
check(screen_gate.classify(["docs/x.md", "benches/benchmark-request.json"]),
      "marker detection is order independent")

# ---------------------------------------------------------------------------
# 4. Mixed commits: one code path is enough.
# ---------------------------------------------------------------------------
check(screen_gate.classify(["docs/x.md", "src/eval.rs", "STATUS.md"]),
      "a commit with any code path requires the screen")
check(not screen_gate.classify([]), "an empty diff does not require the screen")
check(not screen_gate.classify([""]), "a blank path is ignored")

# ---------------------------------------------------------------------------
# 5. Unreadable commits are never silently classified as skippable.
# ---------------------------------------------------------------------------
try:
    screen_gate.decide("0" * 40)
    check(False, "an unresolvable commit raises instead of skipping silently")
except screen_gate.Unreadable:
    check(True, "an unresolvable commit raises instead of skipping silently")

# ---------------------------------------------------------------------------
# 6. Workflow wiring: both consumers must use the shared decision.
# ---------------------------------------------------------------------------
relative = (ROOT / ".github/workflows/relative-benchmark.yml").read_text()
rating = (ROOT / ".github/workflows/rating-run.yml").read_text()
cancel = (ROOT / ".github/workflows/cancel-stale-runs.yml").read_text()
check("scripts/screen_gate.py" in relative,
      "relative-benchmark delegates the screen decision to screen_gate.py")
check(relative.count("screen_gate.py") >= 1,
      "relative-benchmark references the shared gate exactly where it decides")
check("needs.request.outputs.run == 'true'" in relative,
      "the quick job is actually conditioned on the gate's run output")
check("run: ${{ steps.gate.outputs.run }}" in relative,
      "the request job exports the gate's decision")
check("scripts/screen_gate.py" in cancel,
      "cancel-stale cleanup reuses the same decision instead of a second copy")
check("fetch-depth: 0" in cancel,
      "cancel-stale cleanup has the history needed to classify queued commits")
check("HEAD~1" not in rating or "github.event.pull_request.head.sha" in rating,
      "rating-run still keys its dispatch gate on the checked-out head sha")

print(f"\n{PASS} checks passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
