#!/usr/bin/env python3
"""uci_tee.py — transparent UCI relay with engine telemetry capture.

Usage: python3 scripts/uci_tee.py --log FILE -- CMD [ARGS...]

Spawns CMD as a UCI engine and relays protocol traffic byte-for-byte:
stdin -> child stdin, child stdout -> stdout (line-parsed), child stderr is
inherited (the match harness harvests it). Every child stdout line starting
with 'info ' is ALSO appended to FILE as one compact JSON object per line
({"ts", "pid", "line"}), written with a single O_APPEND write so concurrent
engines can share one log without interleaved fragments.

This wrapper exists for DIAGNOSTIC studies only (e.g. serial-vs-parallel
validation). It never participates in evidence-generation runs: the match
harness is invoked unmodified, and telemetry goes to a side file, never into
games.jsonl / games.pgn / meta.json.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time


def _pump_stdin(child) -> None:
    try:
        for line in sys.stdin.buffer:
            child.stdin.write(line)
            child.stdin.flush()
    except (BrokenPipeError, OSError):
        pass
    try:
        child.stdin.close()
    except OSError:
        pass


def _pump_stdout(child, log_fd: int, pid: int) -> None:
    out = sys.stdout.buffer
    for line in child.stdout:
        out.write(line)
        out.flush()
        if line.startswith(b"info ") and b" nps " in line:
            rec = json.dumps({"ts": round(time.time(), 3), "pid": pid,
                              "line": line.decode("utf-8", "replace").rstrip("\n")})
            try:
                os.write(log_fd, (rec + "\n").encode("utf-8"))
            except OSError:
                pass  # telemetry must never kill a game


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", required=True, help="side-file for captured 'info ... nps' lines")
    ap.add_argument("cmd", nargs=argparse.REMAINDER, help="engine command after '--'")
    args = ap.parse_args()
    cmd = args.cmd
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        ap.error("missing engine command after '--'")

    log_fd = os.open(args.log, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o644)

    def _child_setup() -> None:  # pragma: no cover — runs in forked child
        # If this wrapper is killed (harness timeout paths kill the engine
        # process), the real engine must not survive as an orphan burning CPU:
        # kernel-kill it when the wrapper dies.
        try:
            import ctypes
            ctypes.CDLL(None).prctl(1, 9)  # PR_SET_PDEATHSIG = SIGKILL
        except Exception:
            pass

    # preexec_fn is POSIX-only (Windows raises ValueError); the setup is the
    # Linux PR_SET_PDEATHSIG guard, which has no Windows equivalent.
    popen_kwargs = {} if os.name == "nt" else {"preexec_fn": _child_setup}
    child = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=None,  # stderr inherited: harness harvests it
                             **popen_kwargs)
    t_in = threading.Thread(target=_pump_stdin, args=(child,), daemon=True)
    t_out = threading.Thread(target=_pump_stdout, args=(child, log_fd, child.pid), daemon=True)
    t_in.start()
    t_out.start()
    rc = child.wait()
    t_out.join(timeout=5)
    os.close(log_fd)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
