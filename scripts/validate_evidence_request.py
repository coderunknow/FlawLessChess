#!/usr/bin/env python3
"""Validate benches/evidence-request.json (the evidence-bridge dispatch marker).

The bridge workflow runs this validator as a fail-closed preflight BEFORE its
collection logic, so a malformed marker is rejected with an explicit reason
(annotations on the runner, exit code locally) instead of a mid-loop KeyError.
The companion suite scripts/test_evidence_request.py feeds adversarial markers
to this validator and pins the committed marker's validity.

Checks (all fail-closed):
  * top-level shape: schema == 1, integer revision >= 1, list `runs`
  * every run entry carries the exact key set the bridge reads
  * shard_indices: non-empty list of unique sorted ints within 0..shard_count
  * tc_moves positive int; tc_seconds positive number
  * engine_sha256 / opening_suite_sha256: 64 lowercase hex
  * white/black engine slots: 'flawless' or a key of benches/anchor-pool.json
  * evidence_out (if present) under benches/evidence/
  * run_id: positive int

Exit 0 = valid; exit 1 with a printed reason otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

REQUIRED_KEYS = (
    "run_id", "purpose", "batch", "anchor_id", "white_engine",
    "black_engine", "engine_sha256", "opening_suite_sha256",
    "tc_moves", "tc_seconds", "shard_indices",
)
HEX64 = re.compile(r"[0-9a-f]{64}")
ALLOWED_PURPOSES = {
    "pilot", "control", "screening", "screening-2", "screening-3", "confirmatory",
}
ALLOWED_BATCHES = {"A", "B", "CTRL"}


class Invalid(Exception):
    pass


EVIDENCE_ROOT = "benches/evidence"


def evidence_out_is_contained(out: object) -> bool:
    """True only for a relative path that stays under benches/evidence/ after normalisation.

    A bare prefix test is not enough: "benches/evidence/../../.github/workflows" starts with the
    prefix yet resolves outside the evidence tree (CodeRabbit, evidence-bridge.yml L236-237).
    Absolute paths, backslashes and empty or dot segments are rejected outright.
    """
    if not isinstance(out, str) or not out or "\\" in out or out.startswith("/"):
        return False
    segments = out.split("/")
    if any(seg in ("", ".", "..") for seg in segments):
        return False
    return segments[0] == "benches" and out.startswith(EVIDENCE_ROOT + "/") and len(segments) > 2


def validate(req: dict, pool_keys: set[str]) -> list[str]:
    """Return a list of human-readable problems; empty list = valid."""
    problems: list[str] = []
    if req.get("schema") != 1:
        problems.append("schema must be 1")
        return problems
    rev = req.get("revision")
    if not isinstance(rev, int) or isinstance(rev, bool) or rev < 1:
        problems.append(f"revision must be a positive int, got {rev!r}")
    runs = req.get("runs")
    if not isinstance(runs, list):
        problems.append(f"runs must be a list, got {type(runs).__name__}")
        return problems
    seen_run_ids: set[str] = set()
    for idx, ent in enumerate(runs):
        tag = f"runs[{idx}]"
        if not isinstance(ent, dict):
            problems.append(f"{tag}: entry must be an object")
            continue
        missing = [k for k in REQUIRED_KEYS if k not in ent]
        if missing:
            problems.append(f"{tag}: missing required keys {missing} (present: {sorted(ent)})")
            continue
        run_id = ent["run_id"]
        if not isinstance(run_id, int) or isinstance(run_id, bool) or run_id <= 0:
            problems.append(f"{tag}: run_id must be a positive int, got {run_id!r}")
        else:
            if str(run_id) in seen_run_ids:
                problems.append(f"{tag}: duplicate run_id {run_id}")
            seen_run_ids.add(str(run_id))
        if ent["purpose"] not in ALLOWED_PURPOSES:
            problems.append(f"{tag}: bad purpose {ent['purpose']!r}")
        if ent["batch"] not in ALLOWED_BATCHES:
            problems.append(f"{tag}: bad batch {ent['batch']!r}")
        anchor = ent["anchor_id"]
        if not isinstance(anchor, str) or not re.fullmatch(r"[a-z0-9._-]+", anchor):
            problems.append(f"{tag}: bad anchor_id {anchor!r}")
        for slot in ("white_engine", "black_engine"):
            v = ent[slot]
            if v != "flawless" and v not in pool_keys:
                problems.append(f"{tag}: {slot}={v!r} must be 'flawless' or a pool key")
        for sha_field in ("engine_sha256", "opening_suite_sha256"):
            v = ent[sha_field]
            if not isinstance(v, str) or not HEX64.fullmatch(v):
                problems.append(f"{tag}: {sha_field} must be 64 lowercase hex, got {v!r}")
        tm = ent["tc_moves"]
        if not isinstance(tm, int) or isinstance(tm, bool) or tm <= 0:
            problems.append(f"{tag}: tc_moves must be a positive int, got {tm!r}")
        ts = ent["tc_seconds"]
        if isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0:
            problems.append(f"{tag}: tc_seconds must be a positive number, got {ts!r}")
        count = ent.get("shard_count")
        indices = ent["shard_indices"]
        if not isinstance(indices, list) or not indices \
                or not all(isinstance(i, int) and not isinstance(i, bool) for i in indices):
            problems.append(f"{tag}: shard_indices must be a non-empty list of ints")
        elif len(set(indices)) != len(indices) or indices != sorted(indices):
            problems.append(f"{tag}: shard_indices must be unique and sorted")
        elif isinstance(count, int) and not isinstance(count, bool):
            if count <= 0:
                problems.append(f"{tag}: shard_count must be positive, got {count}")
            elif any(i < 0 or i >= count for i in indices):
                problems.append(f"{tag}: shard_indices out of range 0..{count - 1}")
        else:
            problems.append(f"{tag}: shard_count must be a positive int, got {count!r}")
        if "evidence_out" in ent:
            out = ent["evidence_out"]
            if not evidence_out_is_contained(out):
                problems.append(f"{tag}: evidence_out must live under benches/evidence/: {out!r}")
        elif "evidence_purpose" not in ent:
            problems.append(f"{tag}: needs evidence_out or evidence_purpose")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--request", default="benches/evidence-request.json")
    ap.add_argument("--pool", default="benches/anchor-pool.json")
    args = ap.parse_args()
    try:
        req = json.load(open(args.request))
    except (OSError, ValueError) as exc:
        print(f"evidence-request invalid: unreadable marker: {exc}")
        return 1
    try:
        pool = json.load(open(args.pool))
        pool_keys = {e.get("key") for e in pool.get("engines", [])}
    except (OSError, ValueError) as exc:
        print(f"evidence-request invalid: unreadable anchor pool: {exc}")
        return 1
    problems = validate(req, pool_keys)
    if problems:
        print(f"evidence-request invalid ({len(problems)} problem(s)):")
        for p in problems:
            print(f"  - {p}")
        return 1
    print(f"evidence-request valid: revision {req['revision']}, {len(req['runs'])} run(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
