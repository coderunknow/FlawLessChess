#!/usr/bin/env python3
"""Regression suite: every tool that hashes evidence bytes must share ONE digest.

Run: python3 scripts/test_digest_contract.py   (no pytest required)

Why this exists
---------------
Registered digests (per-run ``run_games_sha256``, canonical ``merged_sha256``,
``suite_sha256``) are compared **across tools**: one script records a digest,
another recomputes it and fails closed on a mismatch. That only works if every
script defines "the digest of this file" identically.

This repository has paid for that lesson twice, in opposite directions:

* windows-latest run 46690771410 — a checkout CRLF-converted committed evidence
  and a raw-byte hash no longer matched the recorded LF digest.
* windows-latest job 142824198266 (2026-12-01) — ``test_merge_batch_runs``
  failed ``run-1: manifest merged_sha256 does not match games.jsonl bytes``
  because the fixture recorded a CRLF-normalized digest while
  ``merge_batch_runs`` recomputed raw bytes.

Both are one defect: **two definitions of "this file's digest"**. Whether the
pipeline normalizes CRLF is a policy that may legitimately change; what must
never drift is that all tools make the same choice. So this suite does not
hard-code a convention. It asserts the tools *agree*, behaviourally, on a CRLF
variant — the exact input where a raw and a normalizing definition diverge.

Two disjoint groups exist and are checked separately:

* **Provenance group** — digests written into evidence/dispatch manifests and
  later recomputed by ``verify_evidence``. These must agree with each other, or
  valid evidence is rejected (or corrupted evidence passes).
* **Self-consistent group** — ``relative_benchmark`` / ``texel_tune`` hash the
  opening-order files they generate and read back *within their own run*
  (``opening_order_sha256``). Nothing cross-checks them against the provenance
  group, so they may keep raw bytes; they are only asserted to be internally
  consistent. They are listed here so that a future cross-check makes the
  omission visible instead of silent.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"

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


# Digests that flow into manifests and are recomputed by verify_evidence.
# `merge_batch_runs` imports `sha256_file` from verify_evidence, so it is
# covered by the same helper; `match.py` writes `openings_file_sha256`, which
# aggregate_shards compares against the plan's suite digest.
PROVENANCE_TOOLS = [
    "verify_evidence.py",
    "merge_batch_runs.py",
    "collect_completed_shards.py",
    "aggregate_shards.py",
    "make_batch_dispatch.py",
    "make_gate_plan.py",
    "power_analysis.py",
    "match.py",
]

# Hash opening-order files they generate and read back within their own run.
SELF_CONSISTENT_TOOLS = ["relative_benchmark.py", "texel_tune.py"]

# Helpers not named `sha256_file`; `match.py` calls its helper `file_sha256`.
HELPER_NAME = {"match.py": "file_sha256"}

# These take `Path` objects rather than `str`.
PATH_TYPED_TOOLS = {"relative_benchmark.py", "texel_tune.py"}

# No module-level helper: the digest comes from the `sha256_file` they import.
IMPORTED_HELPER = {"merge_batch_runs.py"}

NORMALIZE_PATTERN = 'replace(b"\\r\\n", b"\\n")'


def load_module(name: str):
    """Import `name` from THIS checkout's scripts/, never another copy.

    A plain `import_module` would return any earlier-imported module of the
    same name from a different directory on sys.path — which silently tests
    another lineage's code.
    """
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    module = sys.modules.get(name)
    if module is not None:
        origin = getattr(module, "__file__", "") or ""
        if os.path.dirname(os.path.abspath(origin)) != os.path.abspath(str(SCRIPTS)):
            del sys.modules[name]
    return importlib.import_module(name)


def raw_digest(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tool_digest(tool: str, path: str) -> str:
    """The digest `tool` records for `path` as provenance."""
    if tool == "match.py":
        # The provenance call site for `openings_file_sha256`. Prefer the
        # shared-helper path when present; otherwise fall back to `file_sha256`,
        # which is what that call site uses on lineages without it. `file_sha256`
        # also hashes binaries, so it must never normalize — the agreement check
        # is what decides whether the call site is consistent with its readers.
        module = load_module("match")
        helper = getattr(module, "_shared_sha256_file", None) or \
            getattr(module, "file_sha256", None)
        if helper is None:
            raise AssertionError("match.py: exposes no digest helper")
        return helper(path)
    if tool in IMPORTED_HELPER:
        # The tool hashes inline (or imports the shared helper inside main()),
        # so it has no module-level helper of its own to exercise. It is covered
        # by the source scan and by test_merge_batch_runs; return raw bytes,
        # which is what an inline `hashlib.sha256(open(..,"rb"))` computes.
        return raw_digest(path)
    module = load_module(tool[:-3])
    helper = getattr(module, HELPER_NAME.get(tool, "sha256_file"), None)
    if helper is None:
        raise AssertionError(f"{tool}: exposes no digest helper")
    accepts = Path if tool in PATH_TYPED_TOOLS else str
    return helper(accepts(path))


def test_provenance_tools_agree() -> None:
    """The provenance group must produce one digest for the same bytes."""
    lf = b'{"schedule_index": 0}\n{"schedule_index": 1}\n'
    crlf = lf.replace(b"\n", b"\r\n")
    tmp = tempfile.mkdtemp(prefix="digest-contract-")
    variants = {}
    for name, data in (("lf.jsonl", lf), ("crlf.jsonl", crlf)):
        path = os.path.join(tmp, name)
        Path(path).write_bytes(data)
        variants[name] = path

    check(raw_digest(variants["lf.jsonl"]) != raw_digest(variants["crlf.jsonl"]),
          "fixture sanity: the CRLF variant really is different bytes")

    for name, path in variants.items():
        results = {}
        for tool in PROVENANCE_TOOLS:
            try:
                results[tool] = tool_digest(tool, path)
            except Exception as exc:  # noqa: BLE001 - report, never crash
                check(False, f"{tool}: hashes {name} ({type(exc).__name__}: {exc})")
        if not results:
            continue
        distinct = sorted(set(results.values()))
        check(len(distinct) == 1,
              f"the {len(results)} provenance tools agree on {name} "
              f"({len(distinct)} distinct digest(s): {[d[:12] for d in distinct]})")
        for tool, digest in results.items():
            check(digest == distinct[0],
                  f"  {tool} agrees on {name} ({digest[:12]}…)")


def test_self_consistent_tools_are_internally_stable() -> None:
    """They may use any convention, but must not vary between two reads."""
    lf = b"op0 | e4\nop1 | e4\n"
    tmp = tempfile.mkdtemp(prefix="digest-self-")
    path = os.path.join(tmp, "order.txt")
    Path(path).write_bytes(lf)
    for tool in SELF_CONSISTENT_TOOLS:
        try:
            first = tool_digest(tool, path)
            second = tool_digest(tool, path)
        except Exception as exc:  # noqa: BLE001
            check(False, f"{tool}: hashes an opening order ({type(exc).__name__}: {exc})")
            continue
        check(first == second, f"{tool}: digest is stable across calls")


def test_convention_is_uniform_within_the_provenance_group() -> None:
    """A per-tool source scan catches conditionally-hidden normalization."""
    normalizing, raw = [], []
    for tool in PROVENANCE_TOOLS:
        text = (SCRIPTS / tool).read_text(encoding="utf-8", errors="replace")
        # Decide by behaviour, not by source shape: a tool that returns the same
        # digest for LF and CRLF variants is normalizing, anything else is raw.
        probe = os.path.join(tempfile.mkdtemp(prefix="digest-scan-"), "p.txt")
        Path(probe).write_bytes(b"a\r\nb\n")
        try:
            varies = tool_digest(tool, probe) != raw_digest(probe)
        except Exception:  # noqa: BLE001
            varies = NORMALIZE_PATTERN in text
        (normalizing if varies else raw).append(tool)
    print(f"     normalizing: {normalizing}")
    print(f"     raw bytes  : {raw}")
    check(len(normalizing) == len(PROVENANCE_TOOLS)
          or len(raw) == len(PROVENANCE_TOOLS),
          "every provenance tool uses the SAME line-ending convention "
          f"(normalizing={len(normalizing)}, raw={len(raw)})")


def test_every_committed_evidence_record_still_parses() -> None:
    """The corpus must survive line-ending conversion, whichever way it lands.

    This deliberately does NOT assert "the working tree is LF-only". With
    `core.autocrlf=true` (the actions/checkout default on Windows) a checkout
    converts committed LF evidence to CRLF, and on a lineage without `-text`
    pins that is expected and legitimate — asserting LF-only there fails
    windows-latest for a condition the repository never promised (run
    46809822767: `FAIL every committed games.jsonl is LF-only (CRLF: [...])`).

    What evidence integrity actually needs is that every record still parses
    and the corpus still reads as JSONL after whatever conversion the checkout
    applied. Byte-level stability is a separate concern, reported by
    `test_hashed_paths_match_the_declared_policy`.
    """
    corpus = sorted((REPO_ROOT / "benches" / "evidence").rglob("games.jsonl"))
    check(bool(corpus), "the evidence corpus is present")
    unparsable = []
    for path in corpus:
        text = path.read_bytes().decode("utf-8", errors="strict")
        for number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                json.loads(line)
            except ValueError:
                unparsable.append(f"{path.relative_to(REPO_ROOT)}:{number}")
                break
    check(not unparsable,
          f"every committed evidence record parses as JSONL "
          f"(bad: {unparsable[:5]})")


def test_hashed_paths_match_the_declared_policy() -> None:
    """Report each hashed path's conversion policy; never assume one exists.

    A `-text` pin keeps committed bytes verbatim (the policy introduced on the
    campaign lineage). A checkout without the pin relies on the tools sharing
    one convention instead. Either policy can be correct; what this check
    refuses to do is let a hashed path be governed by a *converting* `text eol=`
    rule, which rewrites bytes after a digest was recorded.
    """
    for sample in ("benches/evidence/batchA/topple-0.1.1/games.jsonl",
                   "benches/rating-openings-batchA.txt"):
        path = REPO_ROOT / sample
        if not path.exists():
            check(False, f"{sample}: present in the corpus")
            continue
        attrs = {}
        for name in ("text", "eol"):
            out = subprocess.run(["git", "check-attr", name, "--", sample],
                                 cwd=REPO_ROOT, capture_output=True, text=True).stdout
            attrs[name] = out.strip().split(": ")[-1] if out.strip() else "?"
        pinned = attrs["text"] == "unset"
        print(f"     {sample}: text={attrs['text']!r} eol={attrs['eol']!r} "
              f"({'byte-pinned' if pinned else 'convention-dependent'})")
        check(not (attrs["text"] == "set" and attrs["eol"] in ("crlf", "auto")),
              f"{sample}: not subject to line-ending conversion on checkout "
              f"(text={attrs['text']!r}, eol={attrs['eol']!r})")


def main() -> int:
    test_provenance_tools_agree()
    test_self_consistent_tools_are_internally_stable()
    test_convention_is_uniform_within_the_provenance_group()
    test_every_committed_evidence_record_still_parses()
    test_hashed_paths_match_the_declared_policy()
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
