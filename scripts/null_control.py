#!/usr/bin/env python3
"""The NULL control for a paired same-commit screen: the SAME binary on BOTH sides.

The audit's own interpretation rule (docs/ABLATIONS.md, "Measuring a term") is that a
term's measured effect is only meaningful when it is large compared with the PROFILE'S
OWN RUN-TO-RUN SPREAD ON AN UNCHANGED ENGINE. The paired screen therefore needs a
control: the identical binary, the identical configuration, the identical openings and
the identical seed, played against itself. The score of that null run is the noise
floor the measured effect has to beat.

`scripts/relative_benchmark.py` REFUSES two identical module masks in the same-commit
mode (identical masks would measure nothing) — a screening run must differ. The
control is not a screening run, so it drives `scripts/match.py` directly and summarises
the result with the same estimator the screen uses.

Usage:
    null_control.py --binary PATH --opening-suite PATH --seed N --out DIR
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import relative_benchmark as rb  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", required=True)
    parser.add_argument("--opening-suite", action="append", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--modules", default="", help="module mask handed to BOTH engines")
    args = parser.parse_args()

    out = Path(args.out).resolve()
    if out.exists():
        raise SystemExit(f"refusing to overwrite an existing control directory: {out}")
    out.mkdir(parents=True)

    suite_paths = [Path(p).resolve() for p in args.opening_suite]
    openings = rb.load_opening_suites(suite_paths)
    ordered = rb.shuffled_openings(openings, args.seed)
    used = out / "openings.used.txt"
    rb.write_openings(used, ordered, args.seed)

    binary = Path(args.binary).resolve()
    match_out = out / "match"
    cmd = [
        sys.executable,
        str(HERE / "match.py"),
        "--white-cmd", rb.engine_command(binary),
        "--white-name", rb.CANDIDATE_NAME,
        "--black-cmd", rb.engine_command(binary),
        "--black-name", rb.BASELINE_NAME,
        "--white-artifact", str(binary),
        "--black-artifact", str(binary),
        "--openings", str(used),
        "--out", str(match_out),
        "--movetime", str(rb.MOVETIME_MS),
        "--hash", str(rb.HASH_MB),
        "--threads", "1",
        "--repetitions", "1",
        "--max-moves", "300",
        "--max-errors-per-side", "1",
        "--max-replays-per-game", "0",
        "--batch-id", f"null-control-seed-{args.seed}",
    ]
    if args.modules:
        cmd += ["--white-env", f"FLAWLESS_MODULES={args.modules}",
                "--black-env", f"FLAWLESS_MODULES={args.modules}"]
    started = time.monotonic()
    completed = subprocess.run(cmd, cwd=ROOT, check=False)
    elapsed = time.monotonic() - started

    games_path = match_out / "games.jsonl"
    records = rb.load_jsonl([games_path]) if games_path.is_file() else []
    bootstrap_seed = args.seed ^ 0x5EED2026
    summary = rb.summarize_records(records, [name for name, _moves in ordered], bootstrap_seed)
    summary["profile"] = "null-control"
    summary["seed"] = args.seed
    summary["candidate_modules"] = args.modules
    summary["baseline_modules"] = args.modules
    summary["elapsed_seconds"] = round(elapsed, 3)
    summary["match_exit_code"] = completed.returncode
    summary["binary_sha256"] = rb.sha256_file(binary)
    summary["binary_path"] = str(binary)
    summary["opening_order_sha256"] = rb.sha256_file(used)
    rb.write_json(out / "summary.json", summary)
    rb.print_summary(summary)
    return 0 if completed.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
