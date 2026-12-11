# Search profiling — 2026-12-10 (per-node cost attribution)

Companion to `docs/SEARCH_PROFILE_2026-12-04.md`. Same instrumentation (`profile-search`), but here
the question is different: **which primitive dominates the wall time per node**, and at what call
volume. The 2026-12-04 record establishes the node mix (89% quiescence); this one prices the work
inside those nodes.

Reproduce: `cargo build --release --features profile-search && taskset -c 0 ./target/release/flawless search-profile`
(and `./target/release/flawless bench` for the wall number). Both report the same node total
(28,293,211), which is the check that the counters do not perturb the search.

## 1. Call volume per fixed-depth-10 bench run (28,293,211 nodes)

| Call site | Calls | Calls / node |
|---|---|---|
| `make_move` + `unmake_move` (pairs) | 366,620,895 | **12.96** |
| ↳ `generate_pseudo_tactical` legality filter | 147,692,621 | 5.22 |
| ↳ `has_legal_move` probes | 67,230,060 | 2.38 |
| ↳ quiescence move loops | 26,436,047 | 0.93 |
| ↳ internal-search move loops | 2,793,652 | 0.10 |
| ↳ remainder (root, PV, claim scans) | 122,467,515 | 4.33 |
| `evaluate` | 19,779,394 | 0.70 |
| `has_legal_move` | 19,793,008 | 0.70 |
| `generate_legal` + `generate_legal_tactical` | 10,393,577 + 4,566,081 | 0.53 |

**Reading.** Legality filtering — not the search itself — is the call-volume leader: the two
move-generation filters together account for 215 M of the 366 M make/unmake pairs. `evaluate` runs
only 0.7 times per node but at ~200–320 ns it is the largest single per-call cost.

## 2. In-check nodes and the evasion structure

While the king is under check, every pseudo-legal move used to be made and unmade just to be
filtered. Of the 149.8 M filtered candidates:

| Category | Count | Share |
|---|---|---|
| single checkers | 108.6 M | 72.5% |
| double check (king moves only) | 0.3 M | 0.2% |
| not in check | 40.9 M | 27.3% |
| ↳ of the single-check moves: king moves | 12.2 M | 11.2% |
| ↳ non-king moves landing on the check ray | 3.6 M | 3.3% |
| ↳ **non-king moves off the ray (never legal)** | **92.5 M** | **85.4%** |

This is the basis for the single-checker evasion prefilter now in `movegen::keeps_legal`: 92.5 M
make/unmake pairs per bench run were provably unable to pass the legality test. The prefilter drops
them without touching the position, and the en-passant exception keeps the answer exact.

## 3. Why the evaluation was worth attacking

Microbenchmarks (pinned, min-of-reps, 726 positions collected from real bench-search nodes) at the
baseline tree:

| | ns/call |
|---|---|
| `evaluate` (search path) | ~221–250 |
| ↳ with `space` ablated | −~50 |
| ↳ with `king_attack` ablated | −~18 (7.7%) |
| `breakdown` (tuner path, per-term vector) | +30–40 over `evaluate` |

The per-term vector is accumulated for **every piece of every term** on every evaluation, and under
the shipped identity weights it reaches the total only as a plain sum. That is pure bookkeeping on
the search path, which is what `eval::search_total` now skips.

## 4. Negative signals (kept for the record)

- The per-call wall-clock timers in this instrumentation **distort the components they measure**
  (`Instant::now` per call: `evaluate` reads 436–492 ns under the timer versus ~220–320 ns when
  timed externally). Only the **call counts** from this document are used for attribution; the
  per-call costs above come from separate external microbenchmarks.
- The shared 2-vCPU sandbox produces ±25% run-to-run drift on the same binary, so no single
  before/after bench pair is evidence. All speed claims on this branch are interleaved,
  order-alternated, CPU-pinned pairwise statistics (`benches/nps-ab-2026-12-10-3/`).
- The move-generation work was **not** separately shown to be faster (median −1.2% in a 3-arm
  run, inside the noise band). It is kept as a provable work reduction, not as a measured speedup.

## 5. Follow-up: the evasion prefilter inside `has_legal_move`

`has_legal_move` is called 19,793,008 times per bench run and probes **67,230,060** candidates
(2.38/node). Before this change it answered with a private legality context that had no evasion
knowledge, so those probes made and unmade moves that `generate_legal` had already been proven to
reject without touching the position. It now shares `keeps_legal`, so §2's 92.5M-candidate argument
applies to it as well, and a double-check mask derived from the same `attackers_to` scan rejects
every non-king candidate in those nodes.

Measured against the immediately preceding tree: **+2.65% mean nps (median +2.30%, 8/8 pairs)**,
`benches/nps-ab-2026-12-10-5/`; reproduced at +2.90%/+3.05% (7/8) in `…-4/`.

**Why the gain is smaller than the 92.5M figure suggests.** Most `has_legal_move` calls happen at
quiescence leaves where the side to move is *not* in check (the check share of probes is small), and
in-check probes are dominated by king moves, which the prefilter must pass through by design. The
92.5M count belongs to the tactical generator's filter, not to the probe.

**Harness defect found while validating this.** `scripts/fuzz_legal_differential.py` placed random
material and treated python-chess's `IMPOSSIBLE_CHECK` / `TOO_MUCH_MATERIAL` verdicts as engine
mismatches, so its result tracked the seed, not the engine (the pre-branch binary failed identically
on seeds 1–5). The corpus now filters through `STATUS_VALID`; `scripts/test_fuzz_legal_corpus.py`
pins the behaviour and fails against the old generator.
