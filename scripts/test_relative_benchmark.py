#!/usr/bin/env python3
"""Regression tests for the PR-relative paired engine benchmark tooling."""
from __future__ import annotations

import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from argparse import Namespace
from pathlib import Path

import chess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import relative_benchmark as rb  # noqa: E402

PASS = 0
FAIL = 0


def check(cond: bool, message: str) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {message}")


def make_pair(name: str, candidate_white_result: str, candidate_black_result: str) -> list[dict]:
    """Return one correctly paired AB/BA opening, with results from White's perspective."""
    return [
        {
            "opening": name,
            "white": rb.CANDIDATE_NAME,
            "black": rb.BASELINE_NAME,
            "result": candidate_white_result,
            "counted": True,
            "engine_error": False,
            "adjudicated": True,
            "color_pair": "AB",
            "schedule_index": 0,
        },
        {
            "opening": name,
            "white": rb.BASELINE_NAME,
            "black": rb.CANDIDATE_NAME,
            "result": candidate_black_result,
            "counted": True,
            "engine_error": False,
            "adjudicated": True,
            "color_pair": "BA",
            "schedule_index": 1,
        },
    ]


def random_legal_opening_lines(count: int, seed: int) -> list[tuple[str, list[str]]]:
    rng = random.Random(seed)
    lines: list[tuple[str, list[str]]] = []
    seen: set[tuple[str, ...]] = set()
    while len(lines) < count:
        board = chess.Board()
        moves: list[str] = []
        for _ in range(6):
            legal = list(board.legal_moves)
            move = rng.choice(legal)
            moves.append(move.uci())
            board.push(move)
        key = tuple(moves)
        if key not in seen and not board.is_game_over(claim_draw=True):
            seen.add(key)
            lines.append((f"Test opening {len(lines):03d}", moves))
    return lines


def test_openings_are_verified_and_shuffle_reproducible() -> None:
    quick = rb.load_opening_suites([ROOT / "benches/openings-20.txt"])
    check(len(quick) == 20, "quick profile committed suite has 20 openings")
    suites = [
        rb.load_opening_suites([ROOT / "benches/rating-openings-100-batchA.txt"]),
        rb.load_opening_suites([ROOT / "benches/rating-openings-100-batchB.txt"]),
    ]
    check(len(suites[0]) == 50 and len(suites[1]) == 50, "extended suites each contain 50 openings")
    merged = suites[0] + suites[1]
    check(len({name for name, _ in merged}) == 100, "extended suite names are unique")
    check(
        [name for name, _ in rb.shuffled_openings(merged, 20261124)]
        == [name for name, _ in rb.shuffled_openings(merged, 20261124)],
        "same seed reproduces opening order",
    )
    check(
        [name for name, _ in rb.shuffled_openings(merged, 20261124)]
        != [name for name, _ in rb.shuffled_openings(merged, 20261125)],
        "different seed changes opening order",
    )


def test_color_pairing_and_wdl_summary() -> None:
    games = make_pair("open-1", "1-0", "1/2-1/2")
    games += make_pair("open-2", "0-1", "1/2-1/2")
    errors = rb.validate_run_records(games, ["open-1", "open-2"])
    check(not errors, "exact AB/BA color reversal validates")
    summary = rb.summarize_records(games, ["open-1", "open-2"], 7, bootstrap_replicates=1000)
    check(summary["valid"], "valid paired games pass validation")
    check(summary["wdl"] == {"W": 1, "D": 2, "L": 1}, "candidate W/D/L counted from both colors")
    check(summary["score"]["points"] == 2.0 and summary["score"]["percent"] == 50.0,
          "paired score percentage computed correctly")
    check(summary["relative_elo"]["estimate"] == 0.0, "50% maps to zero relative logistic Elo")


def test_invalid_or_uncounted_game_is_not_scored() -> None:
    games = make_pair("open-1", "1-0", "1-0")
    games[0]["counted"] = False
    games[0]["engine_error"] = True
    summary = rb.summarize_records(games, ["open-1"], 9, bootstrap_replicates=100)
    check(not summary["valid"], "engine-error/un-counted attempt invalidates the run")
    check(summary["games"] == 1 and summary["wdl"] == {"W": 0, "D": 0, "L": 1},
          "engine-error loss is excluded from scored W/D/L")


def test_zero_score_is_severe_without_finite_elo_claim() -> None:
    games: list[dict] = []
    names = []
    for i in range(20):
        name = f"open-{i}"
        names.append(name)
        games += make_pair(name, "0-1", "1-0")
    summary = rb.summarize_records(games, names, 11, bootstrap_replicates=1000)
    check(summary["valid"], "complete zero-score benchmark remains structurally valid")
    check(summary["severe_regression"], "zero-score boundary triggers severe-regression policy")
    check(summary["relative_elo"]["estimate"] is None, "perfect boundary is not clamped to finite Elo")
    check(summary["relative_elo"]["ci95"] == [None, None], "boundary CI values are null, not clamped")


def test_three_run_aggregate_is_clustered_and_provenance_checked() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        suite_lines = random_legal_opening_lines(100, 55)
        for run_no in range(1, 4):
            run = root / f"replicate-{run_no}"
            match = run / "match"
            match.mkdir(parents=True)
            rb.write_openings(run / "openings.used.txt", suite_lines, 20261123 + run_no)
            games: list[dict] = []
            for index, (name, _moves) in enumerate(suite_lines):
                pair = make_pair(name, "1-0", "1/2-1/2")
                for row in pair:
                    row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
                games.extend(pair)
            (match / "games.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
            )
            (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
            manifest = {
                "kind": "relative_engine_match",
                "profile": "extended",
                "status": "completed",
                "seed": 20261123 + run_no,
                "candidate_commit": "candidate-sha",
                "baseline_commit": "baseline-sha",
                "candidate_binary": {"sha256": "c" * 64},
                "baseline_binary": {"sha256": "b" * 64},
                "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
                "opening_order_file": "openings.used.txt",
                "opening_order_sha256": rb.sha256_file(run / "openings.used.txt"),
                "elapsed_seconds": 1.0,
            }
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=72))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code == 0, "three valid extended replicates aggregate successfully")
        check(result["valid"] and result["games"] == 600, "aggregate retains all 600 paired games")
        check(result["opening_clusters"] == 100, "bootstrap unit stays 100 openings, not 600 games")
        check(len(result["replicates"]) == 3, "aggregate records all replicate seeds")


def test_a_perfect_score_is_a_positive_relative_signal() -> None:
    # At a perfect score the logistic Elo model has no finite value (the boundary is 1.0), so
    # the classification must be driven by the score interval and not by the Elo estimate.
    games: list[dict] = []
    names = []
    for i in range(20):
        name = f"open-{i}"
        names.append(name)
        # The results are from White's perspective: the candidate is White in the first game and
        # Black in the second, so a candidate win is "1-0" then "0-1".
        games += make_pair(name, "1-0", "0-1")
    summary = rb.summarize_records(games, names, 17, bootstrap_replicates=1000)
    check(summary["valid"], "a clean sweep is structurally valid")
    check(summary["games"] == 40, "every game of the sweep is scored")
    check(summary["score"]["fraction"] == 1.0, "the sweep scores a full point per game")
    check(
        summary["classification"] == "POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY",
        "a perfect score is a positive relative signal, not INCONCLUSIVE",
    )
    check(summary["relative_elo"]["estimate"] is None, "the Elo boundary stays null, not clamped")
    check(summary["relative_elo"]["ci95"] == [None, None], "the boundary CI values stay null")
    check(not summary["severe_regression"], "a perfect score is not a severe regression")


def test_game_without_the_candidate_is_excluded_from_the_scorable_set() -> None:
    # A row that does not name the candidate cannot be scored. It must be left out of the
    # confidence interval as well, otherwise the interval and the point estimate are computed
    # over different sets of games.
    games = make_pair("open-1", "1-0", "1/2-1/2")
    stray = dict(games[0])
    stray["white"] = "somebody-else"
    stray["black"] = "somebody-else"
    games.append(stray)
    summary = rb.summarize_records(games, ["open-1"], 13, bootstrap_replicates=200)
    check(not summary["valid"], "a game without the candidate is a validation error")
    check(summary["games"] == 2, "the game without the candidate is not scored")
    check(summary["opening_clusters"] == 1, "the game without the candidate is not clustered")


