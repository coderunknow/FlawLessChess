#!/usr/bin/env python3
"""Regression tests for scripts/null_control.py.

The null control is the audit's own interpretation rule made executable: a term's
measured effect is only meaningful against the PROFILE'S OWN RUN-TO-RUN SPREAD on an
unchanged engine. The control therefore plays ONE binary against ITSELF, in ONE
configuration, over the same openings and with the same seed as the screen it
calibrates.

The tool is checked here with the deterministic stub engine (the same one the
relative-benchmark suite uses), so the test needs neither a built engine nor a
tournament.

Run: python3 scripts/test_null_control.py   (needs python-chess; no pytest required)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import null_control  # noqa: E402  (import check: the module must load)
from test_relative_benchmark import mate_in_one_openings, write_stub_engine  # noqa: E402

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


def run_control(binary: Path, suite: Path, seed: int, out: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [
            sys.executable,
            str(HERE / "null_control.py"),
            "--binary", str(binary),
            "--opening-suite", str(suite),
            "--seed", str(seed),
            "--out", str(out),
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    return proc.returncode, (proc.stdout + proc.stderr)[-400:]


def test_the_null_control_measures_one_binary_against_itself() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        openings = mate_in_one_openings(1, 909)
        suite = tmp / "openings.txt"
        suite.write_text(
            f"{openings[0][0]}|{' '.join(openings[0][1])}\n", encoding="utf-8"
        )
        out = tmp / "control"
        code, tail = run_control(stub, suite, 4242, out)
        check(code == 0, f"the null control runs ({tail.strip()[-160:]})")
        summary = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        check(summary["valid"], "the control run is structurally valid")
        check(summary["validation_errors"] == [], "the control run has no validation errors")
        check(summary["games"] == 2, "one opening yields the AB/BA pair of the control")
        check(summary["profile"] == "null-control", "the summary is labelled as a control")
        check(summary["candidate_modules"] == "" and summary["baseline_modules"] == "",
              "the control plays the identical configuration on both sides")
        check(len(summary["binary_sha256"]) == 64,
              "the control records the digest of the binary it played")
        check(len(summary["opening_order_sha256"]) == 64,
              "the control records the digest of the seeded opening order")
        check((out / "openings.used.txt").is_file(), "the seeded opening order is saved")
        check((out / "match" / "games.jsonl").is_file(), "the raw games are saved")

        # A second run into the same directory must be refused: evidence is never
        # overwritten in place.
        code2, _tail2 = run_control(stub, suite, 4242, out)
        check(code2 != 0, "the control refuses to overwrite an existing evidence directory")


def test_the_control_pins_off_off_whatever_the_runner_inherits() -> None:
    """Both engines run the OFF/OFF configuration even if the runner exports module/ablation switches.

    The parent process carries FLAWLESS_MODULES and FLAWLESS_ABLATE; the stub engine logs what
    each engine process actually received. Every process must see the empty configuration.
    """
    saved = {k: os.environ.get(k) for k in ("FLAWLESS_MODULES", "FLAWLESS_ABLATE", "STUB_ENV_LOG")}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        openings = mate_in_one_openings(1, 911)
        suite = tmp / "openings.txt"
        suite.write_text(f"{openings[0][0]}|{' '.join(openings[0][1])}\n", encoding="utf-8")
        log = tmp / "engine-env.log"
        os.environ["FLAWLESS_MODULES"] = "king_attack,htn"
        os.environ["FLAWLESS_ABLATE"] = "space"
        os.environ["STUB_ENV_LOG"] = str(log)
        try:
            code, tail = run_control(stub, suite, 515, tmp / "control")
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        check(code == 0, f"the control completes under inherited switches ({tail.strip()[-120:]})")
        seen = {line.strip() for line in log.read_text(encoding="utf-8").splitlines() if line.strip()}
        check(seen == {"modules=|ablate="},
              f"both engine processes run the OFF/OFF configuration ({sorted(seen)})")
        summary = json.loads((tmp / "control" / "summary.json").read_text(encoding="utf-8"))
        check(
            summary["candidate_effective_modules"] == ["king_attack"]
            and summary["baseline_effective_modules"] == ["king_attack"],
            "the summary records the effective (shipped default) module configuration of both sides",
        )
        check(summary["candidate_flawless_ablate"] == "" and summary["baseline_flawless_ablate"] == "",
              "the summary records the empty ablation mask of both sides")


def test_an_unknown_module_term_is_refused() -> None:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        stub = write_stub_engine(tmp / "stub_engine.py")
        suite = tmp / "openings.txt"
        suite.write_text("", encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(HERE / "null_control.py"), "--binary", str(stub),
             "--opening-suite", str(suite), "--seed", "1", "--out", str(tmp / "c"),
             "--modules", "bogus"],
            capture_output=True, text=True, timeout=120,
        )
        check(proc.returncode != 0 and not (tmp / "c").exists(),
              "an unknown module term is refused before any directory is written")



def test_the_control_is_usable_as_a_library() -> None:
    check(hasattr(null_control, "main"), "the control exposes a main() entry point")
    check(callable(null_control.main), "the control's main() is callable")


def main() -> int:
    test_the_null_control_measures_one_binary_against_itself()
    test_the_control_pins_off_off_whatever_the_runner_inherits()
    test_an_unknown_module_term_is_refused()
    test_the_control_is_usable_as_a_library()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
