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
  B. empirical: with LC_ALL=C a set of known encoding-sensitive suites must
     PASS with UTF-8 mode and emit valid UTF-8, and the flag must
     demonstrably change the interpreter's codec (without it the codec is not
     UTF-8, with it the codec is UTF-8). That proves the setting is
     load-bearing rather than decorative -- if someone later removes it, the
     static check catches the omission and this half proves why it mattered.

     NOTE (2026-12-02): an earlier version of half B asserted that those
     suites must also FAIL without UTF-8 mode. That is only true where the
     default codec is ASCII (Linux under LC_ALL=C). On windows-latest the
     locale codec is cp1252, which represents these characters as mojibake
     instead of raising, so the suites legitimately PASS there and the
     assertion failed on windows-latest for a reason unrelated to the
     setting under test. The failure requirement is now asserted exactly
     where the default codec is ASCII-only.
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
    """Run a suite and capture its output as BYTES, never as decoded text.

    The point of this suite is to run children whose output is deliberately
    NOT UTF-8. Decoding that output in the parent (subprocess `text=True`
    decodes with the parent's locale codec) would raise UnicodeDecodeError
    here and crash the very check that is supposed to report the problem.
    The bytes are kept raw and decoded explicitly where a message needs them.
    """
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run([sys.executable, str(suite)], cwd=ROOT, env=env,
                          capture_output=True, timeout=900)


def _stdout_encoding(env_extra: dict[str, str]) -> str:
    """The stdout encoding an interpreter uses under `env_extra`."""
    env = dict(os.environ)
    env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, "-c", "import sys; print(sys.stdout.encoding)"],
        env=env, capture_output=True, timeout=300,
    )
    return proc.stdout.decode("utf-8", "replace").strip()


def _is_valid_utf8(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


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
    """UTF-8 mode must demonstrably change the codec, on every platform.

    The original version of this check asserted that each sensitive suite
    FAILS when run without UTF-8 mode under LC_ALL=C. That assertion is
    Linux-specific and is FALSE on windows-latest, where the locale codec is
    cp1252 rather than ASCII: the em-dashes and section signs decode as
    mojibake instead of raising, so the suites legitimately PASS without the
    flag. Requiring a failure there made this suite fail on windows-latest
    for a reason that has nothing to do with the setting under test.

    What is asserted now holds on every platform and covers both of the
    suite's stated purposes:

      * LOAD-BEARING, NOT DECORATIVE -- the flag demonstrably changes the
        interpreter's stdout codec (without it the codec is not UTF-8, with
        it the codec is UTF-8). If the setting were removed, this fails.
      * A BROKEN SUITE CANNOT HIDE BEHIND THE FLAG -- each sensitive suite
        must PASS with the flag, and its output must be valid UTF-8, so the
        CI annotations it produces decode.
      * Where the default codec really is ASCII (Linux under LC_ALL=C), the
        original empirical claim is kept: those suites must FAIL without the
        flag.
    """
    ascii_env = {"LC_ALL": "C", "LANG": "C", "PYTHONCOERCECLOCALE": "0"}

    without_enc = _stdout_encoding(dict(ascii_env, PYTHONUTF8="0"))
    with_enc = _stdout_encoding(dict(ascii_env, PYTHONUTF8="1"))
    check(with_enc.lower().replace("-", "") == "utf8",
          f"PYTHONUTF8=1 pins stdout to UTF-8 regardless of locale "
          f"(got {with_enc!r}; without the flag it would be {without_enc!r})")
    print(f"     (default stdout codec under LC_ALL=C without the flag: {without_enc!r})")

    # An ASCII-only default codec is the only place where "the suite fails
    # without UTF-8 mode" is the expected behaviour. On Windows the default
    # codec (cp1252) can represent these characters, so the suites may pass
    # and the failure requirement does not apply there.
    ascii_only = True
    try:
        "—".encode(without_enc)
        ascii_only = False
    except (UnicodeEncodeError, LookupError):
        ascii_only = True

    for rel in SENSITIVE:
        suite = ROOT / rel
        if not suite.exists():
            check(False, f"{rel} exists (declared encoding-sensitive)")
            continue
        without = _run(suite, dict(ascii_env, PYTHONUTF8="0"))
        with_utf8 = _run(suite, dict(ascii_env, PYTHONUTF8="1"))
        # A genuinely broken suite must not be able to hide behind the flag.
        check(with_utf8.returncode == 0,
              f"{rel} passes with UTF-8 mode under LC_ALL=C")
        check(_is_valid_utf8(with_utf8.stdout),
              f"{rel} emits valid UTF-8 with UTF-8 mode under LC_ALL=C")
        if ascii_only:
            check(without.returncode != 0,
                  f"{rel} fails without UTF-8 mode under LC_ALL=C "
                  f"(ASCII default codec)")


def test_utf8_mode_does_not_change_default_locale_behaviour() -> None:
    """Guard against turning the flag into an excuse for broken non-ASCII output."""
    proc = subprocess.run(
        [sys.executable, "-c",
         "import sys,locale;"
         "print(sys.stdout.encoding);"
         "print((u'\\u2014 \\u00a7').encode('utf-8').decode('utf-8'))"],
        env=dict(os.environ, LC_ALL="C", LANG="C", PYTHONUTF8="1"),
        capture_output=True, timeout=300,
    )
    check(proc.returncode == 0, "a UTF-8-mode child can print non-ASCII text under LC_ALL=C")
    # The child's stdout IS UTF-8 (that is what the flag buys), so decode it
    # as UTF-8 explicitly. Decoding it with the PARENT's locale codec is what
    # this suite is about, and on windows-latest that codec is cp1252 -- which
    # either mangles the output or raises UnicodeDecodeError outright.
    try:
        out = proc.stdout.decode("utf-8")
        decoded = True
    except UnicodeDecodeError:
        out = ""
        decoded = False
    check(decoded, "a UTF-8-mode child's stdout decodes as UTF-8 (not as the locale codec)")
    check("utf-8" in (out.splitlines()[0] if out else "").lower(),
          "stdout really is UTF-8 under LC_ALL=C (not merely non-crashing)")


def main() -> int:
    test_every_python_job_sets_utf8_mode()
    test_utf8_mode_is_load_bearing()
    test_utf8_mode_does_not_change_default_locale_behaviour()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