def test_opening_order_digest_is_verified_before_aggregation() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        suite_lines = random_legal_opening_lines(100, 56)
        digests = []
        for run_no in range(1, 4):
            run = root / f"replicate-{run_no}"
            match = run / "match"
            match.mkdir(parents=True)
            used = run / "openings.used.txt"
            rb.write_openings(used, suite_lines, 20261123 + run_no)
            digests.append(rb.sha256_file(used))
            games: list[dict] = []
            for index, (name, _moves) in enumerate(suite_lines):
                pair = make_pair(name, "1-0", "1/2-1/2")
                for row in pair:
                    row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
                games.extend(pair)
            (match / "games.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
            )
            (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
            manifest = {
                "kind": "relative_engine_match",
                "profile": "extended",
                "status": "completed",
                "seed": 20261123 + run_no,
                "candidate_commit": "candidate-sha",
                "baseline_commit": "baseline-sha",
                "candidate_binary": {"sha256": "c" * 64},
                "baseline_binary": {"sha256": "b" * 64},
                "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
                "opening_order_file": "openings.used.txt",
                "opening_order_sha256": digests[-1],
                "flawless_ablate": "",
                "elapsed_seconds": 1.0,
            }
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate-ok"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=73))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code == 0 and result["valid"], "replicates with a matching opening digest aggregate")

        # Corrupt one replicate's saved opening order: the digest no longer matches the manifest.
        # The file stays well-formed, so only the digest check can catch it.
        tampered = root / "replicate-2" / "openings.used.txt"
        lines = tampered.read_text(encoding="utf-8").splitlines()
        index = next(i for i, line in enumerate(lines) if "|" in line)
        name, _sep, moves = lines[index].partition("|")
        parts = moves.split()
        parts[0] = "a2a3" if parts[0] != "a2a3" else "h2h3"
        lines[index] = f"{name}|{' '.join(parts)}"
        tampered.write_text("\n".join(lines) + "\n", encoding="utf-8")
        out2 = Path(td) / "aggregate-bad"
        code2 = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out2), bootstrap_seed=73))
        result2 = json.loads((out2 / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code2 != 0, "a mismatched opening-order digest fails the aggregation")
        check(not result2["valid"], "a mismatched opening-order digest invalidates the aggregate")
        check(any("digest mismatch" in e for e in result2["validation_errors"]),
              "the digest mismatch is reported as a validation error")


def test_missing_opening_order_digest_is_rejected() -> None:
    # Regression for the Phase F defect: a manifest WITHOUT opening_order_sha256 used
    # to satisfy `digest_ok = not recorded_digest or ...`, so the saved opening order
    # was folded into the pooled result unverified. Missing digests must now fail
    # closed exactly like mismatches, and a missing used file stays rejected too.
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        suite_lines = random_legal_opening_lines(100, 58)
        run = root / "replicate-1"
        match = run / "match"
        match.mkdir(parents=True)
        rb.write_openings(run / "openings.used.txt", suite_lines, 20261124)
        games: list[dict] = []
        for index, (name, _moves) in enumerate(suite_lines):
            pair = make_pair(name, "1-0", "1/2-1/2")
            for row in pair:
                row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
            games.extend(pair)
        (match / "games.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
        )
        (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
        manifest = {
            "kind": "relative_engine_match",
            "profile": "extended",
            "status": "completed",
            "seed": 20261124,
            "candidate_commit": "candidate-sha",
            "baseline_commit": "baseline-sha",
            "candidate_binary": {"sha256": "c" * 64},
            "baseline_binary": {"sha256": "b" * 64},
            "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
            "opening_order_file": "openings.used.txt",
            # NOTE: opening_order_sha256 deliberately absent — that is the defect.
            "flawless_ablate": "",
            "elapsed_seconds": 1.0,
        }
        (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate-no-digest"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=75))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code != 0, "a manifest without an opening-order digest fails the aggregation")
        check(not result["valid"], "a missing opening-order digest invalidates the aggregate")
        check(any("lacks opening_order_sha256" in e for e in result["validation_errors"]),
              "the missing digest is reported as a validation error naming the field")

        # Empty-string digest is equally unverifiable and must not sneak past.
        manifest["opening_order_sha256"] = ""
        (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        out2 = Path(td) / "aggregate-empty-digest"
        code2 = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out2), bootstrap_seed=75))
        result2 = json.loads((out2 / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code2 != 0 and not result2["valid"],
              "an empty opening-order digest is rejected like a missing one")

        # The saved file itself missing stays rejected (pre-existing guarantee, pinned here).
        manifest["opening_order_sha256"] = "f" * 64
        (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        (run / "openings.used.txt").unlink()
        out3 = Path(td) / "aggregate-no-file"
        code3 = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out3), bootstrap_seed=75))
        result3 = json.loads((out3 / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code3 != 0 and not result3["valid"],
              "a missing openings.used.txt is still rejected")
        check(any("missing openings.used.txt" in e for e in result3["validation_errors"]),
              "the missing saved opening order is reported as a validation error")


def test_replicates_with_different_ablation_masks_cannot_be_combined() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        suite_lines = random_legal_opening_lines(100, 57)
        for run_no in range(1, 4):
            run = root / f"replicate-{run_no}"
            match = run / "match"
            match.mkdir(parents=True)
            rb.write_openings(run / "openings.used.txt", suite_lines, 20261123 + run_no)
            games: list[dict] = []
            for index, (name, _moves) in enumerate(suite_lines):
                pair = make_pair(name, "1-0", "1/2-1/2")
                for row in pair:
                    row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
                games.extend(pair)
            (match / "games.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
            )
            (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
            manifest = {
                "kind": "relative_engine_match",
                "profile": "extended",
                "status": "completed",
                "seed": 20261123 + run_no,
                "candidate_commit": "candidate-sha",
                "baseline_commit": "baseline-sha",
                "candidate_binary": {"sha256": "c" * 64},
                "baseline_binary": {"sha256": "b" * 64},
                "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
                "opening_order_file": "openings.used.txt",
                "opening_order_sha256": rb.sha256_file(run / "openings.used.txt"),
                "flawless_ablate": "" if run_no != 2 else "space",
                "elapsed_seconds": 1.0,
            }
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate-mixed"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=74))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code != 0, "replicates under different ablation masks cannot be combined")
        check(not result["valid"], "mixed ablation masks invalidate the aggregate")
        check(any("ablation masks differ" in e for e in result["validation_errors"]),
              "the mixed ablation mask is reported as a validation error")

        # Mixed opt-in module masks (FLAWLESS_MODULES) are equally incombinable:
        # a module-ON replicate and a default-off replicate measure different engines.
        for run_no in (1, 2, 3):
            run = root / f"replicate-{run_no}"
            manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
            manifest["flawless_ablate"] = ""
            manifest["flawless_modules"] = "" if run_no != 2 else "king_danger"
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate-mixed-modules"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=76))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code != 0, "replicates under different module masks cannot be combined")
        check(not result["valid"], "mixed module masks invalidate the aggregate")
        check(any("module masks differ" in e for e in result["validation_errors"]),
              "the mixed module mask is reported as a validation error")


def test_candidate_env_identity_records_both_switches() -> None:
    """The manifest identity records FLAWLESS_ABLATE and FLAWLESS_MODULES exactly as set."""
    import os as _os

    saved = {k: _os.environ.get(k) for k in ("FLAWLESS_ABLATE", "FLAWLESS_MODULES")}
    try:
        _os.environ["FLAWLESS_ABLATE"] = "space"
        _os.environ["FLAWLESS_MODULES"] = "king_danger"
        identity = rb.candidate_env_identity()
        check(identity["flawless_ablate"] == "space", "the ablate mask is recorded verbatim")
        check(identity["flawless_modules"] == "king_danger", "the module mask is recorded verbatim")
        check(identity["flawless_ablate_applies_to"] == "candidate only", "ablate applies_to candidate")
        check(identity["flawless_modules_applies_to"] == "candidate only", "modules applies_to candidate")
        del _os.environ["FLAWLESS_ABLATE"]
        del _os.environ["FLAWLESS_MODULES"]
        identity = rb.candidate_env_identity()
        check(identity["flawless_ablate"] == "" and identity["flawless_modules"] == "",
              "unset switches are recorded as empty strings, not missing fields")
    finally:
        for k, v in saved.items():
            if v is None:
                _os.environ.pop(k, None)
            else:
                _os.environ[k] = v


def test_eval_weights_are_recorded_and_pinned_to_identity() -> None:
    """Review 2026-12-02: the raw runner-level FLAWLESS_EVAL_WEIGHTS value is
    recorded as provenance, while BOTH engine processes are pinned to the
    identity weights — an inherited weight override must never reach an engine
    unnoticed (every shipped benchmark identity claims the identity weights)."""
    import os as _os

    saved = _os.environ.get("FLAWLESS_EVAL_WEIGHTS")
    try:
        _os.environ["FLAWLESS_EVAL_WEIGHTS"] = "P:100,300,0,0"
        identity = rb.candidate_env_identity()
        check(identity["flawless_eval_weights"] == "P:100,300,0,0",
              "the raw runner-level eval-weights value is recorded as provenance")
        args = rb.module_env_args("one-sided", "all", "all", "", "")
        check(args.count("--white-env") == 3 and args.count("--black-env") == 3,
              "module_env_args pins modules, ablate AND eval-weights per engine")
        check(args.count("FLAWLESS_EVAL_WEIGHTS=") == 2,
              "both engine processes are pinned to the identity weights")
    finally:
        if saved is None:
            _os.environ.pop("FLAWLESS_EVAL_WEIGHTS", None)
        else:
            _os.environ["FLAWLESS_EVAL_WEIGHTS"] = saved


def test_replicates_with_different_module_masks_cannot_be_combined() -> None:
    """The module mask is part of the run identity, exactly like the ablation mask.

    The paired A/B screen runs ONE binary in two configurations, so a pooled
    summary that mixes two module masks would be meaningless. The aggregation
    must refuse the mix instead of quietly producing a number.
    """
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        suite_lines = random_legal_opening_lines(100, 59)
        for run_no in range(1, 4):
            run = root / f"replicate-{run_no}"
            match = run / "match"
            match.mkdir(parents=True)
            rb.write_openings(run / "openings.used.txt", suite_lines, 20261124 + run_no)
            games: list[dict] = []
            for index, (name, _moves) in enumerate(suite_lines):
                pair = make_pair(name, "1-0", "1/2-1/2")
                for row in pair:
                    row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
                games.extend(pair)
            (match / "games.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
            )
            (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
            manifest = {
                "kind": "relative_engine_match",
                "profile": "extended",
                "status": "completed",
                "seed": 20261124 + run_no,
                "candidate_commit": "candidate-sha",
                "baseline_commit": "baseline-sha",
                "candidate_binary": {"sha256": "c" * 64},
                "baseline_binary": {"sha256": "b" * 64},
                "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
                "opening_order_file": "openings.used.txt",
                "opening_order_sha256": rb.sha256_file(run / "openings.used.txt"),
                "flawless_ablate": "",
                "candidate_modules": "king_attack" if run_no != 2 else "",
                "baseline_modules": "",
                "elapsed_seconds": 1.0,
            }
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate-mixed-modules"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=75))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code != 0, "replicates under different module masks cannot be combined")
        check(not result["valid"], "mixed module masks invalidate the aggregate")
        check(any("module masks differ" in e for e in result["validation_errors"]),
              "the mixed module mask is reported as a validation error")


# ---------------------------------------------------------------------------
# The paired same-commit comparison: ONE binary, TWO configurations.
#
# The stub engine below is a real UCI engine (python-chess based) that records the
# environment it was started with. It is what makes the per-side isolation
# testable end to end: the candidate process and the baseline process are the
# SAME executable, so the only thing that can tell them apart is the
# environment each one was handed.
# ---------------------------------------------------------------------------

STUB_ENGINE = r'''
import os
import sys

import chess

LOG = os.environ.get("STUB_ENV_LOG", "")
if LOG:
    with open(LOG, "a") as fh:
        fh.write("modules=%s|ablate=%s\n" % (
            os.environ.get("FLAWLESS_MODULES", ""),
            os.environ.get("FLAWLESS_ABLATE", ""),
        ))

board = chess.Board()
print("id name stub", flush=True)
while True:
    line = sys.stdin.readline()
    if not line:
        break
    parts = line.split()
    if not parts:
        continue
    cmd = parts[0]
    if cmd == "uci":
        print("uciok", flush=True)
    elif cmd == "isready":
        print("readyok", flush=True)
    elif cmd == "setoption":
        pass
    elif cmd == "ucinewgame":
        board = chess.Board()
    elif cmd == "position":
        board = chess.Board()
        if "moves" in parts:
            for token in parts[parts.index("moves") + 1:]:
                board.push_uci(token)
    elif cmd == "go":
        moves = list(board.legal_moves)
        if not moves:
            print("bestmove 0000", flush=True)
            continue
        pick = None
        for move in moves:
            board.push(move)
            mated = board.is_checkmate()
            board.pop()
            if mated:
                pick = move
                break
        if pick is None:
            pick = moves[0]
        print("bestmove " + pick.uci(), flush=True)
    elif cmd == "quit":
        break
'''


def write_stub_engine(path: Path) -> Path:
    """Write the stub engine as a Python script and return its path.

    The stub is a `.py` file, so the harness starts it THROUGH THE INTERPRETER
    (`relative_benchmark.engine_command`): Windows has no shebang support and
    `CreateProcess` needs an executable image, so it rejects a script with
    "%1 is not a valid Win32 application" (hosted run 46779618786). The shebang
    line is kept so the file also runs directly on POSIX.
    """
    script = path if path.suffix == ".py" else path.with_suffix(".py")
    script.write_text(f"#!{sys.executable}\n" + STUB_ENGINE, encoding="utf-8")
    script.chmod(0o755)
    return script


def test_a_python_engine_is_started_through_the_interpreter() -> None:
    """The harness must be able to START the stub engine on EVERY platform.

    Windows has no shebang support and `CreateProcess` needs an executable image, so
    a `.py` engine has to be started as `<interpreter> <script> uci`. The command is
    a whitespace-free token list, because `scripts/match.py` splits it on whitespace.
    The rule is platform-INDEPENDENT on purpose: then this POSIX run checks exactly
    the command shape the Windows runner needs.
    """
    with tempfile.TemporaryDirectory() as td:
        stub = write_stub_engine(Path(td) / "stub_engine.py")
        command = rb.engine_command(stub)
        tokens = command.split()
        check(tokens[0] == sys.executable,
              "a python engine is started through the current interpreter")
        check(tokens[1] == str(stub), "the script is the interpreter's first argument")
        check(tokens[-1] == "uci", "the engine command ends with the uci argument")
        check(len(tokens) == 3, f"the engine command carries no extra token ({command!r})")
        check(all(not any(ch.isspace() for ch in token) for token in tokens),
              "every token of the engine command is whitespace-free")


def test_a_native_binary_is_started_directly() -> None:
    """A real engine binary is not wrapped in anything: it is started as it is."""
    binary = Path("target") / "release" / "flawless"
    check(rb.engine_command(binary) == f"{binary} uci",
          "a native binary is started directly, without an interpreter in front")


def test_an_engine_path_with_whitespace_is_refused() -> None:
    """`match.py` splits the command on whitespace, so a spaced path cannot be run."""
    try:
        rb.engine_command(Path("/opt/engines/has space/flawless"))
    except SystemExit as exc:
        check("whitespace" in str(exc),
              "the harness refuses an engine path that contains whitespace")
    else:
        check(False, "the harness refuses an engine path that contains whitespace")


def test_a_truncated_match_manifest_is_a_validation_error_not_a_crash() -> None:
    """A match that dies during engine startup leaves an EMPTY manifest behind.

    Parsing it blindly raises a JSON decode error and hides the real cause, so the
    harness has to report it as a validation error and keep going.
    """
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        errors: list[str] = []
        missing = rb._read_match_manifest(tmp / "meta.json", errors)
        check(missing == {}, "a missing match manifest is reported, not raised")
        check(any("missing" in e for e in errors),
              "the missing match manifest becomes a validation error")
        empty = tmp / "empty.json"
        empty.write_text("", encoding="utf-8")
        errors = []
        parsed = rb._read_match_manifest(empty, errors)
        check(parsed == {}, "an empty match manifest is reported, not raised")
        check(any("empty" in e for e in errors),
              "the empty match manifest becomes a validation error")
        broken = tmp / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        errors = []
        parsed = rb._read_match_manifest(broken, errors)
        check(parsed == {}, "a corrupt match manifest is reported, not raised")
        check(any("not valid JSON" in e for e in errors),
              "the corrupt match manifest becomes a validation error")


def _is_mate(board: chess.Board, move: chess.Move) -> bool:
    board.push(move)
    mated = board.is_checkmate()
    board.pop()
    return mated


def mate_in_one_openings(count: int, seed: int) -> list[tuple[str, list[str]]]:
    """Openings that leave the side to move with a mate in one, so every game ends at once."""
    rng = random.Random(seed)
    found: list[tuple[str, list[str]]] = []
    seen: set[tuple] = set()
    while len(found) < count:
        board = chess.Board()
        moves: list[str] = []
        for _ in range(200):
            legal = list(board.legal_moves)
            if not legal:
                break
            move = rng.choice(legal)
            board.push(move)
            moves.append(move.uci())
            if board.is_game_over(claim_draw=True):
                break
            if any(_is_mate(board, candidate) for candidate in board.legal_moves):
                key = (board.board_fen(), board.turn, board.castling_rights, board.ep_square)
                if key not in seen:
                    seen.add(key)
                    found.append((f"Stub opening {len(found):03d}", list(moves)))
                break
    if len(found) < count:
        raise AssertionError(f"only found {len(found)} mate-in-one openings, wanted {count}")
    return found


def test_the_same_commit_baseline_identity_is_validated() -> None:
    """The same-commit baseline is the candidate's own binary, and nothing else."""
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        binary = tmp / "flawless"
        binary.write_bytes(b"candidate binary\n")
        copy = tmp / "flawless-copy"
        copy.write_bytes(b"candidate binary\n")
        other = tmp / "flawless-other"
        other.write_bytes(b"a different binary\n")
        sha = "a" * 40

        def identity(mode: str, candidate_sha, baseline_sha, cand: Path, base: Path,
                     candidate_modules: str = "king_attack", baseline_modules: str = "") -> dict:
            return rb.resolve_baseline_identity(
                mode, candidate_sha, baseline_sha, cand, base, candidate_modules, baseline_modules
            )

        def refused(**kwargs) -> bool:
            try:
                identity(**kwargs)
            except SystemExit:
                return True
            return False

        check(refused(mode="nonsense", candidate_sha=sha, baseline_sha=sha, cand=binary, base=binary),
              "an unknown baseline mode is refused")

        # The pinned baseline is the frozen reference commit and nothing else.
        pinned = identity("pinned", sha, rb.PINNED_BASELINE_SHA, binary, other)
        check(refused(mode="pinned", candidate_sha=sha, baseline_sha=None, cand=binary, base=other),
              "a pinned run without a baseline commit is refused (no provenance)")
        check(refused(mode="pinned", candidate_sha=sha, baseline_sha="", cand=binary, base=other),
              "a pinned run with an empty baseline commit is refused")
        check(pinned["baseline_mode"] == "pinned", "the pinned mode is recorded as pinned")
        check(pinned["baseline_reference"] == rb.PINNED_BASELINE_SHA,
              "the pinned baseline reference is the frozen commit")
        check(pinned["baseline_commit"] == rb.PINNED_BASELINE_SHA,
              "the pinned baseline commit is the frozen commit")
        check(refused(mode="pinned", candidate_sha=sha, baseline_sha=sha, cand=binary, base=binary),
              "the pinned mode refuses a baseline commit that is not the frozen reference")

        # The milestone baselines (PREREGISTRATION.md 2026-12-03) are registered pins too.
        for milestone_sha, label in (
            ("ced0fc2bbd2a8c9407c90438db71ebf9f716b1d2", "A"),
            ("98e5cd985df6a04a674673ff92b8ca167996cbca", "B"),
        ):
            pinned_milestone = identity("pinned", sha, milestone_sha, binary, other)
            check(pinned_milestone["baseline_commit"] == milestone_sha,
                  f"milestone baseline {label} is accepted as a pinned baseline")
            check(pinned_milestone["baseline_reference"] == milestone_sha,
                  f"milestone baseline {label} records its own reference")

        # The same-commit baseline needs the candidate commit, and it IS that commit.
        check(refused(mode="same-commit", candidate_sha=None, baseline_sha=None, cand=binary, base=binary),
              "the same-commit mode refuses a run without a candidate commit")
        check(refused(mode="same-commit", candidate_sha=sha, baseline_sha="b" * 40,
                      cand=binary, base=binary),
              "the same-commit mode refuses a baseline commit that is not the candidate commit")
        check(refused(mode="same-commit", candidate_sha=sha, baseline_sha=rb.PINNED_BASELINE_SHA,
                      cand=binary, base=binary),
              "the same-commit mode refuses an accidental pinned-baseline commit")

        # Two identical module masks would measure nothing.
        check(refused(mode="same-commit", candidate_sha=sha, baseline_sha=sha, cand=binary, base=binary,
                      candidate_modules="king_attack", baseline_modules="king_attack"),
              "the same-commit mode refuses two identical module masks")
        check(refused(mode="same-commit", candidate_sha=sha, baseline_sha=sha, cand=binary, base=binary,
                      candidate_modules="", baseline_modules=""),
              "the same-commit mode refuses two empty module masks")

        # The baseline must be the candidate's own binary: the same file, or a copy
        # with an identical digest. A different executable is refused.
        check(refused(mode="same-commit", candidate_sha=sha, baseline_sha=sha, cand=binary, base=other),
              "the same-commit mode refuses a baseline binary with a different digest")
        same_file = identity("same-commit", sha, sha, binary, binary)
        check(same_file["baseline_commit"] == sha and same_file["baseline_reference"] == sha,
              "the same-commit baseline commit and reference are the candidate commit")
        copy_identity = identity("same-commit", sha, sha, binary, copy)
        check(copy_identity["baseline_mode"] == "same-commit",
              "a byte-identical copy of the candidate binary is accepted as the baseline")


def test_the_module_environment_isolates_the_two_sides() -> None:
    """The module mask and the ablation mask travel with the ENGINE PROCESS."""
    pinned = rb.module_env_args("pinned", "king_attack", "", "space")
    check("--white-env" in pinned and "--black-env" in pinned,
          "the per-engine environment overrides are always handed to the match manager")
    check("FLAWLESS_MODULES=king_attack" in pinned,
          "the candidate module mask is handed to the white engine process")
    check("FLAWLESS_MODULES=" in pinned,
          "the baseline module mask is handed to the black engine process")
    check("FLAWLESS_ABLATE=space" in pinned,
          "the candidate ablation mask is handed to the white engine process explicitly")
    check("FLAWLESS_ABLATE=" in pinned,
          "the pinned baseline is pinned to the EXPLICIT empty ablation mask: baselines that "
          "honour the switch (ced0fc2/98e5cd9/3a2324a) can never be altered by the runner "
          "environment")

    same = rb.module_env_args("same-commit", "king_attack", "", "space")
    check("FLAWLESS_ABLATE=space" in same,
          "the same-commit candidate keeps the ablation it was asked for")
    check("FLAWLESS_ABLATE=" in same,
          "the same-commit baseline is pinned to the empty ablation mask")

    ab = rb.module_env_args("same-commit", "", "", "", "space")
    check("FLAWLESS_ABLATE=space" in ab,
          "the baseline side can be pinned to a non-empty ablation mask: one binary, one "
          "term off for the baseline and on for the candidate, nothing else differing")
    black = [t for t in ab if t.startswith("FLAWLESS_ABLATE=")]
    check(black.count("FLAWLESS_ABLATE=space") == 1 and "FLAWLESS_ABLATE=" in black,
          f"each side gets exactly its own explicit mask ({black})")


def test_a_same_commit_run_pairs_one_binary_in_two_configurations() -> None:
    """End to end: the candidate and the baseline are the SAME executable.

    The manifest and the summary have to record that, and the two engine
    processes have to be started with different environments. Otherwise the
    saved evidence cannot be told apart from a pinned-baseline run.
    """
    if shutil.which("rustc") is None:
        print("SKIP: the same-commit end-to-end run needs the Rust toolchain on PATH")
        return
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        openings = mate_in_one_openings(2, 4242)
        suite = tmp / "openings.txt"
        suite.write_text(
            "".join(f"{name}|{' '.join(moves)}\n" for name, moves in openings), encoding="utf-8"
        )
        log = tmp / "engine-env.log"
        saved_counts = dict(rb.PROFILE_OPENING_COUNTS)
        saved_env = {key: os.environ.get(key) for key in ("STUB_ENV_LOG", "FLAWLESS_ABLATE")}
        os.environ["STUB_ENV_LOG"] = str(log)
        # This comparison measures the MODULE axis: the ablation axis is held at empty on
        # both sides. (An ablated same-commit comparison is legitimate on the ablation axis;
        # what is refused is a runner-level FLAWLESS_ABLATE — the explicit --candidate-ablate
        # option is the only interface. See test_same_commit_refuses_an_ablated_candidate.)
        os.environ["FLAWLESS_ABLATE"] = ""
        # Two openings keep the end-to-end run short: the harness itself is exercised,
        # not the sample size (the sample size is checked by the opening-count tests).
        rb.PROFILE_OPENING_COUNTS["quick"] = len(openings)
        out = tmp / "run"
        try:
            code = rb.run_benchmark(Namespace(
                profile="quick",
                candidate=str(stub),
                baseline=str(stub),
                opening_suite=[str(suite)],
                seed=99,
                out=str(out),
                candidate_sha="a" * 40,
                baseline_sha="a" * 40,
                baseline_mode="same-commit",
                candidate_modules="king_attack",
                baseline_modules="",
                candidate_ablate="",
                baseline_ablate="",
            ))
        finally:
            rb.PROFILE_OPENING_COUNTS.clear()
            rb.PROFILE_OPENING_COUNTS.update(saved_counts)
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        check(code == 0, f"the same-commit run completes ({summary.get('validation_errors')})")
        check(manifest["baseline_mode"] == "same-commit", "the manifest records the baseline mode")
        check(manifest["baseline_commit"] == "a" * 40,
              "the manifest records the candidate commit as the baseline commit")
        check(manifest["baseline_reference"] == "a" * 40,
              "the manifest records the candidate commit as the baseline reference")
        check(manifest["candidate_modules"] == "king_attack",
              "the manifest records the candidate module mask")
        check(manifest["baseline_modules"] == "", "the manifest records the baseline module mask")
        check(manifest["flawless_ablate"] == "",
              "the manifest records the candidate ablation mask as empty")
        check(manifest["baseline_ablate"] == "",
              "the manifest records the baseline ablation mask as empty")
        check(manifest["candidate_binary"]["sha256"] == manifest["baseline_binary"]["sha256"],
              "the manifest records one binary on both sides")
        check(summary["baseline_mode"] == "same-commit", "the summary records the baseline mode")
        check(summary["candidate_modules"] == "king_attack" and summary["baseline_modules"] == "",
              "the summary records both module masks")
        seen = {line.strip() for line in log.read_text(encoding="utf-8").splitlines() if line.strip()}
        check(seen == {"modules=king_attack|ablate=", "modules=|ablate="},
              f"the two engine processes got the two configurations ({sorted(seen)})")
        # The match manager records the command it was given. The stub is a script,
        # so the recorded command has to name the interpreter FIRST: that is the
        # shape the Windows runner needs (a script is not an executable image there).
        match_meta = json.loads((out / "match" / "meta.json").read_text(encoding="utf-8"))
        recorded = match_meta["white_cmd"].split()
        check(recorded[0] == sys.executable,
              "the match manager was told to start the stub through the interpreter")
        check(recorded[1] == str(Path(stub).resolve()),
              "the recorded command names the stub script itself")
        check(recorded[-1] == "uci", "the recorded command ends with the uci argument")


def test_replicates_with_different_baseline_modes_cannot_be_combined() -> None:
    """A pinned replicate and a same-commit replicate measure different things."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        suite_lines = random_legal_opening_lines(100, 61)
        for run_no in range(1, 4):
            run = root / f"replicate-{run_no}"
            match = run / "match"
            match.mkdir(parents=True)
            rb.write_openings(run / "openings.used.txt", suite_lines, 20261124 + run_no)
            games: list[dict] = []
            for index, (name, _moves) in enumerate(suite_lines):
                pair = make_pair(name, "1-0", "1/2-1/2")
                for row in pair:
                    row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
                games.extend(pair)
            (match / "games.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
            )
            (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
            manifest = {
                "kind": "relative_engine_match",
                "profile": "extended",
                "status": "completed",
                "seed": 20261124 + run_no,
                "candidate_commit": "candidate-sha",
                "baseline_commit": "candidate-sha" if run_no != 2 else "baseline-sha",
                "candidate_binary": {"sha256": "c" * 64},
                "baseline_binary": {"sha256": "c" * 64 if run_no != 2 else "b" * 64},
                "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
                "opening_order_file": "openings.used.txt",
                "opening_order_sha256": rb.sha256_file(run / "openings.used.txt"),
                "flawless_ablate": "",
                "candidate_modules": "king_attack",
                "baseline_modules": "",
                "baseline_mode": "same-commit" if run_no != 2 else "pinned",
                "elapsed_seconds": 1.0,
            }
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate-mixed-modes"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=77))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code != 0, "a pinned replicate and a same-commit replicate cannot be pooled")
        check(not result["valid"], "mixed baseline modes invalidate the aggregate")
        check(any("baseline modes differ" in e for e in result["validation_errors"]),
              "the mixed baseline mode is reported as a validation error")


def test_same_commit_refuses_an_ablated_candidate() -> None:
    """An ablated same-commit candidate is refused before any engine is started.

    The baseline is pinned to the empty ablation mask in this mode, so a non-empty
    FLAWLESS_ABLATE would change the ablation AND the module between the two sides.
    """
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        openings = mate_in_one_openings(1, 77)
        suite = tmp / "openings.txt"
        suite.write_text("".join(f"{n}|{' '.join(m)}\n" for n, m in openings), encoding="utf-8")
        saved_counts = dict(rb.PROFILE_OPENING_COUNTS)
        saved_env = os.environ.get("FLAWLESS_ABLATE")
        os.environ["FLAWLESS_ABLATE"] = "space"
        rb.PROFILE_OPENING_COUNTS["quick"] = len(openings)
        refused = False
        try:
            rb.run_benchmark(Namespace(
                profile="quick", candidate=str(stub), baseline=str(stub),
                opening_suite=[str(suite)], seed=7, out=str(tmp / "run"),
                candidate_sha="a" * 40, baseline_sha="a" * 40,
                baseline_mode="same-commit", candidate_modules="king_attack",
                baseline_modules="", candidate_ablate="", baseline_ablate="",
            ))
        except SystemExit as exc:
            refused = "refuses a non-empty FLAWLESS_ABLATE" in str(exc)
        finally:
            rb.PROFILE_OPENING_COUNTS.clear()
            rb.PROFILE_OPENING_COUNTS.update(saved_counts)
            if saved_env is None:
                os.environ.pop("FLAWLESS_ABLATE", None)
            else:
                os.environ["FLAWLESS_ABLATE"] = saved_env
        check(refused, "the same-commit run with an ablated candidate is refused")
        check(not (tmp / "run").exists(), "a refused run writes no evidence directory")


def test_module_masks_are_compared_by_effective_configuration() -> None:
    """`all` and its explicit expansion are ONE configuration; a typo is never a no-op."""
    from module_spec import effective_module_terms as eff  # noqa: WPS433 (test-local import)

    explicit = "pawn_structure,fortress,progress,htn,king_safety,king_danger,king_attack"
    check(eff("all") == eff(explicit), "`all` equals its explicit expansion")
    check(eff("") == eff("   ") == frozenset(), "empty and blank specs are the OFF configuration")
    check(eff(" htn , htn ,") == frozenset({"htn"}), "stray separators and duplicates collapse")
    refused = False
    try:
        eff("king_attack,bogus")
    except SystemExit:
        refused = True
    check(refused, "an unknown module term is refused, not silently ignored")
    same = False
    try:
        rb.resolve_baseline_identity(
            "same-commit", "a" * 40, "a" * 40, Path(__file__), Path(__file__),
            "all", explicit,
        )
    except SystemExit as exc:
        same = "two different effective configurations" in str(exc)
    check(same, "same-commit masks that name one configuration are refused")
    pinned_refused = False
    try:
        rb.resolve_baseline_identity(
            "pinned", None, rb.PINNED_BASELINE_SHA, Path(__file__), Path(__file__),
            "king_attack", "htn",
        )
    except SystemExit:
        pinned_refused = True
    check(pinned_refused, "the pinned baseline refuses a module mask it cannot honour")



def test_registry_vocabularies_are_synchronized() -> None:
    """The Rust registry (src/ablation.rs) and the Python vocabulary
    (scripts/module_spec.py) must name the SAME terms — in both directions.
    A Rust-only entry is a no-op ablation the harness would still record
    (the `history_lmr` zombie removed on 2026-12-05); a Python-only entry
    fails closed in the harness but not in the engine. Neither is allowed.
    """
    import re

    from module_spec import ABLATION_VOCABULARY, MODULE_VOCABULARY  # noqa: WPS433

    src = (rb.ROOT / "src" / "ablation.rs").read_text(encoding="utf-8")

    def rust_array(const_name: str):
        m = re.search(
            rf"pub const {const_name}: \[&str; \d+\] = \[(.*?)\];", src, re.DOTALL
        )
        check(m is not None, f"src/ablation.rs still defines {const_name}")
        return tuple(re.findall(r'"([^"]+)"', m.group(1))) if m else ()

    rust_terms = rust_array("TERMS")
    rust_modules = rust_array("MODULE_TERMS")
    check(
        len(rust_terms) == len(set(rust_terms)),
        "the Rust ablation registry has no duplicate terms",
    )
    check(
        set(rust_terms) == set(ABLATION_VOCABULARY),
        f"ablation vocabulary drift: rust={sorted(rust_terms)} python={sorted(ABLATION_VOCABULARY)}",
    )
    check(
        set(rust_modules) == set(MODULE_VOCABULARY),
        f"module vocabulary drift: rust={sorted(rust_modules)} python={sorted(MODULE_VOCABULARY)}",
    )
    check(
        "history_lmr" not in rust_terms,
        "the reverted history_lmr behaviour must not reappear in the registry",
    )


def test_baseline_ablate_runs_one_binary_on_the_ablation_axis() -> None:
    """End to end: ONE binary, candidate unmasked vs baseline ablated.

    The A/B for a search refinement compares the same executable with one
    ablation term on for the candidate and off for the baseline; the manifest
    and summary must record both masks truthfully and the two processes must
    actually receive them.
    """
    if shutil.which("rustc") is None:
        print("SKIP: the same-commit end-to-end run needs the Rust toolchain on PATH")
        return
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        openings = mate_in_one_openings(2, 777)
        suite = tmp / "openings.txt"
        suite.write_text(
            "".join(f"{name}|{' '.join(moves)}\n" for name, moves in openings), encoding="utf-8"
        )
        log = tmp / "engine-env.log"
        saved_counts = dict(rb.PROFILE_OPENING_COUNTS)
        saved_env = {key: os.environ.get(key) for key in ("STUB_ENV_LOG", "FLAWLESS_ABLATE")}
        os.environ["STUB_ENV_LOG"] = str(log)
        os.environ["FLAWLESS_ABLATE"] = ""
        rb.PROFILE_OPENING_COUNTS["quick"] = len(openings)
        out = tmp / "run"
        try:
            code = rb.run_benchmark(Namespace(
                profile="quick",
                candidate=str(stub),
                baseline=str(stub),
                opening_suite=[str(suite)],
                seed=99,
                out=str(out),
                candidate_sha="a" * 40,
                baseline_sha="a" * 40,
                baseline_mode="same-commit",
                candidate_modules="",
                baseline_modules="",
                candidate_ablate="",
                baseline_ablate="space",
            ))
        finally:
            rb.PROFILE_OPENING_COUNTS.clear()
            rb.PROFILE_OPENING_COUNTS.update(saved_counts)
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        check(code == 0, f"the ablation-axis A/B run completes ({summary.get('validation_errors')})")
        check(manifest["candidate_ablate"] == "",
              "the manifest records the candidate ablation mask as empty")
        check(manifest["baseline_ablate"] == "space",
              "the manifest records the baseline ablation mask")
        check(manifest["candidate_effective_ablate_terms"] == [],
              "the manifest records the candidate effective terms as none")
        check(manifest["baseline_effective_ablate_terms"] == ["space"],
              "the manifest records the baseline effective terms")
        check(summary["candidate_ablate"] == "" and summary["baseline_ablate"] == "space",
              "the summary records both ablation masks")
        seen = {line.strip() for line in log.read_text(encoding="utf-8").splitlines() if line.strip()}
        check(seen == {"modules=|ablate=", "modules=|ablate=space"},
              f"the two engine processes got the two configurations ({sorted(seen)})")


def test_candidate_ablate_option_validates_and_fails_closed() -> None:
    """The explicit --candidate-ablate option is validated before anything starts.

    Unknown or malformed specs are refused (the ENGINE ignores unknown names, the
    HARNESS must not: a typo would run the full engine while the manifest claims an
    ablation), and a runner-level FLAWLESS_ABLATE is refused with a pointer to the
    option — inherited environment can never silently alter either engine.
    """
    from module_spec import effective_ablation_terms as eff  # noqa: WPS433 (test-local import)

    check(eff("space,outpost") == frozenset({"space", "outpost"}),
          "known ablation terms are accepted")
    check(eff("") == eff(None) == eff("  ") == frozenset(), "empty specs are the OFF mask")
    check(eff(" space , space ,") == frozenset({"space"}), "stray separators and duplicates collapse")
    check(eff("continuation_history,capture_history") == frozenset(
        {"continuation_history", "capture_history"}), "the history terms are in the vocabulary")
    for bad in ("bogus", "space,bogus", "ALL", "all"):
        refused = False
        try:
            eff(bad)
        except SystemExit:
            refused = True
        check(refused, f"unknown/malformed ablation spec {bad!r} is refused, not ignored")

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        openings = mate_in_one_openings(1, 17)
        suite = tmp / "openings.txt"
        suite.write_text("".join(f"{n}|{' '.join(m)}\n" for n, m in openings), encoding="utf-8")
        saved_counts = dict(rb.PROFILE_OPENING_COUNTS)
        rb.PROFILE_OPENING_COUNTS["quick"] = len(openings)
        refused = False
        try:
            rb.run_benchmark(Namespace(
                profile="quick", candidate=str(stub), baseline=str(stub),
                opening_suite=[str(suite)], seed=7, out=str(tmp / "run"),
                candidate_sha="a" * 40, baseline_sha=rb.PINNED_BASELINE_SHA,
                baseline_mode="pinned", candidate_modules="", baseline_modules="",
                candidate_ablate="bogus", baseline_ablate="",
            ))
        except SystemExit as exc:
            refused = "unknown ablation term" in str(exc)
        finally:
            rb.PROFILE_OPENING_COUNTS.clear()
            rb.PROFILE_OPENING_COUNTS.update(saved_counts)
        check(refused, "an unknown --candidate-ablate term is refused before anything starts")

        # The BASELINE side fails closed exactly the same way: the mask is part of
        # the run's identity, so a typo there must abort, not silently run full.
        refused = False
        try:
            rb.run_benchmark(Namespace(
                profile="quick", candidate=str(stub), baseline=str(stub),
                opening_suite=[str(suite)], seed=7, out=str(tmp / "run2"),
                candidate_sha="a" * 40, baseline_sha="a" * 40,
                baseline_mode="same-commit", candidate_modules="", baseline_modules="",
                candidate_ablate="", baseline_ablate="space,bogus",
            ))
        except SystemExit as exc:
            refused = "unknown ablation term" in str(exc)
        check(refused, "an unknown --baseline-ablate term is refused before anything starts")
        check(not (tmp / "run").exists(), "a refused run writes no evidence directory")
        check(not (tmp / "run2").exists(), "a refused baseline mask writes no evidence directory")


def test_pinned_baseline_refuses_an_ablation_mask() -> None:
    """A pinned reference plays its DEFAULT configuration or the run is refused.

    Whether the reference even reads FLAWLESS_ABLATE depends on its commit, so a
    non-empty --baseline-ablate on a pinned run would be recorded as if it had
    been applied (review 2026-12-04).
    """
    with tempfile.TemporaryDirectory() as td:
        stub = write_stub_engine(Path(td) / "stub_engine.py")
        refused = False
        try:
            rb.resolve_baseline_identity(
                "pinned", "a" * 40, rb.PINNED_BASELINE_SHA,
                stub, stub, "", "", "", "space",
            )
        except SystemExit as exc:
            refused = "default configuration" in str(exc)
        check(refused, "a pinned run refuses a non-empty --baseline-ablate")

        # The default empty mask keeps working.
        ident = rb.resolve_baseline_identity(
            "pinned", "a" * 40, rb.PINNED_BASELINE_SHA, stub, stub, "", "", "", "",
        )
        check(ident["baseline_mode"] == "pinned", "the empty baseline mask is still accepted")


def test_same_commit_refuses_identical_active_configurations() -> None:
    """Modules and ablation are ONE configuration: a term both enabled and
    ablated contributes nothing, so `modules={X}, ablate={X}` is the same
    evaluation as `modules={}, ablate={}` and must be refused (review 2026-12-04).
    """
    with tempfile.TemporaryDirectory() as td:
        stub = write_stub_engine(Path(td) / "stub_engine.py")
        refused = False
        try:
            rb.resolve_baseline_identity(
                "same-commit", "a" * 40, "a" * 40,
                stub, stub, "king_attack", "", "king_attack", "",
            )
        except SystemExit as exc:
            refused = "measure nothing" in str(exc)
        check(refused, "a module the same side ablates is not a difference")

        # A real difference on either axis is still accepted.
        ident = rb.resolve_baseline_identity(
            "same-commit", "a" * 40, "a" * 40,
            stub, stub, "", "", "", "space",
        )
        check(ident["baseline_mode"] == "same-commit", "an ablation-axis A/B is accepted")
        ident = rb.resolve_baseline_identity(
            "same-commit", "a" * 40, "a" * 40,
            stub, stub, "king_attack", "", "", "",
        )
        check(ident["baseline_mode"] == "same-commit", "a module-axis A/B is accepted")


def test_same_commit_refuses_ablation_of_a_disabled_module() -> None:
    """`king_attack` is an opt-in module that is OFF by default: ablating it while it
    is not enabled runs exactly the unablated evaluation, so candidate
    `ablate=king_attack` vs baseline default is a behaviourally identical pair the
    same-commit guard must reject (2026-12-05). The comparison basis is the
    effective enabled-module set (enabled minus ablated) and the effective
    non-module ablation set (ablations outside the FULL module vocabulary).
    """
    from module_spec import effective_configuration as eff  # noqa: WPS433 (test-local import)

    # The basis itself: a disabled-module ablation belongs to neither set.
    check(
        eff("", "king_attack") == (frozenset(), frozenset()),
        "ablating a disabled opt-in module is the empty (default) configuration",
    )
    check(
        eff("", "king_attack,space") == eff("", "space"),
        "a disabled-module ablation does not change an otherwise identical configuration",
    )
    check(
        eff("king_attack", "") == (frozenset({"king_attack"}), frozenset()),
        "an enabled module is an effective difference",
    )
    check(
        eff("", "space") == (frozenset(), frozenset({"space"})),
        "a default-on feature ablation is an effective difference",
    )
    check(
        eff("all", "king_attack") == eff("pawn_structure,fortress,progress,htn,king_safety,king_danger", ""),
        "an enabled-then-ablated module equals simply not enabling it",
    )
    with tempfile.TemporaryDirectory() as td:
        stub = write_stub_engine(Path(td) / "stub_engine.py")
        refused = False
        try:
            rb.resolve_baseline_identity(
                "same-commit", "a" * 40, "a" * 40,
                stub, stub, "", "", "king_attack", "",
            )
        except SystemExit as exc:
            refused = "measure nothing" in str(exc)
        check(refused, "candidate ablate=king_attack vs baseline default is refused as a no-op pair")

        refused = False
        try:
            rb.resolve_baseline_identity(
                "same-commit", "a" * 40, "a" * 40,
                stub, stub, "", "", "king_attack,space", "space",
            )
        except SystemExit as exc:
            refused = "measure nothing" in str(exc)
        check(
            refused,
            "a disabled-module ablation is a no-op difference even next to a real ablation",
        )

        # Genuinely different configurations stay accepted.
        ident = rb.resolve_baseline_identity(
            "same-commit", "a" * 40, "a" * 40,
            stub, stub, "king_attack", "", "", "",
        )
        check(
            ident["baseline_mode"] == "same-commit",
            "an enabled module versus its default-off state is a real difference",
        )
        ident = rb.resolve_baseline_identity(
            "same-commit", "a" * 40, "a" * 40,
            stub, stub, "", "", "", "space",
        )
        check(
            ident["baseline_mode"] == "same-commit",
            "a default-on feature ablation versus the unablated configuration is a real difference",
        )
        ident = rb.resolve_baseline_identity(
            "same-commit", "a" * 40, "a" * 40,
            stub, stub, "", "", "", "king_attack,space",
        )
        check(
            ident["baseline_mode"] == "same-commit",
            "a mixed mask with a real ablation still differs from the default",
        )


def test_ablation_axis_same_commit_e2e_env_isolation() -> None:
    """End to end on the ablation axis: one binary, two processes, isolated masks.

    The candidate process receives the requested ablation EXPLICITLY and the baseline
    process the explicit empty mask — through real subprocesses, with a runner-level
    FLAWLESS_ABLATE set to something ELSE, proving the inherited environment cannot
    alter either engine.
    """
    if shutil.which("rustc") is None:
        print("SKIP: the ablation end-to-end run needs the Rust toolchain on PATH")
        return
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        openings = mate_in_one_openings(2, 909)
        suite = tmp / "openings.txt"
        suite.write_text(
            "".join(f"{name}|{' '.join(moves)}\n" for name, moves in openings), encoding="utf-8"
        )
        log = tmp / "engine-env.log"
        saved_counts = dict(rb.PROFILE_OPENING_COUNTS)
        saved_env = {key: os.environ.get(key) for key in ("STUB_ENV_LOG", "FLAWLESS_ABLATE")}
        os.environ["STUB_ENV_LOG"] = str(log)
        rb.PROFILE_OPENING_COUNTS["quick"] = len(openings)
        out = tmp / "run"
        try:
            code = rb.run_benchmark(Namespace(
                profile="quick", candidate=str(stub), baseline=str(stub),
                opening_suite=[str(suite)], seed=91, out=str(out),
                candidate_sha="a" * 40, baseline_sha="a" * 40,
                baseline_mode="same-commit",
                candidate_modules="", baseline_modules="",
                candidate_ablate="space", baseline_ablate="",
            ))
        finally:
            rb.PROFILE_OPENING_COUNTS.clear()
            rb.PROFILE_OPENING_COUNTS.update(saved_counts)
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        check(code == 0, f"the ablation same-commit run completes ({summary.get('validation_errors')})")
        check(manifest["candidate_ablate"] == "space",
              "the manifest records the candidate ablation mask")
        check(manifest["flawless_ablate"] == "space",
              "the legacy identity field records the candidate ablation mask")
        check(manifest["baseline_ablate"] == "",
              "the manifest records the baseline ablation mask as empty")
        check(manifest["candidate_effective_ablate_terms"] == ["space"],
              "the manifest records the effective candidate ablation terms")
        seen = {line.strip() for line in log.read_text(encoding="utf-8").splitlines() if line.strip()}
        check(seen == {"modules=|ablate=space", "modules=|ablate="},
              f"the two processes got the two ablation configurations ({sorted(seen)})")


def test_runner_env_ablate_refusal_is_end_to_end() -> None:
    """A real subprocess with FLAWLESS_ABLATE set in its environment is refused.

    The refusal names the explicit interface and no evidence directory is created.
    """
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        out = tmp / "run"
        env = dict(os.environ)
        env["FLAWLESS_ABLATE"] = "space"
        proc = subprocess.run(
            [sys.executable, str(HERE / "relative_benchmark.py"), "run",
             "--profile", "quick",
             "--candidate", sys.executable, "--baseline", sys.executable,
             "--opening-suite", str(ROOT / "benches" / "openings-20.txt"),
             "--seed", "1", "--out", str(out),
             "--candidate-sha", "a" * 40, "--baseline-sha", rb.PINNED_BASELINE_SHA],
            capture_output=True, text=True, env=env, timeout=120,
        )
        combined = proc.stdout + proc.stderr
        check(proc.returncode != 0, "a runner-level FLAWLESS_ABLATE refuses the run")
        check("--candidate-ablate" in combined,
              f"the refusal names the explicit per-engine option ({combined[-300:]!r})")
        check(not out.exists(), "a refused run writes no evidence directory")


def test_aggregate_refuses_unparseable_ablate_mask() -> None:
    """A replicate manifest whose ablation mask cannot be parsed is a validation
    error, never a silently ignored no-op."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        suite_lines = random_legal_opening_lines(100, 7)
        for run_no in range(1, 4):
            run = root / f"replicate-{run_no}"
            match = run / "match"
            match.mkdir(parents=True)
            rb.write_openings(run / "openings.used.txt", suite_lines, 20261123 + run_no)
            games: list[dict] = []
            for index, (name, _moves) in enumerate(suite_lines):
                pair = make_pair(name, "1-0", "1/2-1/2")
                for row in pair:
                    row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
                games.extend(pair)
            (match / "games.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
            )
            (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
            manifest = {
                "kind": "relative_engine_match", "profile": "extended", "status": "completed",
                "seed": 20261123 + run_no, "candidate_commit": "candidate-sha",
                "baseline_commit": "baseline-sha",
                "candidate_binary": {"sha256": "c" * 64}, "baseline_binary": {"sha256": "b" * 64},
                "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
                "opening_order_file": "openings.used.txt",
                "opening_order_sha256": rb.sha256_file(run / "openings.used.txt"),
                "flawless_ablate": "" if run_no != 2 else "bogus_term",
                "elapsed_seconds": 1.0,
            }
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        out = Path(td) / "aggregate-unparseable"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=74))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code != 0, "an unparseable ablation mask invalidates the aggregate")
        check(not result["valid"], "an unparseable ablation mask cannot be pooled")
        check(any("unparseable ablation mask" in e for e in result["validation_errors"]),
              "the unparseable mask is reported as a validation error")


def test_aggregate_serializes_effective_ablate_canonically() -> None:
    """Review 2026-12-05: replicates whose raw ablation spellings differ
    (`space,outpost` vs `outpost, space`) are ONE configuration; the pooled
    summary must keep the ablation identity instead of collapsing it to None.
    The raw spellings stay recorded as provenance. Different EFFECTIVE masks
    remain uncombinable (rejected)."""
    def build(root: Path, spellings: list[str]) -> None:
        suite_lines = random_legal_opening_lines(100, 7)
        for run_no, spelling in enumerate(spellings, start=1):
            run = root / f"replicate-{run_no}"
            match = run / "match"
            match.mkdir(parents=True)
            rb.write_openings(run / "openings.used.txt", suite_lines, 20261123 + run_no)
            games: list[dict] = []
            for index, (name, _moves) in enumerate(suite_lines):
                pair = make_pair(name, "1-0", "1/2-1/2")
                for row in pair:
                    row["schedule_index"] = index * 2 + (0 if row["color_pair"] == "AB" else 1)
                games.extend(pair)
            (match / "games.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in games), encoding="utf-8"
            )
            (run / "summary.json").write_text(json.dumps({"valid": True}), encoding="utf-8")
            manifest = {
                "kind": "relative_engine_match", "profile": "extended", "status": "completed",
                "seed": 20261123 + run_no, "candidate_commit": "candidate-sha",
                "baseline_commit": "baseline-sha",
                "candidate_binary": {"sha256": "c" * 64}, "baseline_binary": {"sha256": "b" * 64},
                "opening_suites": [{"path": "suite.txt", "sha256": "a" * 64}],
                "opening_order_file": "openings.used.txt",
                "opening_order_sha256": rb.sha256_file(run / "openings.used.txt"),
                "flawless_ablate": spelling,
                "candidate_ablate": spelling,
                "baseline_ablate": "",
                "elapsed_seconds": 1.0,
            }
            (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        build(root, ["space,outpost", "outpost, space", "space,outpost"])
        out = Path(td) / "aggregate-canon"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=74))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code == 0 and result["valid"],
              "raw-spelling variance of ONE effective mask pools as valid")
        check(result["candidate_ablate"] == "outpost,space",
              f"the effective mask is serialized in canonical term order "
              f"(got {result['candidate_ablate']!r})")
        check(result["baseline_ablate"] == "",
              "the (empty) baseline mask is serialized explicitly")
        check(result["candidate_ablate_raw"] == ["outpost, space", "space,outpost"],
              f"raw spellings are kept as provenance (got {result['candidate_ablate_raw']})")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "runs"
        build(root, ["space,outpost", "space", "space,outpost"])
        out = Path(td) / "aggregate-differ"
        code = rb.aggregate_runs(Namespace(runs_root=str(root), out=str(out), bootstrap_seed=74))
        result = json.loads((out / "aggregate-summary.json").read_text(encoding="utf-8"))
        check(code != 0 and not result["valid"],
              "different EFFECTIVE masks are still rejected (review: keep the reject)")
        check(any("effective ablation masks differ" in e for e in result["validation_errors"]),
              "the disagreement is reported as a validation error")
        check(result["candidate_ablate"] is None,
              "no ablation identity is claimed for a rejected pool")


