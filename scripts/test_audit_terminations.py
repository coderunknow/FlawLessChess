#!/usr/bin/env python3
"""Checks for scripts/audit_terminations.py.

The audit must catch the errors it claims to catch. Each case here is a real
way a record can lie about how a game ended, and the audit is run on a
temporary file holding exactly that lie.
"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import audit_terminations as audit  # noqa: E402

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


def run(records):
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "games.jsonl"
        with open(path, "w", encoding="utf-8") as fh:
            for rec in records:
                fh.write(json.dumps(rec) + "\n")
        counts, problems = audit.audit_file(str(path))
    return counts, problems


# Fool's mate: 1.f3 e5 2.g4 Qh4# -- BLACK delivers the mate, so the recorded
# result is 0-1 and the final position is white to move. (Getting this backwards
# in the fixture is exactly the mistake the audit exists to catch.)
FOOLS_MATE = ["f2f3", "e7e5", "g2g4", "d8h4"]
FOOLS_MATE_RESULT = "0-1"


def mate_record(**over):
    rec = {"counted": True, "reason": "checkmate", "result": FOOLS_MATE_RESULT,
           "moves": FOOLS_MATE, "clock_ms_at_end": {"w": 1000, "b": 1000}}
    rec.update(over)
    return rec


def flag_record(**over):
    rec = {"counted": True, "reason": "flag", "result": "1-0",
           "moves": [], "clock_ms_at_end": {"w": 2065, "b": -1}}
    rec.update(over)
    return rec


# ---------------------------------------------------------------------------
# 1. Honest records pass.
# ---------------------------------------------------------------------------
_, problems = run([mate_record()])
check(problems == [], "a truthful checkmate record passes")

_, problems = run([flag_record()])
check(problems == [], "a truthful flag record passes (loser at -1 ms)")

_, problems = run([flag_record(clock_ms_at_end={"w": 8, "b": 0})])
check(problems == [], "a flag is accepted when the loser sits at exactly 0 ms")

_, problems = run([{"counted": False, "reason": "checkmate", "result": "1-0",
                    "moves": ["not-a-move"]}])
check(problems == [], "uncounted records are skipped, not audited")

# ---------------------------------------------------------------------------
# 2. A wrong termination reason is caught.
# ---------------------------------------------------------------------------
_, problems = run([mate_record(reason="stalemate", result="1/2-1/2")])
check(any("stalemate" in p and "checkmate" in p for p in problems),
      "a mate recorded as a stalemate is caught")

# ---------------------------------------------------------------------------
# 3. A wrong result is caught.
# ---------------------------------------------------------------------------
_, problems = run([mate_record(result="1-0")])
check(any("checkmate recorded" in p for p in problems),
      "a mate awarded to the wrong side is caught")

_, problems = run([mate_record(result="1/2-1/2")])
check(any("checkmate recorded" in p for p in problems),
      "a mate recorded as a draw is caught")

# ---------------------------------------------------------------------------
# 4. A flag whose loser still had time is caught (the inverted-clock error).
# ---------------------------------------------------------------------------
_, problems = run([flag_record(clock_ms_at_end={"w": -1, "b": 2065})])
check(any("lost on time with 2065 ms left" in p for p in problems),
      "a flag against a side that still had time is caught")

_, problems = run([flag_record(clock_ms_at_end={"w": -1, "b": -1})])
check(any("won on time with -1 ms" in p for p in problems),
      "a flag where both sides are out of time is caught")

_, problems = run([flag_record(result="1/2-1/2")])
check(any("flag recorded as" in p for p in problems),
      "a draw recorded on a flag is caught")

_, problems = run([flag_record(clock_ms_at_end={"w": 100})])
check(any("no clock for both sides" in p for p in problems),
      "a flag record missing a side's clock is caught")

# ---------------------------------------------------------------------------
# 5. Illegal moves are a finding, not a crash.
# ---------------------------------------------------------------------------
_, problems = run([mate_record(moves=["e2e5"])])
check(any("illegal move" in p for p in problems),
      "an illegal move fails the audit instead of raising")

# ---------------------------------------------------------------------------
# 6. The committed evidence passes this audit.
# ---------------------------------------------------------------------------
result = audit.main(["--root", str(ROOT / "benches/evidence"), "--quiet"])
check(result == 0, "the committed evidence passes the termination audit")

print(f"\n{PASS} checks passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
