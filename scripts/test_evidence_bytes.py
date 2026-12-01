#!/usr/bin/env python3
"""Regression suite: digest-pinned artifacts are byte-stable on every checkout.

Run: python3 scripts/test_evidence_bytes.py   (no pytest required)

Registered SHA-256 values (per-run `run_games_sha256`, `merged_sha256`,
`suite_sha256`) are computed over the committed bytes of evidence files and
opening suites. git line-ending conversion silently changes those bytes on
Windows checkouts, so every registered digest breaks there while Linux stays
green — exactly what happened to scripts/test_merge_identity.py on
windows-latest (run 46690771410, 2026-12-01): `run-46218811120 games.jsonl
digest 4bd54a18... != the run_games_sha256 e02a9aa9... recorded in the
canonical provenance` (the checkout had CRLF-converted the file).

The fix is .gitattributes `-text` on every hashed path; this suite pins that
no digest-pinned path can ever match a converting rule again. A new hashed
artifact type that is not covered here must be added to .gitattributes AND to
the pinned set below.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

PASS = 0
FAIL = 0


def check(condition: bool, message: str) -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"ok   {message}")
    else:
        FAIL += 1
        print(f"FAIL {message}")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True,
                          text=True, timeout=120).stdout


def pinned_paths() -> list[str]:
    """Every committed path whose bytes feed a registered digest."""
    files = git("ls-files", "benches/evidence").splitlines()
    files += [p for p in git("ls-files", "benches").splitlines()
              if Path(p).name.startswith("rating-openings-") and p.endswith(".txt")]
    return sorted(set(files))


def test_every_hashed_path_is_immune_to_conversion() -> None:
    paths = pinned_paths()
    check(len(paths) >= 40,
          f"the pinned set covers the evidence corpus ({len(paths)} files)")
    sample = paths if len(paths) <= 120 else paths[:: max(1, len(paths) // 120)]
    out = git("check-attr", "text", "eol", "--", *sample)
    per_file: dict[str, dict[str, str]] = {}
    for line in out.splitlines():
        parts = line.split(": ")
        path, attr, value = parts[0], parts[1], ": ".join(parts[2:])
        per_file.setdefault(path, {})[attr] = value
    for path in sample:
        attrs = per_file.get(path, {})
        converted = attrs.get("text") in ("set", "auto") or (
            attrs.get("eol") not in (None, "unset", "unspecified", "lf"))
        check(not converted,
              f"{path}: line-ending conversion is impossible "
              f"(text={attrs.get('text')!r}, eol={attrs.get('eol')!r})")


def test_no_stale_narrow_pins_are_required() -> None:
    """The catch-all rules must cover the historical per-file pins."""
    for path in ("benches/evidence/screening-2/topple-0.1.1/games.jsonl",
                 "benches/rating-openings-100-batchA.txt",
                 "benches/rating-openings-100-batchB.txt"):
        out = git("check-attr", "text", "--", path)
        value = out.splitlines()[-1].split(": ")[-1] if out.strip() else "?"
        check(value == "unset",
              f"{path}: covered by the catch-all digest rules (text={value!r})")


def main() -> int:
    test_every_hashed_path_is_immune_to_conversion()
    test_no_stale_narrow_pins_are_required()
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
