# Changelog

All notable changes are documented here. SemVer 2.0.0. Versions before the V1 release gate are `0.x`.

## [Unreleased] — Lazy SMP and workflow linting (2026-12-16)

### Added
- **UCI `Threads` now supports 1–64 workers (default 1)** through Lazy SMP. Helpers use private histories, share an atomic transposition table, and participate in one exact aggregate `go nodes` limit; pondered finite node budgets are rebased at `ponderhit`.
- **`flawless bench --threads N`** runs the fixed twelve-position, depth-10 benchmark at a selected worker count and records `threads=N` in its evidence fingerprint.
- CI now lints every GitHub Actions workflow with the exact-pinned `@kjanat/actionlint@1.17.1` package. A small Python wrapper is shared by local and CI runs, and regression tests pin discovery, version selection, fail-closed behavior, and CI wiring.

### Fixed
- `relative-benchmark.yml` consumed `needs.request.outputs.modules` without declaring the request job output. The resolver output is now forwarded explicitly, with a workflow regression that checks producer and consumer together.
- README capability/limitation notes now describe the supported SMP range instead of claiming the engine is single-threaded.

### Tests
- Release Rust suite (319 unit tests plus integration binaries) and debug/release all-target Clippy passed on the candidate; workflow linter (11 files), workflow-injection tests (406 checks), and the new wrapper tests (5) passed locally.
- A fresh same-configuration benchmark comparison against the frozen PR-head baseline is in progress; no speedup or playing-strength claim is made until it is analyzed.

## [Unreleased] — standard UCI book/time options (2026-12-14)

### Added
- **`OwnBook`** is now the advertised, standard opening-book toggle. The previous `Book` setter remains accepted as a compatibility alias but is no longer advertised as a separate option.
- **`Move Overhead`** (0–5000 ms, default 0) reserves configured GUI/network time from the engine's own clock budget. Explicit `go movetime` requests stay exact, and a `ponderhit` reuses the setting snapshotted for its original `go ponder`.

### Tests
- New clock-plan unit coverage checks zero-value identity, side-specific subtraction, saturation, option bounds, exact `movetime`, and the `ponderhit` snapshot.
- UCI process tests cover option advertisement, invalid-value retention, and `OwnBook` disable/re-enable; the legacy `Book` setter remains exercised. Five interleaved, CPU-pinned A/B pairs preserved the fixed-benchmark signature and node count; throughput evidence is inconclusive (mean NPS −0.82%, 2/5 wins), with no strength claim.

## [Unreleased] — transient-history safety and PGN JSONL/UCI export (2026-12-14)

### Fixed
- **Transient legal-move and perft probes no longer mutate game history.** Move application now
  distinguishes search/game moves that enter the repetition history from temporary legality and
  perft probes that only need board state. Undo records which path was taken and only pops a hash
  when the move actually pushed one; nested tracked/untracked sequences are covered in
  `src/position.rs` and `tests/transient_history.rs`.
- **PGN structure errors now fail explicitly.** Unterminated brace comments and unmatched opening
  or closing variation parentheses return parse errors instead of silently accepting truncated
  movetext.
- **Search-ordering profiling calls are counted.** `profile-search` previously emitted a nonzero
  ordering timer with a zero call count; a feature-gated regression test now exercises the real
  ordering function and verifies the counter increments.

### Added
- `flawless pgn --format json <file|->` emits versioned JSON Lines, with escaped headers,
  result, SAN/UCI main-line moves, replayable UCI `position` command, and final FEN. The
  `--format uci` form emits one position command per game, including custom FEN starts.
- A python-chess-backed CLI oracle suite is run in CI on Linux and Windows, covering randomized
  replay equivalence, all output formats, escaping, custom FENs, and malformed PGN/arguments.

### Tests
- Focused Rust PGN/history/profiler tests, the PGN Python oracle, legal-position corpus, and workflow-injection regressions passed. Default/all-features release and debug validation, locked release build, and local regression suites passed for the candidate.
- At the time of this entry, the clean exact-head comprehensive final gate and hosted CI were still pending. Five interleaved pinned A/B pairs preserved the benchmark signature and 49,989,600-node count; the candidate's mean NPS was +0.64% vs. baseline and won 3/5 pairs. Treat this as inconclusive/no robust throughput gain, not a strength or rating result.

## [Unreleased] — optional UCI features: Skill Level, UCI_ShowWDL, Debug Log File, eval cache (2026-12-13, branch `arena/c658a58b-flawlesschess`)

### Added
- **`Skill Level 0..=20` (default 20) / `UCI_LimitStrength` / `UCI_Elo 1320..=2850`** — opt-in
  strength handicap for sparring. Below full strength the search runs under a depth cap
  (`6 + level`), skips the opening book, and replaces the strict root pick with a seeded
  softmax over root-move scores (temperature `50 + 40·(19 − level)`; the seed is the
  position hash), while forced mates are still taken at every level and only legal moves
  are played. `UCI_LimitStrength`+`UCI_Elo` map linearly onto the same 0..=20 scale and
  combine with `Skill Level` as `min(skill, elo→skill)`. At level 20 the engine is
  bit-identical to the default search (bench signature `3bf8b925538adbe2` / 49,989,600
  nodes unchanged). Weak levels keep exact root-move scores on purpose: the root sweep
  runs with full windows so fail-low moves are never clamped at the alpha edge.
- **`UCI_ShowWDL` (default false)** — appends `wdl W D L` (per mille, sums to 1000) to
  `info` lines after `score`, from a display-only logistic + draw-curve model calibrated
  at cp = 0 (240/520/240), ±100 (629/250/121) and ±200 (937/28/35); mate scores are fully
  decided. The model never feeds the search (`src/wdl.rs`).
- **`Debug Log File <path>`** — mirrors the complete UCI traffic (">> " sent / "<< "
  received) into the given file; an empty value closes it, a failed open keeps the
  previous log active, and it is thread-safe against the search/UCI writer thread.
- **Per-search evaluation cache** (`src/search.rs`, always on): `ClassicalEvaluator::evaluate`
  is a pure function of (position, halfmove clock), so its value is memoized in a
  direct-mapped 1 MiB cache (65,536 × 16-byte slots, key = Zobrist hash + halfmove clock;
  the clock matters because the KPK overlay enforces the fifty-move rule). Value-identical
  to the uncached search up to the 64-bit Zobrist collision bound: the bench signature and
  node total are exactly unchanged, and 105 randomized positions (2 seeds, depths 5 and 7)
  match the uncached binary move-for-move, score-for-score, node-for-node. Measured on the
  pinned bench protocol: **+5.6% mean nps (+4.9% median, 9/10 paired wins)**
  (see `benches/nps-ab-2026-12-13-evalcache/`).

### Tests
- `tests/skill_level.rs` (13: option handshake, level-20 identity, fixed-depth determinism,
  forced mate at levels 0/5/12/19, depth-cap bound, legality across 5 FENs × 3 levels,
  UCI_Elo alias + clamping, out-of-range reporting, WDL default-off/format/sum, debug-log
  both directions/close/bad path), 7 `skill_tests` + 2 `eval_cache_tests` unit tests in
  `src/search.rs` (softmax invariants incl. mate collapse, book bypass below 20, full-strength
  identity, cache/evaluator equivalence incl. halfmove-keyed slots), `wdl` unit tests (anchors,
  sign symmetry, monotonicity, sum invariant, mate handling) and `elo_to_skill` / effective-skill
  unit tests in `src/uci.rs`. Suite total 503 tests (473 baseline + 30).

## [Unreleased] — bounded quiescence + `go perft` + external book (2026-12-13, branch `arena/4200f794-flawlesschess`)

### Fixed
- **Runaway quiescence in queen-rich positions (F-2026-12-13-a).** The quiet queen-trap
  layers (flights / quiet threats / quiet mates) could re-open at every queen-attacked node
  reached through a non-consuming move, so a single quiescence entry grew geometrically: the
  fuzz finding FEN answered `go depth 1` only after >60 s / 348 M nodes. A per-entry budget
  (`QUIET_LAYER_BUDGET` = 65,536 quiet-layer nodes per quiescence tree, shared counter on the
  searcher) now falls back to capture-only quiescence past the cap. The finding answers in
  **8.4 s / 9,572,710 nodes** with the python-chess-proven mate in 2 (`b5d3`). Bench value
  identity is exact: signature `3bf8b925538adbe2` and 49,989,600 nodes unchanged (measured
  envelope: 22,301 quiet nodes per entry max on Kiwipete — 2.94× headroom, pinned by tests).

### Added
- **`go perft <depth>`** — standalone UCI divide diagnostic (0..=64) under a 64 M visit cap:
  per-move counts, a summary with `status=complete|visit-limit` (partial counts are stated
  lower bounds), `bestmove 0000`. Malformed, mixed (`go depth 3 perft 2`) and out-of-range
  forms fail closed with a syntax notice and never start a search; the GUI's position is
  never consumed (the divide runs on a clone). `perft_divide_limited` mirrors `perft`
  node-for-node; the CLI `divide` values are unchanged.
- **`setoption name Book File value <path>`** — external opening book in a strict text
  format (`<fen> | <best-uci> | [<ponder-uci>]`, `#` comments). The first invalid line (bad
  FEN, malformed/illegal move or ponder, duplicate position) rejects the whole file with an
  error naming the line and the previously active book is kept; an empty value restores the
  embedded book. Loaded recommendations are legality-verified at load time.
- **`Clear Hash` button** — standard UCI option; clears the transposition table (the running
  search is joined first, exactly like a Hash resize) and acknowledges with `info string hash
  cleared`.
- **`Ponder` check option** — advertised and accepted so GUIs stop seeing it as unknown;
  pondering itself remains available through `go ponder`/`ponderhit` and is decided by the
  GUI.

### Tests
- `tests/quiescence_budget.rs` (3: pathology node-count/mate/budget pins, Kiwipete and
  startpos quiet-layer envelope pins), `tests/go_perft_uci.rs` (3: exact divide + position
  preservation, malformed fail-closed matrix, visit-cap honesty), 4 `perft_divide_limited`
  unit tests, 3 `Book::from_file` unit tests, 3 `book_uci.rs` lifecycle/rejection tests,
  `clear_hash_and_ponder_options_are_advertised_and_accepted`, plus the two CodeRabbit
  review fixes (`from_file_strips_inline_comments_after_the_fields`,
  `setoption_value_substring_preserves_internal_whitespace`,
  `book_file_path_with_repeated_spaces_is_preserved`). Suite 453 → 473.

## [Unreleased] — `go mate N` + PGN reader (2026-12-13)

### Added
- **`go mate N`** — the standard UCI mate limit is now implemented (previously parsed and
  ignored). The search stops iterative deepening as soon as a forced mate in at most `N` moves is
  proven (`score >= MATE_SCORE - (2N-1)`), for single-PV non-infinite searches. `N` is clamped to
  `1..=128`; `0`, negative, non-numeric and too-large values are reported on stdout and ignored.
  The opening-book shortcut and the bare-`go` auto-infinite rule exclude `mate_in`.
- **`flawless pgn <file|->`** — a `std`-only PGN reader (`src/pgn.rs`). It parses one or more
  games, strips comments (`{...}` and `;` line comments), nested variations, NAGs and move
  numbers, replays the main line with the engine's own legal-SAN movegen, and prints headers,
  result, moves and the final FEN. Illegal or ambiguous SAN is an error naming the token and the
  FEN (never a silent skip).

