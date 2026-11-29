# Parallel game execution in `scripts/match.py`

Status: implemented and tested (2026-11-29); activation for confirmatory
dispatch is gated on the pre-registered validation study (see
`PREREGISTRATION.md`, "Operational amendment 2026-11-29: parallel game
execution"). This document explains the design, the safety guards, and how to
read the validation evidence.

## Why

A GitHub-hosted `ubuntu-24.04` runner has 4 vCPUs, but a shard played one game
at a time with single-threaded engines — roughly one busy core. `--parallel-games`
overlaps independent scheduled games inside a shard so the shard uses its
runner. Shard counts, game counts and schedules are unchanged; only the
scheduling of already-registered games within one shard job changes.

## Usage

```
python3 scripts/match.py ... [--parallel-games N] [--assume-engine-threads K] [--cpu-budget B]
```

* `--parallel-games N` — play up to N scheduled games concurrently.
  **Default 1 = the historical serial harness** (same code path, one worker;
  proven byte-compatible by `scripts/test_match.py` — 119/119).
* `--assume-engine-threads K` — declares the threads each engine process
  actually uses per move, when `--threads` is not set. Required with
  `--parallel-games > 1`: the CPU budget must be verifiable, never guessed.
* `--cpu-budget B` — vCPUs the batch may occupy (default: detected CPU count).
  Oversubscription is **refused**: `N * threads_per_engine > B` is a hard error.

Flawless is clamped to `Threads: 1` (`src/uci.rs`: `option name Threads type
spin default 1 min 1 max 1`), so `--assume-engine-threads 1` is exact for the
focus engine; the validation study empirically verifies the total CPU demand.

## Thread-usage verification (source audit, 2026-11-29)

`--assume-engine-threads 1` is exact for **every** engine the confirmatory
workflow seats, verified in each engine's source (frozen tag tarballs from
`binary_source_url` in `benches/anchor-pool.json`):

| Engine | Evidence |
|--------|----------|
| Flawless (cb7242c) | `src/uci.rs`: `Threads` option `default 1 min 1 max 1` — clamped single-threaded |
| Topple 0.2.1 (v0.2.1) | `main.cpp`: `unsigned int threads = 1;` + `option name Threads ... default 1` |
| Topple 0.1.1 (v0.1.1) | same code line (`threads = 1`) |
| akimbo 0.1.1 | no threading APIs, no `Threads` option (single-threaded) |
| Wowl 1.3.7 | no threading APIs, no `Threads` option |
| WyldChess 1.1/1.2 | no threading APIs, no `Threads` option |

With `--threads` unset, every seated engine uses exactly one thread per move,
so `4 games × 1 thread = 4 busy cores` on a 4-vCPU runner is within budget by
construction; the study's G1/G2 measurements confirm it under real load.

## Concurrency-safety invariants (enforced + tested)

1. Every game runs its **own** engine pair; nothing engine-side is shared.
2. One lock guards the work queue, counters, the per-side error ledger, the
   abort state, and **whole-record** writes to `games.jsonl`/`games.pgn` —
   concurrent games can never tear, interleave, duplicate or drop a record.
3. The authoritative game key `(shard_id, schedule_index, replay_depth)` is
   unique per attempt; `game_index` is a monotone attempt counter assigned at
   dispatch (serial mode: identical to the historical numbering).
4. Engine-error semantics (protocol §3) are unchanged in shape: error attempts
   are recorded uncounted and replayed depth-first; `max_errors_per_side` aborts
   the batch (exit 2, `meta.completion_status = aborted_engine_errors`); on
   abort, in-flight games finish and are recorded — nothing is lost. One audit
   fix (registered 2026-11-29): failures are counted per **engine identity**
   (`error_engine`, bound to the binary) rather than per seat, so AB/BA color
   reversal cannot split one engine's failures and double the tolerated limit.
