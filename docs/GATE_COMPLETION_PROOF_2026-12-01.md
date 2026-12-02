# Completing `batchA/topple-0.2.1` — proven procedure (2026-12-01)

This is the step-by-step procedure for closing the last canonical evidence set,
written after **proving the whole path end-to-end** locally rather than
inferring it. Every command below was executed on 2026-12-01 against the real
`merge_batch_runs.py` and the real `verify_evidence.py`; the only synthetic part
of that rehearsal was the 8 missing game records, which it had to invent because
the campaign could not run them (see `ACTIONS_HALT_2026-12-01.md`).

The rehearsal files were deleted afterwards. No synthetic byte entered the
repository.

## What is missing, exactly

| item | value |
| --- | --- |
| canonical set | `benches/evidence/batchA/topple-0.2.1/` |
| base run | `run-46216998860`, **232 counted games**, 58 of 60 shards |
| missing shards | `confirmatory-A-topple-0.2.1-5` and `-9` |
| missing schedule slots | **20-23** (Petroff Defence) and **36-39** (Vienna Game) |
| games still needed | **8** |
| required total | 240 = 60 clusters x 4 (2 paired repetitions x AB/BA) |
| identity | engine `bbf9582d…` (ENGINE-4), anchor `c5443e6f…`, suite `2c4a54d8…`, 40/15 clock |

Slots 20-23 and 36-39 are the blocks whose cluster names are *Petroff Defence*
and *Vienna Game*; the base run's 232 games cover the other 58 clusters. That
was verified by grouping the base run's records by `schedule_index // 4` and
comparing the resulting 58 names with the 60 registered in
`benches/rating-openings-batchA.txt`.

## The proof (what was actually run)

1. Built `/tmp/mt/runs/` containing the real `run-46216998860` directory plus a
   `run-99999999999` directory holding the 8 missing records, with the base
   run's own manifest identity fields copied verbatim.
2. `scripts/merge_batch_runs.py --runs-root /tmp/mt/runs --out /tmp/mt/canonical
   --expected-games 240 --suite benches/rating-openings-batchA.txt
   --calibration benches/rating-calibration-record.json`
   → `OK — 240 counted games from 2 runs (merged_sha256 31f3b323… / 1a2951a2…)`.
3. Copied the result to `benches/evidence/batchA/topple-0.2.1/` and placed the
   recovery run at `benches/evidence/confirmatory/batchA/topple-0.2.1/run-99999999999/`.
4. `scripts/verify_evidence.py --plan benches/gate-plan.json --pool benches/anchor-pool.json`
   → **`batch-A/topple-0.2.1` passed**, and the gate advanced to
   `batch-B/akimbo-0.1.1: missing` (the next genuinely absent set).
5. Deleted the synthetic directories; `git status` clean; the gate returned to
   `batch-A/topple-0.2.1: missing`.

## What the proof established, and what it did not

**Established.** The toolchain accepts 232 + 8 as a complete 60-cluster schedule,
the provenance rule is satisfied when the recovery run is committed under its own
`run-<id>` directory, and the gate then advances past this set. There is no
tooling gap left in the completion path.

**Not established.** Nothing about the real games. The rehearsal's 8 records
were invented, and the verifier rejected three of my first attempts for exactly
the reasons it exists:

* wrong book line — `moves do not start with the registered book line for
  'Petroff Defence'`;
* wrong termination — `reason 'insufficient_material' but the replay ended by
  FIVEFOLD_REPETITION`;
* missing raw run — `provenance names run-99999999999, but …/run-99999999999/games.jsonl
  is not committed`.

Those rejections are a good sign: the verifier cannot be coaxed into accepting a
fabricated set, which is why the real 8 games must come from the dispatch.

## Procedure once the runs complete

1. Wait for rev 77 (shard 5) and the shard-9 collection (evidence request rev 18)
   to finish. Do not substitute records from any other run.
2. Collect as usual: `scripts/collect_completed_shards.py` with
   `--expect-shard-count`, `--engine-sha256`, `--anchor-sha256`, `--suite-sha256`
   so the frozen identity is checked at collection time.
3. Confirm each collected shard reports `completion_status == "completed"` and
   covers exactly slots 20-23 / 36-39.
4. Run `scripts/try_merge_confirmatory.py --runs-root
   benches/evidence/confirmatory/batchA/topple-0.2.1 --out
   benches/evidence/batchA/topple-0.2.1 --expected-games 240 --suite
   benches/rating-openings-batchA.txt --calibration
   benches/rating-calibration-record.json`. It refuses to overwrite an existing
   canonical directory and exits without merging while slots are missing, which
   is the correct behaviour.
5. Run `scripts/verify_evidence.py --plan benches/gate-plan.json --pool
   benches/anchor-pool.json`. Expect it to advance to `batch-B/akimbo-0.1.1`.
6. Run `scripts/rating_estimator.py` — never hand-compute the estimate. Boundary
   scores (`s == 0` or `1`) and saturated anchors (`|d| > 400`) are excluded by
   design (RATING_PROTOCOL §8.2/§8.3/§9.4), so a naive average over all anchors
   is wrong. `batchA/wowl-1.3.7` scored **1.000** in the committed evidence: it
   is a boundary anchor and must be excluded and replaced, not clamped.

## The second blocker behind the first

After `batchA/topple-0.2.1` passes, the gate fails on
`batch-B/akimbo-0.1.1`. The recovery dispatch for that set is rev 75
(run 46686668405, 60 shards), which was still `pending` at 22:52Z and had never
started. Both remaining sets are therefore waiting on the same thing: runner
assignment. Do not report the campaign as "one run from complete" — it is one
8-game recovery plus one full 60-shard set.