### Fixed
- **`Position::to_fen` en-passant field.** The target square is now written only when a legal
  en-passant capture exists (the same FIDE "same position" rule the Zobrist hash already uses),
  instead of after any double pawn push. The engine's FEN now agrees with python-chess and with
  its own repetition semantics.

### Tests
- `go_mate_stops_at_the_proven_mate_distance`, `go_mate_one_does_not_stop_on_a_mate_in_two`,
  `go_mate_rejects_invalid_values_visibly`, `unknown_go_token_is_reported_on_stdout`,
  `parse_mate` unit asserts, 11 PGN unit tests, `scripts/test_pgn_reader.py` (python-chess-checked),
  `fen_ep_field_requires_a_legal_capture`. Suite 438 → 453, all green.

## [Unreleased] — opening book + singular extension (2026-12-12)

### Added
- **Embedded opening book (`src/book.rs`).** A curated, hash-keyed opening book applied at the
  root of clock searches only. Entries are authored as move paths from the start position and
  replayed with the engine's own `make_move`, so there is no FEN transcription risk. A
  recommendation is re-verified for legality (and the ponder reply re-verified after the move is
  played), so a Zobrist collision or stale entry degrades to an ordinary search instead of an
  illegal move. **Gate:** the book is consulted only for a real clock search (`go wtime/btime`)
  with no explicit depth/nodes/movetime bound and not held open (no `infinite`/`ponder`);
  fixed-depth/node/movetime and hold-until-stop searches always search (preserves the exact-node
  and ponder tests). UCI option `Book` (check, default true) toggles it; malformed values are
  reported on stdout. Compile-time asserts: every path move is legal, no two entries share a hash.
- **Singular extension (`src/search.rs`).** When the root TT move is a fail-high candidate at a
  non-PV, non-check node of depth >= 3, it is probed at reduced depth; if it still fails high, it
  is "singular" and re-searched at depth+1. The extended score is a valid lower bound (the node
  value is the max over all moves, >= the TT move's score >= beta), so the fail-high cutoff is
  sound. The extension consumes one unit of the shared `EXT_BUDGET`, bounding a chain of singular
  extensions along one line. **Verified strength change:** at startpos depth 10, SE extends `e2e4`
  to depth 11 and finds it genuinely better than `b1c3` — a depth-11 search of `e2e4` scores cp 25
  in BOTH the baseline and the SE build (identical PV), while baseline depth-11 `b1c3` scores cp
  21. The baseline depth-10 comparison (`b1c3` cp 20 > `e2e4` cp 19) is too shallow to see
  `e2e4`'s advantage; SE reveals it one ply earlier. At depth 12, SE's `d2d4` (cp 21) PV
  transposes to the baseline `b1c3` line, confirming soundness.
- **`singular_extensions` profile counter** (`src/prof.rs`), folded and reported in the
  `profile-search` summary.

### Fixed
- **`depth10_bestmove_anchor` startpos anchor updated** to the verified SE result (`e2e4`,
  3,899,671 nodes). The two trivial anchors (king-only, Qb8 mate) are unaffected: SE never
  triggers on them.

### Performance — shared king-check facts (value-identical)
- **One attacker scan per node instead of two (or three).** Previously every node called
  `in_check` (a full enemy-attacker probe of the king square) and then the move generator
  (`generate_legal` / `generate_legal_tactical`) recomputed the same attacker set via
  `king_check_facts` → `attackers_to`; the quiescence fast leaf additionally paid a third scan
  from `has_legal_facts` for its stalemate check. `KingCheckFacts` are now computed ONCE per node
  and shared with the generator and the stalemate predicate, via `generate_legal_with_facts`,
  `generate_legal_tactical_with_facts`, and `has_legal_move_with_facts`
  (`src/search.rs`, `src/movegen.rs`). The facts depend only on the current occupancy and side,
  and `pos` is not mutated between the check test and the consumer call (the make/unmake legality
  probes restore it exactly), so every move list and existence answer is identical. **Verified
  value-identical:** the depth-10 bench signature is unchanged (`3bf8b925538adbe2`, 49,989,600
  nodes — the exact same tree, PVs, scores, and node counts as the SE build); the full suite is
  green with the unit test `shared_facts_legal_equals_standalone_legal` pinning both the legal
  and tactical shared-facts lists against the standalone generators across 13 tricky positions
  (pins, ep, double check, castling).

## [Unreleased] — allocation-free move lists, packed ordering, artifact selfcheck (2026-12-12)

### Performance — +9.58% nodes/s (value-identical), 5/5 interleaved pairs
Baseline frozen before any change: commit `9647542` (`origin/main`), binary sha256
`20c95106006e4b14ede35b51b029c684bcbceca70f7739aac7382a26c5b2d156`, config `flawless bench`
(12 fixed positions, depth 10, 28,293,211 nodes), `taskset -c 0`, alternating A/B order.
Measured on the accumulated stack: mean **+9.58%**, median +10.48%, range +7.92%…+11.03%.
Raw runs and per-pair table: `benches/nps-ab-2026-12-12/`.

- **`MoveList` is lazily initialised (value-identical).** The backing arrays are `MaybeUninit` and
  only `0..len` is ever read, through `from_raw_parts` slices bounded by a now-**private** `len`.
  This removes a ~2.3 KiB `memset` from every `MoveList::new()`, and the search builds one per
  generated node. `truncate` is the only way to shrink and cannot grow the initialised prefix.
- **Move ordering sorts one packed `u64` per candidate (value-identical).** Score, complemented
  colour-relative tie key and the move payload live in one self-describing word, so a single
  unsigned comparison replaces a three-array comparison chain and the per-call key-array fill
  disappears. The sort words are themselves filled through `MaybeUninit`, removing a further
  2.7 KiB of zeroing per node. Order is byte-identical, including the S-14 tie rule.
- **One king-attack scan per node instead of three (value-identical).** `build_legal`,
  `build_legal_tactical` and `has_legal_move_inner` each ran `is_attacked` plus two `attackers_to`
  scans of the same king square; `KingCheckFacts` derives attacked / double-check / single-check-ray
  from one `attackers_to`.
- **Fewer redundant searches and lookups (value-identical).** The repetition branch uses
  `has_legal_move` instead of building the full legal list; `is_attacked`, `attackers_to` and
  `see_square_attacked` skip the magic lookup when the side owns no piece on that geometry;
  SEE's promotion ranks are hoisted out of its recapture loop.
- **`is_repetition` scans the history directly (value-identical)** and stops at the first prior
  occurrence, replacing a `rev`/`take`/`filter`/`count` chain on a ~22M-call path.

### Added
- **`flawless selfcheck`** — audits eval colour symmetry over the 302 mirror pairs, four literal
  classical perft gates, and a `generate_legal` vs full make/unmake differential on all 302
  positions, from data compiled into the binary. No harness, no fixture files on disk, no Python,
  so it audits the artifact a release uploads. **CI runs it fail-closed** next to the bench.
- **UCI `hashfull`** on every `info` line, sampled once per depth over the conventional 1000-entry
  window and counting current-generation entries only.

### Tests
- Suite 415 → 425: `move_list_tests` (lazy-init prefix, `truncate` shrink-only, capacity bounds as
  compile-time assertions), `ordering_word_tests` (the single-comparison sort depends on the score
  half being monotone, the tie key being COMPLEMENTED, and the payload sitting strictly below the
  comparison shift — each of those was violated at least once during this work),
  `hashfull_counts_only_current_generation_entries`, `cli_selfcheck` (2 process tests) and
  `hashfull_is_reported_on_every_iteration_line`.

### Rejected (recorded in `FAILURE_LEDGER.md`)
Four attempts were measured and reverted rather than merged: a pin-line fast path in `keeps_legal`
(moved 162 nodes on bench position 0), a king-first material/PST scan (+0.13%, within noise), a
branchy `sparse` pre-test (−0.48%, 1/4) and a corner-mask guard around the castling-rights loop
(−0.29%, 2/5). The last three share one lesson: at `opt-level 3` with `codegen-units=1`, replacing
an unconditional ALU op with a data-dependent branch loses on this workload.

---

## [Unreleased] — mate-gate prefilter + space rank table (2026-12-11)

### Performance
- **King-attack pricing fused into the mobility pass (value-identical).** `search_total` priced the
  `king_attack` term by calling `king_attack::danger` once per side, which regenerated every enemy
  attack set that the other side's mobility pass had just computed. The search path now accumulates
  each side's attacker units against the enemy king sphere during that same pass
  (`ColorEval::ka_units`), then applies the identical quadratic response
  (`king_attack::danger_from_units`) and adds the term with the same `mg += ka`, `eg += ka / 4`
  expressions the inline path uses. The breakdown and tuner path is unchanged.
- **Packed space table (value-identical).** The per-rank space table stores the full sum (low 32
  bits) and the half sum (high 32 bits) in one `u64`, halving the lookups per attack set (16 to 8).
  All weights are non-negative and compile-time checked, so the fields never borrow from each other.
- **Slider lookups without bounds checks (value-identical).** `rook_attacks` and `bishop_attacks`
  mask the square index with `& 63`, the identity for every valid square, so the 64-entry per-square
  loads carry no bounds checks. The magic-versus-walker exhaustive test still covers the tables.
- **Measured (sandbox, 2 shared vCPU, pinned `taskset -c 0`):** `bench_eval` (300,000 evaluations
  per position, three runs) about 13% lower ns per evaluation. Whole-engine `flawless bench`, ten
  interleaved base/new pairs: mean 816,219 to 847,879 nodes/s (+3.9%, pair ratios 1.018 to 1.049,
  new faster in 10 of 10 pairs). An earlier three-pair run showed +6.7%; the ten-pair run is the
  better estimate, and the two ranges overlap. Signature `a5705924fdd4b5d1` and 28,293,211 nodes are
  identical in every run. Not measured on the Windows reference machine.
- **New test `search_total_matches_breakdown_on_random_walks`** checks that the search-facing score
  equals the breakdown total along deterministic legal random walks, under the default module set,
  with every module on, and with every module off (so both the deferred and the inline king-attack
  paths are exercised). Mutation checks confirmed it fails when the two sides are swapped or the term
  is dropped.
- **`quiet_move_gives_check` mate-gate prefilter (value-identical).** `quiet_move_delivers_mate`
  previously made/unmade every legal quiet move to test whether it delivers mate, and that site
  dominated all `make_move` calls (59% of the 211.98M makes per bench run). A virtual-occupancy
  attack scan (the same pawn/knight/king/bishop/rook-queen tables `Position::is_attacked` uses,
  including king-move discovered checks via the slider ray scan) now rejects quiet moves that give
  no check before the make/unmake. `make_move` calls **211.98M → 90.58M (−57%)**; the
  `quiet_move_delivers_mate` site collapsed 125.2M → 3.8M; make+unmake fell 20.4% → 12.7% of run
  time. Value identity: bench signature `a5705924fdd4b5d1`, 28,293,211 nodes unchanged; 40-position
  search-score differential vs the frozen baseline 0 mismatches.
- **Space rank table (value-identical).** The fused mobility/space block walked each attacked square
  through an `lsb` loop to sum `SPACE_WEIGHT`, dominating the block on dense slider attack sets (a
  queen's ~27 squares walked one at a time). A per-rank 256-entry lookup table (full sum + per-square
  half) replaces the loop; integer addition is associative so the sum is exact. `SPACE_WEIGHT`'s
  vertical symmetry is pinned at compile time (the table is served to both colours by absolute
  square). Eval cost 21.1% → 17.9% of run time.
- **`KING_ZONE_MASKS` precomputed king-zone table (value-identical).** The `king_safety` term built
  its 3×3 attack-zone mask with a 9-iteration nested loop on every eval leaf (2× per leaf). The mask
  depends only on the king's square, so all 64 are precomputed at compile time (same const-fn style
  as the sphere/space tables) and the loop is a single `[u64;64]` table load. The mask is the same
  set of squares, so the term is value-identical.