def main() -> int:
    test_openings_are_verified_and_shuffle_reproducible()
    test_color_pairing_and_wdl_summary()
    test_invalid_or_uncounted_game_is_not_scored()
    test_zero_score_is_severe_without_finite_elo_claim()
    test_three_run_aggregate_is_clustered_and_provenance_checked()
    test_a_perfect_score_is_a_positive_relative_signal()
    test_game_without_the_candidate_is_excluded_from_the_scorable_set()
    test_opening_order_digest_is_verified_before_aggregation()
    test_missing_opening_order_digest_is_rejected()
    test_replicates_with_different_ablation_masks_cannot_be_combined()
    test_candidate_env_identity_records_both_switches()
    test_eval_weights_are_recorded_and_pinned_to_identity()
    test_replicates_with_different_module_masks_cannot_be_combined()
    test_the_same_commit_baseline_identity_is_validated()
    test_the_module_environment_isolates_the_two_sides()
    test_a_python_engine_is_started_through_the_interpreter()
    test_a_native_binary_is_started_directly()
    test_an_engine_path_with_whitespace_is_refused()
    test_a_truncated_match_manifest_is_a_validation_error_not_a_crash()
    test_a_same_commit_run_pairs_one_binary_in_two_configurations()
    test_same_commit_refuses_an_ablated_candidate()
    test_module_masks_are_compared_by_effective_configuration()
    test_same_commit_refuses_identical_active_configurations()
    test_same_commit_refuses_ablation_of_a_disabled_module()
    test_registry_vocabularies_are_synchronized()
    test_pinned_baseline_refuses_an_ablation_mask()
    test_baseline_ablate_runs_one_binary_on_the_ablation_axis()
    test_candidate_ablate_option_validates_and_fails_closed()
    test_ablation_axis_same_commit_e2e_env_isolation()
    test_runner_env_ablate_refusal_is_end_to_end()
    test_aggregate_refuses_unparseable_ablate_mask()
    test_aggregate_serializes_effective_ablate_canonically()
    test_replicates_with_different_baseline_modes_cannot_be_combined()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
