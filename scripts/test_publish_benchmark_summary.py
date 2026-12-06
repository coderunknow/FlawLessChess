#!/usr/bin/env python3
"""Regression tests for scripts/publish_benchmark_summary.py.

The published comment is the part of the benchmark evidence that most readers
actually see. It therefore has to state WHICH comparison was measured: the
baseline mode and reference, the module mask of each side, and the digests of
the two binaries. A summary that renders without them is a summary a reader
cannot interpret, and a summary that renders them wrongly is worse.

Run: python3 scripts/test_publish_benchmark_summary.py   (no pytest required)
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import publish_benchmark_summary as pbs  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, message: str) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"ok   {message}")
    else:
        FAIL += 1
        print(f"FAIL {message}")


def base_summary(**overrides) -> dict:
    summary = {
        "valid": True,
        "classification": "INCONCLUSIVE",
        "games": 40,
        "opening_clusters": 20,
        "elapsed_seconds": 12.5,
        "wdl": {"W": 12, "D": 16, "L": 12},
        "score": {"points": 20.0, "percent": 50.0},
        "relative_elo": {"display": ["-30.0", "+30.0"]},
        "candidate_commit": "a" * 40,
        "baseline_commit": "b" * 40,
        "baseline_reference": "b" * 40,
        "baseline_mode": "pinned",
        "candidate_modules": "",
        "baseline_modules": "",
        "candidate_ablate": "",
        "baseline_ablate": "",
        "candidate_binary_sha256": "c" * 64,
        "baseline_binary_sha256": "d" * 64,
        "validation_errors": [],
    }
    summary.update(overrides)
    return summary


def test_the_rendered_comment_names_the_measured_configuration() -> None:
    body = pbs.render(base_summary(), "Relative engine benchmark")
    check("**Baseline mode:** `pinned`" in body, "the baseline mode is rendered")
    check("`bbbbbbbbbbbb`" in body, "the baseline reference is rendered")
    check("**Module masks:**" in body, "the module masks are rendered")
    check("**Ablation masks:**" in body,
          "the ablation masks are rendered (review 2026-12-05: for a same-binary "
          "ablation comparison they are the only configuration difference)")
    check("candidate `(none: default configuration)`, baseline `(none: default configuration)`" in body,
          "empty ablation masks render explicitly as the default configuration")
    check("**Binaries (sha256):**" in body, "the binary digests are rendered")
    check("`cccccccccccc`" in body and "`dddddddddddd`" in body,
          "both binary digests are rendered")
    check("**Interpretation:**" in body, "the interpretation caveat is kept")


def test_a_paired_module_run_is_rendered_distinctly() -> None:
    body = pbs.render(
        base_summary(
            baseline_mode="same-commit",
            baseline_commit="a" * 40,
            baseline_reference="a" * 40,
            candidate_modules="king_attack",
            baseline_modules="",
            candidate_binary_sha256="e" * 64,
            baseline_binary_sha256="e" * 64,
        ),
        "Relative engine benchmark",
    )
    check("**Baseline mode:** `same-commit`" in body, "the same-commit mode is rendered")
    check("`king_attack`" in body, "the candidate module mask is rendered")
    check("`aaaaaaaaaaaa`" in body, "the candidate commit is the baseline reference")


def test_ablation_masks_are_rendered() -> None:
    """Review 2026-12-05: for a same-binary comparison with equal module masks
    and different ablation masks, the published comment must name both masks —
    otherwise the summary hides the only configuration difference measured."""
    body = pbs.render(
        base_summary(candidate_ablate="space", baseline_ablate="outpost,space"),
        "Relative engine benchmark",
    )
    check("**Ablation masks:**" in body, "the ablation masks line is rendered")
    check("candidate `space`" in body, "the candidate ablation mask is rendered")
    check("baseline `outpost,space`" in body, "the baseline ablation mask is rendered")


def test_a_legacy_summary_without_the_new_fields_still_renders() -> None:
    """An older summary must not crash the publisher."""
    legacy = {
        "valid": True,
        "classification": "INCONCLUSIVE",
        "games": 40,
        "opening_clusters": 20,
        "elapsed_seconds": 1.0,
        "wdl": {"W": 12, "D": 16, "L": 12},
        "score": {"points": 20.0, "percent": 50.0},
        "relative_elo": {"display": ["-30.0", "+30.0"]},
        "candidate_commit": "a" * 40,
        "baseline_commit": "b" * 40,
    }
    body = pbs.render(legacy, "Relative engine benchmark")
    check("**Baseline mode:** `pinned`" in body,
          "a summary without a baseline mode is rendered as the pinned mode")
    check("(none: default configuration)" in body,
          "a summary without module masks says so instead of hiding it")
    check("(not recorded)" in body,
          "a summary without binary digests says so instead of hiding it")


def test_the_validation_errors_are_kept_in_the_comment() -> None:
    body = pbs.render(
        base_summary(valid=False, validation_errors=["the baseline was not the pinned commit"]),
        "Relative engine benchmark",
    )
    check("**Validation errors:**" in body, "the validation errors are rendered")
    check("the baseline was not the pinned commit" in body, "the validation error text is kept")


def test_the_publisher_reads_a_summary_file_and_writes_the_step_summary() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        summary_path = tmp / "summary.json"
        summary_path.write_text(json.dumps(base_summary()), encoding="utf-8")
        step_summary = tmp / "step.md"
        import os

        saved = os.environ.get("GITHUB_STEP_SUMMARY")
        os.environ["GITHUB_STEP_SUMMARY"] = str(step_summary)
        try:
            code = pbs.main(["--summary", str(summary_path), "--no-comment", "--title", "T"])
        finally:
            if saved is None:
                os.environ.pop("GITHUB_STEP_SUMMARY", None)
            else:
                os.environ["GITHUB_STEP_SUMMARY"] = saved
        check(code == 0, "the publisher exits successfully")
        written = step_summary.read_text(encoding="utf-8")
        check("## T" in written, "the title is written to the step summary")
        check("**Baseline mode:** `pinned`" in written,
              "the step summary names the baseline mode")


def main() -> int:
    test_the_rendered_comment_names_the_measured_configuration()
    test_a_paired_module_run_is_rendered_distinctly()
    test_ablation_masks_are_rendered()
    test_a_legacy_summary_without_the_new_fields_still_renders()
    test_the_validation_errors_are_kept_in_the_comment()
    test_the_publisher_reads_a_summary_file_and_writes_the_step_summary()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
