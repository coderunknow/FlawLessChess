# Ablation switch (`FLAWLESS_ABLATE`)

Diagnostic mechanism for measuring how much each heuristic of this engine contributes. It is
**not** a user-facing feature and it is **not** a way to weaken the shipped engine: the default
build has it switched off.

## Usage

The engine reads one environment variable at start-up:

```text
FLAWLESS_ABLATE=space,outpost
```

The value is a comma-separated list of term names. Every listed term is disabled in that
process. The variable is read exactly once per process, so a running search cannot change
behaviour half-way through a game.

```bash
# Full engine (default).
./target/release/flawless uci

# Same binary with the space term switched off.
FLAWLESS_ABLATE=space ./target/release/flawless uci

# Two terms at once; unknown names are ignored.
FLAWLESS_ABLATE=space,outpost,typo ./target/release/flawless uci
```

## Terms

| Term          | Effect when disabled                                                     | Location            |
|---------------|--------------------------------------------------------------------------|---------------------|
| `space`       | The `space` evaluation term contributes nothing to the score.            | `src/eval.rs`       |
| `counter_move`| The counter-move heuristic is neither recorded nor used for move order.  | `src/search.rs`     |
| `outpost`     | The `outpost` evaluation term contributes nothing to the score.          | `src/eval.rs`       |
| `pawn_structure` | The free-path passer refinement contributes nothing (classic isolated/doubled/passed terms stay on). | `src/eval.rs` |
| `fortress`    | The fortress corridor clamp is not applied (F1/F2 recognition is inert). | `src/eval.rs`       |
| `progress`    | The positional-progress ordering bonus is never computed or applied.     | `src/search.rs`     |
| `htn`         | The HTN root-ordering bias is never computed or applied.                 | `src/htn.rs`        |
| `king_safety` | The pawn-shelter and attack-unit danger scores are not added to the totals. | `src/eval.rs`    |
| `king_danger` | The research attacker-weighted danger term is not added to the totals.   | `src/eval.rs`       |

Unknown or empty names are ignored: a typo can never silently disable a different term. The
shipped default (variable unset) disables nothing.

## Opt-in terms (`FLAWLESS_MODULES`) and research terms

`pawn_structure`, `fortress`, `progress`, `htn` and `king_safety` are **modules**: they ship
OFF by default and are enabled with `FLAWLESS_MODULES=all|<csv>` (the ablation switch still
disables anything, and wins over the enable). `all` is exactly that registered five-term block
(candidate M / ENGINE-7). `king_danger` is a **research term** (PREREGISTRATION.md "D1"):
opt-in by explicit name only (`FLAWLESS_MODULES=all,king_danger` or `FLAWLESS_MODULES=king_danger`),
never swept into `all`, so the accepted module build stays reproducible from flags. When
`king_danger` is active it supersedes the `king_safety` term's danger component (the two danger
models never add up); the pawn-shelter component belongs to `king_safety` alone.

## Design guarantees

* **Default off.** With `FLAWLESS_ABLATE` unset the mask is `0` and every term behaves exactly as
  it does in a normal build. A regression test asserts this
  (`outposts_follow_the_classical_definition_and_are_colour_symmetric`).
* **Process-wide and read once.** The mask is computed once from the environment and cached in a
  `OnceLock`. The evaluation reads one bit mask per side and the search captures it once per
  `Searcher`, so the hot path pays an atomic load and a bit test — never a string comparison.
* **Baseline unaffected.** The pinned baseline commit `6ab5b33` predates this module and ignores
  the variable entirely. A benchmark can therefore hand the same environment to both engines:
  the baseline plays exactly as it always does.
* **Deterministic.** The switch only changes which terms contribute to the score. It never
  changes the search's determinism or the move ordering contract of the remaining heuristics.

## Measuring a term

The relative benchmark harness (`scripts/relative_benchmark.py`) inherits the environment of the
runner, so an ablation run is the same benchmark with one extra variable set:

```bash
# Full candidate versus the pinned baseline.
python scripts/relative_benchmark.py run --profile quick \
  --candidate ./target/release/flawless --baseline ./baseline/flawless \
  --opening-suite benches/openings-20.txt --seed 20261124 \
  --candidate-sha "$CANDIDATE_SHA" --baseline-sha "$BASELINE_SHA" --out bench/full

# Same games, with the space term switched off in the candidate.
FLAWLESS_ABLATE=space python scripts/relative_benchmark.py run --profile quick \
  --candidate ./target/release/flawless --baseline ./baseline/flawless \
  --opening-suite benches/openings-20.txt --seed 20261124 \
  --candidate-sha "$CANDIDATE_SHA" --baseline-sha "$BASELINE_SHA" --out bench/no-space
```

The two runs use the same seed and the same opening suite, so the schedule is identical and the
comparison is paired over the openings.

**The difference between the two summaries is a screening estimate, not a measured contribution.**
The same openings do not make fixed-movetime games reproducible: the reached depth depends on the
machine speed and the timing jitter, so the played games differ between runs even with the same seed.
The hosted ablation study is the concrete demonstration: every variant came out INCONCLUSIVE with
completely overlapping intervals, so the study could not distinguish the variants from noise at that
sample size.

A term's contribution is only established when the difference between the ablated and the full engine
is large compared with the profile's own run-to-run spread on an *unchanged* engine, and when the
paired difference over the shared openings is itself significant. Until then, report the difference as
an estimate and say plainly that the measurement is inconclusive.

**Ablation output is a diagnostic, not a strength claim.** It says how much a term moves the
score of a fixed opponent pool; it is not a rating, and a term that measures as "important" does
not by itself prove that the engine got stronger with it.

## The ablation mask is part of the evidence record

The mask selects which evaluation terms are active, so it is part of the identity of a measured
candidate. Two runs with the same commit and the same seed still differ when the mask differs,
so the mask is recorded in the metadata written **before** the first game starts:

* `scripts/match.py` writes `flawless_ablate` into the batch manifest. The value is the effective
  value of the environment variable, including the unset case (recorded as the empty string).
* `scripts/relative_benchmark.py` writes `flawless_ablate` into the run manifest, together with
  `flawless_ablate_applies_to`, which names the candidate as the only engine that honours it.

The aggregation step refuses to combine replicates whose masks differ, so a full run and an
ablated run can never be pooled into one summary by accident. An unset mask and a mask of `""`
mean the same thing: no term is switched off.

## Source

* `src/ablation.rs` — the switch, the mask, and its unit tests.
* `src/eval.rs` — the `space` and `outpost` terms consult the mask.
* `src/search.rs` — the counter-move heuristic consults the mask.
