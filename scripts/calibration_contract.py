#!/usr/bin/env python3
"""calibration_contract.py — the runner-calibration record contract for gate evidence.

The registered calibration method lives in `benches/anchor-pool.json`
(`calibration`: Stockfish 10 bench vs the CCRL reference machine, i7-4770K:
3,939,338 nodes in 2,054 ms; frozen evidence anchor-verify.yml run 43597866181
job sf10-calibration). The pool's registered decision is that every batch set
plays the registered 40/15 wall-clock TC and the runner deviation from the
i7-4770K equivalence is *documented here and in batch manifests*, with the
null controls as the experimental validation of score transferability.

This module implements that documented contract for the evidence pipeline:

* every canonical batch/control manifest must carry a `calibration` block;
* the block must be self-consistent (median, factor_k, equivalent TC all
  recompute from the recorded numbers) and must reference the registered
  method and reference machine;
* `merge_batch_runs.py` fails closed without a valid record, and
  `verify_evidence.py` fails closed if a committed manifest's record is
  missing or invalid.

Nothing here invents acceptance thresholds: an out-of-family runner factor is
documented (and judged by the registered null controls), never silently
rejected or silently accepted — the pipeline only fails closed when the record
itself is missing, malformed, inconsistent, or off-method.
"""
from __future__ import annotations

import json

REQUIRED_FIELDS = (
    "method",
    "ref_nodes",
    "ref_ms",
    "runner_runs_ms",
    "runner_median_ms",
    "factor_k",
    "equivalent_tc_minutes_per_40_moves",
    "source",
)

# Registered reference machine (CCRL 40/15 list; anchor-pool.json calibration).
REF_NODES = 3939338
REF_MS = 2054.0


class CalibrationError(ValueError):
    pass


def _err(where: str, msg: str) -> CalibrationError:
    return CalibrationError(f"{where}: calibration record invalid — {msg}")


def validate_calibration_record(rec, where: str) -> None:
    """Fail closed unless `rec` is a complete, self-consistent calibration record."""
    if not isinstance(rec, dict):
        raise _err(where, f"calibration block must be an object, got {type(rec).__name__}")
    for field in REQUIRED_FIELDS:
        if field not in rec:
            raise _err(where, f"missing required field {field!r}")
    method = rec["method"]
    if not isinstance(method, str) or "Stockfish 10" not in method:
        raise _err(where, "method must reference the registered Stockfish 10 bench calibration")
    if rec["ref_nodes"] != REF_NODES:
        raise _err(where, f"ref_nodes {rec['ref_nodes']!r} != registered {REF_NODES}")
    if not isinstance(rec["ref_ms"], (int, float)) or abs(float(rec["ref_ms"]) - REF_MS) > 1e-6:
        raise _err(where, f"ref_ms {rec['ref_ms']!r} != registered {REF_MS}")
    runs = rec["runner_runs_ms"]
    if not isinstance(runs, list) or not runs or any(
        not isinstance(x, (int, float)) or x <= 0 for x in runs
    ):
        raise _err(where, f"runner_runs_ms must be a non-empty list of positive numbers, got {runs!r}")
    if not isinstance(rec["runner_median_ms"], (int, float)) or rec["runner_median_ms"] <= 0:
        raise _err(where, f"runner_median_ms must be positive, got {rec['runner_median_ms']!r}")
    ordered = sorted(float(x) for x in runs)
    recomputed_median = ordered[len(ordered) // 2]
    if abs(float(rec["runner_median_ms"]) - recomputed_median) > 0.51:
        raise _err(
            where,
            f"runner_median_ms {rec['runner_median_ms']} does not match the median of "
            f"runner_runs_ms ({recomputed_median})",
        )
    want_factor = round(REF_MS / float(rec["runner_median_ms"]), 4)
    if not isinstance(rec["factor_k"], (int, float)) or abs(float(rec["factor_k"]) - want_factor) > 1e-3:
        raise _err(
            where,
            f"factor_k {rec['factor_k']!r} != ref_ms/runner_median_ms ({want_factor})",
        )
    want_eq = round(15.0 / (REF_MS / float(rec["runner_median_ms"])), 4)
    got_eq = rec["equivalent_tc_minutes_per_40_moves"]
    if not isinstance(got_eq, (int, float)) or abs(float(got_eq) - want_eq) > 1e-3:
        raise _err(
            where,
            f"equivalent_tc_minutes_per_40_moves {got_eq!r} != 15/(ref_ms/runner_median_ms) ({want_eq})",
        )
    if not isinstance(rec["source"], str) or not rec["source"].strip():
        raise _err(where, "source must be a non-empty provenance string")


def load_calibration_record(path: str, where: str) -> dict:
    try:
        with open(path) as handle:
            rec = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise _err(where, f"cannot read calibration record {path}: {exc}") from exc
    validate_calibration_record(rec, where)
    return rec
