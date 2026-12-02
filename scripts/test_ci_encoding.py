#!/usr/bin/env python3
"""Regression suite: the CI Python step must run in UTF-8 mode.

Run: python3 scripts/test_ci_encoding.py   (no pytest required)

Why this exists (2026-12-01). windows-latest CI failed twice in a row on
*decoding*, not on behaviour:

  * run 46688344157 (`a5038f5`, windows-latest): a suite failed on Windows
    while ubuntu-latest passed on the same commit;
  * the fixes that followed (`4eb0c6e`, `3437320`) are titled
    "read workflow text as utf-8 - locale decoding failed ... on windows-latest".

Two independent legacy-codec surfaces cause that:

  1. `open(path)` / `Path.read_text()` without `encoding=` uses the
     *locale* codec. On GitHub's Windows images that is cp1252, which cannot
     decode the UTF-8 em-dashes and section signs this repository writes
     everywhere ("\u2014", "\u00a7", "\u2026").
  2. stdout uses the *console* codec. Printing those same characters raises
     UnicodeEncodeError under a non-UTF-8 locale.

Both surfaces disappear in UTF-8 mode, which is why the fix is one job-level
`PYTHONUTF8: "1"` instead of hundreds of `encoding=` arguments that the next
new script will not remember to pass. It is also forward-looking: PEP 686
makes UTF-8 mode the default in Python 3.15, so UTF-8 mode is the encoding the
repository will get anyway -- this pins it now, on every OS, instead of
waiting for a locale-dependent failure.

The suite has two halves:

  A. static: every job in .github/workflows/ci.yml that runs a Python suite
     must set PYTHONUTF8=1 (job-level `env:` or an export in the same step);
  B. empirical: with LC_ALL=C (an ASCII locale, i.e. the worst case a runner
     can present) a set of known encoding-sensitive suites must FAIL without
     UTF-8 mode and PASS with it. That proves the setting is load-bearing
     rather than decorative -- if someone later removes it, the static check
     catches the omission and this half proves why it mattered.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CI = ROOT / ".github" / "workflows" / "ci.yml"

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


def parse_jobs(text: str) -> dict[str, dict]:
    """Split ci.yml into `jobs:` entries without a YAML dependency.

    The workflow is small and written in a strict 2-space style, so an
    indentation walk is enough and keeps this suite runnable where PyYAML is
    not installed (the encoding check must not itself depend on the harness
    install succeeding).
    """
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.rstrip() == "jobs:")
    except StopIteration:
        return {}
    jobs: dict[str, dict] = {}
    body: list[str] = []
    name: str | None = None
    for line in lines[start + 1:]:
        if line and not line.startswith(" "):
            break  # dedented out of `jobs:`
        if line.startswith("  ") and not line.startswith("   ") and line.strip().endswith(":"):
            if name is not None:
                jobs[name] = {"lines": body}
            name = line.strip()[:-1]
            body = []
        else:
            body.append(line)
    if name is not None:
        jobs[name] = {"lines": body}
    for job in jobs.values():
        job["text"] = "\n".join(job["lines"])
    return jobs


def runs_python_suite(job: dict) -> bool:
    return "scripts/test_" in job["text"]


def sets_utf8_mode(job: dict) -> bool:
    text = job["text"]
    return "PYTHONUTF8" in text and ('"1"' in text or "'1'" in text or "=1" in text)


def test_every_python_job_sets_utf8_mode() -> None:
    jobs = parse_jobs(CI.read_text(encoding="utf-8"))
    check(bool(jobs), f"ci.yml declares jobs (found {len(jobs)})")
    python_jobs = {name: job for name, job in jobs.items() if runs_python_suite(job)}
    check(bool(python_jobs),
          f"at least one job runs the Python suites (found {sorted(python_jobs)})")
    for name, job in sorted(python_jobs.items()):
        check(sets_utf8_mode(job),
              f"job `{name}` sets PYTHONUTF8=1 (legacy cp1252/ASCII codecs are not in play)")


def _run(suite: Path, env_extra: dict[str, str]) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run([sys.executable, str(suite)], cwd=ROOT, env=env,
                          capture_output=True, text=True, timeout=900)


# Suites that failed under LC_ALL=C before UTF-8 mode was set. They are the
# empirically sensitive ones: each reads a workflow/document with a
# non-ASCII character and/or prints one.
SENSITIVE = [
    "scripts/test_merge_batch_runs.py",
    "scripts/test_rating_estimator.py",
    "scripts/test_screen_gate.py",
    "scripts/test_match.py",
]


def test_utf8_mode_is_load_bearing() -> None:
    """Without UTF-8 mode these fail in an ASCII locale; with it they pass.

    The negative half is a POSIX-locale experiment: `LC_ALL=C` only creates an
    ASCII codec situation where the locale module drives the codec (Linux). On
    Windows the ANSI code page (cp1252) applies regardless of LC_ALL, so the
    suites do not fail there and the negative assertion cannot hold — the
    Windows side of the same defect class is covered instead by the static
    `PYTHONUTF8=1` check above and by the positive half here.
    """
    ascii_env = {"LC_ALL": "C", "LANG": "C", "PYTHONCOERCECLOCALE": "0"}
    posix_locale = os.name != "nt"
    for rel in SENSITIVE:
        suite = ROOT / rel
        if not suite.exists():
            check(False, f"{rel} exists (declared encoding-sensitive)")
            continue
        if posix_locale:
            without = _run(suite, dict(ascii_env, PYTHONUTF8="0"))
            check(without.returncode != 0,
                  f"{rel} fails without UTF-8 mode under LC_ALL=C "
                  f"(this is the windows-latest failure mode)")
        with_utf8 = _run(suite, dict(ascii_env, PYTHONUTF8="1"))
        # A genuinely broken suite must not be able to hide behind the flag.
        check(with_utf8.returncode == 0,
              f"{rel} passes with UTF-8 mode under LC_ALL=C")


def test_utf8_mode_does_not_change_default_locale_behaviour() -> None:
    """Guard against turning the flag into an excuse for broken non-ASCII output."""
    proc = subprocess.run(
        [sys.executable, "-c",
         "import sys,locale;"
         "print(sys.stdout.encoding);"
         "print((u'\\u2014 \\u00a7').encode('utf-8').decode('utf-8'))"],
        env=dict(os.environ, LC_ALL="C", LANG="C", PYTHONUTF8="1"),
        capture_output=True, text=True, timeout=300,
    )
    check(proc.returncode == 0, "a UTF-8-mode child can print non-ASCII text under LC_ALL=C")
    check("utf-8" in (proc.stdout.splitlines()[0] if proc.stdout else "").lower(),
          "stdout really is UTF-8 under LC_ALL=C (not merely non-crashing)")


def main() -> int:
    test_every_python_job_sets_utf8_mode()
    test_utf8_mode_is_load_bearing()
    test_utf8_mode_does_not_change_default_locale_behaviour()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
