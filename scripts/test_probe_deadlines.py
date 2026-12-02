#!/usr/bin/env python3
"""Regression tests for the search-deadline calibration of the local probes.

Two false failures were found in the 2026-12-01 full local gate, both of the
same shape: a wall-clock deadline that was calibrated against an OLDER, much
cheaper engine, so a CORRECT engine was reported as broken.

1. `scripts/tt_bestmove_probe.py` used a 60 s per-position deadline whose
   comment claimed a depth-limited search "takes well under a second". After
   ENGINE-5 (`82db83f`) landed the bounded quiet-queen-threat quiescence
   layer, the depth-6 tree on random middlegame positions grew from ~65k nodes
   to tens of millions. Measured worst cases on the reference host: 73.0 s
   (seed 41, Hash 1 MB) and 98.9 s (seed 43, Hash 64 MB). The probe reported
   "NO RESPONSE" and exited 1 on a correct engine.

2. `tests/protocol_regressions.rs` used a fixed 60 s deadline for its
   `bestmove` waits. The same depth-6 mate search takes ~7.7 s in a release
   build and ~79 s in a DEBUG build (the debug build keeps overflow checks on
   and is ~10x slower), so the debug-profile run failed a correct engine.

The property under test is NOT "the deadline is big" — a bigger deadline that
silently accepts a hung engine would be a regression in the opposite
direction. It is:

  * every probe deadline is BOUNDED (a hung engine must still fail the
    probe, not hang the gate forever), and
  * every probe deadline is at least the SLOWEST search the probe can
    actually issue, so a correct engine is never reported as broken.

The slowest-search bound is checked structurally (the deadline constant must
exceed the recorded measured worst case) rather than by re-running the search,
so the test stays fast and deterministic.
"""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Measured on the reference host (2026-12-01, release build, rustc 1.99.0,
# LTO). These are the SLOWEST per-position searches each probe can issue, not
# averages: the probe must survive its own worst position.
TT_BESTMOVE_WORST_S = {
    # scripts/tt_bestmove_probe.py 400 6 41 1
    (41, 1): 73.0,
    # scripts/tt_bestmove_probe.py 400 6 43 64
    (43, 64): 98.9,
}

# The measured worst case for the depth-6 mate search that the Rust protocol
# regressions drive, in a DEBUG build (release is ~7.7 s on the same host).
RUST_DEBUG_WORST_S = 79.0

failures: list[str] = []
checks = 0


def check(cond: bool, msg: str) -> None:
    global checks
    checks += 1
    if not cond:
        failures.append(msg)


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def numeric_const(text: str, name: str) -> float | None:
    m = re.search(rf"^{re.escape(name)}\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*$", text, re.M)
    return float(m.group(1)) if m else None


def except_handler_body(text: str, header_re: str) -> str | None:
    """Return the body of the first `except` block whose header matches.

    The body is bounded by INDENTATION, not by a regex over "all following
    indented lines". That distinction matters: in the probe the `except`
    handler sits inside a `try` inside a `for`, and the statements that follow
    the handler in the same loop body are indented at the SAME level as the
    handler's own body. A naive "all more-indented lines" capture therefore
    runs on past the end of the handler and swallows the sibling
    illegal-move branch, whose `failures += 1` would then satisfy a check
    meant for the timeout branch.

    The handler body is exactly the run of lines that follow the header and
    are indented STRICTLY DEEPER than the header line; the first line that
    dedents to the header's level (or shallower) ends the block.
    """
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if not re.search(header_re, line):
            continue
        header_indent = len(line) - len(line.lstrip())
        body: list[str] = []
        for nxt in lines[i + 1 :]:
            if not nxt.strip():
                body.append(nxt)
                continue
            indent = len(nxt) - len(nxt.lstrip())
            if indent <= header_indent:
                break
            body.append(nxt)
        return "\n".join(body)
    return None


# ---------------------------------------------------------------- tt_bestmove
probe = read("scripts/tt_bestmove_probe.py")
search_s = numeric_const(probe, "SEARCH_S")
check(search_s is not None, "tt_bestmove_probe.py: SEARCH_S constant not found")
if search_s is not None:
    check(
        search_s > max(TT_BESTMOVE_WORST_S.values()),
        f"tt_bestmove_probe.py: SEARCH_S={search_s}s does not cover the measured "
        f"worst per-position search ({max(TT_BESTMOVE_WORST_S.values())}s) — a "
        f"correct engine would be reported as hung",
    )
    # A deadline that is effectively unbounded would turn a hung engine into a
    # hung gate. Bound it generously but finitely.
    check(
        search_s <= 3600.0,
        f"tt_bestmove_probe.py: SEARCH_S={search_s}s is unbounded enough that a hung "
        f"engine would stall the gate rather than fail it",
    )
    # The timeout must still be a timeout: the probe has to fail closed.
    check(
        "read_until(\"bestmove\", SEARCH_S)" in probe,
        "tt_bestmove_probe.py: the per-position deadline is no longer applied to the "
        "bestmove wait — a hung engine would not fail the probe",
    )
    check(
        "NO RESPONSE" in probe,
        "tt_bestmove_probe.py: the timeout no longer reports a failure — a hung "
        "engine would be silently skipped",
    )
    # The fail-closed property must be asserted ON THE TIMEOUT BRANCH itself.
    # A file-wide search for `failures += 1` is satisfied by the illegal-move
    # and PV-mismatch branches too, so a mutation that deletes the increment
    # from the timeout handler would still pass this suite — the probe would
    # print "NO RESPONSE" and then exit 0, i.e. fail OPEN on a hung engine.
    # Require the increment to live inside the handler that catches the
    # search deadline.
    handler_body = except_handler_body(
        probe, r"except\s*\(\s*TimeoutError\s*,\s*RuntimeError\s*\)\s*as\s+\w+\s*:"
    )
    check(
        handler_body is not None,
        "tt_bestmove_probe.py: the per-position timeout handler that catches "
        "TimeoutError/RuntimeError is missing — a hung engine would no longer "
        "be caught at all",
    )
    if handler_body is not None:
        check(
            re.search(r"failures\s*\+=\s*1", handler_body) is not None,
            "tt_bestmove_probe.py: the TIMEOUT branch no longer increments "
            "failures — a hung engine would be reported but not counted, so "
            "the probe would exit 0 (fail OPEN)",
        )
        check(
            "NO RESPONSE" in handler_body,
            "tt_bestmove_probe.py: the TIMEOUT branch no longer reports the "
            "timeout — the failure would be silent",
        )
    check(
        "sys.exit(1 if failures or rc != 0 else 0)" in probe,
        "tt_bestmove_probe.py: the probe no longer exits non-zero on failure",
    )

# The measured worst cases must be recorded next to the constant, so the next
# person to retune the engine can see why the deadline is what it is.
for (seed, hash_mb), worst in TT_BESTMOVE_WORST_S.items():
    check(
        f"{worst}" in probe,
        f"tt_bestmove_probe.py: the measured worst case {worst}s (seed {seed}, "
        f"Hash {hash_mb} MB) is not recorded beside the deadline",
    )

# --------------------------------------------------------------- Rust protocol
rust = read("tests/protocol_regressions.rs")
check(
    "fn search_budget(" in rust,
    "tests/protocol_regressions.rs: no profile-scaled search_budget() helper — the "
    "debug build will again fail a correct engine on the depth-6 mate searches",
)
check(
    "cfg!(debug_assertions)" in rust,
    "tests/protocol_regressions.rs: search_budget() does not scale with the build "
    "profile",
)
check(
    "search_budget(Duration::from_secs(" in rust,
    "tests/protocol_regressions.rs: search_budget() is defined but never applied to a "
    "bestmove wait",
)
# Every `bestmove` wait must go through the scaled helper; a raw
# `Duration::from_secs(...)` there is the exact bug that failed the gate.
raw_waits = [
    m.group(0)
    for m in re.finditer(r'read_until\(\s*"bestmove"\s*,[^;]*?\);', rust)
    if "search_budget(" not in m.group(0)
]
check(
    not raw_waits,
    "tests/protocol_regressions.rs: some bestmove waits still use an unscaled "
    f"deadline: {raw_waits[:3]}",
)
check(
    str(int(RUST_DEBUG_WORST_S)) in rust or f"{RUST_DEBUG_WORST_S}" in rust,
    "tests/protocol_regressions.rs: the measured debug worst case is not recorded "
    "beside the budget helper",
)

if failures:
    print(f"FAIL: {len(failures)} of {checks} checks failed")
    for f in failures:
        print(f"  - {f}")
    sys.exit(1)
print(f"{checks} checks passed, 0 failed")