- **SEE empty-slider skip (value-identical).** `see_least_attacker` now skips the bishop/rook
  magic-attack lookup when the side has no diagonal/orthogonal sliders: ANDing an attack set with an
  empty piece set is zero, so omitting the lookup is value-identical. Helps endgame positions with no
  sliders; neutral on the middlegame benchmark (isolated A/B vs the pre-SEE commit mean +1.0%,
  median +0.1%, within noise).
- **Pre-existing `clippy::needless_range_loop` fix (value-identical).** Move ordering now iterates
  `moves.moves` with `enumerate().take(len)` instead of indexing by `i`; same order, same keys.
  `cargo clippy --all-targets` is clean.
- **Measured (interleaved `taskset`-pinned A/B, 8 pairs, identical config):** candidate tree vs the
  frozen baseline `dc3fee40` (`/home/user/baseline/flawless-dc3fee40`) = **+13.99% mean nps,
  +13.22% median, 8/8 pairwise wins** (min +9.03%, max +21.44%), value identity in all 16 runs
  (`benches/nps-ab-2026-12-11-spacetable/`); cumulative **+13.95% mean, +14.04% median, 8/8 wins**
  after the king-zone table (`benches/nps-ab-2026-12-11-kingzone/`).

### Tests
- `search::progress_tests::quiet_move_gives_check_matches_make_unmake_reference` — for every quiet
  move across six FENs (including king-discovered rook and bishop checks, startpos, rook+king,
  en-passant, knight-check), `Searcher::quiet_move_gives_check` equals the `make_move` + `in_check`
  + `unmake` reference.
- `eval::tests::space_rank_table_matches_weight_reference` — the per-rank `SPACE_RANK` sum/half
  tables equal the per-square `SPACE_WEIGHT` reference for all 8×256 rank masks, and the vertical-
  symmetry invariant holds at runtime.

## [Unreleased] — evasion prefilter reaches `has_legal_move`; fuzz-corpus repair (2026-12-10)

### Performance
- **`has_legal_move` now shares the evasion prefilter (value-identical).** The existence probe had
  its own `HasLegalCtx` carrying only the pin/king/en-passant rule, so it still made and unmade the
  candidates `generate_legal` had already been proven to reject without touching the position:
  67,230,060 probes per bench run. It now calls the same `keeps_legal` as both legal generators and
  `HasLegalCtx` is gone. **Measured +2.65% mean nps, +2.30% median, 8/8 pairwise wins** against the
  immediately preceding tree in the same interleaved pinned protocol (`benches/nps-ab-2026-12-10-5/`),
  reproduced by a second pass (+2.90% median +3.05%, 7/8), value identity in all 32 runs.
- **Double check rejects every non-king candidate (value-identical).** Two independent attackers
  cannot be answered by one capture or block. The check is derived from the single `attackers_to`
  scan the single-check ray already performs, so it costs one `count_ones`. Worth 0.3M of 149.8M
  candidates per run — kept as a work reduction pinned by tests, not claimed as a measured win.

### Tests
- `movegen::legal_fast_path_tests::has_legal_move_sees_the_only_evasion_is_en_passant` — two
  positions (python-chess-verified) whose ONLY legal move is an en-passant capture off the check
  ray. Without the ep exception the existence probe answers false in a position the engine must
  move in, which the search would read as mate/stalemate.
- `movegen::legal_fast_path_tests::double_check_prefilter_matches_reference` — double checks whose
  only escapes are quiet king flights.
- `scripts/test_fuzz_legal_corpus.py` — a harness self-test, see below.

### Fixed
- **`scripts/fuzz_legal_differential.py` was failing on its own fixtures.** Its placement generator
  emitted boards python-chess calls `IMPOSSIBLE_CHECK` / `TOO_MUCH_MATERIAL` (the side *not* to move
  standing in check, or more material than the pawn count allows) and then reported the engine's
  correct answer as `engine-accepts-oracle-invalid`; the result depended on the random seed 1–5,
  not on the engine. The generator now skips collided kings and filters through `STATUS_VALID`, and
  `scripts/test_fuzz_legal_corpus.py` pins both the source guards and the end-to-end result on three
  seeds (it fails on the old generator, by construction). 43/43 Python suites pass.

## [Unreleased] — per-node search restructure: eval bookkeeping bypass + evasion prefilter (2026-12-10)

### Performance
- **Evaluation: search path skips per-term bookkeeping (value-identical).** `eval_color`
  accumulated a 12-entry `(mg, eg)` term vector for every piece of every term on every
  evaluation; under the shipped identity weights that vector reaches the total only as a plain
  sum (`scale_milli(v, 1000) == v`). `eval::search_total` computes the same `mg`/`eg` totals without
  it; `breakdown`/`term_vector` (the Texel tuner and the CLI breakdown) keep the full vector, and
  any non-identity weight set falls back to the full breakdown. ~19.8M evaluations per bench run.
- **Evaluation: precomputed pawn geometry (value-identical).** The neighbouring-file mask, the
  ahead-ranks mask and the passed-pawn span are looked up from tables built from the same scalar
  formulas instead of recomputed per pawn per evaluation (twice per node, once per colour).
  Exhaustive equivalence tests pin each table against its scalar twin.
- **Move generation: one shared legality filter.** `generate_legal` and `generate_legal_tactical`
  now share `keeps_legal` + `LegalCtx` instead of carrying two copies of the same loop.
- **Move generation: single-checker evasion prefilter (value-identical).** While in check by exactly
  one piece, a non-king move whose destination is neither the checker nor a square between it and
  the king can never be legal. 92.5M of the 149.8M filtered candidates per bench run are such moves
  (`docs/SEARCH_PROFILE_2026-12-10.md` §2); they are now dropped without make/unmake. En-passant
  destinations are exempt, because an ep capture removes the checker from its *side* square — this
  exception is load-bearing and was caught by the bench value-identity gate.
- **Measured (interleaved `taskset`-pinned A/B, 8 pairs, identical config):** vs the frozen
  baseline `b4ca652` (`main` tip, binary SHA-256 `6f963f00…`) = **+15.49% mean nps, +15.87% median,
  8/8 pairwise wins** (min +5.98%, max +25.62%), value identity (bench signature
  `a5705924fdd4b5d1` + 28,293,211 nodes) in all 16 runs — `benches/nps-ab-2026-12-10-3/`.
- **Attribution (not pooled):** an eval-only binary measured in the same protocol gave median
  +9.96% (6/6); the full tree vs that binary was median −1.22% (2/6), i.e. **the move-generation
  work is value-identical but not separately shown to be faster** — it is kept as a provable work
  reduction, not as a measured speedup.

### Tests
- `movegen::legal_fast_path_tests::single_check_evasions_match_python_chess` — six fixtures whose
  legal sets were taken from `python-chess 1.11.2` (ep resolving a pawn check, ep that cannot,
  bishop block, knight check, rook block/capture, double check), each also checked against the
  make/unmake reference.
- `movegen::legal_fast_path_tests::evasion_prefilter_matches_reference_on_random_walks` — seeded
  random walks (120 positions) comparing the prefiltered generator with the reference filter.
- `eval::tests::precomputed_pawn_masks_match_scalar_references` and
  `eval::tests::pawn_span_agrees_with_passed_pawn_bits` — exhaustive over the tables' whole input
  domains, including all 2^16 own/enemy pawn placements used by the passer test.

## [Unreleased] — lazy has_legal_move, mailbox make/unmake, order-key precompute (2026-12-10)

### Performance
- **Lazy `has_legal_move` (value-identical).** The legality probe (19.79M calls per bench run)
  materialised the full pseudo-legal move list before its early-exit filter; it now probes
  candidates as they are enumerated and returns at the first legal move, with the same
  `generate_legal` rule (fast-path predicate + make/unmake for king/pinned/ep/in-check). One
  promotion representative suffices for the existence question (occupancy-identical variants).
  Instrumented cost fell from 1012 ns/call to near the probe floor.
- **Position mailbox `board: [u8; 64]` (value-identical).** `make_move` identified the moving
  and the captured piece by scanning up to six piece bitboards each (367.0M makes per bench
  run); with the mailbox mirror (maintained exclusively by `add_piece`/`remove_piece`) both are
  O(1) lookups, and `piece_on`/`captured_piece` (unmake, move ordering, delta pruning) follow.
  Mailbox-vs-bitboard consistency is asserted by `debug_check_invariants`.
- **Precomputed colour-relative tie keys in `order_and_score` (value-identical).** The insertion
  sort recomputed both relative keys on every score-tied comparison; the keys are now computed
  once per move. Same score, same tie rule, byte-identical order. The quiescence enemy-queen
  square scan is skipped when the flight budget is exhausted (all consumers inert).
- **`MOVE_LIST_CAPACITY` 512 → 336 (value-identical).** Every `MoveList::new()` zero-fills the
  stack list; the generator bound for accepted positions is ≤ 323 pseudo-legal moves (mobility-
  maximal feasible split: 9 queens + 2R/2B/2N + king), so 336 cuts ~34% of the per-list
  zero-fill (~14M+ lists per bench run) with the hard overflow assert unchanged.
- **Measured (interleaved `taskset`-pinned A/B, 10 pairs, identical config):** intermediate tree
  vs the frozen baseline `f2e2fe0` (SHA-256 `68beb576…`) = +18.50% mean nps (`benches/nps-ab-
  2026-12-10/`); **final tree = +28.08% mean nps, +28.35% median, 10/10 pairwise wins** (min
  +25.32%, max +29.51%), value identity (bench signature `a5705924fdd4b5d1` + 28,293,211 nodes)
  in all 40 runs. Evidence: `benches/nps-ab-2026-12-10-2/` (SUMMARY.md, results.tsv, raw
  outputs, both binary digests). New `profile-search` timers attribute the pre-change hot path
  (make+unmake 22.8%, has_legal_move 18.8%, eval 11.6%) and stay available for the next
  milestone.

### Fixed
- **Run-table boundary is checkout- and clone-invariant (CI).** The hosted quick-run table's
  engine-change boundary was resolved by walking from the checkout tip, which flipped with the
  clone's depth (a shallow clone grafts the lineage of a measured branch away — the PR #22
  ubuntu failure) and with the tip's merge shape (the 2026-12-01 flip). The boundary is now
  searched over the measured runs' own commit lineages (fixed by their SHAs), the newest match
  is picked by (committer UNIX time, SHA) — walk order and committer timezones can no longer
  change the answer — and the tool refuses to run on a shallow clone instead of silently
  producing a different table than CI. `test_refresh_run_table.py` pins both invariants (32
  checks).
- **Lazy-probe capture-promotion coverage (CodeRabbit review).** The capture-promotion test
  fixture also allowed the quiet push promotion, so `has_legal_move` never exercised the
  capture-promotion branch; the new fixture's legal set is exactly the four b7xa8 promotion
  captures (python-chess-verified).

## [Unreleased] — quiescence fast-leaf restructure, tactical/has-legal/perft fast paths, between-table, IIR measured and reverted (2026-12-09)

