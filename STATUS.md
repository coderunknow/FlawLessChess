# STATUS — Flawless Chess Engine

**Project state: `ACTIVE / INCOMPLETE`**. The V1 strict 2,000 rating gate remains **NOT PASSED**; no official rating or strength claim is made. The registered evidence is still incomplete: Batch A/topple-0.2.1 lacks shard 5 (slots 20–23), Batch B/akimbo-0.1.1 has no committed confirmatory runs, and the prospective power gate is blocked. This is separate from the UCI/PGN compatibility work below; benchmark evidence is not a substitute for rating evidence.

**Current branch:** `arena/957159a7-flawlesschess`, based on `main` at `a8463006e320986057f6e618bc27afd136ef5282`; existing PR #33 is open/draft. The PGN source fix is `811e8465700a05c6063d60331162257025f066a1`. Exact-head gate on `1b7bbd5` passed, but that predates the new source test modules. CodeRabbit's valid `997805d` finding was fixed in `a7182a9` with deterministic UCI/search tests and the review thread was replied to/resolved. Hosted CI on `a7182a9` found a stale generated `STATUS.md` quick-run attribution; it has now been refreshed to `a7182a9` and its 135-check suite passes. The a7182a9 exact gate was stopped before completion; a clean exact-head gate and fresh hosted/review checks on the post-refresh commit are pending. Do not treat older gate results as validation of that head.

## 2026-12-15 fresh audit follow-up (gate remediation in progress)

- Reproduced a text-output defect: a PGN with a Black-to-move FEN at fullmove 42 printed `moves: 1. O-O`; White-to-move at 42 also restarted at 1. Root cause was SAN-token-index numbering in the CLI, not replay.
- Implemented FEN-based side/fullmove numbering (including the initial `N...` marker for Black), centralized PGN start-position parsing, and made FEN fullmove zero fail closed. Added CLI regression cases for Black at 42 across a three-ply line, White at 42, and zero rejection; added a Rust boundary test; documented the behavior in README and `docs/audit/2026-12-15-pgn-text-move-numbering.md`.
- Focused validation passed: PGN unit filter 18/18, zero-fullmove unit test 1/1, `cargo fmt --all -- --check`, release build, and `scripts/test_pgn_reader.py` (0 failures).
- Exact-head `scripts/final_gate.sh` on `e5445c2` completed cleanly but returned `FAILS=1` because python-chess accepts fullmove zero while the engine correctly rejects it under the one-based FEN rule. The fuzzer oracle was corrected; the exact-head gate on `1b7bbd5` then passed `FAILS=0` with a clean start/end, including `fen_extremes_s101` (400 cases, zero failures). Do not count the `e5445c2` result as a pass or substitute any older gate for the current test commit.
- Hosted checks on `1b7bbd5`: Ubuntu, MSRV, Windows x64 artifact, `anchor-verify` builds/calibration/Deliberate-verify, and CCRL fetch passed; only `windows-latest` failed. Its ponder-node regression used a 50 ms timing assertion and observed 284.1 µs after ponder reached 143,184 nodes. CodeRabbit's review on `997805d` correctly found the first node-count replacement compared against a stale progress sample. The final test design removes that false-pass assertion, keeps the process test for held-search behavior, and adds deterministic tests for cap rebasing at a known hit count and the UCI flag handoff. Formatting and both unit tests plus the process test passed locally; the review thread was replied to and resolved.
- Hosted run `49507910105` on `a7182a9` passed all non-Python jobs but Ubuntu and Windows both failed `scripts/test_run_table.py`: the generated STATUS attribution still pointed to `811e846` after `src/` test modules changed in `a7182a9`. Refreshed only the generated block with `scripts/refresh_run_table.py --write`; the suite now passes 135/135. The exact gate on `a7182a9` was stopped before completion; a new clean full gate and fresh hosted checks/review on the post-refresh commit are required.
- PR #33 remains OPEN/DRAFT/MERGEABLE; the `997805d` CodeRabbit finding has been dispositioned, but a fresh review of the final post-refresh head is pending. The strict V1 rating gate remains **NOT PASSED**; do not merge while registered rating evidence is incomplete.

## 2026-12-15 mission audit (completed on PR head `29e1f13`)

- **Selected planned scope:** the active UCI compatibility follow-up recorded here and in PR #33: standard `OwnBook` support with the legacy `Book` setter alias, plus bounded `Move Overhead` (0–5000 ms) that reserves time only from the engine's own clock, leaves explicit `movetime` unchanged, and is snapshotted across `ponderhit`. The PR also carries PGN JSONL/UCI exports and transient-history correctness hardening; these remain in the selected PR scope.
- **Fresh frozen pre-change baseline:** commit `a8463006e320986057f6e618bc27afd136ef5282`, tree `66630ca7d84be634a6697e5d356a6e05794f6bb5`, Rust 1.100.1, release/locked/offline build; binary SHA-256 `ac09103ec9bcb9d21ff1e9ab14de71ffbf6adecfda8c30524a903abf09b2432e`. Five CPU-0-pinned runs preserved signature `3bf8b925538adbe2` / 49,989,600 nodes. Best baseline: 48.39 s (lower is better) and 1,033,094 NPS (higher is better). Full evidence: `benches/nps-ab-2026-12-15-mission-baseline/`.
- **Exact-head paired benchmark:** candidate `e85a122a635520d5232f282404d2fa3552a42bd9`, tree `424a9668cc4270a5cc47aba0dd7fc273db8e20fb`, binary SHA-256 `6dc9eddb1ecc8a59299026ae4b189d525b4f20a28e48659a97e383f3d47601ab`. Five interleaved pairs (alternating order) all retained the same signature and node count. Candidate NPS was −0.30% by ratio of means and −0.63% by ratio of medians; 2/5 paired wins. This is a small, noisy sample: no general speedup or playing-strength claim is made. Full paired records: `benches/nps-ab-2026-12-15-mission-ab/`.
- **Exact-head consolidated gate on `29e1f13`:** `scripts/final_gate.sh` recorded commit `29e1f133f70fd5756edfad08dc290bd2413b7db3`, tree `ea46e107ae632c103abd898199f7b0826096e016`, clean start/end, and `FAILS=0`. Formatting, debug/release Clippy, debug/release builds, release/debug Rust tests, every `scripts/test_*.py` suite, seeded perft/legal/search differentials, UCI/protocol/resource probes, clock/self-play probes, and two full-game legality probes all passed. The summary is `/tmp/flawless-final-gate-29e1f13/summary.txt`; the audit commit is docs/evidence only, with no source/test/script/workflow diff from benchmarked source `e85a122`.
- **Hosted review on `29e1f13`:** all listed GitHub checks passed, including Ubuntu and Windows. CodeRabbit completed successfully with zero annotations. The two older inline findings were verified fixed in source commit `4f91ea6` (bounded PGN UCI/JSON export length; child-process tests assert successful exit status).
- **Rating status:** the independent V1 evidence gate remains **NOT PASSED**. Batch A/topple-0.2.1 shard 5 (slots 20–23) is missing, Batch B/akimbo-0.1.1 has no committed confirmatory evidence, and prospective power is blocked. Do not merge, tag, publish, dispatch confirmatory runs, or claim a project rating until the registered evidence and rating criteria are satisfied.

The `arena/f1ef0dd4-flawlesschess`, `arena/4200f794-flawlesschess`, `arena/eeb142c3-flawlesschess`, `arena/3f17ca39-flawlesschess`, `arena/bd4f1316-flawlesschess`, and `arena/a3e3704b-flawlesschess` lines below are historical checkpoints, preserved.
**Starting commit (verified 2026-11-14):** `98b1a00203183d9c7ccb175f7d6eb8f5ef5eb429` (only an Apache-2.0 `LICENSE` present).
**Engine identity (UCI):** `Flawless`
**License:** Apache-2.0 (preserved)

> **Previous session snapshot (2026-12-13, branch `arena/4200f794-flawlesschess`, based on `main` = `c0ae9db`; historical).**
> Goal 13:00 UTC. Frozen baseline `c0ae9db` (fmt/clippy clean, suite 453/0, bench signature
> `3bf8b925538adbe2`, **49,989,600 nodes**, depth 10, 12 positions, 1 thread, 16 MB TT,
> `taskset -c 0`, rustc 1.100.1; binary
> `/home/user/baseline/flawless-c0ae9db` sha256 `056ff930…`).
> **Shipped:** F-2026-12-13-a FIXED (`25e0707`, per-entry quiet-layer budget — bench
> value-identical, pathology `go depth 1` 8.4 s / 9,572,710 with mate-in-2 `b5d3`); three
> features (`947d9be`: `go perft <depth>`, external `Book File`, `Clear Hash`+`Ponder`).
> **Evidence:** A/B 10 pairs all 20 runs signature+nodes-gated — mean **+0.34%**, median
> **+0.17%**, 5/10 wins (±2–3% box noise ⇒ throughput unchanged within noise,
> value-identical); suite **473/0** release (debug green 470/0 at `ed12b41`; the 3
> CodeRabbit-fix tests release-verified at `933e9ab`); fmt + clippy `-D warnings` clean;
> CodeRabbit review: Low merge risk, 4/4 pre-merge checks, both findings fixed in `933e9ab`;
> `scripts/final_gate.sh` on `ed12b41`: **80/80 steps, FAILS=0**, tree clean, release SHA-256
> `64a38d6dc0a419b310930a6e37c11790f0973c89b6e8c9bd09b9db05d11b0eef`; diftest 2,321 positions
> 0 mismatches; `fuzz_fen_extremes` seed 1002 (the original finding) 400 cases 0 failures.
> Run details:
> `benches/nps-ab-2026-12-13/README.md`; full gate entry appended to `AGENTS_LOG.md`
> after `scripts/final_gate.sh` runs on this head.

