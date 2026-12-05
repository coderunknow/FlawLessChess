#!/usr/bin/env python3
"""The dispatched recovery must be exactly the work that is still missing.

This is the invariant that was broken twice, in opposite directions, on the same
set (`batchA/topple-0.2.1`):

  * dispatch revision 77 dispatched ONE shard while asserting another had been
    collected. It had not — no `run-46686639799` existed — so the four-game
    recovery could never have completed the set (236/240 forever).
  * the day's final audit report then still described revision 78's "two
    recovery shards, 8 games" after the evidence-bridge had committed that run
    and revision 80 had shrunk the dispatch to shard 5 alone. Acting on that
    description would have measured slots 36-39 a second time, which
    `read_committed_runs` rejects as duplicate counted indices — a permanent
    block on the canonical merge, not a retry.

Both failures are the same question asked of committed evidence instead of a
document: *is the dispatched set exactly the missing set?* This suite asks it
from the evidence bytes:

  1. counted schedule slots, recomputed from every committed `run-*` file;
  2. duplicate counted indices, which must be empty;
  3. the dispatch's `shard_indices` must equal the missing shards;
  4. each dispatched shard's `schedule_indices_by_shard` must equal that
     shard's missing slots, so a partial shard cannot be silently "recovered";
  5. the dispatch must not include a shard that is already counted.

It is silent (passes) while a canonical set does not exist yet and prints the
state, so it stays useful during a recovery rather than only after one.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SLOTS_PER_SHARD = 4          # rating-240-v1: 2 paired repetitions x AB/BA
SHARD_COUNT = 60

PASS = 0
FAIL = 0


def check(cond: bool, msg: str) -> bool:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {msg}")
    return cond


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} failed: {done.stderr[:300]}")
    return done.stdout


def committed_paths(prefix: str) -> list[str]:
    return git("ls-tree", "-r", "--name-only", "HEAD", prefix).split()


def counted_slots(base: str) -> tuple[dict[int, str], list[int], list[str]]:
    runs = sorted({p.split("/")[-2] for p in committed_paths(base) if p.endswith("games.jsonl")})
    slots: dict[int, str] = {}
    duplicates: list[int] = []
    for run in runs:
        for line in git("show", f"HEAD:{base}/{run}/games.jsonl").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("counted") is not True:
                continue
            index = record.get("replay_of_schedule_index")
            if index is None:
                index = record.get("schedule_index")
            if index in slots:
                duplicates.append(index)
            slots[index] = run
    return slots, duplicates, runs


def test_recovery_matches_missing_work() -> None:
    cfg = json.loads(git("show", "HEAD:benches/dispatch.json"))
    batch, anchor = cfg.get("batch"), cfg.get("anchor_id")
    check(cfg.get("purpose") == "confirmatory",
          f"dispatch.json describes a confirmatory run (got purpose={cfg.get('purpose')!r})")
    # SLOTS_PER_SHARD/SHARD_COUNT above describe sample_design 'rating-240-v1'
    # exactly (review 2026-12-02): a dispatch of any other design must not be
    # reconciled with them — fail closed and update the constants deliberately.
    check(cfg.get("sample_design") == "rating-240-v1",
          f"the pinned schedule constants (SLOTS_PER_SHARD={SLOTS_PER_SHARD}, "
          f"SHARD_COUNT={SHARD_COUNT}) describe sample_design 'rating-240-v1' "
          f"exactly; the committed dispatch is sample_design="
          f"{cfg.get('sample_design')!r} and must not be checked with them")
    if cfg.get("sample_design") != "rating-240-v1":
        return
    base = f"benches/evidence/confirmatory/batch{batch}/{anchor}"
    canonical = f"benches/evidence/batch{batch}/{anchor}/games.jsonl"

    slots, duplicates, runs = counted_slots(base)
    total = SHARD_COUNT * SLOTS_PER_SHARD
    print(f"{base}: runs={runs} counted={len(slots)}/{total} "
          f"canonical={'present' if canonical in git('ls-tree', '-r', '--name-only', 'HEAD') else 'absent'}")
    check(not duplicates,
          f"{base}: duplicate counted schedule indices {sorted(set(duplicates))} — the "
          f"canonical merge fails closed on these, so they must be fixed, never merged")
    check(len(slots) <= total, f"{base}: {len(slots)} counted exceeds the {total} registered slots")

    if not runs:
        print("  no recovery state yet: nothing to reconcile")
        return
    missing = sorted(set(range(total)) - set(slots))
    missing_shards = sorted({i // SLOTS_PER_SHARD for i in missing})
    dispatched = sorted(cfg.get("shard_indices") or [])
    print(f"  missing slots={len(missing)} shards={missing_shards}; dispatch rev "
          f"{cfg.get('revision')} shards={dispatched}")
    check(dispatched == missing_shards,
          f"dispatch revision {cfg.get('revision')} dispatches shards {dispatched} but the "
          f"committed evidence is short of {missing_shards} — dispatch exactly the missing work")
    already = sorted(set(dispatched) - set(missing_shards))
    check(not already,
          f"dispatch re-measures shards {already} that are already counted; the merge would "
          f"fail closed on duplicate schedule indices")
    sched = cfg.get("schedule_indices_by_shard") or {}
    for shard in missing_shards:
        want = [slot for slot in missing if slot // SLOTS_PER_SHARD == shard]
        check(sched.get(str(shard)) == want,
              f"shard {shard}: dispatch schedule map {sched.get(str(shard))} != missing slots {want}")


def main() -> int:
    test_recovery_matches_missing_work()
    print(f"\n{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