### Performance
- **Quiescence fast-leaf restructure (value-identical).** `quiesce_core`'s default node (not in
  check, no queen-trap layer open, no inherited move list) generated its moves BEFORE the
  stand-pat beta cutoff and fell back to the FULL legal generator whenever no capture existed
  (purely to tell "no captures" from "terminal"). The new fast-leaf path answers the cheap
  questions first — draw rules, `has_legal_move` (early-exit) for mate/stalemate, stand-pat —
  and runs the tactical generator only for nodes that actually search captures. The queen-evasion
  scan is skipped with the flight budget exhausted (its consumers are inert at 0) and
  `Position::is_repetition` early-exits at the second hash match. Bench signature
  `a5705924fdd4b5d1` and 28,293,211 nodes unchanged; a fast-vs-historical pipeline equivalence
  test and two draw-precedence tests pin the semantics (401/0 suite).
- **Measured (interleaved `taskset`-pinned A/B, 10 pairs, identical config):** candidate vs the
  frozen baseline `3836743` (SHA-256 `7aeb239f…`) = **+4.98% mean nps, +5.88% median, 10/10
  pairwise wins** (min +2.16%, max +6.98%), value identity in all 20 runs. Evidence:
  `benches/nps-ab-2026-12-09-2/` (SUMMARY.md, results.tsv, raw outputs, both binary digests).
  Instrumented counters (`profile-search`, zero production cost): 62.7% of qsearch nodes take
  the fast path and 11,380,254 nodes per bench run return at stand-pat with zero generation.