> **Session (2026-12-13, branch `arena/f1ef0dd4-flawlesschess` — landed as PR #30).**
> Full-phase audit (search, eval, movegen, position/FEN, UCI/CLI, history, book, TT, scripts, CI)
> plus two features and one correctness fix. Frozen verified baseline `a19dd5c`: bench signature
> `3bf8b925538adbe2`, **49,989,600 nodes**, depth 10, 12 positions, 1 thread, 16 MB TT
> (2,097,152 entries), `taskset -c 0`, rustc 1.100.1 (20ddd0171); baseline binary
> `/home/user/baseline/flawless-a19dd5c` (SHA-256 `a3fedaa8…c5ed0e`); tests **438/0**; fmt +
> clippy clean. Every change below is **value-identical on the bench** (signature and node count
> unchanged); no strength claim is made.
> - **`go mate N`** (`src/search.rs`, `src/uci.rs`): a standard UCI limit, previously parsed-but-
>   ignored (old F-26). `SearchLimits.mate_in` + an early iterative-deepening stop when
>   `score >= MATE_SCORE - (2N-1)` (single-PV, not `infinite`). `parse_mate` accepts a positive
>   count `<= MAX_PLY` (128) and reports `0`/negative/non-numeric/`129+` on stdout, so a bad value
>   is ignored rather than silently changing the search. The opening-book and bare-`go`
>   auto-infinite rules exclude `mate_in`. Regressions: `go_mate_stops_at_the_proven_mate_distance`
>   (stops at depth 3 with `mate 2` on a shortest-mate-2 FEN), `go_mate_one_does_not_stop_on_a_
>   mate_in_two`, `go_mate_rejects_invalid_values_visibly`; the old F-26 test became
>   `unknown_go_token_is_reported_on_stdout`.
> - **PGN reader** (`src/pgn.rs`, `src/main.rs`, `scripts/test_pgn_reader.py`): `flawless pgn
>   <file|->` parses one or more games, strips comments/nested variations/NAGs, replays the main
>   line with the engine's own legal-SAN movegen and prints headers, result, moves and the final
>   FEN. Illegal SAN is an error naming the token and the FEN, never a silent skip. 11 unit tests
>   plus a python-chess-checked suite (random games replayed exactly, hand cases).
> - **FEN en-passant fix** (`src/position.rs`): `to_fen` wrote the ep target after *any* double pawn
>   push, so a position with no capturer advertised one and disagreed with python-chess and with
>   the engine's own `ep_included` hash/repetition semantics. It now writes the target only when a
>   legal ep capture exists. Regression: `fen_ep_field_requires_a_legal_capture`.
> - **Open finding (documented, not changed): runaway quiescence in queen-rich positions.** On the
>   legal FEN `4NQ2/NP3n1P/1NP2q1b/Qq1rp1N1/r2b2k1/1p3p2/6N1/bK6 b q - 0 1`, `go depth 1` does not
>   finish within 300 s (>500M nodes; the queen-flight/threat quiet layers keep quiet moves and the
>   tree grows geometrically). Reproduced on the frozen baseline, so it is pre-existing. Disabling
>   `queen_flight_mode` fixes it but cuts the bench to 15.7M nodes (−69%) — a strength change, not
>   a free fix; a ply cap that restores reasonable time (≤16) cuts the bench to 36.2M. Recorded in
>   `FAILURE_LEDGER.md` with the full measurement; left for an owner decision, as with F-32/F-41.
> - **Verification on the head:** `cargo test --release --locked` **453/0** (unit 266, correctness
>   48, protocol_regressions 58, uci_smoke 11, movetime_smoke 13, movegen_edge_cases 23,
>   mate_distance 8, depth10_bestmove_anchor 2, lichess 3, book_uci 6, cli_batch 3, cli_divide 3,
>   cli_selfcheck 2, clock_smoke 3, alloc_count 1, alloc_mutex 1, alloc_probe 1); fmt + clippy
>   `--all-targets --all-features -D warnings` clean; all **44 CI Python suites** pass; diftest
>   2321/0; bench identity `3bf8b925538adbe2` / 49,989,600 nodes. `scripts/final_gate.sh` result
>   recorded in `AGENTS_LOG.md`.
> - **`;` line comments** (`src/pgn.rs`): the reader now strips PGN `;` comments to end of line
>   (previously a `;` comment made the game fail as an illegal SAN token). Line breaks are kept in
>   the movetext buffer so the comment ends at the right place; a `;` inside `{...}` is text.
>   Tests: `semicolon_line_comments_are_stripped`,
>   `semicolon_inside_a_brace_comment_does_not_truncate`, plus a python-chess-checked case.


> **Current session (2026-12-10, branch `arena/3f17ca39-flawlesschess`, based on `main` = `f2e2fe0`
> = PR #20 merge).** Environment rebuilt after sandbox restore with component-hash verification
> (see AGENTS_LOG). Frozen verified baseline `f2e2fe0`: bench signature `a5705924fdd4b5d1`, nodes
> 28,293,211, tests 401/0, fmt+clippy clean; baseline binary preserved for A/B (SHA-256
> `68beb576…`). New `profile-search` timers attribute the hot path: make+unmake 22.8%,
> `has_legal_move` 18.8% (1012 ns/call — full pseudo-legal list before the early-exit filter),
> eval 11.6%. Landed, **value-identical** (signature + node count unchanged in all 20 A/B runs):
> the **lazy `has_legal_move`** (candidates probed as enumerated, first legal move wins — same
> `generate_legal` rule, one promotion representative for existence), the **`Position` mailbox**
> `board: [u8; 64]` (O(1) moving/captured-piece identification in make/unmake and O(1)
> `piece_on`/`captured_piece`; mirror checked by `debug_check_invariants`), **precomputed
> colour-relative order keys** in `order_and_score` (byte-identical order), and the enemy-queen
> scan gated on the flight budget, and **`MOVE_LIST_CAPACITY` 512 → 336** (smallest provably
> sufficient capacity — generator bound ≤ 323 for accepted positions, ~34% less stack zero-fill
> per `MoveList::new()`, hard overflow assert unchanged). Interleaved taskset-pinned A/B vs the
> frozen baseline binary: intermediate tree **+18.50% mean nps** (10 pairs,
> `benches/nps-ab-2026-12-10/`), final tree **+28.08% mean nps, +28.35% median, 10/10 pairwise
> wins** (min +25.32%, max +29.51%) (`benches/nps-ab-2026-12-10-2/`) — value identity in all
> 40 runs. Suite **403/0** (2 new tests); fmt + clippy
> (`--all-targets`, `--all-features`) clean. Differential batteries: diftest 2321/0, perft-random
> 1044/0, fuzz-legal 8351/8351, UCI protocol 12/12, fuzz-uci 100/0, fen-extremes 200/0; all 42
> Python harness suites pass (135/135 checks; quick-run table regenerated after the standard
> branch-history fetch). Perft gates: perft(5) 4,865,609, perft(6) 119,060,324, Kiwipete
> perft(4) 4,085,603. eval (12.8% instrumented) and make/unmake (24.4%) are the known
> remaining headroom, documented for future gated work.
>
> **Current session (2026-12-11, branch `arena/eeb142c3-flawlesschess`, based on `main` = `dc3fee4`
> = PR #23 merge).** Continued hot-path optimisation on top of `dc3fee4`. Frozen verified baseline
> `dc3fee40`: bench signature `a5705924fdd4b5d1`, nodes 28,293,211, ~723k nps (`taskset -c 0`,
> depth 10, 12 positions, 1 thread, 16 MB TT); baseline binary preserved for A/B
> (`/home/user/baseline/flawless-dc3fee40`). Landed, **value-identical** (signature + node count
> unchanged in all 16 A/B runs): the **`quiet_move_gives_check` mate-gate prefilter** (a
> virtual-occupancy attack scan rejects quiet moves that give no check before `quiet_move_delivers_mate`
> makes/unmakes; `make_move` calls 211.98M → 90.58M, −57%; make+unmake 20.4% → 12.7%), the
> **space rank table** (per-rank 256-entry lookup replacing the per-square `lsb` space loop; eval
> 21.1% → 17.9%), and the **`KING_ZONE_MASKS` precomputed 3×3 king-zone table** (the `king_safety`
> term's per-leaf 9-iteration zone-mask loop replaced by a `[u64;64]` table load, value-identical).
> Interleaved taskset-pinned A/B vs the frozen baseline: **+13.99% mean nps,
> +13.22% median, 8/8 pairwise wins** (`benches/nps-ab-2026-12-11-spacetable/`), cumulative
> **+13.95% mean, +14.04% median, 8/8 wins** after the king-zone table
> (`benches/nps-ab-2026-12-11-kingzone/`). A further **SEE empty-slider skip** in `see_least_attacker`
> (skip the bishop/rook magic lookup when the side has no diagonal/orthogonal sliders — value-
> identical; helps endgame positions with no sliders, neutral on the middlegame benchmark:
> isolated A/B vs the pre-SEE commit mean +1.0%, median +0.1%, within noise) plus a pre-existing
> `clippy::needless_range_loop` fix in move ordering (value-identical iterator refactor; clippy
> `--all-targets` now clean). Suite **412/0**
> (2 new tests: `quiet_move_gives_check_matches_make_unmake_reference`,
> `space_rank_table_matches_weight_reference`); fmt + clippy (`--all-targets`, `--all-features`)
> clean. Differential batteries: diftest 2321/0, perft(5) 4,865,609, perft(6) 119,060,324 exact,
> 40-position search-score differential vs baseline 0 mismatches. Re-profile after the changes:
> eval 24.7% (top cost; sub-split mobility 5.8%, king_attack 4.4%, SEE 4.2%, material 3.4%,
> positional 2.2%, pawn 2.0%, KPK 0.8% — all O(pieces) bitboard scans on magic tables near their
> floor), make+unmake 12.7%, `has_legal_move` 4.6%.
>
> **CI/run-table integrity addendum (2026-12-10, commits `b9ccd00`/`027151e`/`13cd566`).**
> The ubuntu `test_run_table.py` failure was root-caused to **clone depth**, not git version:
> the sandbox clone was shallow (merge base `f2e2fe0` grafted away) while CI's
> `fetch-depth: 0` clone is full, and the tip-rooted `git log --full-history` walks were
> environment-sensitive twice over (grafts truncate the lineage that holds the primary
> group's introducer `98e5cd9`; ref set/merge shape — the 2026-12-01 flip). Fix: the boundary
> is now searched over the primary group's OWN commit lineages (the seeds, fixed by the
> runs' SHAs) with the newest match picked by (committer UNIX time, SHA); a shallow clone is
> refused loudly (`_ensure_full_history`). The regenerated table at the branch head is
> byte-identical to what CI generates at `refs/pull/22/merge` (verified by regenerating at
> the exact merge ref in a separate worktree). `test_refresh_run_table.py` grew to 32 checks:
> the seed-lineage search and the shallow refusal are pinned. The banner tracks the branch's
> last `src/` change by design — a test-only `src/` touch (`027151e`, CodeRabbit review fix)
> moves it, so the table was regenerated (`13cd566`). CI: all four jobs green on `b9ccd00`;
> `13cd566` re-verified after the banner regen.

> **Prior session (2026-12-09 (3), branch `arena/bd4f1316-flawlesschess`, based on `main` = `3836743`
> = PR #18 merge; merged as PR #19 = `ab446ba`, 2026-12-10T01:17:47Z).** Environment rebuilt after
> sandbox restore with hash verification (see
> AGENTS_LOG). Frozen verified baseline `3836743`: bench signature `a5705924fdd4b5d1`, nodes_total
> 28,293,211, tests 397/0, fmt+clippy clean; baseline binary preserved for A/B (SHA-256 `7aeb239f…`).
> Landed, **value-identical** (signature + node count unchanged in all 20 A/B runs): the
> **quiescence fast-leaf restructure** — draws → `has_legal_move` (early-exit terminal probe) →
> stand-pat → tactical search on the default qsearch node (62.7% of qnodes; 11,380,254 nodes per
> bench run now return at stand-pat with zero generation), queen-evasion scan gated on the flight
> budget, `is_repetition` early-exit at the second hash match. Interleaved taskset-pinned 10-pair
> A/B vs the frozen baseline binary: **+4.98% mean nps, +5.88% median, 10/10 pairwise wins**
> (`benches/nps-ab-2026-12-09-2/`). Suite **401/0** (4 new tests incl. a fast-vs-historical
> pipeline equivalence test and two draw-precedence tests); fmt + clippy
> (`--all-targets`, `--all-features`) clean. Differential batteries: diftest 2321/0, perft-random
> 906/0, fuzz-legal 8351/8351, UCI protocol 12/12, malformed 37/37; all 42 Python harness suites
> pass (135/135 checks; quick-run table regenerated after the standard branch-history fetch).

> **Prior session (2026-12-09 (2), branch `arena/b1609190-flawlesschess`, based on `main` = `960829e`,
> merged as PR #18).** Frozen verified baseline `960829e`: bench signature `a5705924fdd4b5d1`,
> nodes_total 28,293,211, tests 393/0. Landed, value-identical: **legality fast path for
> `generate_legal_tactical` (89.8% of bench nodes), `has_legal_move` and `perft`** and a
> **precomputed 64x64 between-squares table** for `pinned_pieces`. Interleaved taskset-pinned
> A/B, 10 pairs vs the pre-change binary: **+3.96% mean nps, 10/10 pairwise wins**
> (`benches/nps-ab-2026-12-09/`). Suite 397/0 (4 new differential/polarity tests). An IIR
> strength candidate (fixed-depth nodes −48.1%) was implemented, measured in a pre-registered
> 80-game screen vs the pinned baseline, found INCONCLUSIVE, and reverted per the frozen rule;
> evidence kept in `benches/iir-*-2026-12-09/`.

> **Repository-state reconciliation (2026-11-24).** The entries above and much of the checklist and
> review history in this file were written during the development of PR #1 (branch
> `arena/b756c5f1-…`) and describe work that was in flight at that time. As of the current
> `main` HEAD (`6ab5b33`, the PR #5 merge):
> - Pull requests #1, #3, #4 and #5 are MERGED into `main`; PR #1 is no longer open or draft.
> - The only open PR is #2 (`arena/8259ce1c` → `main`, head `5f952b12912dc6c77f8339fd8216aa90e6338fc0`),
>   which is **Draft** and **CONFLICTING** with `main`. It holds the unvalidated SPEED-1 / HIST-1 /
>   EVAL-2 experiments (fast legality filter, continuation/counter/capture history, evaluation
>   upgrade behind ablation flags). Per the mission, PR #2 is NOT merged, NOT cherry-picked, and
>   NOT silently closed here; it is audited against `main` in this session's report and its
>   candidates remain for a later, gated iteration.
> - `STATUS.md`, `MERGE_READINESS.md`, `TESTING.md`, `BENCHMARKING.md` and `AGENTS_LOG.md` still
>   reference the pre-merge branch state and CI runs on commits (`ca61ea6`, `f2176b6`, `c24020b9`,
>   `071f875`, `5b63e27`, …) that are not the current `main` HEAD. Those records are preserved as
>   historical evidence; current-state claims below are re-scoped to `6ab5b33`.
> - The V1 release gate (absolute rating > 2,000, two-sided 95% CI lower bound strictly > 2,000)
>   remains NOT MEASURED and NOT MET; no absolute Elo claim is made.

> ### Current session (2026-12-01, branch arena/247fe7df-flawlesschess — PR #6 open, unmerged)
>
> **PR #6 is OPEN and NOT YET MERGE-READY. Nothing below is a strength claim.**
> The absolute V1 gate is decided by committed evidence only; at this checkpoint the
> `rating-gate` check is red because two canonical sets are still executing, not because any
> rule or threshold changed.
>
> **Three evidence-integrity defects were found by auditing the gate against the committed
> evidence and are fixed, each with regression coverage** (details in
> `docs/REVIEW_DISPOSITION_2026-12-01.md` and `docs/GATE_EVIDENCE_STATE_2026-12-01.md`):
>
> 1. **Nothing replayed a move.** `verify_evidence.py` proved the bytes were the registered bytes
>    but never that they described legal games, and the estimator reads only `result` — so one
>    flipped result token on an untouched `games.jsonl` moved the gate number while every check
>    passed (the merged digest is recomputed over the tampered bytes). `scripts/replay_verify.py`
>    now replays every counted record on a fresh `python-chess` board and fails closed on an
>    illegal move, a fen/count mismatch, a non-terminal position, or a result the rules do not
>    prove. A missing rules oracle aborts the gate instead of silently downgrading it.
> 2. **The canonical manifest was never checked against the runs it came from.** A 240-game set
>    and a set whose merge silently skipped a 4-game shard were indistinguishable. Provenance is
>    now verified end to end: the entries must total exactly `n_counted`, name committed
>    `run-<id>` directories, match their recorded digests and identities, and no run may appear
>    twice.
> 3. **`collect_completed_shards.py` selected shards only by `completion_status`.** A shard job
>    that died before writing `meta.json` was invisible, so the collected set was silently short
>    a shard — the mechanism by which (2) could have gone unnoticed. It now requires every
>    registered shard index exactly once plus per-shard digest/count and one frozen identity.
>
> **A correction to my own first audit is recorded rather than quietly dropped:** the replay
> check initially required a rules-terminated position for every counted result, which rejects
> 2,076 of 4,275 counted games — the registered harness records clock forfeits as
> `reason: "flag"`, and a flag fall is by construction not rules-terminal. Clock-forfeit records
> are now verified against the harness's own semantics (see below), not against a rules ending.
> Re-audited: every committed counted game replays legally with 0 problems.
>
> The clock semantics were then tightened once more, and that tightening is recorded because it
> overrides an assumption I had made: `scripts/match.py` flags a side only when its clock is at
> or below zero, so a caught flag ALWAYS records a non-positive remainder for the flagged side
> and a strictly positive one for the winner. An intermediate 100 ms tolerance ("a caught flag
> might still show a few ms") was therefore unjustified looseness, and the check now requires
> exactly what the harness can produce — flagged side `<= 0`, winner `> 0`, the flagged side
> derived from the replay (the side to move at the final position) rather than trusted from the
> record, the position not already rules-decided (the harness ends claimable draws before the
> clock can decide), and the result awarding the game to the side that did not flag. Counted
> records must also carry a registered ending reason, and a rules-decided record's `reason` must
> agree with how the replay actually ended (a `checkmate`-labelled threefold is corruption, not
> a pass). Verified against all committed counted evidence: **7,319 counted games over 47
> evidence files, 0 mismatches**, including all 2,076 flag games.
>
> **Gate evidence state (slot-level, computed from the committed bytes).** 8 canonical
> (batch, anchor) sets verify. `A/akimbo-0.1.1` became canonical during this session when
> recovery run `46635890642` completed (236 + 4 = 240, provenance now
> `run-46218811120 + run-46573997411 + run-46635890642`). Still genuinely incomplete:
> `A/topple-0.2.1` (232/240, shards 5 and 9 — rev 72 run queued) and `B/akimbo-0.1.1`
> (0/240 — rev 73 run queued). Both are ordinary workflow executions; nothing in the
> repository can produce those games without fabricating evidence.
>
> **Review threads.** All 19 inline threads that carried no author reply are dispositioned in
> `docs/REVIEW_DISPOSITION_2026-12-01.md`: 15 already fixed earlier on this branch, 2 not
> defects (the code they describe no longer exists or is already correct), 1 fixed in this
> session, 1 is the missing-evidence execution state above. No finding was closed by assertion:
> each names the code fact or regression test that decides it.
>
> ### Current session (2026-11-28, branch arena/247fe7df-flawlesschess — PR #6 open, mission Phases A–K)
>
> **PR #6 is OPEN and NOT MERGE-READY at this checkpoint.** The absolute V1 rating gate remains
> **UNKNOWN / NOT MEASURED / NOT MET** — the ENGINE-4 confirmatory campaign (240 counted games ×
> 3 anchors × 2 batches, `rating-240-v1`) is still executing on hosted runners and its registered
> recovery protocol (rev 57 A/wowl shard 31; bridge rev 7 → rev 58 A/topple; A/wyld shard 17) is
> queued behind it. Nothing here is a strength claim; no checklist item is checked without
> evidence at the cited head. Per the 2026-11-28 mission instruction the PR must be left open,
> merge-ready, for an explicitly authorized merge — no merge, tag or release is performed.
>
> What this session verified (details and commit SHAs in `MERGE_READINESS.md`
> "2026-11-28 — mission Phases A–K checkpoint"): all five registered Phase-E findings fixed with
> regression suites (comments pagination, en-passant captured square, pinned pseudo-attacker
> exclusion, exact source-record flag identity, engine-failure abort rc 3); batch A/B colour-pair
> seating fixture and a silent false-green (reversed `check()` args) fixed; the CI suite list now
> runs all 18 Python suites at the exact head; 51 review threads re-fetched with the five fixed
> findings replied and resolved; the ten named review items verified against source; the
> search/eval diff reviewed coherent and the workflow-injection surface scanned clean. Harness
> battery **18/18 green** at `851bfc2`, outputs inspected. Hosted CI at the exact head and the
> full-depth adversarial audit remain in progress; ENGINE-5 (queen-trap) is NOT in `src/` and
> must complete its own preregistered chain before it can be a merge candidate.
>
> ### Current session (2026-11-25, branch arena/247fe7df-flawlesschess — PR #6 draft)
>
> **PR #6 is a draft and is NOT MERGE-READY.** The absolute V1 rating gate remains
> **UNKNOWN / NOT MEASURED / NOT MET**, and nothing in this session is a strength claim.
>
> The 20 CodeRabbit findings raised on the previous head were read back and dispositioned in commit
> `67bee13`:
>
> 1. **Workflow (3 findings, all fixed).** The dispatch seed and profile are passed through the step
>    environment, validated there and written with `printf` and a quoted variable, so an input can
>    never become shell source. The quick regression screen now runs on every pull request instead of
>    PR #6 only. The publishing step now receives `SEED_BASE`, so the published title names the real
>    seed range. The rustfmt annotation encodes `%`, CR and LF as `%25`, `%0D` and `%0A` — the
>    previous `tr '\n' '%0A'` replaced a newline with a bare `%` and flattened a multiline diff.
> 2. **Evidence provenance (3 findings, all fixed).** The effective `FLAWLESS_ABLATE` value, including
>    the unset case, is now written into the batch manifest (`scripts/match.py`) and the run manifest
>    (`scripts/relative_benchmark.py`) *before* the first game starts, and the aggregation step refuses
>    to combine replicates whose masks differ. `docs/ABLATIONS.md` documents the field and the rule.
>    `AGENTS_LOG.md` gained an addendum naming the candidate commit (`78f42ca4c382…`), the hosted run
>    (`45426475825`) and the artifact id of every replicate of the 600-game result.
> 3. **Harness (6 findings, all fixed).** A game without the candidate is now excluded from the
>    scorable set as well as from the point estimate, so the confidence interval and the estimate
>    cover the same games. The saved opening order is verified against its recorded digest before
>    aggregation, and a damaged file is reported as a validation error instead of crashing the
>    aggregator. `scripts/diagnose_weaknesses.py` now reads the piece-square tables from the engine
>    source (the copied bishop table had 63 entries), signs the evaluation by the side to move, handles
>    a closed stdout, reaps the engine, measures the material loss through the opponent's reply with a
>    never-stale reference, prints the returned UCI string directly and writes the losing games as PGN.
>    `scripts/tactic_test.py` accepts the free rook capture, handles EOF during initialisation and
>    tolerates a closed stdin during cleanup.
> 4. **Outpost advancing pawn (1 finding, false positive).** The cited position
>    `4k3/1p6/8/2N5/8/8/8/4K3 w - - 0 1` scores outpost 0 because the knight is not pawn-defended, and
>    the defended variant with the same b7 pawn also scores 0, because the b7 pawn steps to b6 and
>    attacks c5. The algorithm is unchanged; the b7 case, its colour mirror and the undefended case
>    were added as regressions.
>
> Local gate suite on `c6ef5bb`: **51/51 steps, FAILS=0** (raw output retained under
> `benches/gate-c6ef5bb/`). Within it: fmt clean, clippy `-D warnings` clean, `cargo test --release
> --locked` 183/183, difftest 2,275 positions d=2 with 0 mismatches, perft(6) 119,060,324, match harness
> 112/112, benchmark suite 37/37, weakness-diagnostic suite 31/31, benchmark-request resolver suite
> 33/33, tactical diagnostic 6/6 on the refined engine. The bench signature stays at
> `141943aa23b3fc68`, identical to the pinned baseline `6ab5b33`.
>
> Hosted relative evidence, read back:
>
> * **Extended profile, revision 2** (run `45529006866`, candidate `5be7d7b`, 600 games, 100 opening
>   clusters): **227 W / 156 D / 217 L**, **50.8%**, relative Elo **-19.7 to +31.4** (95% CI),
>   **INCONCLUSIVE**.
> * **Extended profile, revision 3 — the final head** (run `45546563480`, candidate `13f8162`, 600 games,
>   100 opening clusters, independent seed 20261201/02/03): **229 W / 163 D / 208 L**, **51.7%**,
>   relative Elo **-11.0 to +35.4** (95% CI), **INCONCLUSIVE**. The engine source at the measured
>   candidate is byte-identical to the final head.
>
>   The three extended runs read 49.8%, 50.8% and 51.7%, and **every interval straddles 50%**. The
>   point estimates drift while the interval keeps covering the baseline: that is what a small
>   underlying effect looks like, and reading the drift as a strength signal would be reading noise.
> * **Ablation matrix** (run `45529550258`, candidate `d306cbc`, `screen` profile, seed `20261130`,
>   200 games per variant): `full` 53.5%, `no-space` 53.8%, `no-counter-move` 47.8%, `no-new-terms`
>   46.8% — **every variant INCONCLUSIVE with overlapping intervals**. The study therefore does **not**
>   measure the contribution of any of the three terms at this sample size; the switch itself is
>   verified, the magnitude of each term's contribution is not.
>
> All of this is screening evidence against a single opponent at a fixed movetime. It is **not** an
> official rating, **not** an absolute rating and **not** a strength claim.
>
> Still open: a fresh independent review at the final head SHA and the absolute rating gate. No merge,
> tag or release has been performed.

> ### Previous session (2026-11-24, branch arena/247fe7df-flawlesschess — PR #6 draft)
>
> Three engine improvements implemented, each committed separately with full local validation
> (fmt, clippy -D warnings, 172/172 tests, diftest 2321/0, perft(6)=119060324, bench signature
> 141943aa23b3fc68 unchanged):
>
> 1. **Time management** (commit d5305ee): removed the predictive-overrun early stop that halted
>    clock-based searches well before the soft budget. At 10 s the engine previously stopped at
>    116 ms of a 234 ms soft budget (depth 9); it now runs to depth 10 at ~253 ms. Hard budget
>    still caps worst-case overspend; fixed-depth/movetime searches unaffected.
> 2. **Counter move heuristic** (commit a162baa, HIST-1 from PR #2 audit): when a quiet move
>    causes a fail-high cutoff in reply to the opponent's previous move, store it as a counter
>    move ordered just above killers (92,000) and below good captures. Counter table cleared each
>    root search; not used in null-move search or quiescence.
> 3. **Space evaluation** (commit 4038b75, EVAL-2 from PR #2 audit): reward control of important
>    squares weighted by centrality. Colour-symmetric via square mirroring (sq ^ 56). Tapered:
>    full weight middlegame / half endgame. Added `space` field to `EvalBreakdown` and CLI `eval`
>    output.
>
> No claim of strength improvement is made for any of these changes; no rating evidence has been
> re-measured. PR #2 (open, draft, conflicting) remains NOT merged, NOT cherry-picked, NOT touched.

## Checklist (binary acceptance criteria — see TASK in prompt)

- [x] Repository recon complete (Phase 0)
- [x] Starting commit / remote state verified and recorded
- [x] Rust toolchain available (1.99.0, installed from npm `@toolchain-bin/*` because static.rust-lang.org is unreachable; see `docs/ENVIRONMENT.md`)
- [x] Architecture RFC published (Phase 1) — see ARCHITECTURE.md (accepted for v1 scope)
- [x] Chess foundation: perft COMPLETE 2026-11-14 — full CPW reference matrix 27/27 exact matches (startpos d1–d6, Kiwipete d1–d5, pos3 d1–d6, pos4 d1–d6 incl. d6 = 706,045,033, pos5 d1–d5; raw record `benches/perft_full_20261114.md`); python-chess oracle cross-check MATCH (`scripts/perft_oracle.py`); startpos d3 = 8902 additionally asserted in CI every push/PR, both OSs
- [x] Differential testing vs python-chess (pinned 1.11.2, GPL-3.0+, test-only oracle) — DIFTEST PASSED, 76,240 positions, 305 d3 perft comparisons, 0 mismatches
- [x] UCI protocol implemented and smoke-tested (async stop via worker thread + AtomicBool, clocks, MultiPV, ponder/ponderhit) — fuzzed smoke-level (seeded, deterministic; tests/uci_smoke.rs) — see TESTING.md; deep fuzzing NOT performed
- [x] Search baseline: iterative deepening + alpha-beta + TT (8-byte) + quiescence + null-move + LMR + aspiration + MultiPV (uncommitted until this phase checkpoint; see below)
- [x] Classical evaluation baseline (tapered PSTs, mobility, bishop pair, king zone, tempo); NNUE interface deferred, NNUE NOT default
- [x] Benchmark harness (fixed-time `movetime`/`depth`, paired openings, color reversal, opening-clustered CI) — `scripts/match.py` + `scripts/stats.py` + `benches/openings-20.txt`; verified end-to-end (smoke-match 2/2 wins vs SF 19 WASM Skill 0)
- [x] CI green on Linux + Windows (fmt, clippy -D warnings, release tests, release build, UCI handshake, UCI bestmove smoke, perft d3 sanity) + MSRV (1.80) job — PR #1, runs 43562935232 / 43563085939 / 43563499046 (clippy-fix regression, caught by CI, fixed in 837361f) / 43563628232 / 44c8369-era all green (except the known-bad b85b3f7); Kilo Code Review bot fails for account credits (not a code issue); CodeRabbit manually triggered (incremental) — see "Reviews" below
- [x] Match infrastructure: paired openings, color reversal, opening-clustered bootstrap CIs — `scripts/match.py` + `scripts/stats.py` (used for probes); panic-fallback games flagged `engine_error` and excluded from stats by default
- [x] **Rating harness v2 (2026-11-14)**: true UCI clock TC (`--tc 40/15` repeating schedule, `wtime/btime/winc/binc/movestogo`, actual-elapsed charging, flag fall, ponder off, `add`/`reset` period policy), historical deterministic repetition schedule (60×17×2=2,040/anchor/batch, superseded for future confirmation by append-only RATING-100) + exact AB/BA reversal, deterministic shard slicing (`--shard-index/--shard-count`), engine-error record→immediate-replay→abort-after-2 policy, move-cap recorded unadjudicated (never a silent draw), manifest v2 written before game 1 and finalized after (interrupted runs stay `in_progress`), opening-suite SHA-256 + schedule hash + shard identity in manifest, anchor-pool schema hardening (rejects TBD/null/placeholders, malformed SHA-256, ambiguous uncertainty conventions, unverified licenses/binaries). Regression suites: `scripts/test_match.py` (**104/104**), `tests/clock_smoke.rs` + `uci::tests::clock_limits_*` (Flawless clock-management verification; **34/34** cargo tests incl. the bestmove-handoff stress regression)
- [x] **Rating estimator (2026-11-14)**: `scripts/rating_estimator.py` implements RATING_PROTOCOL §9.6–9.8 — joint opening-cluster bootstrap (≥10,000, same cluster draw across anchors), per-anchor logistic d_a, σ_matched = SD of joint replicates, published-error → SD convention conversion (sd/se/ci95/ci90/ci99), GLS over Σ_m+Σ_c with documented diagonal-WLS fallback, separate match-only vs match+calibrated CIs, batch combination that pools match noise but adds shared calibration ONCE, null controls (anchor-vs-anchor ±75 Elo; self-match ~0.5), fail-closed `gate` subcommand that recomputes from raw evidence. Regression suite `scripts/test_rating_estimator.py` (**53/53**, incl. `scripts/verify_evidence.py` fail-closed checks on committed evidence). Shard aggregator `scripts/aggregate_shards.py` (fail-closed §5.2 rejection rules; smoke-verified both directions)
- [x] **Rating workflows (2026-11-14)**: `anchor-research.yml` (fetch official CCRL 40/15 list from a hosted runner — open egress — with full provenance), `rating-run.yml` (workflow_dispatch shard execution, frozen commit/engine-hash/suite-hash verification, hardware capture, fails CLOSED until a verified anchor pool exists), `rating-gate.yml` (stable `rating-gate` job: aggregate+verify then independent estimator recomputation; SUCCESS only if all three lower CI bounds strictly > 2,000 and both null controls pass). Note: GitHub delivers `workflow_dispatch`/`workflow_run` only to workflow files on the default branch (main has only `LICENSE`), so remote runs go through `pull_request`-path triggers until merge; the permanent dispatch path is `gh workflow run`.
- [x] Identity migration to Flawless (ADR-0002) — historical evidence kept under old identifiers
- [x] Correctness audit pass 1 + 2 (mate>draw precedence, quiesce/RFP terminals, searchmoves MultiPV=1, clock_limits panic, panic-fallback plumbing) — all reproduced by regression tests; bench signature `d790483532d87af0` → `3086f65159758c9d`
- [x] UCI integration smoke + seeded deterministic fuzz (`tests/uci_smoke.rs`)
- [x] **UCI no-argument startup compatibility (2026-11-19)**: launching `flawless` with no arguments enters UCI mode (previously exited 2 with usage text, which broke GUIs that start the engine with `Process.start(path, [])`). Regression tests run the real executable in both launch modes (`tests/uci_smoke.rs`). Windows x64 artifact job added to CI. Scope is UCI startup compatibility only: no search, evaluation or rating claim. See `docs/audit/2026-11-19-uci-no-args-compatibility.md`.
- [ ] Absolute rating > 2,000 (two-sided 95% CI lower bound STRICTLY GREATER THAN 2,000) — NOT MEASURED, NOT MET. CTRL-1 PASS remains candidate-independent; CTRL-2 PASS applies only to the pre-fix binary. CTRL-2-R run 43820392119: resolver + 120/120 shards succeeded, but aggregate-and-commit-evidence was SKIPPED, so no self-match estimate exists. SCREEN-2R remains selection-only (topple-0.1.1 2176.8, topple-0.2.1 2236.4, mean 2206.6). SCREEN-3 run 43820645420: resolver + 60/60 shards succeeded, but aggregate-and-commit-evidence was SKIPPED, so no third-anchor screening estimate exists. No gate plan or Batch A/B evidence exists.
- [ ] RATING-100 confirmatory sample — NOT AUTHORIZED / BLOCKED. Proposed 100 counted games per anchor per batch (50 opening clusters × AB/BA), with disjoint A/B suites; all historical gate conditions and controls remain unchanged. The delta-method prospective sensitivity report is BLOCKED because full third-anchor covariance and Batch-B cluster variance are absent and power is weak near the 2,000 threshold. No confirmatory dispatch may proceed until a reviewed evidence-backed PASS exists.
- [ ] SEE-based capture ordering candidate — implemented in source but NOT YET BUILT, TESTED, BENCHMARKED OR REVIEWED. No Elo gain or NPS improvement is claimed.
- [ ] Reviews: CodeRabbit review 5903125228 fully dispositioned (13/13 findings; 11/11 threads replied+resolved 2026-11-14); FRESH review at the exact final SHA still required; Copilot BLOCKED (quota, lower-effort retry needs web UI); Codex RATE_LIMITED; Qodo BLOCKED (trial ended); Kilo BLOCKED (credits)
- [x] PR #1 ("Flawless V1 checkpoint: identity + correctness audit + CI") is **MERGED** into `main`
  (`6ab5b33`). It is not open and not draft. The PR-stay-open statements here are historical only;
  PR #1 must not be re-opened, re-merged, or used as the basis of a new PR without explicit
  authorization.
- [ ] Correctness, reliability, documentation, release gates (see TESTING.md)
- [ ] v1.0.0 stable release (**NOT AUTHORIZED — gate not passed**)

## Hard constraints / environment notes

- No crates.io access (blocked): the engine is implemented with **zero external dependencies** (pure `std`).
- No static.rust-lang.org access: toolchain installed from npm packages `@toolchain-bin/{rustc,cargo,rust-std,rustfmt,clippy}-1.99.0-x86_64-unknown-linux-gnu` into `/home/user/.toolchain/sysroot`.
- Reference machine (target): Windows 10 LTSC 2021, i5-7300U (4 threads), 8 GB RAM. This dev sandbox: 2 vCPU, ~4 GB RAM, Linux.
- Opponent binaries for anchored rating testing are limited; see BENCHMARKING.md for the honest state of rating evidence.

## Measured strength probes (internal, in-sandbox; NOT a CCRL/CEGT rating)

Pinned opponent: Stockfish 19 WASM `stockfish-19-lite-single` (npm `stockfish@19.0.1`, single-threaded,
hashes recorded in BENCHMARKING.md). TC: 100 ms/move fixed; 20 openings ×2 colors paired; output
committed under `benches/probe-*`.

| Probe | SF setting | Ours W/D/L | Score | 95% opening-clustered CI | Logistic Elo diff vs this setting |
|-------|-----------|------------|-------|---------------------------|-----------------------------------|
| probe-001 | Skill 0 | 40/0/0 | 1.000 | [1.000, 1.000] | boundary: perfect observed score; no finite estimate (unbounded above) |
| probe-003 | Skill 5 (pre-RFP/CE) | 11/13/16 | 0.438 | [0.325, 0.550] | −44 (CI [−127, +35]) |
| probe-002 | Skill 10 | 1/7/32 | 0.113 | [0.050, 0.175] | −359 (CI [−512, −269]) |
| probe-004 | Skill 5 (RFP+CE build) | 14/14/12 | 0.525 | [0.412, 0.637] | +17 (CI [−61, +98]) |
| probe-005 | Skill 5 (post-refactor, 100 ms) | 20/8/12 | 0.600 | [0.463, 0.725] | +70 (CI [−26, +168]) |
| A/B 004 | vs pre-change build, 50 ms | 18/13/9 | 0.613 | [0.487, 0.725] | +80 (CI [−9, +168]) |

Conclusion (honest): our strength is bracketed between pinned SF-Skill-5 and SF-Skill-10 at
movetime 100 ms on this hardware. The RFP+check-extension change moved the needle in the right
direction (+80 in the A/B, +17 vs Skill 5, both CIs wide and overlapping zero at 40–120 games).
Absolute Elo is UNKNOWN and unverifiable from this sandbox — no calibrated anchor was available, so
no absolute number in either direction is supported by evidence; v1.0.0 gates NOT met; rating
estimate = **INCONCLUSIVE**. Do not present these numbers as official ratings.

## Next preregistered task

1. Keep engine development evidence-based: if time permits, probe skill 3/7 to tighten the bracket, or run
   longer-TC probes; do not tune to the probe opponent.
2. ~~NPS / bench regression tracking~~ DONE (2026-11-14): `cargo run --release -- bench` — fixed
   depth 10 over 12 positions, deterministic FNV-1a signature `3086f65159758c9d`
   (2,317,474 nodes); `bench_eval` for eval throughput; CI runs perft d3 + UCI handshake + bestmove smoke.
3. Remaining V1 gaps: benchmark CLI `bench`, time-management validation vs clocks, EF RN search-consistency
   checks, Windows-specific verification (CI covers build only), and documentation of the release gates.
4. NEVER claim v1.0.0 status; never present in-sandbox numbers as CCRL/CEGT.

## Local verification re-run (2026-11-14, workspace restore #3)

Toolchain (npm @toolchain-bin @1.99.0 pins) rebuilt per docs/ENVIRONMENT.md; DIFTEST re-passed
(legal-move sets identical; perft-d2 2295/2295, 0 mismatches, seed 20261114); `cargo test --release`
29/29 green; clippy clean (1 latent too_many_arguments fixed via StoreRequest); bench re-measured:
signature unchanged `fc907eba40b7869f`, 2,221,199 nodes @ d10 (43% reduction; 259,619 nps).

## CI status on current head (2026-11-14, verified via gh run list/view)

- Head `ca61ea6` (PR #1): CI run **43579289640 — SUCCESS** (ubuntu-latest, windows-latest, msrv rust 1.80 all green).
- Head `89189a6` (docs-only): CI run 43579193978 — SUCCESS (all three jobs).
- Head `e769d9a` (PR #1): CI run **43578826380 — SUCCESS** (ubuntu-latest, windows-latest, msrv rust 1.80 all green).
- Head `45f8507`: CI run 43578590768 — SUCCESS (all three jobs).
- Head `1fb14ae`: CI run 43578036659 — SUCCESS (all three jobs).
- (Failures 43577034924 on db174e4 and 43577274974 on 4aa7f06 were the clippy `too_many_arguments`
  episode — fixed by StoreRequest in d6dc221; remote annotations then confirmed the root cause.)
- CodeRabbit re-review: requested 2026-11-14T09:25Z on head `e769d9a` → returned **"Review rate
  limited"** (neutral, e769d9a check-run). The automatic push-review path is disabled for this OSS
  repository ("Review skipped: manual review required for this OSS repository" on 89189a6/ca61ea6).
  `@coderabbitai resume` posted 2026-11-14T09:47Z — awaiting result. **No review pass may be claimed
  until CodeRabbit completes on the exact final head SHA.**
- Evidence pipeline: scripts/match.py now records hardware/OS, per-side artifact SHA-256 (incl.
  dynamically loaded WASM), git commit, adjudication and color-pairing text in meta.json; pre-
  registered ≥60-line opening suites for batch A/B (`benches/rating-openings-batchA.txt`,
  `batchB.txt`, FEN-verified, mutually disjoint); value-free anchor descriptor template
  (`benches/anchor-pool.template.json`). Manifest is now written and closed before the first game
  so provenance survives an interrupted batch (fixed after observing it buffered for a whole run).
- probe-005 (post-refactor regression probe vs SF19-lite Skill 5, committed): 24/40 = 0.600,
  opening-clustered 95% CI [0.463, 0.725], logistic +70 (CI [-26, +168]), 0 engine-error games —
  same band as probe-004 (0.525), no regression. Relative statistic only; not a rating.

## Rating status (absolute; release-gate relevant)

- **Absolute rating: UNKNOWN.** The in-sandbox probes (SF Skill 0/5/10 WASM) are relative comparisons
  vs one unrated-for-our-purposes opponent configuration, not a calibrated absolute scale, and are NOT
  a CCRL/CEGT rating. Stockfish Skill Level is not a calibrated Elo anchor.
- **The V1 release gate (two-sided 95% CI of calibrated absolute rating, lower endpoint STRICTLY
  GREATER THAN 2,000 Elo — amended from ≥ 2,000 on 2026-11-14, docs/RATING_PROTOCOL.md §9;
  vs a credible pool with documented methodology, pinned opponents, paired openings, ≥2 independent
  confirmation batches with ≥2,000 games per anchor per batch, preregistered) is NOT measured and
  NOT met. Nothing may be claimed otherwise.**
- Blocker (exact, UPDATED 2026-11-14 late): the sandbox still cannot reach computerchess.org.uk, but
  GitHub-hosted runners CAN — `anchor-research.yml` has now captured the official CCRL 40/15 list
  (URL `https://computerchess.org.uk/4040/rating_list_all.html`, retrieved 2026-11-14T10:49:28Z,
  HTTP 200, 3,912,738 bytes, SHA-256 `ce365c55b2869502de6addeada4c261d3bd2f50a5a9aef484db9f571aabe15f0`;
  4,873 parsed rows; November 13, 2026 update; "Bayeselo" computed; **published errors are 95%
  confidence intervals** → anchor-pool `error_convention: ci95`). What remains external: (a) selecting
  ≥3 eligible anchors whose EXACT listed versions have legally downloadable binaries (open-source
  candidates mapped: akimbo 0.1.1=2441±19, Topple 0.2.1=2439±14, WyldChess 1.2=2445±21, Halogen 6=
  2441±23, Counter 1.2=2447±14, CT800 1.42=2441±23, Cheese 1.4=2448±17, Kimbo 0.3.0=2439±17 — all
  CCRL 40/15 Nov 13 2026; GitHub homes+licenses resolved via API), plus BELOW-2200 anchors (lower-band
  extraction in progress) so the pool brackets 2,000; (b) the match execution at scale (thousands of
  40/15-class games — GitHub Actions shards per rating-run.yml; local 2-vCPU screening cannot); (c) the
  hardware calibration (Stockfish 10 bench procedure → i7-4770k equivalence) before confirmatory runs.
- Pre-registered protocol for when the gate IS executed: `docs/RATING_PROTOCOL.md` §9.
- Next actions for the gate (in priority order): (1) finish anchor vetting: exact-version binary
  acquisition + SHA-256 + license verification on hosted runners (anchor-research → anchor-verify);
  fill `benches/anchor-pool.json` (NEVER the template) with verified values incl. ci95 conventions;
  (2) run null-control + pilot shards via rating-run.yml to measure throughput and TC equivalence;
  (3) preregister + freeze Batch A/B schedules; (4) execute ≥2 confirmation batches × ≥2,000 games
  per anchor (60×17×2 shards); (5) rating-gate must pass with all three lower bounds > 2,000;
  (6) publish raw evidence + stats; only then evaluate v1.0.0 authorization.

## Reviews (per-reviewer state, head SHA at time of record)

Current head: see `git log --oneline -1`. PR #1 is OPEN, unmerged, **Draft** (converted 2026-11-14).

| Reviewer | State | Notes |
|----------|-------|-------|
| CodeRabbit | **Not re-run on current `main` HEAD.** Last substantive review 5903125228 (13/13 dispositioned) was at PR #1 branch head `f07c4633`/e769d9a, before PRs #1–#5 were merged into `main` (`6ab5b33`). Push-triggered reviews are DISABLED for this OSS repo ("manual review required for this OSS repository"); `@coderabbitai resume` was posted 2026-11-14T09:47Z but the service is rate limited. No review pass may be claimed on the exact current `main` SHA until a reviewer completes there. | REVIEW: do not claim pass before a reviewer completes on `6ab5b33` (or the iteration's final HEAD). |
| GitHub Copilot | BLOCKED | quota insufficient at default effort (2026-11-14). API re-request rejected (`422: not a collaborator`). No findings recorded. |
| Codex | RATE_LIMITED | documented retry attempted 2026-11-14T05:47Z → usage limit; no findings available. |
| Qodo | BLOCKED | trial ended (billing-blocked, 2026-11-14). No code findings. |
| Kilo | BLOCKED | account out of credits (2026-11-14). No code findings. |

Review policy: a reviewer FINISHED only when the service actually completes and findings are dispositioned.

> **PR #1 status (corrected).** PR #1 ("Flawless V1 checkpoint: identity + correctness audit + CI",
> branch `arena/b756c5f1-…`) is **MERGED** into `main` (`6ab5b33`). It is NOT open and NOT draft.
> The earlier "open, unmerged, draft=true" statement in this file is stale and superseded by the
> merge. PR #1 remains open+unmerged only as a historical record; it must not be re-opened or
> re-merged here.

## CHECKPOINT — 2026-11-14T15:10Z (pre-waiting-boundary)

- HEAD `f2176b6` (branch arena/b756c5f1-…, PR #1 open/draft, mergeable).
- Completed this segment: rating-run marker-dispatch mechanism (revs 1–6) + fixes
  (config double-encoding; --white-cmd word-split; top-commit marker gate); PILOT-1
  dispatched + 2 harness defects found/fixed pre-game; runner engine hash frozen
  `fd75726d…` (2 reproducible builds); both null controls REGISTERED + dispatched;
  5 CodeRabbit threads dispositioned + resolved (uci.rs:433 stress regression added);
  estimator key-matching fix (pool names non-unique) + 4 tests (suite 50/50, match 104/104,
  rust 34); aggregate mixed-hardware policy; evidence job + evidence-bridge workflows.
- In flight (server-side): pilot 43602273258 + dup 43603558950 (4+4 games); CTRL-2
  43603826611 (240 games, shards running); CTRL-1 43604654709 (240 games, queued).
  In-flight runs predate the evidence job -> collect via evidence-bridge after completion.
- Next exact actions: (1) poll runs to completion; (2) dispatch evidence-bridge
  (benches/evidence-request.json: 43602273258->pilot, 43603558950->pilot-dup,
  43603826611->control, 43604654709->control); (3) evaluate controls vs fixed thresholds
  (±75 Elo; 0.5 in 95% binomial CI) + pilot throughput; (4) preregister Batch A/B
  (2,040 games/anchor, engine hash fd75726d…, suites hashes frozen, seeds fixed);
  (5) dispatch batches progressively; (6) aggregate + rating_estimator gate (all three
  unrounded lower bounds > 2000); (7) §4 audit finish + fresh CodeRabbit at final SHA;
  (8) MERGE_READINESS + final audit + "Is this complete?".
- Missing evidence: pilot results; CTRL-1/CTRL-2 results; batch A/B games + CIs;
  fresh final-head CodeRabbit review; final full CI on final SHA.

## CHECKPOINT — 2026-11-15T07:00Z (SCREEN-2 in flight; workspace restore #6 session)

- HEAD `c24020b9` on `arena/b756c5f1-asilzkkbatwabaieokwvfotrsioiij` (PR #1 open/draft/unmerged — verified).
- Completed this segment (all committed):
  1. Evidence pipeline: detached-HEAD push defect FIXED in evidence-bridge.yml + rating-run
     evidence job (explicit refspec HEAD:refs/heads/$BRANCH, arena-branch safeguard, verified
     rebase-retry, bridge aggregate mirror); regression suite scripts/test_evidence_push.sh
     10/10; HOSTED VERIFICATION: evidence-bridge rev 3 run **43683839993 SUCCESS** — pilot,
     pilot-dup, CTRL-1, CTRL-2 evidence committed to the branch (2ec762e).
  2. Evidence recovery COMPLETE: all six datasets committed under benches/evidence/
     (pilot, pilot-dup, control/flawless-self, control/topple-0.1.1-vs-topple-0.2.1,
     screening/topple-0.1.1, screening/topple-0.2.1); every dataset independently
     re-aggregated from original run artifacts = committed bytes (hashes in AGENTS_LOG).
  3. Evaluations: pilot throughput 29.43/29.53 min/game; CTRL-1 PASS (−125.32 vs −115 → err
     −10.3 ≤ 75); CTRL-2 PASS after estimator metric fix (self-match must measure the SEAT
     perspective via recorded color_pair; focus matching case-insensitive; suite 65/65;
     threshold unchanged): 0.5146, CI [0.4792, 0.5500].
  4. SCREENING-1/2 evaluated per the registered rule: est ≈ 1632 Elo (scores 0.0208/0.0083);
     selection rule yields only wowl-1.3.7 non-saturating → Batch A/B DEFERRED (a doomed
     ~300-runner-hour campaign was NOT dispatched; compute not wasted).
  5. Root cause: ~95% of rating losses are FLAG FALLS; src/uci.rs clock_limits overspend
     (soft clamp 20–30_000 ms; hard=6×soft). ENGINE-1 reserve-bearing budget REGISTERED then
     implemented; cargo 35/35, fmt/clippy clean, test_match 104/104, estimator 65/65; bench
     signature UNCHANGED fc907eba40b7869f.
- IN FLIGHT (server-side, GitHub Actions): SCREEN-2 re-screening of the ENGINE-1 candidate —
  rev 9 run **43685671431** (vs topple-0.1.1, seed 20261123) + rev 10 run **43686056730**
  (vs topple-0.2.1, seed 20261124); 15 shards × 8 games each at 40/15; engine_sha256 "freeze"
  (runner build records the new candidate hash); expected wall time ≈ 4–9 h; the evidence job
  (fixed push path) auto-commits benches/evidence/screening-2/<anchor>/ when all 15 shards of
  a run succeed.
- Next exact actions (resume procedure):
  1. `git fetch && git log --oneline -5` — expect 2 evidence commits (screening-2 dirs) after
     the runs complete; verify run conclusions + artifacts (both runs must be SUCCESS).
  2. Verify each screening-2 dataset: strict re-aggregation from the 15 shard artifacts,
     byte-compare vs committed; check flag rate ≤ 10/120 (ENGINE-1 acceptance 4); measure the
     freeze hash from manifests and PIN it in PREREGISTRATION (SCREEN-2 result section).
  3. Evaluate: d̂ per anchor; est = mean(R_a + d̂_a); re-apply the UNCHANGED selection rule.
  4. If ≥3 non-saturating anchors: commit benches/gate-plan.json (rule-derived set + documented
     span interpretation) with the Batch A dispatch revision BEFORE any batch game; update
     dispatch.json (confirmatory, pinned hash, seeds 20261121/20261122, 255 shards × 8,
     suites batchA/batchB); dispatch Batch A then B progressively; re-run CTRL-2 self-match
     with the new binary (registered decision — see ENGINE-1 acceptance notes) before the gate.
  5. If still no compliant set: continue the §8 improvement cycle (next most promising
     independently testable improvement; do not tune to the screening outcome).
  6. Fresh CodeRabbit review at the exact final SHA; CI green there; final manifest.
- Missing evidence: SCREEN-2 results (in flight); new-candidate controls (CTRL-2 re-run with
  the new binary registered as pre-gate requirement); Batch A/B games + CIs; fresh final-SHA
  CodeRabbit review; final full CI.
## Execution state (2026-11-16, segment 22)

- **SCREEN-2R COMPLETE (VERIFIED PASS):** both anchors' 120-game canonical evidence committed
  (topple-0.1.1 via run 43714600687; topple-0.2.1 via merged runs 43714620645+43806800011,
  evidence commit 0cdeedf). Byte-match verified via BOTH download paths; flag losses 0/120
  and 0/120 (acceptance <=10 PASS); 0 engine errors; engine hash = pinned 9663697d... in
  every shard manifest. Corrected screening estimates (after the draw-scoring reporting fix,
  see FAILURE_LEDGER 2026-11-16 ~07:25Z): 2176.8 (topple-0.1.1) and 2236.4 (topple-0.2.1);
  combined est 2206.6 — SELECTION-ONLY, not a rating claim.
- **In flight (server-side):** CTRL-2-R rev 13 = run 43820392119 (self-match, flawless vs
  flawless, 120 shards x 2, seed 20261125; evidence -> benches/evidence/control/flawless-self-r/);
  SCREEN-3 rev 14 = run 43820645420 (akimbo-0.1.1, mechanical anchor choice |est-R|=234.4
  minimum, 60 shards x 2, seed 20261126; evidence -> benches/evidence/screening-3/akimbo-0.1.1/).
- **Gate tooling audited vs RATING_PROTOCOL §9 (VERIFIED PASS):** rating_estimator.py joint
  cluster bootstrap / sigma_matched-as-SD / GLS / shared-calibration batch combination;
  verify_evidence.py identity+count fail-closed; rating-gate.yml strictly->2000 decision on
  all three unrounded CI lower bounds; GLS fallback fails the gate by design.
- **NOT yet done (binary):** CTRL-2-R result; SCREEN-3 result; gate-plan.json commit; Batch A
  revs 15-18; Batch B revs 19-22; merge+verify; 2000 gate; audit closeout; final CodeRabbit
  review at final SHA; final CI matrix; Ready-for-review flip.

## 2026-11-17 — first hosted validation and follow-up

The first PR CI at `7d368cd` passed the Rust 1.80 MSRV job; Linux and Windows stopped at rustfmt in the newly added SEE helpers before tests. The formatter layout has been corrected. Anchor verification recorded the new deterministic depth-10 signature `141943aa23b3fc68`; its expected value has been updated, but the new candidate binary SHA-256 remains pending a successful verification rerun. The rating gate failed closed due to no gate plan, and rating-run skipped all shard jobs; no tournament was dispatched.

## 2026-11-17T10:31Z — validation checkpoint

- Current HEAD at checkpoint: fe6d34067e776ca64e676617c2102966675b4744 (PR open, draft, not merged).
- New RATING-100 selector verifier failure on CI run 44062359630 is contained: both operating systems passed Rust formatting, clippy, Rust unit tests and the Python regression suites, then failed at the exact deterministic opening-subset check. The suite-generator SHA-256 constant defect was fixed; corrected suite hashes are recorded in PREREGISTRATION.md and the machine report. Hosted verification on the corrected commit is pending.
- ENGINE-2 SEE ordering candidate: hosted PR merge-tree bench signature 141943aa23b3fc68, binary SHA-256 168dc0ab22749f8dc7a6be5248cd7426f9f2bfd3fda8077bc6218959ad6e41d7. This is a deterministic build identity, not an Elo, speedup or playing-strength result.
- RATING-100 remains BLOCKED. The rating gate failed closed because no gate plan/evidence exists; no confirmatory batch was launched.


## 2026-11-17 — exact-head build validation

At commit 5b63e273d77cfb097f0ad73bc28dda05cc19adad, hosted CI run 44066217195 passed on Ubuntu, Windows and Rust 1.80. The amended opening-suite verifier, Python harness/estimator/reduced-sample/dispatch-recovery tests, power-model smoke and engine release/UCI/perft checks all passed. Anchor-verification run 44066217113 succeeded 13/13; the exact source tree built binary SHA-256 168dc0ab22749f8dc7a6be5248cd7426f9f2bfd3fda8077bc6218959ad6e41d7 with bench signature 141943aa23b3fc68.

The RATING-100 power file is sourced from ENGINE-1 SHA-256 9663697da62e33229d516af3681c442e268287c59d6b97ff2cd13256b564d428. New manifest and dispatch guards prevent its reuse for ENGINE-2. ENGINE-2 has an identified binary, but its own screening and controls have not been run. RATING-100 remains BLOCKED and no confirmatory games have been dispatched.

## 2026-11-17T10:43Z — provenance guard validation correction

Commit 29b627e added ENGINE-1/ENGINE-2 binary isolation for RATING-100. The first CI rerun caught a regression-test expectation mismatch: an unknown engine hash is rejected by the explicit SCREEN-2 allowlist before the same-binary comparison. Production behavior is the intended stricter fail-closed result; the test expectation is being corrected. The commit is not yet CI-green. Anchor verification 44067364568 remains successful, and no tournament ran.

## 2026-11-17T10:47Z — Windows hash portability correction

CI on c564c5c passed Ubuntu but failed the Windows power-analysis smoke because Windows Git checkout changed raw SCREEN-2 JSONL line endings to CRLF while manifest merged_sha256 was created on Linux LF bytes. The next commit makes hash verification OS-independent by canonicalizing line endings only, retaining the exact JSONL records, and adds tamper/CRLF regression tests. The c564c5 CI run is not green; exact-head rerun pending.

## Session update 2026-11-17 (manual review fixes)

- PR head (code): `071f875`. Commits this session: `5980d53` (R-02, R-12), `81ad551` (R-03, R-10), `1ec9eeb` (R-07), `b39df4e` (R-08), `071f875` (R-05 tests).
- Manual review disposition: `REVIEW_MANUAL_071f875.md`. Of 15 findings: 7 fixed, 4 not reproduced, 4 accepted (unchanged).
- Gates at head: fmt clean, clippy `-D warnings` clean, 45/45 tests (+2 R-05 tests), DIFTEST default 2,321 positions 0 mismatches, perft subset exact, bench signature `141943aa23b3fc68` unchanged.
- Preliminary Elo (internal, not gate evidence): NOT MEASURED this session. No match runs were executed.
- Open: MSRV 1.80 unverified; ENGINE-1 hash no longer matches the code (decision needed); rating-gate fail-closed cause not investigated; R-08 residual overrun.

## 2026-11-19 — UCI no-argument startup compatibility

- Trigger: user diagnostic bundle `diagnostic-report.zip` (CrispChess Extended 2.3.2-dev6+23, Windows 10 LTSC): engine `flawlessv1 patch2.exe` failed with `exited while searching (exit code 2)` and usage text on stderr.
- Root cause: `src/main.rs` treated a missing argument as an error. Fix: no arguments now run `flawless::uci::run_uci()`; `-h`/`--help` are explicit help. `uci` and all CLI subcommands are unchanged.
- Verification at the implementation commit (local, Linux, Rust 1.99.0): fmt, clippy `-D warnings`, `cargo test --release --locked` all green (11 uci_smoke tests incl. 3 new no-argument tests); perft(3)=8902; bench signature `141943aa23b3fc68` before and after (unchanged).
- Not verified locally: Rust 1.80 MSRV compile (no 1.80 toolchain obtainable in this sandbox; delegated to the CI `msrv` job), Windows execution (delegated to CI `windows-latest` and `windows-x64-artifact`). CI results in `docs/audit/2026-11-19-uci-no-args-compatibility.md` are historical, recorded through `07b68a8`. Current-head evidence (through `c64b743`, run 44700737123) is in `docs/audit/2026-11-19-v0.1.0-release-candidate.md`.
- Side effect: the engine binary changed, so previously registered ENGINE-2 binary hashes no longer identify this build. No rating gate, dispatch or power-report status changed; RATING-100 remains BLOCKED and V1 is NOT complete.

## 2026-11-19 — v0.1.0 pre-V1 release candidate (status update)

- Version `0.1.0` (pre-V1; not v1.0.0; not tagged; no release). Product: FlawLessChess. UCI name: Flawless. Cargo package: `flawless` (kept; the naming decision is made: the package stays `flawless` (user decision), see the release-candidate report).
- Fixed: `go movetime N` early return (search stopped at 39–100% of N). Now 100–101% of N. Clock searches unchanged. Tests: `tests/movetime_smoke.rs`.
- Verified locally on the candidate head: fmt, clippy `-D warnings`, `cargo test --release --locked` (all suites), release build, bench signature `141943aa23b3fc68` (unchanged), perft d3 8902 / d4 197281, diftest 2,321/0, six full games with python-chess referee (all legal), UCI protocol probes 10/10, malformed input 37/37, Python harness suites.
- Not verified: Windows artifact bytes (SHA-256, PE machine, manifest) by hand; real GUI playability in Arena or Cute Chess; independent AI review; MSRV 1.80 on the new head (depends on CI).
- Release gates: see `docs/audit/2026-11-19-v0.1.0-release-candidate.md`. The V1 rating gate remains NOT MET and does not apply to a pre-V1 claim.

## 2026-11-24 — current session (branch arena/247fe7df-flawlesschess at `4038b75`, PR #6 draft)

Toolchain recovered from npm `@toolchain-bin/*` 1.99.0 pins into `/home/user/.toolchain/sysroot` (static.rust-lang.org unreachable; crates.io unreachable). Python venv with python-chess 1.11.2 at `/home/user/.venv`.

### Changes implemented

1. **Time management** (src/search.rs): removed the predictive-overrun early stop that halted searches well before the soft budget on clock-based time controls. At 10 s the engine previously stopped at 116 ms of a 234 ms soft budget (depth 9); it now runs to depth 10 at ~253 ms. At 1 min it reaches depth 12 at ~1.65 s. Hard budget still caps worst-case overspend; fixed-depth/movetime searches unaffected (bench signature unchanged).

2. **Counter move heuristic** (src/search.rs, HIST-1 from PR #2 audit): when a quiet move causes a fail-high cutoff in reply to the opponent's previous move, store it as a counter move. Ordered just above killers (92,000) and below good captures. Counter table cleared each root search like killers/history; not used in null-move search or quiescence.

3. **Space evaluation** (src/eval.rs, src/main.rs, EVAL-2 from PR #2 audit): reward control of important squares weighted by centrality (centre squares weighted most). Colour-symmetric via square mirroring (sq ^ 56). Tapered: full weight in middlegame, half in endgame. Added `space` field to `EvalBreakdown` and CLI `eval` output.

### Validation (local, this sandbox)

- `cargo fmt --all -- --check`: clean
- `cargo clippy --release --all-targets -- -D warnings`: clean
- `cargo test --release`: **172/172 passed** (49 lib + 3 cli_batch + 3 cli_divide + 3 clock_smoke + 43 correctness + 12 movetime_smoke + 51 protocol_regressions + 11 uci_smoke)
- `scripts/diftest.py`: **2,321 positions d=2, 0 mismatches** (python-chess oracle)
- `./target/release/flawless perft 6`: **119,060,324** (matches CPW reference)
- `./target/release/flawless bench`: signature **141943aa23b3fc68** (unchanged from pre-change baseline)
- `scripts/test_match.py`: **111/111 passed**
- `scripts/test_rating_estimator.py`: 65/65 checks pass; null control FAIL is pre-existing (anchor/environment issue, not engine-related)

### Not done

- Absolute rating: UNKNOWN / NOT MET (V1 gate requires >2,000 with 95% CI lower bound strictly >2,000)
- Fresh CodeRabbit review at final SHA: not yet performed
- MSRV 1.80 compile: not locally verifiable (no 1.80 toolchain obtainable; delegated to CI)
- Windows execution: not locally verifiable (delegated to CI)
- Continuation history (remaining HIST-1 element): not yet implemented
- Outpost/other evaluation terms (remaining EVAL-2 elements): not yet implemented
- PR #2 (open, draft, conflicting): NOT merged, NOT cherry-picked, NOT touched

## 2026-11-24 — outpost correction, tempo semantics, ablation switch, paired benchmark (PR #6 draft)

Toolchain recovered again from the npm `@toolchain-bin/*` 1.99.0 pins into `/home/user/.toolchain/sysroot`
(rustc 1.99.0, cargo 1.99.0, rustfmt 1.10.0, clippy 0.1.99; `static.rust-lang.org`, `crates.io` and the
Actions log host are unreachable from this sandbox). Python venv with python-chess 1.11.2 at `/home/user/.venv`.
The Actions log host being blocked is why CI failures are surfaced through annotations and why the benchmark
summary is published to a pull request comment.

### Changes implemented

1. **Outpost evaluation corrected (src/eval.rs, EVAL-2).** The zone is now the classical one: White outposts
   are on ranks 5-6, Black outposts on ranks 3-4, files b-g. The previous zone (ranks 5-8 / 1-4) included the
   opponent's back rank and the rank in front of it, where no enemy pawn can ever stand; "cannot be attacked
   by an enemy pawn" held vacuously there, so any piece deep in enemy territory scored as an outpost. Values
   unchanged (knight +30 mg / +15 eg, bishop +15 mg / +8 eg).
   The audit of PR #2 (see below) then showed that the term was still missing two classical conditions, which
   are now implemented: the square must be **defended by one of our own pawns** (otherwise the piece is simply
   chased away), and no enemy pawn may be able to **step forward** and attack the square (the push is only
   blocked by one of our own pieces). Both directions are pinned by regression tests, and the 13 test
   position pairs were generated and verified with python-chess instead of being written by hand.
2. **Tempo semantics made explicit and pinned by a test (src/eval.rs, tests/correctness.rs).** The score is
   now computed as `relative = if side == WHITE { tapered } else { -tapered }; total = relative + TEMPO`. The
   previous single expression depended on how `+` binds to an `if` expression; that binding was checked
   against the rustc parser (the statement-expression restriction only applies in statement position, so the
   tempo was applied to both colours) and the behaviour is now pinned by the pre-existing 303-pair colour
   symmetry test plus a new dedicated test. `EvalBreakdown` additionally exposes `mg`, `eg` and `phase`.
3. **Ablation switch (src/ablation.rs, docs/ABLATIONS.md).** `FLAWLESS_ABLATE=space,counter_move,outpost`
   disables the listed terms for the process. Off by default, read once, applied as a bit mask. The pinned
   baseline predates the module and ignores the variable, so both engines of a benchmark can share the
   environment.
4. **Benchmark harness and workflow (scripts/, .github/workflows/relative-benchmark.yml).** The quick profile
   runs on every pull request of PR #6; the extended profile runs three replicates of 100 paired openings and
   aggregates them with an opening-clustered bootstrap. `scripts/match.py` propagates an explicit thread count
   and records schedule and replay metadata per game. Summaries are published to the job summary and to a
   pull request comment because the artifact host is not reachable from this sandbox.

### Validation (local, this sandbox, toolchain 1.99.0)

- `cargo fmt --all -- --check`: clean
- `cargo clippy --release --all-targets -- -D warnings`: clean
- `cargo test --release --locked`: **183/183 passed** (55 lib + 3 cli_batch + 3 cli_divide + 3 clock_smoke +
  45 correctness + 12 movetime_smoke + 51 protocol_regressions + 11 uci_smoke)
- `scripts/diftest.py --games 300 --seed 1234`: **2,321 positions d=2, 0 mismatches** (DIFTEST PASSED)
- `./target/release/flawless perft 6`: **119,060,324** (matches the CPW reference)
- `./target/release/flawless bench`: signature **141943aa23b3fc68**, identical to the pinned baseline
  `6ab5b33` on the same machine and stable over three runs. The signature covers the chosen moves, and with
  the refined definition none of the twelve bench positions contains a pawn-defended outpost square, so the
  outpost term contributes nothing there. The earlier, looser definition changed the signature to
  `ce6a84301216fadd`; the refinement restores it.
- `scripts/test_match.py`: **112/112 passed**; `scripts/test_relative_benchmark.py`: **20/20 passed**

### Relative benchmark evidence (screening only)

- **Extended profile, hosted CI, 3 replicates, 600 real UCI games** (candidate vs pinned baseline `6ab5b33`,
  100 paired openings per replicate, seeds 20261124/20261125/20261126, movetime 100 ms, hash 64 MB, one
  thread): **217 W / 164 D / 219 L**, score 299.0/600 = **49.8%**, relative Elo **-23.2 to +21.5**
  (95% CI, opening-clustered percentile bootstrap). Classification **INCONCLUSIVE**, `valid: true`.
  **No strength difference is measurable against the pinned baseline.**
- Quick profile, hosted CI, 40 games per run on the **same 20 openings and the same seed**. The rows
  below are grouped by binary identity: the 27 heads from `98e5cd9` share one **byte-identical
  release binary**, and the three heads before it do not. The search fix (`7ba0576` + `a33065e`)
  changed `src/` again, so **no hosted quick run is on the current candidate's binary yet** — the
  generated claims below say so explicitly and quote the range of the earlier binary:

<!-- BEGIN GENERATED: hosted quick-run table -->

| Head | Engine change | W/D/L | Score | Classification |
|---|---|---|---|---|
| `504924b` | different engine (pre-refinement) | 9/14/17 | 40.0% | INCONCLUSIVE |
| `78f42ca` | different engine (pre-refinement) | 11/12/17 | 42.5% | INCONCLUSIVE |
| `dcdc4b4` | different engine (pre-refinement) | 9/11/20 | 36.2% | NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE |
| `98e5cd9` | **last `src/` change** (complete the classical outpost definition) | 13/13/14 | 48.8% | INCONCLUSIVE |
| `5be7d7b` | **no engine change** | 16/8/16 | 50.0% | INCONCLUSIVE |
| `6aae7f7` | **no engine change** | 21/10/9 | 65.0% | POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY |
| `40b3556` | **no engine change** | 17/8/15 | 52.5% | INCONCLUSIVE |
| `90227a6` | **no engine change** | 17/13/10 | 58.8% | INCONCLUSIVE |
| `7510ded` | **no engine change** | 20/7/13 | 58.8% | INCONCLUSIVE |
| `d306cbc` | **no engine change** | 16/12/12 | 55.0% | INCONCLUSIVE |
| `794a465` | **no engine change** | 15/9/16 | 48.8% | INCONCLUSIVE |
| `c2cc288` | **no engine change** | 16/9/15 | 51.2% | INCONCLUSIVE |
| `3e0fe75` | **no engine change** | 15/13/12 | 53.8% | INCONCLUSIVE |
| `f0316b0` | **no engine change** | 16/12/12 | 55.0% | INCONCLUSIVE |
| `13f8162` | **no engine change** | 12/13/15 | 46.2% | INCONCLUSIVE |
| `25d7d66` | **no engine change** | 19/11/10 | 61.3% | INCONCLUSIVE |
| `02b58bd` | **no engine change** | 17/10/13 | 55.0% | INCONCLUSIVE |
| `ad9915d` | **no engine change** | 19/9/12 | 58.8% | INCONCLUSIVE |
| `68f5111` | **no engine change** | 18/13/9 | 61.3% | POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY |
| `c428d66` | **no engine change** | 19/10/11 | 60.0% | INCONCLUSIVE |
| `ff10c55` | **no engine change** | 17/10/13 | 55.0% | INCONCLUSIVE |
| `97c8a81` | **no engine change** | 22/10/8 | 67.5% | POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY |
| `e61d635` | **no engine change** | 9/13/18 | 38.8% | INCONCLUSIVE |
| `6fa1032` | **no engine change** | 14/17/9 | 56.2% | INCONCLUSIVE |
| `99bef01` | **no engine change** | 17/10/13 | 55.0% | INCONCLUSIVE |
| `bfc5ce4` | **no engine change** | 16/15/9 | 58.8% | INCONCLUSIVE |
| `fc7407c` | **no engine change** | 16/12/12 | 55.0% | INCONCLUSIVE |
| `c6ef5bb` | **no engine change** | 17/12/11 | 57.5% | INCONCLUSIVE |
| `b701006` | **no engine change** | 21/9/10 | 63.7% | INCONCLUSIVE |
| `75a8fde` | **no engine change** | 18/9/13 | 56.2% | INCONCLUSIVE |

  **On the identical earlier binary the profile ranges from 38.8% to 67.5%** (27 runs, listed above, all on the identical release binary), and the same binary produced the label `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY` in 3 runs and `INCONCLUSIVE` in the other 24. The two extremes are 28.7 points apart on code that did not change.
  The 3 runs below the engine-change boundary (40.0%, 42.5%, 36.2%) are on a *different* engine and are not part of that range. The overall observed range across all heads is 36.2%–67.5%, but it spans two different engines; the same-binary range is 38.8%–67.5%.
  The engine-change boundary is `98e5cd9`, the last commit that produced that binary's `src/` tree.
  No hosted quick runs are on the current candidate engine yet: the last `src/` change on this branch is `a7182a9` (verify ponder node cap rebase deterministically). Every row above predates it.
  Every row above was transcribed from the published hosted summary and re-checked against the scoring formula `(wins + draws / 2) / games`; the counts and the scores agree in all of them. The block is generated by `scripts/refresh_run_table.py` from the committed fixture `benches/quick-run-summaries.json`, and `scripts/test_run_table.py` fails if it drifts from the published summaries.

<!-- END GENERATED: hosted quick-run table -->

  At a fixed 100 ms movetime the reached depth depends on the machine speed and the timing jitter, so
  the played games are **not** reproducible across runs even with the same opening seed — the seeded
  shuffle fixes the opening order, not the games. A 40-game profile at this time control carries
  roughly ±30 Elo of pure sampling noise and its classification label must not be read as a strength
  signal. The 600-game profile is the only one of these worth reading.
- A local run of the same quick profile scored 24/6/10 (67.5%), which is inside the same spread: the
  local machine and the hosted runner play different games.
- Every one of these is a fixed-movetime screening comparison against a single opponent. None of them is an
  official or absolute rating, and none of them is a strength claim.

### PR #2 audit (read only, PR #2 untouched)

PR #2 (`arena/8259ce1c-flawlesschess`, head `5f952b1`, draft, conflicting with `main`) diverged from
`main` at `5e36b06` and carries 49 commits and 12,971 insertions across 66 files. It is **not** merged,
cherry-picked or modified. The audit found:

- **Overlap:** PR #2 also implements an outpost term, plus continuation/counter/capture history, a fast
  legality filter and a large rating-harness expansion. The space evaluation and the counter-move heuristic
  of this PR were taken from PR #2's ideas earlier and are reimplemented here independently.
- **Technical finding, acted upon here:** PR #2's outpost term requires the square to be defended by one of
  our own pawns and to be safe from an enemy pawn that can also step forward to attack it. This PR's term
  had neither condition and rewarded an undefended piece. The two classical conditions were ported into
  this PR's own implementation (not PR #2's code) and are covered by regression tests.
- **Technical finding, not acted upon:** PR #2's zone is "rank 4 or beyond for White", which includes the
  4th rank — White's own half — and its outpost value is a flat +16 mg / +8 eg for knight and bishop.
  This PR keeps its explicit zone (White ranks 5-6, Black ranks 3-4) and differentiated values
  (knight +30/+15, bishop +15/+8).
- **Not comparable:** PR #2's own screening results are recorded as INCONCLUSIVE for its evaluation and
  search work, and its branch is in conflict with `main`. Porting its fast legality filter or its
  continuation/capture history would need its own measurement and is out of scope for this iteration.

### Not done

- Absolute rating: **UNKNOWN / NOT MEASURED / NOT MET** (the V1 gate needs >2,000 with a 95% lower bound
  strictly above 2,000 against a defined anchor pool and time control; nothing here measures that).
- Fresh independent review at the final head SHA: not performed in this session.
- PR #2 (open, draft, conflicting): NOT merged, NOT cherry-picked, NOT touched.

### Current session (2026-12-01, PR #6 continuation — campaign recovery executing)

**V1 absolute rating gate: UNKNOWN / NOT MET (campaign executing).** The §8.3 replacement sets
are in flight on hosted runners, all serial per the registered study verdict: rev 71
A/akimbo-0.1.1 shard 35 (run 46635890642, executing), rev 73 B/akimbo-0.1.1 full set (run
46636069617, queued), rev 72 A/topple-0.2.1 shards 5+9 (run 46636999827, queued). Committed
evidence state: batchA/akimbo-0.1.1 = 228 + 8 = 236/240 (run-46218811120 + bridge-collected
run-46573997411), batchA/topple-0.2.1 = 232/240, batchB/topple-0.2.1 = 240 canonical,
topple-0.1.1 and wyldchess-1.1 both batches 240 canonical. The rating-gate remains red by
design until all four §8.3 sets are canonical and the estimator gate re-runs.

Session highlights (details in MERGE_READINESS.md 2026-12-01 checkpoint): parallel-games
study completed with registered G2-FAIL verdict (confirmatory stays serial; study evidence
committed); evidence-bridge fail-closed reasons now surface as annotations with a marker
preflight validator + adversarial suite; eval-symmetry probe fixed for decided positions
(engine verified correct); ENGINE-7 bench signature `4ba9e3cc338dcba7` re-verified at the
session head; full local validation battery green (217 Rust tests + 23 Python suites + all
UCI/search/fuzz/perft probes). No merge, tag, or release performed.

---

## 2026-12-02 addendum — current integration state (PR #10)

- **Current branch for PR #10:** `arena/3661c211-flawlesschess` (base `main` = `6ab5b33`). The "Current branch" line above
  is a historical record from 2026-11-24 and is kept as written.
- **Status:** OPEN, not merged. Legacy PRs #2, #6, #7, #8, #9 are open and unclosed; their per-commit disposition is in
  `docs/LEGACY_PR_LEDGER_2026-12-02.md`.
- **Engine identity:** ENGINE-8 `cb367fdefc74746e` (bench signature verified on the final code). ENGINE-7 `4ba9e3cc338dcba7`
  and ENGINE-4 `bbf9582…` are separate identities. The absolute rating of ENGINE-8 is not measured, and no strength
  claim is made.
- **Rating gate:** FAIL on canonical evidence (A/topple-0.2.1 missing shard 5; B/akimbo-0.1.1 missing from this tree). It is
  an ENGINE-4 campaign gate and not a PR #10 merge requirement. No campaign was dispatched.
- **Advisory benchmark:** `46868510958` pending in the heavy queue. Not run. Diagnostic only.
- **Branch protection:** unreadable for this token (403). Owner action in the readiness record §6.
- The generated run table above is not refreshed by this addendum. `refresh_run_table.py` hard-codes the old branch.

## 2026-12-03 addendum — search-correctness milestone (branch `arena/18c59da3-flawlesschess`, stacked on `ced0fc2` / PR #10)

- **What landed:** quiet-mate quiescence fix (confirmed defect, 3 regression tests); TT extension-budget contextual key
  (confirmed defect, regression test; corpus nodes −27.6%); exact KPK solver with independent 0/662,704 validation
  (verdicts + ply distances; enumeration complete) and a rule-safe evaluation overlay; ENGINE-9 registration with the
  new evidence fingerprint (binary SHA-256 / source SHA / nodes / config), legacy bench signature `cb367fdefc74746e`
  preserved; Texel dataset/objective validation improvements (validation only, default weights frozen).
- **Strength validation (preregistered; baselines never pooled):** stage-1 quick screens — vs A `ced0fc2`:
  INCONCLUSIVE (47.5% [38.75, 56.25]); vs B `98e5cd9…`: NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE (35.0% [25, 45]).
  Neither screen met the registered criterion; stage 2 was not run and the results are reported as-is. No strength
  claim; correctness evidence carries the milestone.
- **Identities:** candidate `d9d025947a853d233ee04c8df18e91d46878df5b` (binary `3e018e4b…`); ENGINE-9 anchor
  `8d6a78ef…` (binary `6b84dbf8…`, 35,098,299 nodes); ENGINE-8 records unchanged. Evidence:
  `benches/evidence/milestone-screen-vs-{a,b}/` (manifests, fingerprints, run history).
- **Merge plan:** the milestone PR stays OPEN and UNMERGED; PR #10 is closed without merging after the milestone PR
  is verified (branch and history preserved). No force-push, no branch deletion, no history rewrite, no releases.

## 2026-12-04 addendum — move-ordering strength upgrade (ENGINE-10, PR #11; POSITIVE relative signal)

- **What landed:** context-aware move ordering — continuation history (previous piece/destination ×
  moving piece/destination), capture history (attacker type × destination × captured type, refining
  order only inside the SEE bands), bounded gravity updates (caps ±100k/±20k/±8k; depth² step; search
  maluses for quiet alternatives and losing captures), per-search aging (halving) and — decisive —
  **persistence across the game's moves** (the UCI engine owns the tables and hands them to each
  search thread; `ucinewgame` resets). TT-move/winning-capture/quiet-promotion/killer/counter ordering
  bands, and every mate/repetition/fifty-move safeguard, are unchanged and asserted. No new mechanisms
  duplicated; ablation bits 1<<10/1<<11 isolate the two heuristics.
- **Validation:** Rust release **315/0** (20 new tests: key coverage incl. promotion/en-passant,
  gravity saturation, decay, band invariants, colour mirroring, determinism, persistence+aging);
  Python **42/42**; `cargo fmt` 0; `cargo clippy --all-targets -- -D warnings` 0. Fixed-depth bench
  (12 positions, depth 10): 35,313,900 → **27,295,392 nodes (−22.7%)**, nps +1.1%, signature
  `cb367fdefc74746e` identical (same PVs). Ablation isolation: continuation-off 32,970,853;
  capture-off 43,461,935; both-off 35,313,900 (= baseline exactly). Memory ≈1.13 MiB + ≈18 KiB per
  search session, boxed once, no hot-path allocation. Runtime overhead measured, not assumed.
- **Registered strength protocols (PREREGISTRATION.md 2026-12-04 ×3, every entry committed before its
  games; frozen baseline `3a2324a` = pre-upgrade `3a2324a…`):**
  1. screening, seed 20262001 (40 quick games): 13/12/15 = 47.5%, Elo [−127.0, +88.7] — INCONCLUSIVE
     at the stop rule (seeds 20262002-04 reserved, unrun).
  2. per-`go`-histories confirmation, 3 × 200 extended (seeds 20262021-23): pooled 208/170/222 =
     48.8%, Elo −8.1 [−32.5, +15.6] — INCONCLUSIVE; this exposed the spec gap (histories died at
     every `go`), fixed in `308a3d4`.
  3. persistent-history confirmation, 3 × 200 extended (seeds 20262031-33, candidate `308a3d4`/binary
     `45c05091…`): per rep 55.0% / 52.2% / 54.5%; **pooled 237/173/190 = 53.9% (323.5/600), relative
     Elo +27.3 [95% CI +1.2, +52.5]**, score CI [50.17%, 57.5%] (cluster bootstrap) → per the
     pre-registered acceptance criterion (CI lower > 50%): **POSITIVE_STRENGTH_SIGNAL_SUPPORTED**
     against the pre-upgrade engine at this time control. Relative claim only — absolute Elo remains
     UNMEASURED; the harness tier-label for 3-replicate evidence is
     `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY`.
- **Identities:** **ENGINE-10 = `308a3d4`** (binary `45c05091661b8b2beb78d4693220f3e263f0bc70b3a962b4d9a0f0102a5cbf9c`,
  bench anchor 27,295,392 nodes / `cb367fdefc74746e`). Protocol-1/2 candidate `cebb878`/`bbf4bd79…`
  superseded by ENGINE-10; runs stand as recorded. ENGINE-9 and all earlier identities/records
  untouched. Evidence: `benches/evidence/move-order-{screen-20262001,confirm-2026-12-04,persist-2026-12-04}/`.
- **Merge plan:** PR #11 stays OPEN and UNMERGED pending review; nothing merged, closed, renamed, or
  force-pushed; no workflow/release/branch-protection changes; append-only records preserved.

## 2026-12-04 (2) — Integration hardening (PR-11 integration plan, Phases 0–6)

- **Review disposition (Phase 1):** all 12 CodeRabbit threads on PR #11 verified, answered with
  dispositions, and RESOLVED. #7 (KPK build inside a search deadline) was VALID → fixed;
  #5 (runner env isolation) PARTIAL → fixed; 10 verified already fixed at `ca19c08`.
- **KPK init (Phase 2, `7d1e2fe`):** genuinely fallible `build_table()` behind
  `OnceLock<Option<Box<[u8]>>>`; `table()` never builds; search falls back cleanly; oracle
  re-verified **662,704 / 0 / 0**. Memory-constrained runs: disabled (ulimit 25 000, exit 0) /
  ready (30 000).
- **Ablation interface (Phase 3, `628d2ae`):** `--candidate-ablate` sole interface; both engine
  processes pinned explicitly; effective masks in manifests; aggregate refuses mixed masks;
  unknown terms fail closed. Extended in `92e4d5b` with symmetric `--baseline-ablate` for
  same-commit ablation A/Bs.
- **Search profiling (Phase 4, `8a0e984`):** `profile-search` instrumentation (search-neutral,
  bench nodes identical); analysis `docs/SEARCH_PROFILE_2026-12-04.md` — qsearch 89% of nodes,
  TT cutoffs 6.4%, LMR re-search 0.084%, first-move cutoffs 97.8%; history separates reduced
  fail-highs within index buckets (idx 3: 790 vs 154). Bench semantics regression from Phase 2
  found and fixed (`warm_up()` on searching CLI commands; 27,295,392 / `cb367fdefc74746e`
  restored exactly).
- **History-aware LMR (Phase 5, `9ae847c`):** bounded ±1 ply reduction refinement by quiet
  history (`HIST_LMR_UNIT` = 512), ablation term `history_lmr`. Ablated bench reproduces the
  historical engine exactly (27,295,392 / `cb367fdefc74746e`); active bench 26,960,346 /
  `229ee7ea7e0e6f4b`. Rust 324/0; Python 42/42; fmt/clippy 0.
- **Protocol 4 (Phase 6):** preregistered 2026-12-04 (4) BEFORE play (commit `aca9e74`):
  same-commit ablation A/B of `history_lmr` at 100 ms/move, seeds 20262041-43, 3 × 200 extended
  paired openings with exact colour reversal, cluster bootstrap; power analysis pre-stated
  (≈17% power for +10 Elo at N = 600). Decision rule frozen: POSITIVE retains default-on;
  NEGATIVE/INCONCLUSIVE reverts the behaviour (correctness work stays). Results and the applied
  decision follow in the next entry.
- Validations so far (at `9ae847c`/`92e4d5b`): Rust **324/0**; Python **42/42** files
  (benchmark suite 145 checks incl. real-subprocess e2e); `cargo fmt --check` 0;
  `cargo clippy --all-targets --all-features -- -D warnings` 0; KPK oracle 662,704/0/0;
  bench (control) 27,295,392 / `cb367fdefc74746e` exact.

## 2026-12-04 (3) — Protocol 4 result and decision

- **Protocol 4 (history-aware LMR `history_lmr`, same-commit ablation A/B at 100 ms/move):**
  per rep 71/58/71 (50.0%) / 71/53/76 (48.75%) / 75/57/68 (51.75%); **pooled 217/168/215 =
  50.17% (301.0/600), relative Elo +1.2 [−18.0, +20.3], score CI [47.42%, 52.92%]** (cluster
  bootstrap over 100 opening clusters) → **INCONCLUSIVE** per the pre-registered criterion.
  Evidence: `benches/evidence/hist-lmr-ab-2026-12-04/` (3 reps + aggregate).
- **Decision (frozen rule):** the refinement is reverted; the engine default is the ablated
  behaviour (bench 27,295,392 / `cb367fdefc74746e`, i.e. the corrected historical engine).
  Correctness fixes, instrumentation and the harness interface remain. No strength claim is made
  for or against the refinement; the profiling analysis (`docs/SEARCH_PROFILE_2026-12-04.md`)
  stands as the mechanism record. ENGINE-10 remains the registered improvement of PR #11.

## 2026-12-06 — PR #11 CODE-READY drive (branch `arena/18c59da3-flawlesschess`, head includes `ce25e88`)

- **Adversarial re-audit** of the nine commits since `1cfa611` plus the full PR surface (source-level, not changelog-level): UCI lifecycle race fixes re-verified (`eval_gen` 0→1 at first `isready`; frozen evaluator overlay; `rehome_worker_tt` at both collection points); effective ablation configuration (env-vs-flag refusal + manifest EFFECTIVE masks) verified; Texel `is_flawless` verified; workflows carry no `pull_request_target` and no untrusted-context `run:` interpolation; no `unwrap()` on user-input paths; no `shell=True`/`eval`/`pickle` in the harness.
- **Finding fixed (`ce25e88`):** the confirmatory execution-partition gate existed only as inline workflow Python, and `scripts/test_job_plan.py` asserted `check(True, ...)` about it unconditionally. The gate is extracted verbatim as `job_plan.confirmatory_jobs_or_refuse` (called by `rating-run.yml`) and the tests now prove the real behaviour: the committed revision-81 `benches/dispatch.json` is refused, an exactly-derived partition is planned, and wrong `games_per_job` / `job_timeout_minutes` / `job_count` are refused (job_plan suite 50 checks, 0 failed).
- **KPK fifty-move guard — documented limitation (unchanged):** `search_score` abstains when `halfmove + plies_to_promotion − 1 > 99`; exact for quiet lines, over-conservative when the win pushes the pawn earlier (the push resets the FIDE clock mid-line). The safety contract's one-directional guarantee is intact; closing the gap would change established search semantics and the pinned bench anchor, so it stays documented for an owner-commissioned measured change.
- **Validation on the final code tree (`ce25e88`):** fmt clean; clippy `--release --all-targets --all-features -- -D warnings` clean; `cargo test --release --locked` **328/0**; python suites **42/42**; KPK oracle **662,704 / 0 / 0**; bench **`cb367fdefc74746e` / 27,295,392**; `perft(5)` **4,865,609**; UCI lifecycle, constrained-search and memory-allocation-failure fallback checks green.
- **Status:** PR #11 = **CODE-READY on branch content**; **BLOCKED on owner-only decisions** (PR #10 closed/unmerged → integration path; any strength campaign). Not MERGE-READY — merge readiness follows the owner's integration decision. Counts for the current PR: 36 commits / 125 files over `ced0fc2` (this block's commit included).

## 2026-12-05 — PR #11 final integration-readiness triage (code head `5fb04d0`)

- **29-finding triage closed** (CodeRabbit `6152691904` + 2 inline + 1 session finding): 18 fixed with fail-on-old regression tests (commits `297d040`, `d8281e9`, `a3cbd04`, `cd83ae9`, `546e5ca`, `cd95efb`, `5fb04d0`), 2 already fixed, 1 superseded, 1 declined per policy (F25), 1 deferred with evidence (F10 multi-wave dispatch = protocol change), 2 minors recorded. Table + evidence: `docs/INTEGRATION_STATE_2026-12-04.md` addendum.
- **Battery on `5fb04d0`:** fmt/clippy clean; `cargo test --release --locked` **328/0**; python **42/42**; bench **`cb367fdefc74746e` / 27,295,392**; perft(5) **4,865,609**; KPK **662,704/0/0**.
- **Hosted:** anchor-verify 47535784655 — WANT_SIG + calibration + 11 anchor builds **RAN, 14/14 green** (deep jobs executed under the fixed gate); CI 47535784668 4/4 green.
- **Status:** CODE-READY + fully triaged; **BLOCKED on owner decisions** (path A/B/C — recommendation B; ENGINE-8 ratification; outpost; review vs waiver; `main` protection). Not MERGE-READY by self-review; the decision is the owner's.

## 2026-12-09 addendum — value-identical speed work + pre-registered IIR screen (branch `arena/b1609190-flawlesschess`)

- **Environment restored** (sandbox snapshot had wiped toolchain/venv/opponents): Rust 1.100.1
  reinstalled from `@ihason/rust-portable-linux-x64@1.100.1` (bundle SHA-256 verified
  `e9a61b5a…`), python-chess 1.11.2 venv, pinned SF 19 WASM lite-single from npm `stockfish@19.0.1`
  (both artifact SHA-256 verified against BENCHMARKING.md pins).
- **Baseline frozen at `960829e`** (== `main`): fmt/clippy clean, 393/0, perft(5) 4,865,609,
  bench `a5705924fdd4b5d1` / 28,293,211 nodes (matches the immediately preceding session record).
- **Landed (value-identical):** `9f41c33` legality fast path for `generate_legal_tactical`,
  `has_legal_move`, `perft`/`perft_divide` (rule proven by perft gates + new differential tests);
  `16ae96f` precomputed between-squares table (exhaustive equivalence test). Search output
  unchanged everywhere: signature `a5705924fdd4b5d1`, 28,293,211 nodes in every run.
- **Measured:** interleaved taskset-pinned bench A/B vs the `960829e` binary (10 pairs):
  baseline mean 428,793 nps vs candidate mean 445,755 nps = **+3.96% (median +4.61%), 10/10
  pairwise wins**, value identity in all 20 outputs. Evidence: `benches/nps-ab-2026-12-09/`
  (raw outputs + both binary SHA-256 digests + SUMMARY.md). Kiwipete perft-5 pinned timing
  ~neutral (+0.9%) — the gain concentrates in quiescence-heavy positions, as expected.
- **IIR strength candidate — measured, REVERTED.** Commit `c922026` (ablation switch
  `internal_iterative_reduction`) cut fixed-depth bench nodes 48.1% and changed the startpos
  depth-10 bestmove (`b1c3` → `d2d4`). Preregistration (PREREGISTRATION.md 2026-12-09, frozen
  before play) ran a two-batch screen vs the pinned `960829e` binary at 100 ms/move:
  batch 1 (openings-20, 40 games) 19.0/40 = 47.5% [0.350, 0.600]; pre-declared extension batch
  (rating-openings-batchB first 40) 23.5/40 = 58.8% [0.450, 0.713]; **pooled 42.5/80 = 53.1%
  [0.438, 0.625] — INCONCLUSIVE** under the frozen Wilson rule. Per the frozen decision rule
  the change was reverted (`25d613d`); the bench anchor stands unchanged. Evidence:
  `benches/iir-screen-vs-960829e-2026-12-09/` + `benches/iir-extension-batchB-vs-960829e-2026-12-09/`.
  Screening evidence only — no Elo estimate, no strength claim.
- **Correctness batteries on the final tree:** Rust suite 397/0 (4 new tests); diftest 2321
  positions / 0 mismatches; perft-random differential 20 games / 906 checks / 0 failures;
  fuzz-legal differential 8351 FENs / 8351 agree / 0 unexplained rejections; UCI protocol probe
  12/12; UCI malformed probe 37/37; all 42 Python harness suites pass — `test_run_table.py`
  fixed by fetching the referenced branch history and regenerating the quick-run table with
  `refresh_run_table.py --write` (135/135 checks, the tool's own remedy for table drift).
- **Status:** branch is green locally (fmt, clippy `--all-targets --all-features -D warnings`,
  397/0, perft gates, bench anchor preserved). CI and review follow on the PR.

## 2026-12-10 (5) — per-node search restructure (branch `arena/8916e2f0-flawlesschess`)

- **Baseline:** `b4ca652` (== `main`), bench `a5705924fdd4b5d1` / 28,293,211 nodes, 401/0, perft(5)
  4,865,609, fmt/clippy clean. Baseline binary `6f963f00…` frozen for A/B.
- **Landed (value-identical):** `eval::search_total` (search path skips the per-term vector under
  the identity weights; tuner/CLI paths unchanged, non-identity weights fall back); precomputed pawn
  geometry tables with exhaustive equivalence tests; one shared legality filter for both legal
  generators; single-checker evasion prefilter with the en-passant exception.
- **Measured:** 8 interleaved `taskset`-pinned pairs vs `b4ca652`: **+15.49% mean nps, +15.87%
  median, 8/8 wins** (min +5.98%, max +25.62%), value identity in all 16 runs —
  `benches/nps-ab-2026-12-10-3/`. Not pooled with the earlier same-day measurements (different
  baseline and tree). Eval-only attribution: median +9.96% (6/6); full tree vs eval-only −1.22%
  (2/6) — the move-generation work is a provable work reduction, **not** a separately demonstrated
  speedup.
- **Negative signal, resolved:** the first evasion prefilter changed the depth-10 bench by 27 nodes
  (en-passant evasions land off the ray). Fixed and pinned by a python-chess-verified fixture.
- **Gates on the final tree:** fmt clean; clippy `--release --all-targets --all-features -D
  warnings` clean; Rust **408/0**; diftest 2321/0; fuzz-legal 8351/8351 (3 justified); perft-random
  906/0; UCI 12/12; malformed 37/37; fuzz-uci 100/0; perft(5) 4,865,609; perft(6) 119,060,324;
  Python 42/42 suites. Bench anchor preserved exactly.
- **Status:** branch green locally; PR and hosted CI follow.

## 2026-12-10 (6) — `has_legal_move` shares the evasion prefilter (branch `arena/8916e2f0-flawlesschess`)

- **Baseline for this step:** `e2af65b`, the immediately preceding landed tree (not `b4ca652`).
- **Landed (value-identical):** `has_legal_move` uses `keeps_legal`/`LegalCtx` (its private
  `HasLegalCtx` is deleted), so the single-check ray test now covers its 67.2M probes per bench run;
  plus a double-check mask derived from the same `attackers_to` scan.
- **Measured:** **+2.65% mean nps, +2.30% median, 8/8 pairs** (`benches/nps-ab-2026-12-10-5/`),
  reproduced at +2.90%/+3.05% (7/8) in `…-4/`; value identity `a5705924fdd4b5d1` + 28,293,211 nodes
  in all 32 runs. Compositional: +15.49% over `b4ca652`, then +2.65% over that.
- **Fixed a pre-existing harness defect:** `fuzz_legal_differential.py` emitted unreachable
  placements and counted python-chess's own `IMPOSSIBLE_CHECK` rejection as an engine mismatch, so
  the suite's verdict depended on the seed (the pre-branch binary failed identically). Generator
  repaired; new `scripts/test_fuzz_legal_corpus.py` pins it and fails on the old generator.
- **Gates:** Rust 410/0; fmt clean; clippy clean; perft(5) 4,865,609; perft(6) 119,060,324; diftest,
  perft-random, fuzz-legal (5 seeds), fuzz-uci, fuzz-interleave, fuzz-fen-extremes, UCI probes all
  PASS; 43/43 Python suites.
- **Status:** branch green locally; PR #23 carries both increments.

## 2026-12-10 (7) — CodeRabbit review of PR #23

- Three findings, all fixed: the passer test placed friendly and enemy pawns on the same ranks, so
  it could not distinguish a real passer (repaired and verified by mutation); the fuzz corpus
  generator's turn-flip "repair" was unreachable and would have created illegal positions
  (deleted, `STATUS_VALID` is the single rule); the corpus self-test validated a transcription
  instead of the harness, so the harness gained `--dump-corpus` and the suite now validates the
  emitted corpus.
- Gates after the fixes: Rust 410/0, fmt/clippy clean, bench anchor `a5705924fdd4b5d1` /
  28,293,211 nodes, perft(5) 4,865,609, perft(6) 119,060,324, 43/43 Python suites, fuzz-legal
  5 seeds PASS with `oracle_invalid=0`.
