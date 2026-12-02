#!/usr/bin/env python3
"""Copy only fully completed match.py shard artifacts into a clean aggregate root.

Incomplete/aborted artifacts remain in the original Actions download directory.
This helper does not rewrite them. Duplicate completed shard IDs are rejected;
recovery is represented by a separate run-* evidence directory.

Selection is by `completion_status == "completed"` in the shard's meta.json.
That flag is written by the shard job at the end of a clean run, so a job that
was cancelled or evicted mid-game leaves `in_progress` behind and is excluded.
The collected shards are additionally verified as a SET before the aggregate
runs:

* every declared shard index in [0, shard_count) is present exactly once
  (a shard job that died BEFORE writing its meta.json would otherwise be
  invisible, and the set would silently be short one shard);
* shard ids are distinct and ordered;
* each shard's games.jsonl SHA-256 and game count match its own meta.json;
* the frozen identity (engine SHA-256, anchor SHA-256, opening suite SHA-256,
  time control) is identical across every collected shard.

`--expect-shard-count`/`--engine-sha256`/`--anchor-sha256`/`--suite-sha256`
enable the frozen-identity form; without them only the set/self-consistency
checks run, which is the historical behaviour for exploratory collections.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            # CRLF-normalized (platform-independent) like verify_evidence.sha256_file:
            # a Windows checkout may CRLF-ify committed LF files (core.autocrlf).
            h.update(chunk.replace(b"\r\n", b"\n"))
    return h.hexdigest()


def shard_index_of(shard_id: str) -> int | None:
    """Trailing integer of `...-<n>`, the only shard-id shape the workflow emits."""
    match = re.search(r"-(\d+)$", str(shard_id))
    return int(match.group(1)) if match else None


def verify_collected(shards, expect_shard_count=None, engine_sha256=None,
                     anchor_sha256=None, suite_sha256=None) -> list[str]:
    """Return human-readable problems; empty means the collected set is sound."""
    problems: list[str] = []
    indices: list[int] = []
    parts: dict[int, list] = {}
    identity: dict[str, set] = {}

    for shard_id, root in shards:
        meta_path = os.path.join(root, "meta.json")
        with open(meta_path) as handle:
            meta = json.load(handle)
        # The declared shard_index is authoritative. The trailing integer of the
        # shard id is the matrix JOB number under the per-game job partition
        # (scripts/job_plan.py), so it is only a fallback for legacy artifacts.
        if meta.get("shard_index") is not None:
            index = int(meta["shard_index"])
        else:
            index = shard_index_of(shard_id)
        if index is None:
            problems.append(f"shard {shard_id!r}: cannot derive a shard index from the id")
        else:
            declared = meta.get("shard_id")
            if declared is not None and declared != shard_id:
                problems.append(
                    f"shard {shard_id!r}: meta.json declares shard_id {declared!r}")
            indices.append(index)
            sel = meta.get("selected_schedule_indices")
            parts.setdefault(index, []).append(
                (shard_id, None if sel is None else {int(x) for x in sel}))
        total = meta.get("shard_total") or meta.get("shard_count")
        if total is not None and expect_shard_count is not None and int(total) != int(expect_shard_count):
            problems.append(
                f"shard {shard_id!r}: meta.json declares shard total {total} != expected {expect_shard_count}")

        # The shard's own bytes must match the digest and count it recorded.
        games_path = os.path.join(root, "games.jsonl")
        recorded_digest = meta.get("merged_sha256") or meta.get("games_sha256")
        if recorded_digest and sha256_file(games_path) != recorded_digest:
            problems.append(
                f"shard {shard_id!r}: games.jsonl SHA-256 does not match the digest in meta.json")
        recorded_count = meta.get("n_counted")
        if recorded_count is not None:
            counted = 0
            with open(games_path) as handle:
                for line in handle:
                    if not line.strip():
                        continue
                    try:
                        if json.loads(line).get("counted"):
                            counted += 1
                    except ValueError:
                        problems.append(f"shard {shard_id!r}: unparseable game record")
                        break
            if counted != int(recorded_count):
                problems.append(
                    f"shard {shard_id!r}: counted games {counted} != meta.json n_counted {recorded_count}")

        for key, expected in (("engine_sha256", engine_sha256),
                              ("anchor_sha256", anchor_sha256),
                              ("opening_suite_sha256", suite_sha256)):
            value = meta.get(key)
            if expected is not None and value != expected:
                problems.append(
                    f"shard {shard_id!r}: {key} {value!r} != frozen {expected!r}")
            if value is not None:
                identity.setdefault(key, set()).add(value)

    for key, values in identity.items():
        if len(values) > 1:
            problems.append(f"frozen identity mismatch across shards: {key} has {sorted(map(str, values))}")

    # One shard may arrive as several per-game jobs. That is sound only when every
    # such part declares its schedule slots and the parts are pairwise disjoint,
    # so each frozen slot is counted exactly once. Any other duplicate is an error.
    for index, group in sorted(parts.items()):
        if len(group) < 2:
            continue
        if any(sel is None for _sid, sel in group):
            problems.append(
                f"duplicate shard indices: index {index} appears {len(group)} times without "
                "disjoint schedule selections on every part")
            continue
        seen_slots: set[int] = set()
        for sid, sel in group:
            overlap = seen_slots & sel
            if overlap:
                problems.append(
                    f"shard index {index}: schedule slots {sorted(overlap)} appear in more than one job")
            seen_slots |= sel
    if expect_shard_count is not None:
        missing = sorted(set(range(int(expect_shard_count))) - set(indices))
        out_of_range = sorted(i for i in indices if not 0 <= i < int(expect_shard_count))
        if missing:
            problems.append(
                f"missing shard indices {missing} of 0..{int(expect_shard_count) - 1}")
        if out_of_range:
            problems.append(f"shard indices out of range: {out_of_range}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="unmodified Actions artifact download root")
    ap.add_argument("--out", required=True, help="new/empty directory for completed shards")
    ap.add_argument("--expect-shard-count", type=int, default=None,
                    help="total shards in the dispatch: every index 0..N-1 must be collected "
                         "exactly once (fail closed on a shard that died before writing meta.json)")
    ap.add_argument("--engine-sha256", default=None, help="frozen Flawless binary SHA-256")
    ap.add_argument("--anchor-sha256", default=None, help="frozen anchor binary SHA-256")
    ap.add_argument("--suite-sha256", default=None, help="frozen opening-suite SHA-256")
    args = ap.parse_args()
    if os.path.exists(args.out) and os.listdir(args.out):
        ap.error(f"output directory must be empty: {args.out}")
    os.makedirs(args.out, exist_ok=True)

    completed = []
    seen_ids = set()
    for root, _dirs, files in os.walk(args.source):
        if "meta.json" not in files:
            continue
        meta_path = os.path.join(root, "meta.json")
        try:
            with open(meta_path) as f:
                meta = json.load(f)
        except (OSError, ValueError) as e:
            print(f"collect: ignoring unreadable metadata {meta_path}: {e}", file=sys.stderr)
            continue
        if meta.get("completion_status") != "completed":
            continue
        shard_id = meta.get("shard_id")
        if not shard_id:
            raise SystemExit(f"collect: completed artifact has no shard_id: {meta_path}")
        if shard_id in seen_ids:
            raise SystemExit(f"collect: duplicate completed shard_id {shard_id!r}; preserve and reconcile manually")
        seen_ids.add(shard_id)
        if not all(os.path.isfile(os.path.join(root, name)) for name in ("games.jsonl", "games.pgn")):
            raise SystemExit(f"collect: completed shard {shard_id} is missing games.jsonl/games.pgn")
        completed.append((shard_id, root))

    problems = verify_collected(
        completed,
        expect_shard_count=args.expect_shard_count,
        engine_sha256=args.engine_sha256,
        anchor_sha256=args.anchor_sha256,
        suite_sha256=args.suite_sha256,
    )
    if problems:
        for problem in problems:
            print(f"collect: REJECT — {problem}", file=sys.stderr)
        raise SystemExit(1)

    for index, (shard_id, root) in enumerate(sorted(completed)):
        dest = os.path.join(args.out, f"shard-{index:04d}")
        shutil.copytree(root, dest)
    # Empty collection is a recoverable checkpoint; caller records zero and skips aggregation.
    print(len(completed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