- **Legality fast path extended to the quiescence hot path.** `generate_legal_tactical`
  (quiescence's dominant generator; 89.8% of bench nodes) made and unmade every pseudo-tactical
  move to filter legality. It now uses the same pinned-piece rule as `generate_legal` (a move by
  a non-king, non-pinned piece that is not en passant, while the king is not in check, cannot
  expose the king), as do `has_legal_move` (runs on quiescence's quiet-mate predicate, the
  repetition-mate check and boundary-claim scans) and `perft`/`perft_divide` (which skip only
  the post-move king-attack probe). Value-identical: bench signature `a5705924fdd4b5d1` and
  28,293,211 nodes unchanged; perft gates exact (startpos d6 119,060,324; Kiwipete d5
  193,690,690; position 3 d6 11,030,083; position 4 d6 706,045,033).
- **Precomputed between-squares table.** `between_mask` (a scalar walk inside `pinned_pieces`,
  called once per generated node by both legal generators) is now a lazily built 64x64 table
  produced by the same walk; an exhaustive 4096-pair test pins table == scalar.
- **Measured (interleaved `taskset`-pinned A/B, 10 pairs, same machine, identical binary
  conditions):** candidate `16ae96f` vs baseline `960829e` = **+3.96% mean nps, 10/10 pairwise
  wins**, signature and node count identical in all 20 runs. Raw outputs + binary digests:
  `benches/nps-ab-2026-12-09/`. Kiwipete perft-5 timing is ~neutral (+0.9%, check/pin-dense
  positions keep the tested path); the gain concentrates where quiescence dominates.

### Search (measured, then reverted by pre-registered rule)
- Internal iterative reduction was implemented behind an ablation switch, measured in a
  pre-registered two-batch screen (80 games vs the pinned pre-change binary at 100 ms/move):
  fixed-depth bench nodes 28,293,211 -> 14,667,252 (-48.1%), but playing strength came back
  INCONCLUSIVE (47.5% [0.350, 0.600] then 58.8% [0.450, 0.713]; pooled 53.1% [0.438, 0.625]).
  Per the frozen decision rule (PREREGISTRATION 2026-12-09) the change was reverted; evidence
  kept: `benches/iir-screen-vs-960829e-2026-12-09/`, `benches/iir-extension-batchB-vs-960829e-2026-12-09/`.

### Tests
- Tactical fast path equals the make/unmake reference on hand-picked pin/EP/king-capture/
  destination-shield positions plus a deterministic 24-game random walk with per-node checks.
- `has_legal_move` polarity (stalemate/mate false; free quiet move true via the fast path;
  in-check king capture true via the tested path) versus the reference scan.
- Exhaustive between-table equivalence (64x64).

## [Unreleased] — quiescence in-check correctness fix (2026-12-09)

### Fixed
- **Quiescence in check searched only captures.** A quiescence node where the side to move was in
  check (reached from another quiescence node) built its move list from the tactical generator,
  which holds captures and promotions only. When a capture existed, the king's quiet evasions were
  never searched, so a checked side could be scored as losing material it could keep. Every legal
  evasion is now searched in check; off check the tactical path is unchanged.
  Regression test `quiescence_in_check_considers_quiet_evasions` fails before the fix (score -218)
  and passes after it. Depth-10 bench: best moves unchanged (signature `a5705924fdd4b5d1`), node
  count 27,995,922 -> 28,293,211 (the count recorded for the ENGINE-9 anchor). See FAILURE_LEDGER
  2026-12-09.

### Performance
- Legal move generation skips the make/unmake test for moves that cannot expose the king (not in
  check, piece not pinned, not en passant). Value-identical: bench signature and node count unchanged
  (`a5705924fdd4b5d1`, 28,293,211 nodes). Clean A/B on the depth-10 bench: +14.1% nps (mean of two
  runs each); `perft 4` on Kiwipete 2.1x faster. See DESIGN_LOG 2026-12-09 12:38 UTC.

### Tests
- Legal fast path equals the make/unmake reference on tricky positions (pins, en passant, checks).
- Quiescence terminal detection: quiet-only positions stand pat (not a draw), stalemate is a draw,
  checkmate scores mate.
- `depth10_bestmove_anchor`: startpos node pin updated 575,914 -> 578,884 (same best move `b1c3`).

## [Unreleased] — time-management correctness, UCI protocol harness, king_attack screening (2026-12-07)

- **Performance (search, value-identical): quiescence tactical-movegen (2026-12-08, PR #15).**
  Quiescence previously called the full `generate_legal` move generator (all pseudo-legal moves,
  each legally filtered via make/unmake) at every recursive quiesce node. Quiescence only needs
  **captures and promotions**, not quiet pushes or piece development. A new tactical move generator
  (`generate_pseudo_tactical` / `generate_legal_tactical` in `src/movegen.rs`) produces exactly
  captures (incl. en passant) and non-capture promotions, in the same per-piece order as
  `generate_pseudo_legal`, so the legality-filtered set is **set-identical** to filtering the full
  legal list by `is_capture || promo != NONE` (verified by a direct set-equivalence differential
  over 12 positions: 0 mismatches). `quiesce_core` now computes the queen-evasion/threat preconditions
  (pure geometry, no movegen) before movegen and selects the tactical generator by default, falling
  back to full `generate_legal` only when the tactical list is empty (so mate/stalemate terminal
  detection stays exact) and when a queen-flight/threat quiet layer is active (which needs quiet
  moves). The queen-evasion/enemy-queen/threat scans are computed once and reused. **+28.73% mean
  nps** (median +28.67%), proven by a clean CPU-pinned interleaved A/B, 6 runs each (`taskset`-pinned,
  1 thread, depth 10): baseline mean 296,405 nps -> optimized mean 381,530 nps (**6/6 runs positive**,
  range +27.23% to +30.69%). Value-identity intact in every run: bench signature `a5705924fdd4b5d1`
  unchanged, depth-14 `score`/`bestmove` match the baseline exactly on 5 varied FENs. The startpos
  depth-10 node count is intentionally lower (575,914 vs 578,884) because fewer moves are generated
  at quiesce leaves; the bestmove and all search values are unchanged. `tests/depth10_bestmove_anchor.rs`
  updated to the new verified node count with an explanatory comment. Suite 363/0, fmt + clippy clean.
- **Performance (eval, value-identical): king_safety shield gating + sphere_mask table (2026-12-08, PR #15).**
  The `king_safety` shield computation (per-leaf slider-attack lookups) is now gated on
  `ablation::module_active(KING_SAFETY)`: its value reached the score/breakdown only through
  `add_term` and the `ColorEval::king_safety` field is never read, so it was dead work whenever
  the module was OFF (the default). Byte-identical when ON; **+2.83% nps** (mean) on the default build,
  proven by a **clean CPU-pinned interleaved A/B, 7 runs each** (`taskset`-pinned, 1 thread, depth 10):
  baseline mean 288,218 nps -> optimized mean 296,367 nps (**median +3.69%, all 7 runs positive**),
  bench signature `a5705924fdd4b5d1` and nodes_total 28,293,211 unchanged in every run. An earlier
  3-run A/B (+2.81%) was superseded; its run 1 was contaminated by concurrent CPU load and discarded.
  Evidence: `benches/evidence/king-safety-gating-ab-2026-12-08.md`. `king_attack::sphere_mask` is now
  a compile-time `const [u64; 64]` table (single load) instead of a per-call 5x5 loop — byte-identical, no measured gain, kept as
  a clean refactor of a hot helper. New regression tests: `eval::king_safety_term_is_gated_on_its_module`,
  `eval::king_safety_is_zero_for_an_uncastled_king_even_when_module_on`,
  `king_attack::sphere_mask_table_matches_the_reference_loop_for_every_square`, and
  `tests/depth10_bestmove_anchor.rs` (depth-10 bestmove + node-count anchor over a fast bench subset,
  replicating `cmd_bench`'s setup), and `correctness::searched_principal_variation_is_fully_legal`
  (walks the full searched PV, asserting each PV move is legal in its parent position; a hard,
  non-flaky invariant that catches make/unmake or PV-reconstruction bugs). No behavioral
  change to search or evaluation output; suite 363/0.
- **Fixed (uci): the time-management drift trio** — G6: movetime searches overran the user's
  movetime when the first iteration exceeded it (floor now 50 ms); G7: the post-iteration
  soft/hard decision used fresh `Instant::now()` values while the budget was anchored at the
  search's `t0`, and re-derived hard each iteration (fresh 500 ms headroom) — cumulative drift
  blew past movetime in repeated `go movetime` sessions; G8: `time_limit_ms` reset the soft
  budget at every iteration start. A predictive soft/hard cutoff (`predict_next_iter_ms`,
  >=90% next-iteration prediction accuracy at 1110 nodes) now triggers on the predicted next
  iteration crossing the soft budget, so post-`bestmove` clock-burn can no longer grow without
  bound. 15 time-management regression tests including real e2e `movetime` overrun checks.
- **Fixed (uci): time-bank accounting** — accrual now covers only our-clock moves
  (`bank_move` carries `(t0, soft_limit)`; `spent = ended - t0`), fixing 100% under-accrual on
  the first banked move (every game), 100%-of-soft over-accrual on `ponderhit`-armed bank
  moves (incl. the 40-move double-count `bb63b0a`), and the stray-`stop` double-accrual
  (p14 loss). `cmd_ponderhit` arms clock/bank state only when it actually hit a ponder search,
  using one shared `hit_origin` for both clock arms. `ucinewgame` resets the bank to 0 so a
  second game's move 1 cannot spend the previous game's credit. `update_time_bank` computes
  the saving before applying it (no intermediate saturation: `u64::MAX` arguments keep their
  credit). 5 targeted regression tests.
- **Fixed (ci): hosted-workflow portability** — engine-SHA resolution and Python version
  normalization restored for `anchor-verify` and `relative-benchmark` after the runner image
  change; all four jobs (ubuntu, windows, windows-release-artifact, MSRV 1.80) green.
- **Added (tests): the UCI end-to-end protocol harness** — the 19 registered UCI protocol
  tests (the F-1..F-24 violation framework, with the F-24 movetime floor calibrated to
  50 ms) run as real binary e2e tests in CI on all four hosted targets.
- **Added (engine): `king_attack` ablation module (default-OFF)** — attacker-material-weighted
  king-sphere pressure (`src/king_attack.rs`, bit `1 << 9`, wired through `src/ablation.rs`).
  Ablated, the engine is byte-exact ENGINE-8 (bench `cb367fdefc74746e`). A preregistered two-step
  screening cycle (rev-8 quick screen 31.25% [19.1, 46.7]; rev-9 confirmation, 200 games, 0
  contaminated, 38.5% [32.0, 45.4], Wilson 95% excluding 50%) is recorded as **screening
  evidence only, not an Elo claim**; the default stays OFF pending owner decision
  (see `benches/diagnostics/lichess-2026-12-06/phase3-4-validation.md` §9 and the dated
  PREREGISTRATION.md addendum).
- **Added (scripts): screening and evidence tooling** — `king_danger_probe` comparison arms
  carry the default terms in both arms (the treatment spec isolates `king_attack` only);
  run-table/summary refreshers with 135+ checks; null-control and relative-benchmark suites
  (18/166 checks) guard the evidence pipeline end to end.

## [Unreleased] — selective symbolic reasoning, regression attribution, ENGINE-6 (2026-11-30)

- **Fixed (uci): the UCI/KPK initialization race** — TT bounds generated under the cold
  evaluator could leak past the first `isready` from a running or finished-but-uncollected
  worker, and an in-flight search could switch evaluator semantics when the KPK overlay
  finished building. The evaluator mode is now frozen per search; worker state carries the
  evaluator generation and stale bounds are invalidated at re-homing. 5 regression tests.
- **Fixed (scripts): texel opponent classifier** — missing `re` import (NameError on every
  engine name) and alias-prefix misclassification (`candidate-stockfish`). Exact aliases,
  token-matched engine name, versioned build names preserved. 12 tests.
- **Fixed (scripts): same-commit no-op guard** — ablating a disabled opt-in module is a
  no-op configuration and is now refused; effective enabled/ablated sets compared exactly.
  Single-run summaries record both ablate masks. 3 previously unregistered tests now run.
- **Removed (ablation): the `history_lmr` registry entry** — its behaviour was reverted after
  protocol 4 (INCONCLUSIVE); the entry was a no-op. Rust/Python vocabularies synchronized,
  regressions added. Historical protocol records unchanged.
- **Investigated and reverted (search): qsearch hot-path micro-optimizations** — measured
  slower or noise-neutral in interleaved paired runs (see docs/INTEGRATION_STATE_2026-12-04.md
  addendum); no change retained.

- **Changed (toolchain): pinned Rust 1.99.0 → 1.100.1** (controlled upgrade validation,
  2026-12-05). Same source built by both compilers: identical bench signature
  `cb367fdefc74746e`, node count 27,295,392, perft(5) 4,865,609, 322/0 tests, identical
  163-ply UCI self-game; 5×2 interleaved bench timing identical within runner noise
  (68.13 s vs 68.09 s mean for the fixed 27,295,392-node workload) and equal peak RSS
  (~35.2 MiB). MSRV 1.80 declaration and its CI job are unchanged. No engine behavior
  change of any kind.
- **Fixed (lint): six clippy 0.1.100 lints** (new in the 1.100.1 toolchain) satisfied with
  behavior-identical rewrites: `history.rs` decay loop, `position.rs` `needless_bool`,
  four read-only index loops in `search.rs` (see commit message). Proven inert by the
  unchanged bench signature and node counts on both compilers.
- **Added (build): bench metadata records the compile toolchain** (`rustc:` line in the
  evidence fingerprint), so one source SHA built by two compilers is distinguishable in
  benchmark evidence. Legacy `bench signature` line byte-for-byte unchanged.

- **Added (eval): pawn-structure module** — free-path passer refinement (+8 mg / +14 eg for a
  passer with no enemy pawn on its own/adjacent files ahead), classic isolated/doubled terms now
  feature-gated behind the `pawn_structure` ablation switch; passed-rank table stays always on.
- **Added (eval): bounded fortress recognition** — F1 (one minor per side, no pawns/heavies) and
  F2 (fully locked pawn chains, no heavies) clamp the tapered score toward 0 within a ±30 cp
  corridor. Evaluation claim only: search draw rules and the legal move set are untouched.
- **Added (search): positional progress tracking** — the root worst-placed piece gets a bounded
  quiet-move ordering bonus (`progress` switch). Ordering-only.
- **Added (search): bounded HTN strategic planner** — a small task hierarchy (KingSafety /
  PawnBreak / PieceImprovement / QuietDevelopment) biases ROOT move ordering at depth ≥ 6 only,
  Zobrist-cached, `htn` switch. No pruning, no eval effect, no move filtering.
- **Added (endgame): tablebase probe seam** — `FLAWLESS_TABLEBASE_PATH`, fail-closed, root-only,
  no bundled data; format reader registered follow-up (`docs/ENDGAME_SURVEY_2026-11-30.md`).
- **Added (tuning): Texel pipeline** (`scripts/texel_tune.py`) — datasets refused without
  provenance + license headers; train/validation/held-out split by game (no same-game leakage);
  loss curves logged; `ship-verdict.json` ships only on held-out improvement with validation
  agreement; SPSA gated behind a prior reliable Texel verdict.
- **Added (bench): `match.py --nodes` fixed-node time control** — the deterministic-equal-budget
  complement to fixed-movetime A/B.
- **Fixed (search, registered attempt + revert): `EXT_BUDGET` 3 → 2 tried and REJECTED** —
  budgets 1 and 2 both break the registered F-64 proof `root_quiet_mate_threat_with_eleven_replies_is_not_reduced`;
  the constant stays 3 (full evidence + candidate ledger in `docs/REGRESSION_INVESTIGATION_2026-11-30.md` §6).
- **Added (docs): regression investigation report** — hosted 479-game aggregate (34.0%), local
  bisect, same-seed ablation screens, 3-seed registered confirmation, fixed-node complement,
  module overhead measurement, and the registered follow-up studies.
- **Changed (identity): ENGINE-6 preregistered** — bench signature `f3861daae6a2f867` (anchor-verify
  updated in-protocol). ENGINE-5-era hosted evidence stays valid for ENGINE-5 and is
  diagnostic-only for ENGINE-6 strength claims.
- **Changed (docs): `FLAWLESS_ABLATE` terms now seven** — `space`, `counter_move`, `outpost`,
  `pawn_structure`, `fortress`, `progress`, `htn`.

## [Unreleased] — review disposition and evidence provenance (2026-11-25)

- **Fixed (CI): the benchmark workflow no longer interpolates dispatch inputs into shell source.** The
  dispatch profile and seed are passed through the step environment, validated there, and written to
  `GITHUB_OUTPUT` with `printf` and a quoted variable, so an input can never be executed as a command.
- **Fixed (CI): the quick regression screen now runs on every pull request of this repository**
  instead of PR #6 only. Pull requests from forks stay excluded: the job checks out and runs the
  pull request's own code while holding a `pull-requests: write` token.
- **Fixed (CI): the publishing step now receives `SEED_BASE`**, so the published title names the real
  seed range (`seeds 20261124..20261126`) instead of an empty base.
- **Fixed (CI): the rustfmt annotation encodes the diff correctly.** `tr '\n' '%0A'` replaced a newline
  with a bare `%` (the second argument of `tr` is a character *set*), which flattened a multiline diff.
  The percent sign, carriage return and newline are now encoded as `%25`, `%0D` and `%0A`.
- **Added (evidence): the effective `FLAWLESS_ABLATE` value is recorded in the manifests** written before
  the first game starts — in `scripts/match.py` (the batch manifest) and in `scripts/relative_benchmark.py`
  (the run manifest) — including the unset case. The aggregation step refuses to combine replicates whose
  masks differ, so a full run and an ablated run can never be pooled into one summary by accident.
  `docs/ABLATIONS.md` documents the field and the rule.
- **Fixed (benchmark harness): a game without the candidate is left out of the scorable set** as well, so
  the confidence interval is computed over exactly the games the point estimate is computed over.
- **Fixed (benchmark harness): the saved opening order is verified against its digest** before aggregation,
  and a damaged file is reported as a validation error instead of crashing the aggregator.
- **Fixed (diagnostics): `scripts/diagnose_weaknesses.py` reads the piece-square tables from the engine
  source** instead of keeping a copy that had drifted (the copied bishop table had 63 entries and would
  have raised `IndexError` on the last square). The evaluation sign now follows the side to move, a closed
  stdout is handled, the engine is reaped after a shutdown timeout, the material loss is measured through
  the opponent's reply with a reference material that is never stale, the returned UCI string is printed
  directly, and the losing games are written as PGN.
- **Fixed (diagnostics): `scripts/tactic_test.py` accepts the free rook capture** in the `win_rook` fixture
  (an exchange of equal value that the opponent cannot recapture is a win), handles EOF during UCI
  initialisation, and tolerates a closed stdin during cleanup.
- **Added (tests): the outpost advancing-pawn cases** — the b7 pawn, its colour mirror and the undefended
  variant — as regressions. The reported advancing-pawn defect in `src/eval.rs` was reproduced and is a
  **false positive**: the cited position scores outpost 0 because the piece is not pawn-defended, and the
  defended variant with the same b7 pawn also scores 0. The algorithm is unchanged.
- **Added (tests): four new benchmark-harness checks** covering the candidate exclusion, the opening-order
  digest and the ablation-mask consistency rule (benchmark suite 37/37), a check that a perfect score is a
  positive relative signal, and a resolver suite (33 checks) that pins both the push-request and the
  manual-dispatch branches of the benchmark request resolver. The weakness diagnostic gained its own
  suite (20 checks) covering the replayable PGN, the unfinished-game handling and the replace-on-every-run
  behaviour of the losing-games file.

- **Measured (relative benchmark, screening only):** the revision-2 extended run on the refined head
  (hosted run `45529006866`, candidate `5be7d7b`, 600 real UCI games, 100 opening clusters) finished
  **227 W / 156 D / 217 L**, score **305.0/600 = 50.8%**, relative Elo **-19.7 to +31.4** (95% CI),
  classification **INCONCLUSIVE**. The point estimate moved from 49.8% to 50.8% between the two
  revisions and the interval still straddles 50%: **no measurable strength difference against the
  pinned baseline**. Screening evidence only — not an absolute rating and not a strength claim.
- **Measured (relative benchmark, screening only):** the revision-3 extended run on the exact final head
  (hosted run `45546563480`, candidate `13f8162`, 600 real UCI games, 100 opening clusters, independent
  seed) finished **229 W / 163 D / 208 L**, score **310.5/600 = 51.7%**, relative Elo **-11.0 to +35.4**
  (95% CI), classification **INCONCLUSIVE**. The three extended runs now read 49.8%, 50.8% and 51.7%,
  and **every interval straddles 50%**: the point estimates drift while the interval keeps covering the
  baseline, which is what a small underlying effect looks like. **No measurable strength difference
  against the pinned baseline.** Screening evidence only — not an absolute rating and not a strength
  claim. The published title now reads `seeds 20261201..20261203`; the earlier run read `seeds ..2`
  because the publishing step did not receive the seed base, which the review found and this branch
  fixed.
- **Measured (ablation matrix, screening only):** the four variants of the ablation study (hosted run
  `45529550258`, candidate `d306cbc`, `screen` profile, seed `20261130`, 200 games each) came out at
  `full` 53.5%, `no-space` 53.8%, `no-counter-move` 47.8%, `no-new-terms` 46.8%, and **every variant is
  INCONCLUSIVE with completely overlapping intervals**. The study therefore **does not measure the
  contribution of any of the three terms** at this sample size. The switch itself is verified
  deterministically; the magnitude of each term's contribution is not measured. A sharper design
  would need a paired difference over the shared openings and a reproducible time control.

## [Unreleased] — outpost correction, tempo semantics, ablation switch, paired benchmark (2026-11-24)

- **Fixed (eval, EVAL-2): the outpost term.** White outposts are now on ranks 5-6 and Black outposts on
  ranks 3-4 (files b-g). The previous zone (ranks 5-8 / 1-4) included the opponent's back rank and the
  rank in front of it, where no enemy pawn can ever stand, so "cannot be attacked by an enemy pawn" was
  vacuously true and pieces deep in enemy territory scored as outposts. The term now also applies the two
  remaining classical conditions: the square must be **defended by one of our own pawns**, and no enemy
  pawn may be able to **step forward** and attack it (the push is blocked only by one of our own pieces).
  Values are unchanged (knight +30 mg / +15 eg, bishop +15 mg / +8 eg). The bench signature stays at
  `141943aa23b3fc68`, unchanged from the pinned baseline: none of the twelve bench positions contains a
  pawn-defended outpost square.
- **Changed (eval): the tempo bonus is computed explicitly** as `relative = +/- tapered; total = relative +
  TEMPO`, instead of one expression that relied on the binding of `+` to an `if` expression. The binding was
  verified against the rustc parser (the tempo was applied to both colours) and is now pinned by a
  regression test for both colours and for the colour mirror. `EvalBreakdown` additionally exposes `mg`,
  `eg` and `phase`.
- **Added (diagnostics): the `FLAWLESS_ABLATE` ablation switch** disables the `space` and `outpost`
  evaluation terms and the `counter_move` move ordering heuristic for one process. Off by default, read
  once, applied as a bit mask; the pinned baseline predates it and ignores the variable. See
  `docs/ABLATIONS.md`.
- **Added (tests): outpost boundary and symmetry cases** (opponent back rank, the rank in front of it, edge
  file, own half, pawn-challenged square, two outposts at once) and a tempo regression test.
- **Changed (CI): the relative strength benchmark** runs the quick paired profile on every pull request
  and the three-replicate extended tournament on demand; results are published to the job summary and
  to a pull request comment. The rustfmt gate reports its diff through annotations, because the Actions log
  host is not reachable from the development sandbox.
- **Changed (CI): the anchor-verify bench signature** follows the evaluation. The refined outpost term
  leaves the signature at `141943aa23b3fc68`, unchanged from the pinned baseline, so the expectation is
  unchanged; the intermediate, looser definition moved it to `ce6a84301216fadd`.

- **Measured (relative benchmark, screening only):** the three-replicate extended profile (600 real UCI
  games, candidate against the pinned baseline `6ab5b33`, 100 opening clusters, opening-clustered bootstrap)
  finished **217 W / 164 D / 219 L**, score **49.8%**, relative Elo **-23.2 to +21.5** (95% CI),
  classification **INCONCLUSIVE**. No strength difference against the pinned baseline is measurable. The
  The hosted quick runs of the same 20-opening profile, on heads with a **byte-identical release
  binary** (the last change to `src/` on the branch is the outpost refinement `98e5cd9`), have ranged from
  **38.8% to 67.5%** — **28.7 points on code that did not change** — and the same unchanged engine
  has produced both the label `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY` and plain `INCONCLUSIVE`.
  The generated table in `STATUS.md` carries every row and the current counts. The range is a lower bound: the profile runs on every push, so every further push adds
  another run. Every row was transcribed from the published hosted summary and re-checked against the
  scoring formula `(wins + draws / 2) / games`; an earlier transcription had the wrong W/D/L in six rows
  and had missed two runs entirely, and the correction is appended to `AGENTS_LOG.md`. A fixed
  100 ms movetime makes the reached depth depend on the machine speed and the timing jitter, so the
  played games are not reproducible across runs even with the same opening seed: the seeded shuffle
  fixes the opening order, not the games. The 40-game profile therefore carries roughly ±30 Elo of
  pure sampling noise and its classification label must not be read as a strength signal; the 600-game
  profile is the meaningful one.

## [Unreleased] — engine improvements (2026-11-24)

- **Changed (search):** removed the predictive-overrun early stop that halted clock-based searches
  well before the soft budget. At 10 s the engine previously stopped at 116 ms of a 234 ms soft
  budget (depth 9); it now runs to depth 10 at ~253 ms. Hard budget still caps worst-case
  overspend; fixed-depth/movetime searches unaffected.
- **Changed (search, HIST-1 from PR #2 audit):** added counter move heuristic. When a quiet move
  causes a fail-high cutoff in reply to the opponent's previous move, store it as a counter move
  ordered just above killers (92,000) and below good captures. Counter table cleared each root
  search; not used in null-move search or quiescence.
- **Changed (eval, EVAL-2 from PR #2 audit):** added space evaluation, rewarding control of
  important squares weighted by centrality. Colour-symmetric via square mirroring; tapered full
  weight in middlegame / half in endgame. Added `space` field to `EvalBreakdown` and CLI `eval`
  output.
- **Docs:** Reconciled STATUS.md, CHANGELOG.md, AGENTS_LOG.md to the actual GitHub state as of
  `main` = `6ab5b33` (PR #5 merge). PRs #1/#3/#4/#5 merged; PR #1 not open or draft; PR #2 open,
  draft, conflicting and NOT merged/cherry-picked/touched. Recorded environment constraint
  (no Rust toolchain obtainable from static.rust-lang.org in this sandbox; toolchain recovered
  from npm `@toolchain-bin/*` 1.99.0 pins).

## [Unreleased] — documentation reconciliation & next-iteration plan (2026-11-24, superseded)

Kept as historical record; the engine changes above supersede the plan-only entry.

## [Unreleased] — independent audit remediation (2026-11-20)

- **Fixed (F-52, from external review of `bf026f8`): three engine defects and one probe gap.** `go ponder nodes N` now counts its cap from `ponderhit` (it was spent while pondering, so the search returned at once). `go movestogo` beyond `u64::MAX` saturates instead of falling back to 40 moves. `position fen` now rejects en-passant targets whose pawn came from an occupied square or whose halfmove clock is not 0 (`f6 0 1` with a bishop on `f7` was accepted). `uci_malformed_probe.py` no longer accepts `bestmove (none)` for a fully restricted search. Tests: `protocol_regressions` ponder cap, `uci` movestogo, `correctness` FEN (3).
- **Fixed (LOW, F-51): a refused search thread held `go ponder` until `stop`, even with a clock, movetime, depth or node limit.** `ponderhit` now releases that answer, because a limited ponder has no search left to wait for. A bare `go ponder` is still held until `stop`. Regression test `refused_thread_answers_go_ponder_with_clock_at_ponderhit`.
- **Fixed (MEDIUM, F-49): time checks ran only every 1024 nodes.** At small budgets (a 300 ms sudden-death clock, where the planned budget is the 1 ms floor), one move could overrun by up to ~5 ms, and a long game could run out of time. The clock is now checked every 128 nodes; the measured worst-case overrun at a 1 ms budget fell from about 5 ms to about 2.5 ms. The time-budget policy and the bench signature are unchanged.

- **Changed (owner decision 2026-11-22, F-46): `go searchmoves` is strict.** When no named move is legal, the engine
  answers `bestmove 0000` and prints `info string searchmoves names no legal move in this position; no move searched`
  on stdout (it used to search all legal moves). Malformed tokens are reported on stdout, and the list runs to the next
  `go` keyword. This supersedes the F-09 widening. Tests: `protocol_regressions` searchmoves (4), search unit tests (2).
- **Fixed (LOW, F-47): `table_entries` multiplied before clamping.** Library callers with a huge size overflowed; the
  size is now clamped to 1..=1024 MiB first. Test: `tt::size_tests_f40::table_entries_clamp_before_multiplying`.
- **Fixed (test tooling, F-48): probes could pass silently or wait without limit.** The mate-proof probe now classifies
  every position (unverified claims exit 3, not 0); the FEN fuzzer checks enough legal positions; the UCI probes stop at
  the first handshake stall; new `scripts/failure_mode_probe.py` runs every engine probe against broken engines
  (51/51 pairs as expected). Not an engine change.
- **Fixed (LOW, F-45): `setoption name Hash` rounded the size down without saying so.** `Hash 100` allocated 64 MiB
  silently. The engine now stores and reports the size it allocates (`info string option Hash 100 MiB allocates 64 MiB …`).
  The size rule has one definition (`tt::effective_table_mib`). Tests: `tt::size_tests_f40::effective_table_mib_matches_the_allocation`,
  `protocol_regressions::hash_rounding_is_reported_on_stdout`.
- **Fixed (MEDIUM, F-12): `flawless moves` and `flawless hash` stopped at the first non-UTF-8 stdin line.** Later
  FENs got no reply. Each bad or overlong line now gets one `error` reply and the batch continues. Tests:
  `tests/cli_batch.rs` (3 tests).
- **Fixed (LOW, F-13): a failed stderr write panicked the engine (exit 101).** Diagnostics now use `err_line!`, which
  ignores write errors, so an oversized input line no longer ends the session. Test:
  `protocol_regressions::stderr_write_failure_does_not_stop_the_session_on_an_oversized_line` (fails on the previous code).
- **Fixed (LOW, F-14): a root position with insufficient material returned an empty PV.** Single-PV search now
  searches the root (interior nodes keep the draw rule), so `bestmove` comes from the search. Test:
  `protocol_regressions::insufficient_material_root_is_searched_and_yields_a_pv` (fails on the previous code).
  Bench node total: 2,311,437 (signature unchanged `849a85bf7e8e1eba`).
- **Fixed (MEDIUM, F-15): a negative `wtime`/`btime`/`movetime` made the search unbounded.** The value failed to parse,
  so `go` had no time limit and never answered without `stop`. A negative time is now 0 (answer at once); values above
  `u64::MAX` saturate. Test: `protocol_regressions::negative_time_values_answer_at_once` (fails on the previous code).
  Probe: `scripts/uci_extreme_args_probe.py`.
- **Fixed (MEDIUM, F-16): a refused hash-table allocation aborted the engine.** `setoption name Hash value 1024` under
  a low memory limit killed the process (SIGABRT). The refusal is now reported on stdout and the previous table is kept;
  start-up halves the default table until the allocator accepts it. Test:
  `protocol_regressions::hash_allocation_refusal_does_not_abort_the_engine` (Linux; fails on the previous code).
- **Fixed (MEDIUM, F-17): a refused search thread panicked `go`.** The engine now answers with the first legal move and a
  stdout notice instead of exiting 101. Same test.
- **Hardened:** stdout-ordering locks recover from poisoning instead of panicking. Piece-bitboard invariant test over
  random legal games: `correctness::piece_bitboards_stay_in_sync_over_random_games`.
- **CI:** the test workflow declares `permissions: contents: read`; `dtolnay/rust-toolchain` is pinned to a commit SHA
  (was `@master`) in `ci.yml` and `rating-run.yml`.

- **Fixed (LOW, F-10): closed stdout panicked the engine.** When the reader closed the pipe, the next
  `println!` panicked with `Broken pipe` (exit 101). All protocol and CLI output now goes through
  `out_line!`, which exits with status 0. Test: `protocol_regressions::closed_stdout_ends_the_process_quietly`
  (fails on the previous code with the panic).
- **Fixed (MEDIUM, S-14): search scores were not colour-symmetric.** Equal-score moves were ordered by raw square
  numbers, so a position and its mirror could search differently at depth 4 (2 of 40 positions in the first probe,
  6 of 120 in a later probe). A colour-relative tie-break removes this with no LMR change. Tests:
  `correctness::search_scores_are_colour_symmetric_on_recorded_pairs` (11 pairs, `tests/data/search_symmetry_pairs.tsv`)
  and the existing 303-pair static-evaluation check. The bench signature changes to `849a85bf7e8e1eba`.
- **Fixed (LOW, S-08): `go nodes N` spent up to 1,023 extra nodes.** The cap is now checked on every node in
  search and quiescence, so the search spends exactly N nodes. Tests: `correctness::node_cap_is_spent_exactly`,
  `protocol_regressions::go_nodes_limit_is_spent_exactly_and_reported`.
- **Fixed (LOW, CodeRabbit on 7d5b489): an oversized input line could leave a stale position in use.** A dropped line may be a
  `position` command, so the position is now marked invalid: `go` answers `bestmove 0000` until a valid `position` arrives.
  Test: `protocol_regressions::oversized_position_line_does_not_leave_the_old_position_in_use`.
- **Test hardening (CodeRabbit on 7d5b489):** the closed-stdout test waits with bounded reads and kills the child on failure; the ponder
  test no longer asserts an exact count (the search is uncapped until `ponderhit`; the exact cap is tested elsewhere).
- **Tests:** `protocol_regressions::ponder_node_cap_is_enforced_after_ponderhit` now asserts the exact cap (20,000)
  after the first `info depth`. `protocol_regressions::mixed_searchmoves_restricts_to_the_legal_named_move` covers
  mixed legal and illegal `searchmoves`.

- **Fixed (HIGH): a legal-looking FEN could crash the engine in release builds.** `position fen` accepted
  up to 27 white pieces (`KQQQQQBk/Q5RB/Q6Q/Q6Q/Q6Q/Q6Q/Q1QQ3Q/QR3QQQ w - - 0 1` has 22 queens), overflowing the
  fixed move list (`MoveList`). FEN parsing now rejects material no game can reach (more than 16 pieces,
  more than 8 pawns, or promoted pieces exceeding the missing pawns). `MoveList` capacity is 512 with a
  documented bound (335 pseudo-legal moves) and a hard check on push. Tests: `correctness` material tests,
  `protocol_regressions::impossible_material_fen_is_rejected_without_crashing`.
- **Fixed (HIGH): a non-UTF-8 input line ended the UCI session.** Stdin is now read as bytes with a 64 KiB
  line bound; invalid UTF-8 is decoded lossily, and oversized lines are dropped with an `info string`.
  Tests: `protocol_regressions::non_utf8_input_line_does_not_end_the_session`,
  `oversized_input_line_is_dropped_and_session_continues`, and the `uci` line-reader unit tests.
- **Fixed (HIGH): `go wtime N` (or `btime` alone) had no time limit.** A single side's clock now bounds the
  search. Test: `protocol_regressions::single_side_clock_bounds_the_search`.
- **Changed: the advertised Hash maximum is 1024 MiB (was 4096).** The transposition table is capped at
  1 GiB, so 4096 was accepted and silently capped. Values outside 1..=1024 are rejected with an `info string`
  on stdout. Test: `protocol_regressions::hash_limit_is_advertised_and_enforced`.
- **Fixed: Threads, Hash and MultiPV rejections are reported on stdout** (they were on stderr, which GUIs do
  not show). The build is single-threaded: `Threads` other than 1 is reported and ignored. Test:
  `protocol_regressions::threads_other_than_one_is_reported_on_stdout`.
- **Fixed (LOW): clock arithmetic saturates** (`clock_limits` could wrap on enormous clocks). Test:
  `uci::tests::clock_limits_saturate_instead_of_wrapping`.
- **Fixed (LOW): the search thread has a 16 MiB stack** (was the 2 MiB default).
- **Added tests:** CPW perft references (startpos d1–d4, Kiwipete d1–d3, positions 3–6), castling-rights
  tests (stale rights generate no castling), the ponder node cap after `ponderhit`
  (`protocol_regressions::ponder_node_cap_is_enforced_after_ponderhit`), and the illegal-only `searchmoves`
  process test.
- **CI:** `persist-credentials: false` on the checkouts of the `test` and `msrv` jobs.
- **Fixed (MEDIUM): FENs with two checkers on one line through the king, or with three checkers, were accepted.**
  Found by differential fuzzing against python-chess. Such positions cannot occur in a legal game. Tests:
  `correctness::fen_rejects_two_checkers_on_one_line_through_the_king`, `fen_rejects_more_than_two_checkers`,
  and `fen_accepts_a_legal_double_check_from_knight_and_queen`.
- **Added: verification tools** `scripts/fuzz_legal_differential.py` (random legal games vs python-chess legal move
  sets), `scripts/fuzz_uci_grammar.py` (random UCI sessions), `scripts/fullgame_en_passant_probe.py` (full engine game
  with a forced en passant capture; in CI), `scripts/eval_symmetry_probe.py` (informational search symmetry), and the
  static-evaluation colour-symmetry test over 303 pairs (`tests/data/eval_symmetry_fens.tsv`).

## [0.1.0] — pre-V1 (2026-11-20 audit remediation; tag and Release pending the gates in FINAL_AUDIT_PROGRESS.md)

**Pre-V1. Not v1.0.0. The V1 rating gate is not met and no absolute rating is claimed.**
Product name: FlawLessChess. UCI engine name: Flawless. Cargo package: `flawless`.

- **Fixed: `go movetime N` returned after only 39–100% of N (measured on this branch's pre-fix search code).** Iterative deepening stopped on a
  growth prediction that was meant only for clock budgets. A fixed-time search now runs until the
  requested time (measured 100–101% of N at 300, 1000 and 3000 ms). Clock-based searches are unchanged.
  Regression tests: `tests/movetime_smoke.rs` (real process, interactive waits; fails on the old rule).
- **Fixed: `ponderhit` answered immediately after `go ponder movetime N` or a clock-free `go ponder`.**
  `last_clocks` was recorded on every `go` (zeros when no clock was sent), so `ponderhit` recalculated
  a ~20 ms budget. A movetime ponder now keeps its deadline; a bare `go ponder` waits for `stop`.
  Regression tests: `ponder_movetime_ponderhit_keeps_the_movetime_deadline`, `bare_go_ponder_keeps_searching_until_stop`.
- **Fixed: `go ponder nodes N` ignored its node cap after `ponderhit`.** The ponderhit fallback left
  `infinite` set, so the cap was never checked. Regression test: `ponder_node_cap_is_enforced_after_ponderhit`.
- **Fixed: `go searchmoves` naming only illegal moves returned `bestmove 0000`** in a position with legal moves.
  The search now keeps all legal root moves in that case. Regression test: `searchmoves_with_no_legal_move_still_searches_the_position`.
- **Added: en passant forced-root test** (`t_en_passant_capture` in `scripts/uci_protocol_probe.py`) and a Linux resource
  probe step in CI. Full-game en passant is still NOT VERIFIED (no played game in the set contains one).
- **Fixed: no-argument launch starts UCI mode** (see the next section).
- **Added:** `tests/movetime_smoke.rs` (8 real-process timing and lifecycle tests); CI steps for
  `scripts/uci_protocol_probe.py`, `scripts/uci_malformed_probe.py` and `scripts/selfplay_games.py`
  (python-chess referee, full games).
- **Added:** the Windows artifact manifest records the product name, package version and the
  `--version` output of the exact exe; the artifact job refuses an exe whose version differs from
  `Cargo.toml`.
- **Added:** `docs/WINDOWS_GUI_TEST.md` (Arena / Cute Chess test checklist) and
  `docs/audit/2026-11-19-v0.1.0-release-candidate.md` (gate table).
- **Version:** `0.1.0-dev.1` → `0.1.0`. `flawless --version` prints `Flawless 0.1.0`.
- **Not claimed:** GUI playability (not yet tested by the project), Windows artifact integrity (not yet
  inspected by hand), independent review (pending), V1 status (not met).

## [Unreleased] — UCI no-argument startup compatibility + Windows x64 artifact (2026-11-19)

- **Fixed: launching `flawless` with no command-line arguments now starts UCI mode** (stdin/stdout).
  Previously it printed usage to stderr and exited with code 2, so conventional UCI GUIs that start
  a custom engine as `Process.start(path, [])` and then send `uci` failed with
  `Engine "…exe" exited while searching (exit code 2)` (reproduced from a user diagnostic bundle).
  `flawless uci` behaves exactly as before; the handshake bytes are identical in both modes.
- **CLI**: `-h` / `--help` are now explicit (stdout, exit 0) and list the subcommands. Unknown
  commands still exit 2 with the message on stderr, now with a pointer to `--help`. `perft`,
  `divide`, `bench`, `eval`, `bench_eval`, `moves`, `hash` and `version` / `--version` are unchanged.
- **Tests**: `tests/uci_smoke.rs` now runs the real executable with zero arguments through the
  full lifecycle (uci → uciok, isready → readyok, position startpos, go depth 2 → legal bestmove,
  quit → exit 0), checks no unsolicited stdout and no usage banner, checks no-arg/explicit-`uci`
  handshake parity, EOF exit, and CLI regressions. The new no-argument tests fail on the previous
  binary and pass on this one.
- **CI**: new job `windows-x64-artifact` (windows-latest, `x86_64-pc-windows-msvc`, Rust 1.99.0)
  builds `flawless.exe`, verifies the PE machine type is x86-64 (0x8664), smoke-tests the exact file,
  and uploads `flawless.exe`, `SHA256SUMS.txt` and `BUILD-MANIFEST.txt` as the workflow artifact
  `flawless-windows-x64-<commit-sha>`. The upload is mandatory (no `continue-on-error`).
- **Engine binary identity changed** by this release (source change in `src/main.rs`). Search,
  evaluation and the bench signature (`141943aa23b3fc68`) are unchanged. Previously registered
  ENGINE-2 binary hashes in the rating documents no longer identify this build; no rating evidence
  is reused or re-authorized by this change.

## [Unreleased] — Flawless identity migration + correctness audit (2026-11-14)

- **Identity migration** (ADR-0002): engine, package, library and binary renamed to **Flawless**;
  `id name Flawless`; `id author coderunknow (Apache-2.0)` (authorship unchanged). Repository
  observed as `coderunknow/Flawless-Chess-Engine` (externally renamed; this project did not rename
  it; old URL auto-redirects). Historical benchmark evidence, PGNs and append-only logs keep the old
  identifiers by policy.
- **Audit pass 1 (correctness)** — each defect reproduced by a failing→passing test:
  (1) checkmate now outranks the fifty-move and repetition draw rules in search (FIDE 9.6.2);
  (2) quiescence: terminal (mate/stalemate) check moved before stand-pat cutoffs and delta pruning;
  (3) main search: no-legal-moves terminal check moved before null-move/futility/RFP, and claimable
  draw rules require !in_check — mate can no longer be pruned or mis-scored as a draw;
  (4) `go searchmoves` was silently ignored by the MultiPV=1 PVS path — root restriction now
  enforced at ply 0 for both MultiPV paths; empty `searchmoves` falls back to all legal moves;
  (5) panic-fallback turns are now detectable by the match runner (`engine_error` / `engine_error_turns`
  in JSONL), excluded from stats by default, and the engine emits a GUI-visible stdout marker;
  (6) bench signature `d790483532d87af0` → `3086f65159758c9d` (2,317,474 nodes) — expected consequence.
- **Audit pass 2**: `clock_limits` `u64::clamp` min>max panic at `t<30ms` fixed; UCI bestmove smoke
  (depth 2) and MSRV (Rust 1.80) CI jobs added; remaining `|| true` masks removed from CI.
- **Tests**: 24 integration + 4 unit tests, incl. seeded deterministic UCI fuzz (`tests/uci_smoke.rs`)
  replacing the non-reproducible one-off fuzz claim.
- **Reviews**: CodeRabbit manually triggered (incremental; see PR #1) — review in progress/recorded
  by SHA; Codex documented retry attempted — usage-limited; Copilot quota (lower-effort retry needs
  web UI, API cannot request); Qodo/Kilo billing-blocked (not code findings).
- Absolute Elo remains **UNKNOWN**; the ≥2,000 Elo release gate is NOT measured and NOT met;
  no calibrated pool reachable from this sandbox. v1.0.0 NOT authorized.

## [Unreleased] — Phase 3 (evaluation) + Phase 4 (search) + UCI (2026-11-14)

- Tapered classical evaluation (`src/eval.rs`): material + PST (MG/EG), mobility baselines,
  bishop pair, king-zone pressure (MG only), tempo bonus. `bench_eval` reports ~100–500 ns/eval.
- Zobrist transposition table (`src/tt.rs`): 8-byte entries, power-of-two sizing, generation aging,
  mate-score ply-relative adjustment, TT-move extraction for PV recovery.
- Alpha-beta search (`src/search.rs`): iterative deepening + aspiration windows + PVS + quiescence
  (delta-pruning, MVV-LVA ordering), null-move pruning (non-PV, non-check, non-pawn material),
  futility pruning (depth ≤ 2, non-PV), LMR (log-based table, re-search on fail-high), killer +
  history heuristics, MultiPV full-window root iterations, TT-based PV extraction, seldepth tracking.
- UCI layer (`src/uci.rs`): full V1 command set — `position` (startpos/fen/bare fen + moves),
  `go` (depth/nodes/movetime/infinite/wtime/btime/winc/binc/movestogo/searchmoves/ponder), `stop`,
  `ponderhit`, `setoption` (Hash, MultiPV honest, Threads capped at 1), `ucinewgame`, `debug`.
  Search runs on a worker thread; `bestmove` is printed by the worker as soon as search ends
  (fixed: previously `bestmove` was only emitted on the next stdin command / EOF).
- `stop_and_join`: aborts search via shared AtomicBool, joins worker, hands the TT back to the
  main thread exactly once per `go`.
- Abort safety: root move scores collected after an abort are discarded (they are garbage), preventing
  corrupt PV/TT handoff after `stop` / `quit` / time abort.
- `format_score`: mate scores only reported when genuinely mate-bounded (|score| ≥ MATE_SCORE−100),
  clamped rather than overflowing.
- Score 13/12 cp found at depth 6 from startpos (b1c3); ~900k nps in-sandbox (2 vCPU).
- No claim of playing strength yet; perft/diftest gates unchanged (14/14 tests pass).
- UCI worker now catches search-thread panics and always emits a bestmove (GUI never hangs);
  LMR table sized to worst case ([MAX_PLY+1][256]) — fixes move-30 search-thread panic on
  high-material/mate positions.
- Match harness: `scripts/match.py` (UCI game runner: paired openings, color reversal,
  adjudication, PGN+JSONL evidence) + `scripts/stats.py` (logistic Elo diff, opening-clustered
  95% bootstrap CI) + `benches/openings-20.txt` (20 openings, both colors).
- GitHub Actions CI (`.github/workflows/ci.yml`): Ubuntu + Windows, fmt, clippy -D warnings,
  release tests, release build, UCI handshake, perft d3 sanity — green on PR #1.
- Strength probes vs pinned Stockfish 19 WASM (Skill 0/5/10, movetime 100 ms, 20 paired openings ×2 colors):
  40/40 checkmate wins vs Skill 0; 11/13/16 vs Skill 5 (Elo diff −44, CI [−127,+35]); 1/7/32 vs Skill 10
  (Elo diff −359, CI [−512,−269]). Internal in-sandbox bracket; not a CCRL/CEGT rating.
- UCI fuzz: 6 trials × 25 commands — 0 crashes, 0 hangs.
- Search experiment (kept, directional): reverse futility pruning (depth ≤ 3, non-PV,
  mate-bound-safe) + check extensions. A/B vs previous build: score 0.613 (Elo +80, CI overlapping 0);
  vs pinned SF Skill 5 score improved 0.438 → 0.525 (CI overlapping). Not conclusive at 40 games.
- `bench`: fixed-depth-10 search benchmark over 12 fixed positions; deterministic FNV-1a
  `bench signature` (current: `3086f65159758c9d`, 2,317,474 nodes; see DESIGN_LOG 2026-11-14 audit entry); node count is the regression signal.
- Not committed tags; v1.0.0 NOT authorized.

## [0.1.0-dev.1] — 2026-11-14

- Project bootstrap: repository recon, environment record, architecture RFC, ADRs, docs skeleton.
- No engine code yet. Perft gates pending. Not released.

## [Unreleased] — search-correctness milestone (branch `arena/18c59da3-flawlesschess`)

- Fix: quiet checkmate at quiescence could be replaced by the queen-flight stand-in score
  (reproducer `6k1/Q7/8/1n6/2R5/8/8/6K1 w`); the quiet-mate gate is now bounded to the queen layers.
- Fix: the transposition table reused bounds across different remaining check-extension budgets;
  the contextual key now mixes the halfmove clock and the remaining extension budget (bench
  signature `cb367fdefc74746e` unchanged; depth-6 corpus nodes −27.6%).
- Add: `src/kpk.rs`, an exact KPK endgame solver validated against an independent python-chess
  reference (0 mismatches over all 662,704 legal states, verdicts and distances; enumeration
  complete), with a rule-safe search overlay (`kpk::search_score`) and `scripts/kpk_verify.py`.
- Add: benchmark evidence fingerprint (binary SHA-256, full source commit SHA, node count, bench
  config) alongside the preserved legacy bench signature; ENGINE-9 identity registered.
- Add: Texel dataset/objective validation tooling (label-source reporting, self-play corpus
  option, unbounded-fit diagnostic) — validation only; default evaluation weights unchanged.

## [Unreleased] — review fixes (2026-12-03)

### Fixed
- **KPK win overlay vs promotion value (review Major):** wins now score `500 − (plies − 1)`
  instead of just below `MATE_BOUND`, so a verified promotion (material won minus any recapture)
  always outranks delaying it; the search promotes instead of shuffling the winning king
  (`8/4P3/8/8/7k/8/8/K7 w` depth 1 now plays `e7e8q`). Added regression tests for the
  value-of-delaying property and the depth-1 bestmove.
- **Fifty-move edge in the overlay:** a win realized on the very next ply applies at any
  halfmove counter; wins of two plies or more drop out only when `halfmove + plies > 99`.
- **`isready` warm-up can no longer abort the engine:** the KPK table build moved out of the
  first search deadline (deadline-overrun review item) behind a chunked memory rehearsal that
  degrades to the lazy build under tight address-space limits (protocol regression tests'
  50 MB budget).
- `material_is_kpk` counts one king per color, matching the move generator's legality.
- Pinned relative-benchmark runs refuse a non-empty `FLAWLESS_ABLATE` in the inherited
  environment in every run mode (not just same-commit), so pinned comparisons cannot silently
  run ablated engines.
- `texel_fit.py` `opponent_class` recognizes the 'candidate'/'baseline' engine names the harness
  logs. Evidence fingerprint config string reports `tt_entries=2097152` exactly. `build.rs`
  reruns when `tests/` or `examples/` change. `kpk_dump` documents all seven columns;
  `kpk_verify.py` rejects duplicate rows and verdict tags outside {W, D}.

## 2026-12-04 — Integration hardening (PR #11)

### Added
- **Search profiling instrumentation** (feature `profile-search`, `src/prof.rs`): per-Searcher
  counters plus (depth, index) history-correlation buckets; `flawless search-profile` runs the
  fixed bench set under the counters. The default binary compiles none of it and is provably
  search-neutral (bench nodes unchanged). Analysis: `docs/SEARCH_PROFILE_2026-12-04.md`.
- **History-aware LMR refinement** (ablation term `history_lmr`, `src/search.rs`): a bounded
  ±1 ply adjustment of the log-log reduction by the quiet history score at order time
  (`HIST_LMR_UNIT` = 512 points per ply). Applied only where a reduction already exists, after
  the root guard; never for captures, promotions, or sparse positions. With the term ablated the
  engine reproduces the historical bench exactly (27,295,392 nodes / `cb367fdefc74746e`).
- **Symmetric per-engine ablation interface** (`--baseline-ablate` alongside `--candidate-ablate`):
  one binary can be compared with one ablation term on for the candidate and off for the control;
  manifests record both masks and both EFFECTIVE term sets; fail-closed on unknown terms on both
  sides (145-check suite incl. real-subprocess e2e). `docs/ABLATIONS.md` updated.

### Fixed
- **KPK table initialization is genuinely fallible** (review #7): `table()` never builds; the
  build is one fallible one-scratch `build_table()` behind `OnceLock<Option<Box<[u8]>>>`;
  evaluations without a table fall back cleanly; `flawless kpk-init-status` documents the states;
  memory-constrained processes degrade to disabled instead of aborting. Oracle re-verified:
  662,704 states, 0 verdict/ply mismatches.
- **Bench semantics restored** after the KPK init change: the searching CLI commands
  (`bench`, `search-profile`, `features`, `eval`, `bench-eval`) warm the KPK table first, so the
  historical fixed-depth bench (27,295,392 nodes / `cb367fdefc74746e`) is reproduced exactly.
- **Ablation isolation truthfulness** (review #5, Phase 3): the runner refuses a runner-level
  `FLAWLESS_ABLATE` and pins each engine process's mask explicitly; manifests record effective
  term sets on both sides; aggregation refuses mixed masks; unknown terms fail closed in the
  harness.

## 2026-12-04 — Protocol 4 outcome (history-aware LMR)

### Removed
- **History-aware LMR refinement (default behaviour reverted):** the pre-registered same-commit
  ablation A/B (protocol 4, 3 × 200 paired games) measured 50.17% (301.0/600), relative Elo
  +1.2 [−18.0, +20.3], score CI [47.42%, 52.92%] — INCONCLUSIVE per the frozen decision rule,
  so the experimental default-on behaviour is removed from the engine. The commit history keeps
  the implementation (`9ae847c`) for future study; the profiling analysis and the symmetric
  `--baseline-ablate` harness remain. The engine default is again the exact historical bench
  behaviour (27,295,392 nodes / `cb367fdefc74746e`).

## [2026-12-06] — PR #11 CODE-READY drive: adversarial audit + confirmatory-gate extraction
- `scripts/job_plan.py` gains `confirmatory_jobs_or_refuse`, the confirmatory execution-partition gate extracted verbatim from `.github/workflows/rating-run.yml` (which now calls it), so `scripts/test_job_plan.py` executes the real gate instead of asserting `check(True, ...)` about it: the committed revision-81 dispatch is refused, an exactly-derived partition is planned, wrong `games_per_job` / `job_timeout_minutes` / `job_count` are refused (`ce25e88`).
- Audit record and the documented KPK fifty-move-guard limitation: `AGENTS_LOG.md` (2026-12-06 entry) and `STATUS.md` (2026-12-06 block). No engine behaviour changed; bench `cb367fdefc74746e` / 27,295,392 and `perft(5)` 4,865,609 exact on the final tree.
