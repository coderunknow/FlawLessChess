#!/usr/bin/env python3
"""test_calibration_contract.py — regression suite for the runner-calibration
record contract (scripts/calibration_contract.py), its fail-closed enforcement in
merge_batch_runs.py and verify_evidence.py, and its embedding in canonical
manifests. Exits nonzero on any failure.

The contract is the documented one (benches/anchor-pool.json calibration block:
SF10 bench vs the CCRL reference machine i7-4770K; RATING_PROTOCOL §9 records):
every batch/control manifest must document the runner's i7-4770K equivalence,
and the evidence pipeline fails closed when that record is missing or invalid.
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import verify_evidence as ve

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from calibration_contract import (  # noqa: E402
    CalibrationError,
    load_calibration_record,
    validate_calibration_record,
)

GOOD = {
    "method": "Stockfish 10 (official sf_10 tag) bench vs CCRL reference machine",
    "ref_nodes": 3939338,
    "ref_ms": 2054.0,
    "runner_runs_ms": [1998.0, 1984.0, 1996.0],
    "runner_median_ms": 1996.0,
    "factor_k": 1.0291,
    "equivalent_tc_minutes_per_40_moves": 14.5764,
    "source": "anchor-verify.yml run 43597866181 job sf10-calibration (fixture)",
}

FAILURES = []


def check(name, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001 - test harness
        FAILURES.append(f"{name}: {exc}")
        print(f"FAIL {name}: {exc}")
    else:
        print(f"ok   {name}")


def expect_invalid(rec, where="t"):
    try:
        validate_calibration_record(rec, where)
    except CalibrationError:
        return
    raise AssertionError(f"record unexpectedly validated: {rec!r}")


def t_good():
    validate_calibration_record(dict(GOOD), "t")


def t_missing_field():
    for field in GOOD:
        rec = dict(GOOD)
        del rec[field]
        expect_invalid(rec)


def t_not_object():
    expect_invalid([])
    expect_invalid(None)


def t_bad_method():
    rec = dict(GOOD)
    rec["method"] = "hand measurement"
    expect_invalid(rec)


def t_bad_ref():
    rec = dict(GOOD)
    rec["ref_nodes"] = 1234
    expect_invalid(rec)
    rec = dict(GOOD)
    rec["ref_ms"] = 2000.0
    expect_invalid(rec)


def t_bad_runs():
    rec = dict(GOOD)
    rec["runner_runs_ms"] = []
    expect_invalid(rec)
    rec = dict(GOOD)
    rec["runner_runs_ms"] = [0.0, 1.0]
    expect_invalid(rec)


def t_median_inconsistent():
    rec = dict(GOOD)
    rec["runner_median_ms"] = 1800.0  # not the median of runner_runs_ms
    expect_invalid(rec)


def t_factor_inconsistent():
    rec = dict(GOOD)
    rec["factor_k"] = 2.0
    expect_invalid(rec)


def t_eqtc_inconsistent():
    rec = dict(GOOD)
    rec["equivalent_tc_minutes_per_40_moves"] = 15.0
    expect_invalid(rec)


def t_empty_source():
    rec = dict(GOOD)
    rec["source"] = "  "
    expect_invalid(rec)


def t_nonfinite_fields():
    """json.loads accepts NaN/Infinity and `abs(nan - x) > tol` is always False,
    so a non-finite numeric used to validate the whole record (review 2026-12-02)."""
    for field, value in (
        ("ref_ms", float("nan")),
        ("runner_median_ms", float("inf")),
        ("runner_median_ms", float("nan")),
        ("factor_k", float("nan")),
        ("equivalent_tc_minutes_per_40_moves", float("-inf")),
    ):
        rec = dict(GOOD)
        rec[field] = value
        expect_invalid(rec)
    rec = dict(GOOD)
    rec["runner_runs_ms"] = [1998.0, float("nan"), 1996.0]
    expect_invalid(rec)
    rec = dict(GOOD)
    rec["runner_median_ms"] = True  # bool is an int subclass; not a measurement
    expect_invalid(rec)
    rec = dict(GOOD)
    rec["factor_k"] = False
    expect_invalid(rec)
    # Review 2026-12-05: an integer beyond the float range (10**400) must fail
    # with the calibration error contract, not escape as an uncaught
    # OverflowError from math.isfinite.
    for field in ("ref_ms", "factor_k", "runner_median_ms",
                  "equivalent_tc_minutes_per_40_moves"):
        rec = dict(GOOD)
        rec[field] = 10**400
        expect_invalid(rec)
    rec = dict(GOOD)
    rec["runner_runs_ms"] = [1998.0, 10**400, 1996.0]
    expect_invalid(rec)


def t_load_missing_file():
    try:
        load_calibration_record("/nonexistent/calibration.json", "t")
    except CalibrationError:
        return
    raise AssertionError("missing file did not fail closed")


def t_pool_record_validates():
    pool = json.load(open(os.path.join(HERE, "..", "benches", "anchor-pool.json")))
    cal = pool["calibration"]
    rec = {
        "method": cal["method"],
        "ref_nodes": 3939338,
        "ref_ms": 2054.0,
        "runner_runs_ms": cal["runner_runs_ms"],
        "runner_median_ms": cal["runner_median_ms"],
        "factor_k": cal["factor_k"],
        "equivalent_tc_minutes_per_40_moves": cal["equivalent_tc_minutes_per_40_moves"],
        "source": cal["evidence"],
    }
    validate_calibration_record(rec, "pool")


# ---- integration: merge_batch_runs + verify_evidence fail closed / embed ----

def _game(i):
    pair = "AB" if i % 2 == 0 else "BA"
    white, black = ("flawless", "topple-0.1.1") if pair == "AB" else ("topple-0.1.1", "flawless")
    return {"schedule_index": i, "counted": True, "replay_of_schedule_index": None,
            "result": "1/2-1/2", "white": white, "black": black,
            "opening": f"op{i // 2}", "color_pair": pair, "reason": "adj."}


def _write_fixture(root, n_games=100):
    runs = os.path.join(root, "runs")
    os.makedirs(runs, exist_ok=True)
    games = [_game(i) for i in range(n_games)]
    gp = os.path.join(runs, "run-1", "games.jsonl")
    os.makedirs(os.path.dirname(gp))
    with open(gp, "w") as f:
        for g in games:
            f.write(json.dumps(g, sort_keys=True) + "\n")
    # A real run manifest carries the shard ids it aggregated (the canonical
    # merge proves schedule ownership from them). This fixture is one run holding
    # the whole schedule, so it claims every 2-game shard.
    shard_ids = [f"confirmatory-A-topple-0.1.1-{i}" for i in range(n_games // 2)]
    man = {"batch": "A", "anchor": "topple-0.1.1", "engine_sha256": "e" * 64,
           "anchor_sha256": "a" * 64, "opening_suite_sha256": "suite",
           "time_control": {"mode": "clock", "period_moves": 40, "period_seconds": 900.0},
           "n_attempts": n_games, "n_counted": n_games,
           "shard_ids": shard_ids, "n_shards": len(shard_ids),
           "hardware_cpu_model": ["AMD EPYC 9V74 80-Core Processor"],
           "merged_sha256": ve.sha256_file(gp)}
    with open(os.path.join(runs, "run-1", "manifest.json"), "w") as f:
        json.dump(man, f)
    clusters = n_games // 2
    with open(os.path.join(root, "suite.txt"), "w") as f:
        for i in range(clusters):
            f.write(f"op{i}|e2e4 e7e5\n")
    return runs


def t_merge_requires_calibration():
    root = tempfile.mkdtemp(prefix="caltest-")
    runs = _write_fixture(root)
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "merge_batch_runs.py"),
         "--runs-root", runs, "--out", os.path.join(root, "out"),
         "--expected-games", "100", "--suite", os.path.join(root, "suite.txt")],
        capture_output=True, text=True)
    if proc.returncode == 0:
        raise AssertionError("merge succeeded without --calibration (must fail closed)")
    if "--calibration" not in proc.stderr + proc.stdout:
        raise AssertionError("missing --calibration not named in the failure")


def t_merge_fails_closed_on_invalid_record():
    root = tempfile.mkdtemp(prefix="caltest-")
    runs = _write_fixture(root)
    bad = dict(GOOD)
    bad["factor_k"] = 9.0
    bad_path = os.path.join(root, "bad-cal.json")
    json.dump(bad, open(bad_path, "w"))
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "merge_batch_runs.py"),
         "--runs-root", runs, "--out", os.path.join(root, "out"),
         "--expected-games", "100", "--suite", os.path.join(root, "suite.txt"),
         "--calibration", bad_path],
        capture_output=True, text=True)
    if proc.returncode == 0:
        raise AssertionError("merge accepted an inconsistent calibration record")
    if "calibration record invalid" not in proc.stderr:
        raise AssertionError("invalid calibration failure message missing")


def t_merge_embeds_block():
    root = tempfile.mkdtemp(prefix="caltest-")
    runs = _write_fixture(root)
    cal_path = os.path.join(root, "cal.json")
    json.dump(GOOD, open(cal_path, "w"))
    out = os.path.join(root, "out")
    proc = subprocess.run(
        [sys.executable, os.path.join(HERE, "merge_batch_runs.py"),
         "--runs-root", runs, "--out", out,
         "--expected-games", "100", "--suite", os.path.join(root, "suite.txt"),
         "--calibration", cal_path],
        capture_output=True, text=True)
    if proc.returncode != 0:
        raise AssertionError(f"merge failed: {proc.stderr[-400:]}")
    man = json.load(open(os.path.join(out, "manifest.json")))
    validate_calibration_record(man.get("calibration"), "merged manifest")


def t_verify_fails_closed_without_block():
    sys.path.insert(0, HERE)
    import verify_evidence
    root = tempfile.mkdtemp(prefix="caltest-")
    runs = _write_fixture(root)
    cal_path = os.path.join(root, "cal.json")
    json.dump(GOOD, open(cal_path, "w"))
    out = os.path.join(root, "out")
    subprocess.run(
        [sys.executable, os.path.join(HERE, "merge_batch_runs.py"),
         "--runs-root", runs, "--out", out,
         "--expected-games", "100", "--suite", os.path.join(root, "suite.txt"),
         "--calibration", cal_path],
        capture_output=True, text=True, check=True)
    man = json.load(open(os.path.join(out, "manifest.json")))
    del man["calibration"]
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(man, f)
    try:
        verify_evidence.verify_merged_evidence(
            "t", os.path.join(out, "games.jsonl"), os.path.join(out, "manifest.json"),
            {"suite_sha256": "suite",
             "time_control": {"mode": "clock", "period_moves": 40, "period_seconds": 900.0}},
            "e" * 64, "a" * 64, 100, exact_games=100)
    except verify_evidence.EvidenceError as exc:
        if "calibration" not in str(exc):
            raise AssertionError(f"failure not about calibration: {exc}") from exc
        return
    raise AssertionError("verify accepted a manifest without a calibration block")


def t_registered_record_validates():
    # The committed registered record (f7d7c78) must itself satisfy the contract
    # and pin the recorded numbers (superset of d8ec56e's registered-record test).
    path = os.path.join(HERE, "..", "benches", "rating-calibration-record.json")
    rec = load_calibration_record(path, "registered")
    assert rec["ref_nodes"] == 3939338, rec["ref_nodes"]
    assert rec["ref_ms"] == 2054.0, rec["ref_ms"]
    assert rec["runner_median_ms"] == 1996.0, rec["runner_median_ms"]
    assert abs(rec["factor_k"] - 1.0291) < 1e-3, rec["factor_k"]
    assert abs(rec["equivalent_tc_minutes_per_40_moves"] - 14.5764) < 1e-3, rec["equivalent_tc_minutes_per_40_moves"]


def t_committed_manifests_validate():
    # Scope = exactly the manifests verify_all checks against the gate plan:
    # 7 canonical batch sets + the two registered null controls. Older control
    # dirs outside the plan are historical and untouched by the contract.
    root = os.path.join(HERE, "..", "benches", "evidence")
    expected = [
        os.path.join(root, "batchA", name) for name in
        ("topple-0.1.1", "wowl-1.3.7", "wyldchess-1.1")
    ] + [
        os.path.join(root, "batchB", name) for name in
        ("topple-0.1.1", "topple-0.2.1", "wowl-1.3.7", "wyldchess-1.1")
    ] + [
        os.path.join(root, "control", "flawless-self-e4"),
        os.path.join(root, "control", "topple-0.1.1-vs-topple-0.2.1"),
    ]
    for dirpath in expected:
        man = json.load(open(os.path.join(dirpath, "manifest.json")))
        validate_calibration_record(man.get("calibration"), dirpath)


for name, fn in [
    ("good_record_validates", t_good),
    ("missing_field_fails_closed", t_missing_field),
    ("non_object_fails_closed", t_not_object),
    ("wrong_method_fails_closed", t_bad_method),
    ("wrong_reference_fails_closed", t_bad_ref),
    ("bad_runs_fails_closed", t_bad_runs),
    ("median_inconsistent_fails_closed", t_median_inconsistent),
    ("factor_inconsistent_fails_closed", t_factor_inconsistent),
    ("eqtc_inconsistent_fails_closed", t_eqtc_inconsistent),
    ("empty_source_fails_closed", t_empty_source),
    ("nonfinite_and_bool_fields_fail_closed", t_nonfinite_fields),
    ("missing_file_fails_closed", t_load_missing_file),
    ("pool_block_validates", t_pool_record_validates),
    ("merge_requires_calibration", t_merge_requires_calibration),
    ("merge_rejects_invalid_record", t_merge_fails_closed_on_invalid_record),
    ("merge_embeds_validated_block", t_merge_embeds_block),
    ("verify_fails_closed_without_block", t_verify_fails_closed_without_block),
    ("registered_record_validates", t_registered_record_validates),
    ("committed_manifests_validate", t_committed_manifests_validate),
]:
    check(name, fn)

if FAILURES:
    print(f"\n{len(FAILURES)} FAILURES", file=sys.stderr)
    sys.exit(1)
print("\nall calibration-contract checks passed")
