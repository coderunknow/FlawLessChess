#!/usr/bin/env python3
"""Regression checks for collect_completed_shards.py set verification.

The collector is the last gate between hash-verified runner artifacts and the
canonical aggregate. Its historical behaviour selected shards purely by
`completion_status == "completed"`, so a shard job that died BEFORE writing its
meta.json was invisible and the collected set was silently one shard short;
the aggregate then produced a full-looking 240-game set from 236 games.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile

import verify_evidence as ve

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "collect_completed_shards.py")
sys.path.insert(0, HERE)

import collect_completed_shards as ccs  # noqa: E402


def write_shard(root: str, index: int, *, total: int = 4, counted: int = 4,
                completed: str = "completed", engine: str = "e" * 64,
                anchor: str = "a" * 64, suite: str = "s" * 64,
                digest_override: str | None = None) -> str:
    shard_id = f"confirmatory-A-anchor-{index}"
    path = os.path.join(root, shard_id)
    os.makedirs(path, exist_ok=True)
    records = [{"schedule_index": index * 4 + k, "counted": True, "result": "1-0"}
               for k in range(counted)]
    games = os.path.join(path, "games.jsonl")
    with open(games, "w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record) + "\n")
    digest = ve.sha256_file(games)
    with open(os.path.join(path, "games.pgn"), "w", encoding="utf-8") as fh:
        fh.write("[Event \"fixture\"]\n")
    meta = {
        "shard_id": shard_id, "shard_total": total, "shard_count": total,
        "completion_status": completed, "engine_sha256": engine,
        "anchor_sha256": anchor, "opening_suite_sha256": suite,
        "n_counted": counted, "merged_sha256": digest_override or digest,
    }
    with open(os.path.join(path, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh)
    return path


def run(source: str, out: str, *extra: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, SCRIPT, "--source", source, "--out", out, *extra],
                          capture_output=True, text=True)


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)
    print("PASS", label)


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src")
        for index in range(4):
            write_shard(src, index)
        # A cancelled/evicted shard must be excluded, not collected.
        write_shard(src, 3, completed="in_progress")
        proc = run(src, os.path.join(td, "out-a"), "--expect-shard-count", "4")
        check(proc.returncode == 1 and "missing shard indices [3]" in proc.stderr,
              "a shard that never wrote completed meta is reported missing")

    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src")
        for index in range(4):
            write_shard(src, index)
        out = os.path.join(td, "out")
        proc = run(src, out, "--expect-shard-count", "4",
                   "--engine-sha256", "e" * 64, "--anchor-sha256", "a" * 64,
                   "--suite-sha256", "s" * 64)
        check(proc.returncode == 0 and proc.stdout.strip().splitlines()[-1] == "4",
              "a complete, identity-consistent set collects all four shards")

    for label, kwargs, needle in (
        ("wrong engine identity is rejected", {"engine": "f" * 64}, "engine_sha256"),
        ("wrong anchor identity is rejected", {"anchor": "b" * 64}, "anchor_sha256"),
        ("wrong opening suite is rejected", {"suite": "t" * 64}, "opening_suite_sha256"),
        ("a shard whose bytes do not match its digest is rejected",
         {"digest_override": "0" * 64}, "SHA-256"),
    ):
        with tempfile.TemporaryDirectory() as td:
            src = os.path.join(td, "src")
            for index in range(3):
                write_shard(src, index)
            write_shard(src, 3, **kwargs)
            proc = run(src, os.path.join(td, "out"), "--expect-shard-count", "4",
                       "--engine-sha256", "e" * 64, "--anchor-sha256", "a" * 64,
                       "--suite-sha256", "s" * 64)
            check(proc.returncode == 1 and needle in proc.stderr, label)

    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src")
        for index in range(4):
            write_shard(src, index, counted=3)
            # meta.json claims four counted games while the file holds three.
            path = os.path.join(src, f"confirmatory-A-anchor-{index}", "meta.json")
            meta = json.load(open(path))
            meta["n_counted"] = 4
            json.dump(meta, open(path, "w"))
        proc = run(src, os.path.join(td, "out"), "--expect-shard-count", "4")
        check(proc.returncode == 1 and "n_counted" in proc.stderr,
              "a shard whose counted games disagree with meta.json is rejected")

    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src")
        for index in range(4):
            write_shard(src, index, total=4)
        write_shard(src, 0, total=6)
        proc = run(src, os.path.join(td, "out"), "--expect-shard-count", "4")
        check(proc.returncode == 1 and "shard total" in proc.stderr,
              "a shard from a differently sized dispatch is rejected")

    # Identity checks only run when asked; the historical exploratory call still works.
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, "src")
        for index in range(2):
            write_shard(src, index, engine="9" * 64)
        proc = run(src, os.path.join(td, "out"))
        check(proc.returncode == 0,
              "exploratory collection without a frozen identity still works")

    # Unit-level: duplicate indices and out-of-range indices are caught even
    # when every shard looks individually complete.
    with tempfile.TemporaryDirectory() as td:
        shards = []
        for index in (0, 0, 1):
            path = write_shard(os.path.join(td, str(index)), index)
            shards.append((f"confirmatory-A-anchor-{index}", path))
        problems = ccs.verify_collected(shards, expect_shard_count=3)
        check(any("duplicate shard indices" in p for p in problems),
              "duplicate shard indices are rejected")
        check(any("missing shard indices [2]" in p for p in problems),
              "a duplicated index still leaves its sibling missing")

    with tempfile.TemporaryDirectory() as td:
        path = write_shard(td, 7)
        problems = ccs.verify_collected([("confirmatory-A-anchor-7", path)],
                                        expect_shard_count=4)
        check(any("out of range" in p for p in problems),
              "a shard index beyond the registered shard count is rejected")

    # Per-game job partition (scripts/job_plan.py): one shard index arrives as
    # several jobs whose shard ids carry the JOB number, not the shard index.
    def write_part(root, *, shard_index, job, slots):
        shard_id = f"confirmatory-A-anchor-{job}"
        path = write_shard(root, job, total=2, counted=len(slots))
        meta_path = os.path.join(path, "meta.json")
        with open(meta_path) as handle:
            meta = json.load(handle)
        meta.update({"shard_id": shard_id, "shard_index": shard_index,
                     "shard_count": 2, "selected_schedule_indices": list(slots)})
        with open(meta_path, "w") as handle:
            json.dump(meta, handle)
        return shard_id, path

    with tempfile.TemporaryDirectory() as td:
        # Shard 0 is split into jobs 0 and 1; shard 1 is a single job (job 2).
        parts = [write_part(os.path.join(td, "a"), shard_index=0, job=0, slots=[0, 1]),
                 write_part(os.path.join(td, "b"), shard_index=0, job=1, slots=[2, 3]),
                 write_part(os.path.join(td, "c"), shard_index=1, job=2, slots=[4, 5])]
        problems = ccs.verify_collected(parts, expect_shard_count=2)
        check(problems == [],
              f"disjoint per-game jobs of one shard index are accepted: {problems}")

    with tempfile.TemporaryDirectory() as td:
        parts = [write_part(os.path.join(td, "a"), shard_index=0, job=0, slots=[0, 1]),
                 write_part(os.path.join(td, "b"), shard_index=0, job=1, slots=[1, 2]),
                 write_part(os.path.join(td, "c"), shard_index=1, job=2, slots=[4, 5])]
        problems = ccs.verify_collected(parts, expect_shard_count=2)
        check(any("appear in more than one job" in p for p in problems),
              "overlapping schedule slots across jobs are rejected")

    with tempfile.TemporaryDirectory() as td:
        # The declared shard_index wins over the trailing job number in the id.
        parts = [write_part(os.path.join(td, "a"), shard_index=1, job=0, slots=[0, 1]),
                 write_part(os.path.join(td, "b"), shard_index=0, job=7, slots=[2, 3])]
        problems = ccs.verify_collected(parts, expect_shard_count=2)
        check(problems == [],
              "shard index comes from meta.json, not the matrix job number in the id")

    print("\nall collect_completed_shards checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
