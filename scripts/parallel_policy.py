#!/usr/bin/env python3
"""Decide whether a shard job may play games in parallel (review P1, 2026-12-02).

The decision must not come from the code under test. The previous shard step
read `analysis.json` from the FROZEN-TARGET checkout, so a target commit could
carry its own record. This module is evaluated by the resolve job, from the
workflow's own checkout, and it is fail-closed:

* Confirmatory evidence is ALWAYS serial. That is the registered protocol, and
  the 2026-11-29 validation found the parallel NPS ratios too low to accept.
* The validation record is accepted only when its SHA-256 equals the digest
  pinned here. Editing the record without also changing this reviewed constant
  makes it inert.
* Anything missing, unreadable, malformed or not accepted means serial.

The output is written into the dispatch configuration, so the shard job never
reads the validation record itself.
"""
from __future__ import annotations

import hashlib
import json
import os

VALIDATION_RECORD = "benches/diagnostics/match-parallel-validation/run-46367948837/analysis.json"
# SHA-256 of the committed record (verdict_accept_parallel=false, 2026-11-29 study).
VALIDATION_RECORD_SHA256 = "ec379071313769542897795743033c91e4e6125c4a7c943badc7802f1a90fd55"
MAX_PARALLEL_GAMES = 4


def _deny(reason: str) -> dict:
    return {"allowed": False, "max_games": 1, "reason": reason}


def decide(purpose: str, *, record_path: str = VALIDATION_RECORD,
           expected_sha256: str = VALIDATION_RECORD_SHA256) -> dict:
    """Return {'allowed', 'max_games', 'reason'}.

    `allowed` is False unless every check passes. The shard job still caps the
    game count by its own vCPU budget (min(max_games, nproc)), and serial play
    is the result whenever the runner has fewer than two vCPUs.
    """
    if purpose == "confirmatory":
        return _deny("confirmatory evidence is always serial (registered protocol)")
    if not os.path.isfile(record_path):
        return _deny("validation record absent in this checkout; serial by default")
    with open(record_path, "rb") as handle:
        data = handle.read()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        return _deny("validation record SHA-256 does not match the pinned digest; serial")
    try:
        record = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return _deny("validation record is not valid JSON; serial")
    if not isinstance(record, dict) or record.get("verdict_accept_parallel") is not True:
        return _deny("validation verdict does not accept parallel games; serial")
    return {"allowed": True, "max_games": MAX_PARALLEL_GAMES,
            "reason": "pinned validation record accepts parallel games"}


def games_for_runner(decision: dict, nproc: int) -> int:
    """Concurrent games for a runner with `nproc` vCPUs (1 = serial)."""
    if not decision.get("allowed") or nproc < 2:
        return 1
    return max(1, min(int(decision.get("max_games", 1)), nproc))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--purpose", required=True)
    ap.add_argument("--nproc", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args()
    decision = decide(args.purpose)
    print(json.dumps({**decision, "games": games_for_runner(decision, args.nproc)}))