5. Interruption: a killed batch leaves only whole records (at most a torn final
   line, never a mid-file fragment) and `meta.completion_status = in_progress`;
   exact `--schedule-indices` recovery covers missing slots exactly as before.
6. Deterministic aggregation: `scripts/aggregate_shards.py` merges records in
   canonical `(shard_id, schedule_index, replay_depth)` order, so
   `merged_sha256` and every seeded downstream resample depend only on the
   record SET — never on completion/line order.

Regression suite: `scripts/test_match_parallel.py` (63 checks; in the ci.yml
suite list) covers parallel completion, serial equivalence, replay/abort under
concurrency, the oversubscription guard, parallel recovery, interruption crash
semantics, duplicate rejection, and pipeline determinism.

## Validation study (`match-parallel-validation.yml`)

Dispatched through the registered marker
`benches/diagnostics/match-parallel-validation-request.json` (push-triggered —
deliberate dispatch of a branch-only workflow) or workflow_dispatch, as a
diagnostic — never evidence. Identical binary (Flawless @ `cb7242c…`, one
build) and identical schedule
(first 8 openings of `benches/rating-openings-batchA.txt`, AB/BA) in both arms
on the same runner; opponent is the pool-verified topple-0.2.1 build.
Two sections: clock `40/2` × 8 games/arm, movetime 300 ms × 16 games/arm.

Measured per arm: wall-clock, cgroup CPU seconds → busy cores, per-engine
median NPS (via `scripts/uci_tee.py` side telemetry), and game results.

The study job COMMITS its outputs (games/meta/cpu-stats/NPS + the corrected
analysis from `scripts/analyze_match_parallel_study.py`) to
`benches/diagnostics/match-parallel-validation/run-<id>/` and emits the gate
values as run annotations — artifact blobs are unreachable from the working
sandbox, so committed evidence is the record. A `salvage` mode
(`artifact_import_run_id` in the marker) re-imports another run's study
artifact inside Actions and re-runs the committed analyzer — used to recover
runs whose workflow predates the commit step. The analyzer's gates are
fail-closed: G2 requires ≥ 10 NPS samples per engine/arm.

Pre-registered gates (see PREREGISTRATION.md):

| Gate | Criterion |
|------|-----------|
| G1 | parallel arm busy-cores ≥ 3.0 |
| G2 | per-engine median-NPS ratio parallel/serial ∈ [0.85, 1.15] |
| G3 | per-(opening,pair) score deltas: divergence table with exact discordance; color-correlated divergence = bias finding |

Activation rule: `rating-run.yml` passes `--parallel-games min(4, vCPUs)` only
when the checked-out harness supports the flag **and** G1+G2 passed in both
sections. Old frozen trees (e.g. the §8.3 dispatches at `356a3ef…`) execute
byte-identically: the workflow detects harness support and stays serial.

## Runbook: identifying a game's execution mode

`meta.json` of every shard records `parallel_games`, `engine_threads_per_game`,
`cpu_budget`, `cpu_count_detected`. A set is serial when `parallel_games == 1`
(or the fields are absent on pre-amendment trees); evidence inventory labels
sets by mode. Recovery dispatches always pin the same tree as their parent run,
so one registered set is never mixed across harness modes.

## Run-amplification gates (deliberate top-commit triggers)

On a long-lived PR, GitHub's `pull_request` paths filters match the *whole* PR
diff, so every docs/marker push used to re-fire 40-game quick screens and
13-job anchor-verify runs with unchanged inputs. `relative-benchmark.yml`
(quick job) and `anchor-verify.yml` therefore gate on the **top commit's**
changed paths (the `rating-run` deliberate-dispatch pattern): a push whose top
commit touches only `docs/`, `*.md`, `.arena-drafts/`, `benches/evidence/`,
`benches/evidence-request.json`, `benches/dispatch.json`, `benches/diagnostics/`
or `.github/` skips those jobs; code, `Cargo.*`, `benches/benchmark-request.json`
or workflow changes still run them. Fail-open on unclassifiable paths.
