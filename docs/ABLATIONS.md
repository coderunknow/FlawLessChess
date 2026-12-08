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
| `htn`         | The fault-based heuristic threat-net nudges are never applied.           | `src/search.rs`     |
| `king_safety` | The attack-unit king-safety score contributes nothing to the score.      | `src/eval.rs`       |
| `king_danger` | The attacker-weighted king-zone danger term contributes nothing.         | `src/eval.rs`       |
| `king_attack` | The attacker-material-weighted king-sphere danger term contributes nothing. | `src/king_attack.rs` |
| `continuation_history` | Continuation history is neither recorded nor used for quiet-move order (the previous move's context is ignored). | `src/history.rs`, `src/search.rs` |
| `capture_history` | Capture history is neither recorded nor used; captures order by SEE alone inside their bands. | `src/history.rs`, `src/search.rs` |

Registry note (2026-12-05): `history_lmr` is **removed** from the registry. The
behaviour it switched (the history-aware LMR refinement) was reverted after protocol 4
came back INCONCLUSIVE (commit `462bd65`), leaving the entry a no-op: ablating it
measured nothing while the harness recorded an ablation. Historical protocol-4
records (PREREGISTRATION.md, benches/evidence) are unchanged. A regression now
requires every registry term to have a live consumer and the Rust/Python
vocabularies to match.

Unknown or empty names are ignored **by the engine**: a typo can never silently disable a
different term. The shipped default (variable unset) disables nothing. The benchmark harness
(`scripts/relative_benchmark.py`) is stricter on purpose: its `--candidate-ablate` option
**fails closed** on an unknown name, so a typo can never silently run the full engine while the
manifest claims an ablation, and it refuses a runner-level `FLAWLESS_ABLATE` outright — the
per-engine option is the only way to ablate a benchmark run.

## Modules (`FLAWLESS_MODULES`)

Seven evaluation/search refinements are available behind `FLAWLESS_MODULES` (accepted values:
comma-separated term names or `all`; see `src/ablation.rs` `MODULE_TERMS`). Six ship
**opt-in**; `king_attack` ships **enabled by default** since the 2026-12-06 evidence-driven
upgrade (it prices the SQYGYC2X mating net that the default evaluation missed —
`benches/diagnostics/lichess-2026-12-06/phase2-root-causes.md` RC1) and is switched off per
process with `FLAWLESS_ABLATE=king_attack`:

| Module term   | Effect when enabled                                                      | Location            |
|---------------|--------------------------------------------------------------------------|---------------------|
| `pawn_structure` | Isolated/doubled penalties and the free-path passer refinement are applied. | `src/eval.rs`   |
| `fortress`    | The fortress corridor clamp is applied to the tapered score.             | `src/eval.rs`       |
| `progress`    | The positional-progress ordering bonus is computed and used.             | `src/search.rs`     |
| `htn`         | The heuristic threat-net move nudges are applied (depth ≥ 6).            | `src/search.rs`     |
| `king_safety` | The attack-unit king-safety score is applied (mg full, eg quarter).      | `src/eval.rs`       |
| `king_danger` | The attacker-weighted, geometry-based king-zone danger term is applied (mg full, eg quarter; one tempo per attack unit). | `src/eval.rs` |
| `king_attack` | **(default ON)** The attacker-material-weighted pressure on the clipped 5x5 sphere around the king is applied (mg full, eg quarter; quadratic response). | `src/king_attack.rs` |

Default: with `FLAWLESS_MODULES` unset the mask is `src/ablation.rs::DEFAULT_MODULES` =
`king_attack` only, and every other module term contributes nothing. With
`FLAWLESS_ABLATE=king_attack` as well, no module term contributes and the fixed-depth bench
reproduces the ENGINE-8 identity (`cb367fdefc74746e`) byte-exactly; the shipped default
itself is ENGINE-9 (`a5705924fdd4b5d1`, the identity pinned in
`.github/workflows/anchor-verify.yml`). `FLAWLESS_ABLATE`
always wins over `FLAWLESS_MODULES`: a term listed in both is disabled.

## Design guarantees

* **Ablation is opt-out, never opt-in.** With `FLAWLESS_ABLATE` unset nothing is ablated and
  every term behaves exactly as it does in a normal build (including the default-on
  `king_attack`). A regression test asserts this
  (`outposts_follow_the_classical_definition_and_are_colour_symmetric`).
* **Process-wide and read once.** The mask is computed once from the environment and cached in a
  `OnceLock`. The evaluation reads one bit mask per side and the search captures it once per
  `Searcher`, so the hot path pays an atomic load and a bit test — never a string comparison.
* **Each side pinned explicitly.** Whether a baseline honours `FLAWLESS_ABLATE` depends on its
  commit: `6ab5b33` predates the switch and ignores it entirely, while the milestone baselines
  `ced0fc2` / `98e5cd9` and the move-ordering baseline `3a2324a` DO read it. The harness
  therefore pins each engine process to an **explicit** ablation mask (`--candidate-ablate` for
  the candidate, `--baseline-ablate` for the baseline, default the **explicit empty** mask), so
  no side can ever be altered by the runner environment: every baseline plays its full,
  nothing-disabled evaluation exactly as registered unless a run deliberately asks for a
  same-commit ablation A/B (one binary, one term on for one side and off for the other).
* **Deterministic.** The switch only changes which terms contribute to the score. It never
  changes the search's determinism or the move ordering contract of the remaining heuristics.

## Measuring a term

The relative benchmark harness (`scripts/relative_benchmark.py`) ablates through an explicit
per-engine option; both engine processes are handed their ablation mask explicitly, so an
inherited runner environment can never alter either engine unnoticed. A runner-level
`FLAWLESS_ABLATE` is refused (with a pointer to the option below).

```bash
# Full candidate versus the pinned baseline.
python scripts/relative_benchmark.py run --profile quick \
  --candidate ./target/release/flawless --baseline ./baseline/flawless \
  --opening-suite benches/openings-20.txt --seed 20261124 \
  --candidate-sha "$CANDIDATE_SHA" --baseline-sha "$BASELINE_SHA" --out bench/full

# Same games, with the space term switched off in the candidate process
# (the baseline process keeps the explicit empty ablation mask unless told otherwise).
python scripts/relative_benchmark.py run --profile quick \
  --candidate ./target/release/flawless --baseline ./baseline/flawless \
  --opening-suite benches/openings-20.txt --seed 20261124 \
  --candidate-sha "$CANDIDATE_SHA" --baseline-sha "$BASELINE_SHA" \
  --candidate-ablate space --out bench/no-space

# Same-commit ablation A/B on any term: ONE binary, the candidate runs with the
# term on, the baseline with the term ablated. This is the protocol-4 design
# (PREREGISTRATION.md, 2026-12-04 (4), which measured `history_lmr` this way).
python scripts/relative_benchmark.py run --profile extended \
  --candidate ./target/release/flawless --baseline ./target/release/flawless \
  --opening-suite benches/rating-openings-100-batchA.txt \
  --opening-suite benches/rating-openings-100-batchB.txt \
  --candidate-sha "$CANDIDATE_SHA" --baseline-mode same-commit \
  --baseline-ablate space --seed 20262041 --out bench/term-ab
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

* `scripts/match.py` writes `flawless_ablate` into the batch manifest (the runner-level value,
  including the unset case, recorded as the empty string) and `flawless_ablate_effective` with
  the mask of EACH engine process (a `--white-env`/`--black-env` override wins over any
  inherited value, matching how the process is actually started).
* `scripts/relative_benchmark.py` writes `flawless_ablate` / `candidate_ablate` (the
  `--candidate-ablate` value) and `baseline_ablate` (always the empty mask) into the run
  manifest, plus the effective term lists, together with `flawless_ablate_applies_to`, which
  names the candidate as the only engine that honours the switch.
* `scripts/relative_benchmark.py` likewise writes `flawless_modules` (+ `flawless_modules_applies_to`)
  into the run manifest, so a module-ON candidate (e.g. Candidate N's `FLAWLESS_MODULES=king_danger`
  screening dispatches) is distinguishable from a default-off run of the same commit. The
  aggregation refuses to combine replicates whose module masks differ, exactly as for ablation
  masks; `relative-benchmark.yml` validates a dispatched module spec against the module vocabulary
  (`MODULE_TERMS` in `src/ablation.rs`) and hands it to the quick/screen matrix variant and to the
  extended candidate.

The aggregation step refuses to combine replicates whose masks differ, so a full run and an
ablated run can never be pooled into one summary by accident. An unset mask and a mask of `""`
mean the same thing: no term is switched off.

The **module** mask (`FLAWLESS_MODULES`) is part of the evidence record in the same way, and one
step further: it can differ *between the two engines of a single match*, because the paired A/B
screen runs ONE binary in two configurations (a module on for the candidate, off for the
baseline).

* `scripts/match.py` accepts `--white-env KEY=VALUE` / `--black-env KEY=VALUE` and hands the
  overrides to the spawned engine process only. The batch manifest records `engine_env` and the
  effective `flawless_modules` of each side.
* `scripts/relative_benchmark.py` accepts `--candidate-modules` / `--baseline-modules` and records
  them as `candidate_modules` / `baseline_modules` in the run manifest.
* The aggregation step refuses to combine replicates whose module masks differ, so a module-on run
  can never be pooled with a module-off run.

## The paired same-commit baseline (`baseline_mode: "same-commit"`)

A module term cannot be measured against the **pinned** baseline. The pinned reference commit
`6ab5b33` predates the module switch altogether — it has no `src/ablation.rs` at all — so a
"candidate with the module on versus the pinned baseline" comparison measures the module **plus
every other difference between the two commits**. It is a commit-to-commit comparison, not a
module measurement.

The paired same-commit baseline measures the module alone: the baseline **is the candidate's own
binary**, started a second time in a second configuration. The two engine processes are the same
executable; the only thing that differs between them is the module mask each one was handed.

```jsonc
// benches/benchmark-request.json
{
  "schema": 1,
  "profile": "screen",
  "seed": 20261202,
  "baseline_mode": "same-commit",
  "variants": [
    {
      "name": "full",
      "ablate": "",
      "modules": "king_attack",   // the CANDIDATE process
      "baseline_modules": ""      // the BASELINE process (the same binary, module off)
    }
  ],
  "opening_suites": ["benches/openings-20.txt"]
}
```

The workflow builds the candidate once, hands `--baseline-mode same-commit` to
`scripts/relative_benchmark.py`, and lets the harness start the same binary twice. The rules
that make the comparison honest are enforced, not documented-and-hoped-for:

* the resolver refuses a same-commit request with more than one variant or with two identical
  effective configurations — same module masks AND same ablation masks would measure nothing
  (the two sides may differ on either axis or both);
* the harness refuses a same-commit run whose baseline is a *different* executable: the baseline
  must be the same file, or a copy with an identical SHA-256 digest;
* the baseline commit and the baseline reference of a same-commit run are the candidate commit,
  and each side is handed its own explicit ablation mask (the baseline defaults to the empty
  mask; `--baseline-ablate` exists for a deliberate same-commit ablation A/B);
* the aggregation refuses to pool a pinned replicate with a same-commit replicate: they measure
  different things and must never become one number.

The published summary names the configuration that was measured — the baseline mode, the
baseline reference, the module mask of each side and the digest of each binary — so a reader of
the comment can tell a paired module A/B run from a commit-to-commit comparison without opening
the artifact.

## Source

* `src/ablation.rs` — the switch, the mask, and its unit tests.
* `src/eval.rs` — the `space` and `outpost` terms consult the mask.
* `src/king_attack.rs` — the `king_attack` module term (attacker-material weighted king-sphere pressure).
* `src/search.rs` — the counter-move heuristic consults the mask.
* `src/history.rs` — the continuation- and capture-history tables and their gravity updates.
