# DESIGN_LOG.md (append-only)

## 2026-11-14 — Phase 0/1 kickoff

- Verified repository state: starting commit `98b1a00` ("Initial commit"), tree contains only `LICENSE`
  (Apache-2.0). Branch `arena/b756c5f1-asilzkkbatwabaieokwvfotrsioiij`. No tags, no workflows, no other branches.
- Environment: crates.io + static.rust-lang.org unreachable → zero-dependency Rust, toolchain from npm
  `@toolchain-bin/*` (see `docs/ENVIRONMENT.md`).
- Decisions: bitboards + startup-generated magic sliders (ADR-0001); pseudo-legal movegen with
  make/unmake legality filter; single-threaded V1 with future-SMP-safe encapsulation; NNUE deferred
  behind classical baseline; honest `Threads max 1`.
- Risks recorded: (1) rating gate unlikely to be measurable in this sandbox; will report INCONCLUSIVE
  rather than claim pass. (2) Toolchain provenance: npm redistribution of official binaries, checksums
  recorded in ENVIRONMENT.md.

## 2026-11-14 — Phase 3/4/UCI checkpoint (search + evaluation + UCI)

- Decisions: classical tapered eval first (MG/EG PSTs, mobility baselines, bishop pair, king-zone,
  tempo=12 cp); NNUE deliberately NOT built yet (no measured win, no teacher pipeline).
- TT: Zobrist 8-byte entries, power-of-two, generation aging, ply-relative mate scores, TT-move
  extraction for PV recovery (no separate PV array).
- Search: ID + aspiration (depth ≥ 6, ±25 initial, widen ×3+20) + PVS + quiescence (delta 200,
  MVV-LVA) + null-move (depth ≥ 3, non-PV, beta < MATE_BOUND, non-pawn material) + futility
  (depth ≤ 2) + LMR (r = ln d · ln n · 0.6, re-search on fail-high) + killers/history.
  Repetition (2-fold path), 50-move, insufficient material are draws inside search; no-legal-moves
  handled for mate/stalemate.
- UCI: single worker thread; `go` returns immediately; `stop` sets AtomicBool and joins; bestmove
  printed by the worker so it appears even without further stdin commands (fixed — previously
  bestmove was only printed on the next stdin line / EOF, violating the UCI protocol).
- Abort safety: root scores after an abort are discarded; mate scores reported only for genuinely
  mate-bounded |score| ≥ MATE_SCORE−100 (clamped otherwise).
- UCI smoke: depth-limited search on Kiwipete (FEN r3k2r/...) reaches depth 8–10 with MultiPV 3;
  mate-in-1 FEN (6k1/8/6K1/8/8/8/8/1Q6 w - - 0 1) → `bestmove b1b8` at any depth; ~0.9M nps
  single-threaded in sandbox.
- Known gaps (honest): no strength measurement yet; no match/CI; `Threads` hard-capped at 1;
  UCI not fuzzed; see STATUS.md / FAILURE_LEDGER.md (no rating claims).

## 2026-11-14 — First strength probes + CI + match infrastructure

- GitHub Actions CI (Windows+Linux: fmt, clippy -D warnings, release tests, release build, UCI
  handshake, perft d3) — green on PR #1. Kilo review bot fails (insufficient account credits);
  not a code verdict.
- Match infrastructure implemented (`scripts/match.py`, `scripts/stats.py`); 20 verified openings;
  paired games with color reversal; opening-clustered bootstrap 95% CIs.
- Two engine bugs found by benchmarking and fixed: (1) LMR table out-of-bounds panic at depth 64 /
  move-count 64+ (thread died, GUI starved → timeout loss); (2) no fallback bestmove on thread
  panic (worker now wraps search in catch_unwind and emits legal fallback; main thread rebuilds TT).
- Probes vs pinned Stockfish 19 WASM (movetime 100 ms): SF Skill 0 → 40/40 wins (checkmates);
  SF Skill 5 → 11/13/16 (≈ −44 Elo diff); SF Skill 10 → 1/7/32 (≈ −359). Engine is between
  pinned Skill 5 and Skill 10; far from any 2000-Elo gate; results are in-sandbox internal
  estimates only, never to be presented as official ratings.
- NNUE still NOT built; classical eval unchanged pending measured need.

## 2026-11-14 — Search strength experiment: reverse futility pruning + check extensions

- Change (src/search.rs): (1) reverse futility pruning at depth ≤ 3, non-PV, not in check,
  mate-bound-safe (s − 150·depth ≥ beta → fail high); (2) check extension — when in check, child
  searches are made at depth−1+1 instead of depth−1.
- Correctness re-verified: fmt/clippy −D warnings/tests 18/18/diftest PASSED.
- bench signature changed a7a9f01893e9f1a5 → d790483532d87af0 (2,798,466 nodes @ depth 10) — expected.
- A/B (benches/ab-004-rfp-checkext, 40 paired games vs the previous build at movetime 50 ms):
  ours-rfp-cext 18 W / 13 D / 9 L vs ours-before → score 0.613, opening-clustered 95% bootstrap CI
  [0.487, 0.725], logistic Elo diff +80 (CI [−9, +168]). Positive direction; NOT conclusive at this
  sample size/TC; lesson: treat as directional only, keep change since standard and safe, verify
  no correctness regressions (all gates pass).

## 2026-11-14 — Identity migration to Flawless

- Engine public identity migrated from ASILZKKBATWABAIEOKWVFOTRSIOIIJOAZPODB to Flawless (user
  decision; repo now exists as `coderunknow/Flawless-Chess-Engine`, old name auto-redirects).
- Package/library/binary renamed to `flawless`; `flawless::` crate paths; `id name Flawless`;
  `id author coderunknow (Apache-2.0)` keeps authorship (not the product name).
- ADR-0002 recorded. Historical benchmark artifacts/PGNs/append-only logs NOT rewritten (old name
  retained there deliberately). Branch name unchanged (mission: do not rename existing branch).
- Verified: build OK, UCI id line reports Flawless, 18/18 tests pass.

## 2026-11-14 — Audit pass 1: terminal/draw precedence + panic-fallback plumbing

Defects found and fixed (all reproduced by failing→passing tests in tests/correctness.rs):

1. `search()` returned `DRAW_SCORE` for repetition/fifty-move nodes BEFORE detecting checkmate —
   a mated position at halfmove ≥ 100 (or reached off a repeating path) scored as a draw.
   Fix: insufficient-material remains an immediate draw (FIDE dead position); repetition/fifty-move
   shortcuts now require `!in_check`; the no-legal-moves terminal check runs BEFORE null-move/
   futility/RFP and scores mate as -MATE+ply (mate precedence, FIDE 9.6.2). Stalemate → DRAW_SCORE.
2. `quiesce()` applied the stand-pat beta cutoff and delta pruning BEFORE the terminal check —
   a stalemate qsearch node could return a fail-high (beta) or a bogus upper bound (alpha).
   Fix: generate legal moves first; terminal check before any stand-pat cutoff.
3. Reverse futility pruning could fire on a terminal (stalemate) node returning `beta` — now
   unreachable (terminal check precedes RFP).
4. `go searchmoves X` was silently ignored by the MultiPV=1 search path (root restriction was
   only applied to the MultiPV>1 enumeration, not to the PVS main line). Fix: root filter applied
   at ply 0 inside `search()` via a `root_moves` field on `Searcher`; `go searchmoves` with an
   empty move list now falls back to all legal moves instead of emitting `bestmove 0000`.
5. Panic fallback (search thread dies): engine now emits a GUI-visible
   `info string search thread panicked; emitting fallback bestmove` on stdout; match.py detects it,
   tags the game `engine_error=true` with `engine_error_turns`; stats.py excludes such games from
   statistics unless `--include-engine-error` is passed. Previously the fallback was invisible
   (marker went to stderr, which match.py devnull'd) so panicking games were counted as normal.
6. CI: removed remaining `|| true` masks on smoke steps; added a UCI bestmove smoke (depth 2) and
   an MSRV (Rust 1.80) job; Windows + Linux both run smoke tests at runtime.

Consequences:
- bench signature changed d790483532d87af0 → 3086f65159758c9d (2,317,474 nodes): positions 4/6/7
  PVs shifted after the unsound-pruning removal and mate-precedence fix (deterministic per build).
- 24/24 tests incl. 6 new audit regressions. DIFTEST (perft d=2, 2321 positions): 0 mismatches.
- The bench change is a correctness consequence, NOT an optimization; no strength gain claimed.

## 2026-11-14 — CodeRabbit 13a316e findings addressed + sandbox restore survival incident

Context: workspace restore (~07:43Z) wiped `target/`, the entire Rust toolchain
(`/home/user/.toolchain`, `.rustup`, `.cargo`) and the Python venv (`python-chess`). Only the repo
(excluding `target/`) and a base-only `.git` pack survived.

Recovery (no data lost from history — remote is authoritative):
- `.git` objects for the branch were missing locally; `git fetch origin` restored them (tip
  `13a316e` verified). Uncommitted source fixes on disk were preserved and re-applied.
- Toolchain is unrecoverable offline (static.rust-lang.org unreachable; npm `rustc@1.74.0` too old
  for `std::sync::LazyLock`/MSRV 1.80 semantics). Local builds are IMPOSSIBLE until a toolchain
  returns; verification moved to (a) CI and (b) a pinned npm WASM rustfmt
  (`rustfmt@0.1.0`, only for files without `let-else`; its `single_line_if_else_max_width` rule = 50).
- Copilot cloud agent ("Agent Merge on PR #1") pushed `6c749d8` "Fix rustfmt CI formatting diffs"
  (co-authored copilot-swe-agent[bot]) with the same two canonical transforms this session derived
  (position.rs if-else expansion; search.rs if-condition collapse). Local duplicate was discarded.
- Bot push does not auto-trigger `pull_request` CI (GITHUB_TOKEN recursion guard) and
  `workflow_dispatch` is 403 for this integration — CI for 6c749d8 was re-triggered by an ordinary
  session push instead. PR remains OPEN, never merged by this project.

Engine/UCI fixes (9548467, 15526ed, 6c749d8):
- FIDE "same position" ep-hash (file included only when an ep capture is actually legal, incl.
  rank-pin probes); unpack FEN validation for ep squares and side-to-move-attacking-king rejection;
  castling emission now requires the king on e1/e8.
- Mate takes precedence over claimable draws; draws honored in check and in qsearch; NOT-in-check
  draw fast path before the TT probe; TT score cutoffs disabled past halfmove ≥ 90; delta pruning
  is per-capture (victim + promotion swing), sound vs the stand_pat<alpha queen-capture example;
  restricted-root (`go searchmoves`) scores never stored as unrestricted TT bounds; root PV head
  comes from an explicit `root_best`.
- `go infinite`/`go ponder`/bare `go`: clock/node abort inert until ponderhit/stop (should_stop_now);
  bestmove printed exactly once per `go`; ponder holds bestmove until ponderhit/stop; ponderhit
  converts to timed search; `bestmove 0000` on NULL; clock caps soft ≤ remaining, hard ∈ [soft, cap].
- match.py: deadline-safe buffered line reader; broken pipes → engine-error losses (never batch
  crashes); full-move-history `position startpos moves ...`; batch artifacts write-fresh-only with
  refusal to overwrite; meta.json records artifact binary path + SHA-256 and git commit.
- stats.py: 0/1 scores are boundary notation, never clamped finite "Elo" (probe-001 +2400 artifact).
- CI: MSRV job explicit RUSTUP_TOOLCHAIN=1.80.0 + --locked; informational bench step (signature may
  be read from run logs). Note bench signature pending re-measurement on this tree — expect it to
  differ from `fc907eba40b7869f` (3,899,001 nodes @ d10, pre-per-capture-delta-pruning measurement).

Process honesty:
- DIFTEST/bench local verification NOT re-run (needs toolchain + venv, both gone) — PENDING.
- Kilo ACTION_REQUIRED remains a billing limitation, not a code issue. CodeRabbit SKIPPED (bot
  auto-skip); its findings are being addressed commit-by-commit regardless.

2026-11-14 (clippy root cause + CI diagnostics channel):
- CI clippy (deny warnings) failed on ubuntu-latest and windows-latest for several pushes with
  no retrievable log (`gh run view --log*`, `gh api .../actions/jobs/<id>/logs`, and
  `gh run download` all EOF against productionresults*.blob.core.windows.net). Root cause was
  isolated by temporarily rewriting the clippy step to `--message-format=json` piped through an
  embedded python3 converter that re-emitted each level=error compiler-message as an `::error>`
  check annotation (plus a raw head/tail dump in `::notice::`/`::error::`); the annotations API
  (`gh api repos/<owner>/<repo>/commits/<sha>/check-runs` + `/check-runs/<id>/annotations` on
  api.github.com) is the only working diagnostics channel this environment has. The converter's
  first run surfaced `error: unexpected argument '-D' found` — the edit had dropped the `--`
  separator before driver args (`cargo clippy -- -D warnings`, not `cargo clippy ... -D warnings`);
  annotations then showed the true error: `src/position.rs:699` `clippy::manual_range_contains`
  (`if f < 0 || f > 7` → `if !(0..=7).contains(&f)`, fixed in 2c777b5). A prior speculative
  `needless_range_loop` fix (da178a6, `legal.iter()`) was real but not the failure.
- With the fix in place the whole workflow is green (msrv, ubuntu-latest, windows-latest, run
  43574593496 on 2c777b5). The temporary clippy scaffold (continue-on-error + tee + artifact
  upload + verdict step) was removed and the plain step restored (cd9b7d9); run 43574700347
  confirms green with the restored simple step. The JSON→annotations converter remains documented
  here for future log-blocked episodes.
- apt-get is unusable (deb.debian.org unreachable, partial lists root-owned); local toolchain
  remains unavailable. CI is the build oracle. Bench signature still requires a real build;
  informational CI bench step remains the channel, but its output is not machine-readable here
  without log access — re-measurement remains PENDING until toolchain or log access returns.

2026-11-14 (workspace restore #3 — full rebuild, all gates re-verified):
- /home/user/.toolchain, .venv, /home/user/opponents, node_modules wiped again; only pushed origin
  state survived. Rebuilt exactly per docs/ENVIRONMENT.md: npm @toolchain-bin pins
  (rustc/cargo 1.99.0, clippy 0.1.99, rustfmt 1.10.0) + `install.sh --prefix` per component +
  execute-bit fix; venv (python-chess 1.11.2); pinned SF 19 WASM reinstalled and SHA-256 verified
  identical to BENCHMARKING.md (ccb130d7…/ee4f115b…); opponents/ mirrored and re-hashed.
- Local verification on the restored tree (first real build since the wipe):
  `cargo test --release --locked` 29/29 green; `cargo fmt --all --check` clean; clippy 1.99.0
  found ONE latent error invisible while CI logs were blocked: tt::store grew to 8 args
  (clippy::too_many_arguments, -D warnings) — fixed by bundling `StoreRequest` (key, best_move,
  score, depth, bound, ply, halfmove); CI failure on db174e4 (ubuntu exit 101 / windows exit 1)
  was exactly this. CodeRabbit review-2 instrumentation was NOT required in the SAME run — the
  local toolchain displaced blind debugging; the temporary diagnostic step remains on the branch
  pending CI green, then returns to the plain step.
- DIFTEST re-run (seed 20261114, 300 games): legal-move sets identical, perft-d2 2295/2295,
  0 mismatches — PASSED. Bench re-measured (db174e4): signature UNCHANGED `fc907eba40b7869f`
  (depth/score/PV stable) with 2,221,199 nodes @ d10 — 43% fewer nodes than the recorded
  3,899,001, i.e. the per-capture delta-pruning rework is active and effective; 8.56 s,
  259,619 nps on 2 vCPU. BENCHMARKING.md updated.
- CodeRabbit review 5903125228 (13 findings) dispositioned: src (null-move ep-hash inclusion,
  in-check draw-before-TT, restricted-root extract_pv confinement, CLOCK-UNSAFE TT entries for
  fifty-move-horizon subtrees, ponderhit/worker flush mutex, smoke-test drain-after-exit),
  scripts (select-free reader thread, launcher+script artifact hashing, O_EXCL batch reservation,
  stats.py boundary endpoints as no-finite-estimate + bootstrap SD), docs (STATUS de-clamp;
  RATING_PROTOCOL Amendment §9: strict > 2,000 gate, both batches + combined must pass,
  ≥ 2,000 games/anchor/batch, no predictions/clamping, sequential-stopping rules, SD-based
  σ_matched, covariance-aware GLS combination, batch combination retaining shared calibration).

2026-11-14 (CodeRabbit 5903125228 disposition — 13 findings, all verified against current code):
Recorded here so the review trail is complete; each fix is in db174e4 (source/docs) plus CI
evidence-artifacts work in 45f8507 (suites + manifest). Verification: `cargo test --release`
29/29, DIFTEST PASSED (2295/2295), clippy clean, UCI smoke 2-game live match vs pinned SF-lite
Skill 0/5 ran clean through the rewritten handshake (meta.json shows per-side artifact hashes,
hardware/OS, git commit).
1.  RATING_PROTOCOL σ_matched CI-half-width → fixed as Amendment §9 item 6 (SD of joint bootstrap
    replicates; published errors converted to SD via 1/1.96 for 95% half-widths, quantiles otherwise).
2.  RATING_PROTOCOL independent anchor weighting → §9 item 7 (joint opening-cluster bootstrap;
    Σ = Σ_match + diag(ε²); GLS with pseudo-inverse fallback; separate match-only / match+calib CIs).
3.  match.py select() Windows-hostility → reader thread + Condition-free wake event; hard deadline
    per line; EOF surfaces as EngineExited; verified on Linux handshake + quit path.
4.  match.py artifact fingerprinting → launcher (PATH-resolved) + every file-like token hashed;
    --white-artifact/--black-artifact for wrapper-loaded WASM; meta.json "artifacts" list +
    back-compat binary_path/sha256 (first artifact).
5.  match.py output reservation → O_CREAT|O_EXCL on games.pgn/games.jsonl/meta.json BEFORE any
    engine starts; concurrent/rerun invocations fail fast instead of mixing or truncating.
6.  stats.py boundary clamping → fmt_elo reports "boundary: ... no finite estimate" for 0/1 scores
    at point AND interval endpoints; bootstrap SD now printed for downstream anchor math.
7.  search.rs restricted-root override leaking into child continuations → extract_pv(pos, depth,
    from_root); override only when from_root; MultiPV tails bypass it entirely.
8.  search.rs checked repetition/fifty-move vs TT cutoff → in-check draws (insufficient-material
    outright; repetition/fifty-move after confirming legal evasions — mate precedence) resolved
    BEFORE the TT probe; post-movegen guard kept.
9.  search.rs TT clock-context reuse → tt.rs entries whose stored subtree can reach the fifty-move
    horizon (halfmove+depth ≥ 100) store bit-7 CLOCK-UNSAFE in the depth byte; probe never reuses
    their score; move ordering preserved; unit test at 99/1 boundary; horizon self-describes so the
    old current-clock-only 90 constant was removed.
10. uci.rs ponderhit/worker bestmove race → one flush Arc<Mutex<()>> serializes hold-clear with the
    publish/print decision on BOTH sides; send inside the critical section; exactly one bestmove
    prints regardless of order; stop_and_join unchanged (join+recv, swap-guarded).
11. tests/uci_smoke.rs early stop at first readyok → drain_reader collects post-exit lines until
    channel disconnect (bounded) in unknown_commands_do_not_crash and seeded_fuzz trials; all
    collected lines go through assert_no_panic_markers.
12. RATING_PROTOCOL shared calibration across batches → §9 item 8 (batch match-noise pooled by
    inverse variance; calibration variance added ONCE; combined CI reports θ ± 1.96√(v+c)).
13. position.rs null-move ep-hash drift → make_null_move XORs the ep file only when ep_included;
    clears ep_included/ep to -1 consistently; unmake_null_move(prev_ep, prev_ep_included) restores
    both; search.rs call site passes both.
None of the 13 were invalid on inspection; three were documentation-of-method corrections (1,2,12),
ten were implementation defects/footguns fixed in code or its tests.

- 2026-11-14 (rating harness + estimator): (1) Time-control period policy implemented as
  --tc-policy add (default; unused time carries, a fresh period is ADDED at each 40-move
  boundary — classic repeating control) and reset (clock set to period); the preregistration
  must freeze which policy the confirmatory batches use, and the manifest always records it.
  Verify against cutechess/CCRL semantics before freezing. (2) Engine-error replay is
  depth-first (immediate) so a second consecutive failure aborts the batch promptly (§3).
  (3) move_cap termination is recorded unadjudicated '*' and never scored; --move-cap-policy
  draw exists for exploratory runs only. (4) §9.8 combined calibration: exact combined
  calibration variance is c* = sum_a (lam*w_A,a + (1-lam)*w_B,a)^2 * eps_a^2 with
  lam = (1/v_A)/(1/v_A+1/v_B); shared anchor errors are added ONCE and never inverse-variance
  pooled. (5) Match-only vs calibrated intervals use the SAME point estimate (total-GLS
  weights); match-only variance = w' Sigma_m w. (6) Boundary bootstrap replicates (score 0/1
  in any resample) fail closed (EvidenceError) instead of clamping. (7) anchors: error_convention
  must be one of sd/se/ci95/ci90/ci99 — ambiguity is rejected, matching §9.6 conversion rules.

- 2026-11-14 (adversarial review, mission §3.8 — independent pass over high-risk paths):
  * match.py clock: charged time = set_position+go round-trip wall time (IPC latency charged
    to the mover — conservative: never grants extra time; may flag ~ms early). ACCEPTED.
  * match.py go() crash-net in clock mode = remaining clock + 60 s: a hung engine blocks the
    worker up to that bound, then counts toward the per-side abort limit. ACCEPTED (bounded).
  * GameClock tracks periods per side independently (each side gets its own 40-move counter
    and period grants) — correct for repeating TC. Verified by unit tests.
  * Manifest identity: white_artifact/black_artifact hash the --white-cmd/--black-cmd of the
    BATCH (colors swap per game via AB/BA); aggregate_shards checks frozen hashes against
    those top-level artifacts — consistent, no per-game ambiguity.
  * aggregate_shards duplicate-key = (shard_id, schedule_index, replay_depth): replayed
    attempts share schedule_index but differ in replay_depth — no false duplicate hits.
  * rating_estimator: load_batch 'name=path' splits on '=' (paths never contain '=' on POSIX/
    Windows runners); boundary scores raise EvidenceError (fail closed, never clamped);
    mat_inverse verifies A*inv=I to 1e-6 before use; combine_batches λ from match-only
    variances per §9.8 and shared calibration c* added ONCE (never pooled).
  * Gate has NO sequential-testing path: sample size fixed (--min-games), no alpha-spending
    entry points — matches §9.5 (fixed preregistered samples; new batches need new
    preregistration). REPORTED, nothing to change.
  * Residual risk accepted: clock policy 'add' vs cutechess/CCRL semantics not yet verified
    against cutechess source (pilot task); Flawless clock-management verified at smoke level
    (tests/clock_smoke.rs), deeper budget behavior under real 40/15 load is a pilot task.

## 2026-11-14 — §4 engine correctness/reliability audit: closure matrix

Every audit area has reproducible evidence in-repo. Verdicts: PASS = evidence complete and
green at `5eb6ee9`; regression = committed automated test that guards the fix.

| Area | Evidence | Verdict |
|---|---|---|
| FEN handling | `scripts/diftest.py` SAN/FEN round-trips over 76,240 sampled positions (0 mismatches); `tests/correctness.rs` terminal-state FENs; uci `position fen` smoke + fuzz grammar incl. malformed FENs tolerated | PASS |
| Move generation | Perft full CPW matrix **27/27 exact** (startpos d1–d6, Kiwipete d1–d5, pos3 d1–d6, pos4 d1–d6, pos5 d1–d5) + python-chess oracle MATCH; CI asserts startpos d3 on every push (both OSs) | PASS |
| Perft depth ≥6 | startpos d6 = 119,060,324; pos3 d6 = 11,030,083; pos4 d6 = 706,045,033 (`benches/perft_full_20261114.md`) | PASS |
| Zobrist | `tests/correctness.rs` make/unmake round trip + incremental-vs-recomputed hash consistency; DIFTEST repetition detection matches python-chess | PASS |
| TT | `tt::tests::*` (6): store/probe roundtrip, wrong-key miss, depth-preferred replacement, mate scores ply-relative, **clock-unsafe entries suppress score but keep move** (regression for the halfmove-clock defect found by CodeRabbit) | PASS |
| Mate handling | mate>draw precedence + mate-distance ply adjustments (regression `mate_scores_are_ply_relative`); no-startpos crash root-caused (illegal opening `e2e5`) + opener hardening + regression in `scripts/test_match.py` | PASS |
| UCI | `tests/uci_smoke.rs` (4): handshake/quit, unknown-command tolerance with post-exit full drain + panic-marker scan, seeded command fuzz (6×25), **bestmove handoff stress** (30 jittered trials, exactly-once emission without follow-up input — guards the uci.rs hold/ponderhit mutex design) | PASS |
| Clock | repeating 40/15 UCI clock (`scripts/test_match.py` 104 checks: parsing, add/reset periods, flag fall) + `tests/clock_smoke.rs` (3) + `uci::tests::clock_limits_respect_remaining_time`; stop/ponderhit mid-search | PASS |
| Threads | search worker + main-thread command loop handoff proven by the stress regression; `setoption Threads` accepted; panic isolation via `catch_unwind` + legal fallback bestmove (fuzz-verified); single-worker design documented (ARCHITECTURE.md) | PASS |
| Search-vs-oracle | DIFTEST 76,240 positions / 305 d3 perft comparisons / 0 mismatches (`benches/diftest-final-compressed.log` SHA `c3be9174…`) | PASS |
| Engine errors in harness | record → immediate replay → abort-after-2 policy (104-check suite); panic games flagged `engine_error`, excluded from statistics | PASS |

Lint/quality gates: `cargo fmt --check` clean; `cargo clippy --all-targets -- -D warnings` clean;
`cargo test --release` 34/34; Python suites 104/104 + 53/53 (real runners — the custom `main()`
suites are invisible to `python -m unittest`, see FAILURE_LEDGER).

### Residual-risk closure (same day): `--tc-policy add` == cutechess semantics — VERIFIED at source

Verified against `cutechess/cutechess` `projects/lib/src/timecontrol.cpp` (`TimeControl::onMoveMade`,
fetched via the GitHub API 2026-11-14): at a repeating-TC period boundary cutechess executes
`setMovesLeft(m_movesPerTc); setTimeLeft(m_timePerTc + m_timeLeft);` — the new period budget is
**ADDED** to the remaining clock (unused time carries over and accumulates). Flag expiry is
`m_lastMoveTime > m_timeLeft + m_expiryMargin`. Therefore match.py's default `--tc-policy add`
matches cutechess (and hence CCRL 40/15) semantics exactly; `--tc-policy reset` would DEVIATE from
cutechess. The earlier residual risk is CLOSED; the default stands and is the one used by PILOT-1,
the null controls and the planned batches.

## 2026-11-15 — ENGINE-2 design draft (SEE-based pruning) — baseline-gated, registration after SCREEN-2

Audit of src/search.rs (18 fns) + src/eval.rs at 14e2e1c: implemented = PVS-style null-window
re-search (first move full window, rest −alpha−1), iterative deepening, TT, quiescence with
per-capture delta pruning, reverse futility (150·depth), null-move, LMR table (quiet, ≥3rd
move, ≥d3, not-in-check), aspiration, killers + history (±depth²), passed-pawn terms
(passed_pawn_bits @ eval.rs:200). Verified ABSENT (grep): SEE, singular extensions,
countermove heuristic, check-extension policy audit (an `extension` term exists in the
re-search path; its assignment needs review when ENGINE-2 lands).

ENGINE-2 hypothesis (smallest justified change with the largest classical search gain among
verified gaps): add a static exchange evaluation and use it (a) in quiescence to prune
captures losing material after swaps (SEE < 0 when not in check, stand-pat-aware), and
(b) in move ordering so winning captures sort above losing ones (bad-capture demotion after
TT/killer moves). Expected effect (classical-engine literature + our anchors' lineage):
+30–80 Elo at fixed time; measurable at 40/15 via the registered A/B probe (vs SF19-lite
skill-5 band) and, if adopted, via a fresh screening. Risks: SEE mis-scoring promotions/king
captures → guarded implementation (king-capture truncation, promotion add-back), regression
suite (new unit tests with hand-computed SEE values incl. x-rays), bench signature WILL change
(pruning alters node counts) — perft/differential must stay identical (move legality
untouched). Acceptance criteria will be fixed in the registration BEFORE implementation,
using the SCREEN-2 + (candidate) batch baseline as the reference. This entry is a DESIGN
DRAFT ONLY — no code changes under this entry.

## 2026-11-16 — Mission re-entry: FlawLessChess V1 (>2,000) and V2 (>3,000)

- INTENT (owner mission prompt, verbatim scope): complete V1 (strictly above 2,000 Elo: Batch A and Batch B
  lower bounds plus combined lower bound each > 2,000, both null controls pass, ≥ 2,000 games per eligible
  anchor per batch) and V2 (strictly above 3,000 Elo on `benches/anchor-pool-3000.json`, GATE-PLAN-V2).
  Continuous checkpoints via `MISSION_CHECKPOINT.md`. Never merge, force-push, tag, release, or rename.
  No Stockfish-derived code.
- DONE (verified 2026-11-16 ~13:38Z): `MISSION_CHECKPOINT.md` created; AGENTS_LOG segment 24 appended. CTRL-2-R
  and SCREEN-3 are in progress. No gate plan exists yet. No dispatch marker changed in this segment.
- CONTRADICTION (recorded, not resolved): AGENTS.md names the repo `coderunknow/Flawless-Chess-Engine`; the mission
  and GitHub API use `coderunknow/FlawLessChess`. Owner declined repository-name changes; references left as-is.
- NOTE: the owner-supplied GitHub token is not stored in the repository, logs, or memory.

## 2026-11-16 — reconciliation (mission segment 24, cont.)

- CONTRADICTION (documentation only, resolved): dispatch rev 14 (commit 9890407, 06:59Z) quotes SCREEN-2R estimates 2225.9 / 2277.8 and |Δ| ~163–215. These predate commit a495085 (07:07Z, draw-scoring fix). Corrected estimates are 2176.8 / 2236.4, est 2206.6. The mechanical choice (akimbo-0.1.1) is unchanged under both estimates, verified with make_gate_plan.py to /tmp. The committed dispatch description is not rewritten.
- CONTRADICTION (protocol, resolved before any batch dispatch): BATCH-A/B pinned engine_sha256 fd75726d… (pre-ENGINE-1). ENGINE-1 requires the new frozen hash. Resolved by the append-only BATCH-HASH amendment binding Batch A/B to 9663697d…, registered before any batch dispatch. No batch existed under either hash.
- DONE: STATUS.md and MERGE_READINESS.md corrected (stale SCREEN-2 in-flight text; CTRL-2 pass claimed for the ENGINE-1 candidate). MISSION_CHECKPOINT.md rewritten.
- NOT YET VERIFIED: CTRL-2-R result, SCREEN-3 result, CodeRabbit status, python-chess-dependent test_match.py run.
## 2026-11-17 — RATING-100 implementation and SEE ordering candidate (validation pending)

- **Sample-design arithmetic:** the historical registered design is 60 openings × 17 paired repetitions × AB/BA = 2,040 counted games per anchor per batch. The proposed append-only RATING-100 amendment is 50 unique openings × 1 paired repetition × AB/BA = exactly 100 counted games per anchor per batch. With three anchors and two disjoint batches this is 600 counted games instead of 12,240, a 95.0980% reduction. This is a sample-size reduction, not a measured throughput or playing-strength improvement.
- **Suite integrity:** both 50-opening subsets are derived from their respective frozen 60-opening originals by the registered domain-separated SHA-256 selector and retain original line order. Batch A SHA-256: `abf1627495d3ad9c42240f076921e2453e5e30cac42782856ea5f0673ca60239`; Batch B: `f7414154ce2fe38faeac15dadc9f9c250245a54e908422e37451d089ff352219`. They are disjoint. `scripts/verify_opening_subsets.py` independently recomputes the selection, order, hashes and disjointness.
- **Prospective power: BLOCKED.** On the actual selected Batch-A 50-cluster subset, the two available screening anchors have cluster-score SDs 0.26578 and 0.29662 and paired-opening correlation 0.15888. The third-anchor cluster distribution and the disjoint Batch-B distribution are not available. The delta-method sensitivity model (250,000 Monte Carlo replications per scenario) varies third-anchor correlation 0/0.25/0.5 and cluster-SD inflation 1/1.5/2; at a true 2,100 Elo alternative the probability that both batch lower bounds and the combined lower bound all exceed 2,000 is about 63–77% with no variance inflation, 22–31% at 1.5× SD and 8.7–12.4% at 2× SD. This is not a substitute for the registered bootstrap or observed third-anchor/Batch-B covariance. `benches/rating-100-power-assessment.json` therefore remains `BLOCKED` and confirmatory dispatch is fail-closed.
- **Preserved gate:** 40/15 repeating wall-clock TC, frozen engine and anchor binary hashes, opening-cluster bootstrap, joint anchor resampling, GLS, calibration uncertainty, shared cross-batch calibration, both null controls, and the strict unrounded two-sided 95% calibrated CI lower-bound requirement (>2,000 for Batch A, Batch B and combined) remain unchanged. The original BATCH-A/B registrations remain historical and untouched.
- **Recovery integrity:** shard execution can now select exact frozen schedule indices within a shard. This allows a recovery to rerun only the missing AB or BA leg when the other leg was already counted. The batch dispatcher reads committed run manifests, calculates missing schedule indices, rejects identity drift and duplicate counted slots, and emits a per-shard schedule-index map. The canonical merger still requires counted schedule indices 0–99 exactly once, 50 expected opening clusters and exact AB/BA reversal.
- **Evidence lifecycle:** SCREEN-3 run 43820645420 completed with its resolver and all 60 shard jobs successful; its aggregate-and-commit-evidence job was skipped. CTRL-2-R run 43820392119 completed with its resolver and all 120 shard jobs successful; its aggregate-and-commit-evidence job was also skipped. Shard artifacts exist, but no canonical committed aggregate or recomputed screening/control decision was produced by those runs. Do not promote these jobs to completed evidence.
- **Runner observability:** future match shards are instrumented with GNU `time -v` resource records and pre/post cgroup CPU, throttling, cpuset and memory snapshots. These measurements are for subsequent actual throughput analysis; no parallelism speedup or runtime gain is claimed here.
- **Engine candidate:** `src/search.rs` adds material-only SEE for capture ordering (including en passant, slider x-rays and promotions) and demotes losing captures below ordinary quiet moves. SEE-based quiescence pruning was deliberately removed: the approximate pinned-piece model must not prune a potentially forcing capture. Unit tests cover free captures, losing exchanges, x-rays, en passant and capture promotions. This change alters the engine binary hash; the previous ENGINE-1 hash and its screening/control results do not automatically identify or validate this candidate. No playing-strength gain is claimed.
- **Validation status at this checkpoint:** source and workflow changes await the new commit's hosted CI and fresh CodeRabbit review. Tests for exact 100-game sample shape, deterministic suites, dispatch recovery and one-leg schedule-index recovery are pending. Keep PR #1 draft and gate mission ACTIVE / INCOMPLETE.

## 2026-11-17 — first hosted CI findings and correction

- The first CI run on implementation commit `7d368cd` identified rustfmt-only layout differences in the new SEE helper functions on both Linux and Windows. The five formatter diffs have been applied exactly; this is whitespace-only and does not change the search behavior.
- The fixed-depth-10 hosted bench produced signature `141943aa23b3fc68` for the SEE-ordering candidate, compared with the historical pre-SEE signature `fc907eba40b7869f`. The verifier's expected signature is being updated to the measured candidate value. This is an implementation fingerprint, not a strength or NPS improvement.
- The anchor-verification run stopped at the old signature comparison before writing the binary SHA-256 artifact. The new candidate binary SHA-256 is therefore still **NOT VERIFIED** and remains pending a successful exact-head verification run.
- The CI MSRV (Rust 1.80) check passed on `7d368cd`; Linux and Windows stopped at rustfmt before unit tests. No Rust test suite passed on that commit. The gate workflow failed closed because no gate plan exists. The rating-run resolver passed and skipped all shard jobs because this commit did not change `benches/dispatch.json`.

## 2026-11-17 — RATING-100 suite verifier incident and correction

- Hosted CI run 44062359630 on both Ubuntu and Windows passed Rust formatting, Clippy, and all Rust tests (test groups: 12, 3, 21 and 4; no failures). Python harness suites passed: match 111/111, estimator 65/65, reduced-sample 7/7, dispatch-recovery 5/5, merge self-test all cases. Both jobs then failed at scripts/verify_opening_subsets.py because the two selected-suite files did not match the registered lowest-50 SHA-256 selector. No rating games were dispatched.
- Root cause: the first suite-generation helper used an incorrectly populated SHA-256 round-constant table. This was a defect in the generation helper, not in Python's hashlib verifier. The verifier caught it before any confirmation run. The two reduced suite files and all dependent hash pins have been regenerated with the standard SHA-256 algorithm and new expected values; the original 60-opening suites and historical registrations are untouched.
- Corrected byte SHA-256: Batch A 5abdcdbddec0f22d7e6eff8974ee402363c8c3df318b8110d7204adf69f5c1df; Batch B ccb4901742eca25b0b10f1a3c9fdfc17b2967a1939c2d7e466c2c5495b6d4253. Both contain 50 unique opening names and have an empty intersection. The CI smoke step now asserts these exact hashes as well as BLOCKED power state.
- Separate anchor verification run 44062359732 succeeded. The verify-flawless job built the SEE-ordering candidate on PR merge commit 4cdf57c5e0d898e9accc6ec9d51ef00d82290575, measured bench signature 141943aa23b3fc68, and binary SHA-256 168dc0ab22749f8dc7a6be5248cd7426f9f2bfd3fda8077bc6218959ad6e41d7. This identifies that PR merge tree; do not yet register it against the branch source SHA until tree equivalence / exact-head verification is recorded.
- Rating-gate run 44062359728 failed closed as expected because no gate plan or canonical rating evidence exists. Rating-run run 44062359655 resolved successfully and skipped shard/evidence jobs because the dispatch marker was unchanged. No tournament was launched. CTRL-2-R and SCREEN-3 terminal shard artifacts remain unaggregated because their evidence jobs were skipped.
- Current decision: RATING-100 stays BLOCKED; no confirmatory dispatch, merge, tag, release or strength claim. Re-run exact-head CI and anchor verification after the selector correction is committed.


## 2026-11-17 — ENGINE-2 identity verification and power-report scope lock

- Exact-head CI run 44066217195 on PR source commit 5b63e273d77cfb097f0ad73bc28dda05cc19adad: Ubuntu, Windows and Rust 1.80 jobs all succeeded. Linux/Windows passed fmt, Clippy, all Rust test groups, match.py 111/111, rating_estimator 65/65, reduced_sample 7/7, dispatch recovery 5/5, power-manifest tests, merge self-test, deterministic suite verifier, 36-cell power smoke and release/UCI/perft smoke.
- Exact-tree anchor verification run 44066217113: 13/13 jobs succeeded. verify-flawless built merge commit 7434e948357eda05f9435e430c37da082f202741, whose second parent is branch commit 5b63e273d77cfb097f0ad73bc28dda05cc19adad. Both commits have the exact tree 75bc5633e1466d5abf1f4c7d5999bc4a3915e193 (GitHub compare reports zero changed files). Bench signature = 141943aa23b3fc68; binary SHA-256 = 168dc0ab22749f8dc7a6be5248cd7426f9f2bfd3fda8077bc6218959ad6e41d7.
- ENGINE-2 binary identity is now frozen for this exact source tree. This is an identity/build result only, not a strength or throughput measurement.
- New fail-closed provenance guard: the RATING-100 power data come from SCREEN-2 / ENGINE-1, frozen SHA-256 9663697da62e33229d516af3681c442e268287c59d6b97ff2cd13256b564d428. The power-analysis script now verifies the source manifests, raw-game merged hashes, original screening-suite hash, 120 attempts/120 counted games per anchor, both anchor identities and the same ENGINE-1 binary hash before generating a report. The dispatcher and rating-run resolver also require the power report engine hash to equal the candidate binary hash. ENGINE-1 evidence can no longer be reused to authorize ENGINE-2.
- Candidate-specific ENGINE-2 screening and controls remain NOT RUN. RATING-100 remains BLOCKED, no confirmatory dispatch has run, and no playing-strength or throughput claim is made.

## 2026-11-17 — power provenance regression test correction

- CI run 44067364552 on commit 29b627e: Rust / MSRV passed; existing Python suites passed through dispatch recovery 7/7. The new power provenance suite reported 3/4, with one expected-error-string mismatch.
- The test passed a new/unknown engine SHA; production code correctly rejected it in read_screening_manifest at the candidate allowlist, before comparing A and B manifest hashes. Updated the test to expect that earlier, stricter rejection. No weakening or production-code workaround.
- Commit 29b627e is not an accepted CI pass. The follow-up must rerun full CI at its exact HEAD.

## 2026-11-17 — Windows CRLF checkout broke raw screening-manifest verification

- CI run 44067826990 passed Ubuntu but failed Windows in the power-analysis smoke when checking the committed SCREEN-2 games.jsonl against merged_sha256. Git for Windows checked out LF JSONL as CRLF, while the evidence aggregator computed manifest hashes on Linux LF bytes.
- The power analyzer now hashes logical UTF-8 JSONL content after canonicalizing only line endings to LF. Record content, ordering, whitespace and record boundaries remain covered by SHA-256. Exact LF attributes were added for the two source evidence files, plus tests for CRLF portability and actual record tampering.
- No evidence was modified or rewritten; no confirmatory game ran. The power report remains ENGINE-1-specific and BLOCKED. Full exact-head CI is required.


## 2026-11-19 — UCI startup contract: no arguments means UCI mode

- **Decision:** the engine's default startup is the UCI protocol loop. Conventional UCI GUIs (for example CrispChess Extended's generic launcher, `Process.start(profile.path, [])`) start the executable with no arguments and then send `uci` on stdin. A missing argument is therefore a valid launch, not a usage error.
- **Evidence:** user diagnostic bundle `diagnostic-report.zip` (Google Drive, 2026-11-19): `engine.process.lost` 41 ms after start, then `initialize.failed` with `Engine "flawlessv1 patch2.exe" exited while searching (exit code 2)` and the usage text on stderr. Reproduced locally on the pre-change binary: no arguments → exit 2; `uci` → full handshake.
- **Implementation:** `src/main.rs` dispatches `None` and `Some("uci")` to `flawless::uci::run_uci()`. `-h`/`--help` print help to stdout (exit 0). Unknown commands keep exit 2 with the diagnostic on stderr. No banner or other text is written to stdout in UCI mode; diagnostics stay on stderr.
- **Rejected alternative:** matching the executable filename or special-casing the GUI. The contract is the engine's own default, so the fix applies to every launcher that follows the UCI convention.
- **Dependency and search impact:** none. Zero external dependencies; no search, evaluation or move-generation code changed. Bench signature `141943aa23b3fc68` is unchanged.
- **Identity impact:** the release binary changes, so ENGINE-2 hash pins in the rating documents do not describe this build. No rating evidence is reused.
- **Verification boundary:** local Linux results and exact-head CI (Linux, Windows, MSRV, Windows x64 artifact) are recorded in `docs/audit/2026-11-19-uci-no-args-compatibility.md`.

## 2026-11-19 — movetime soft-budget behaviour (observed, deliberately unchanged)

- Observation: `go movetime N` returns after roughly 38–100% of N (interactive, startpos/kiwipete/pos3). Cause: iterative deepening stops when the predicted next iteration (3× the last iteration time) would exceed the soft limit (`src/search.rs`).
- Decision: keep the current behaviour. Changing it alters the timing under which the rating evidence was collected. Any change needs its own evidence and a preregistration note.

## 2026-11-19 — REVERSAL of the movetime "keep current behaviour" entry above

- The earlier entry decided to keep the soft-budget early stop for `go movetime`. The user then authorised a fix. The earlier entry is kept unchanged as history.
- Decision now: `SearchLimits.fixed_time` is set only for `go movetime`. For such searches the growth-prediction stop is disabled; the hard deadline (= N) ends the search, so the search runs to about N (measured 100–101% at 300/1000/3000 ms).
- Clock-based searches (`wtime`/`btime`) keep the prediction rule. `ponderhit` clears `fixed_time` when it recalculates clock limits.
- Known consequence: a fixed-time search can still stop early at `MAX_DEPTH`/`max_depth` 64, or on a forced single-move root, which is legal UCI behaviour.
- Evidence: `tests/movetime_smoke.rs` (fails when the old rule is restored, verified by mutation in a scratch copy); `benches/movetime-20261119/movetime-after-fix.txt`; bench signature `141943aa23b3fc68` unchanged (fixed depth).

## 2026-11-19 — naming decision (user answer)

- The Cargo package stays `flawless` (binary `flawless`). The user declined a rename because it would break crate imports and CI paths.
- `Cargo.toml` `repository` now points to the verified remote `https://github.com/coderunknow/FlawLessChess`. The earlier `Flawless-Chess-Engine` URL is recorded as historical and was not used by CI.
- The product name remains FlawLessChess.

## 2026-11-20 — Audit remediation decisions

- Hash: the advertised maximum is lowered from 4096 to 1024 MiB to match the real 1 GiB TT ceiling (`MAX_HASH_MB`). Raising it needs a TT change and a memory test first.
- MoveList: capacity 512, not 256. The bound is 335 pseudo-legal moves (reachable positions under the FEN material limits: at most 16 pieces and 8 pawns per side); the hard check in `push` makes any future violation a panic in debug and release, never silent corruption.
- FEN material limits: >16 pieces per side, >8 pawns per side, or promoted pieces exceeding the missing pawns are rejected. Such positions cannot arise from a legal game from startpos. Positions from other sources may be rejected, which is the intended trade-off.
- Naming: the Cargo package stays `flawless` (ADR 0002). The GitHub repository and product name are `FlawLessChess` / `Flawless-Chess-Engine`. This is not a rename.
- Threads: stays a single-threaded build. The option is advertised as 1..1 and non-1 values are reported on stdout. No multithreaded search is claimed.

## 2026-11-20 — searchmoves with no legal named move (PR #4 Codex P2)

- Question: `go searchmoves` names only illegal moves. Options were (a) return `bestmove 0000` (the defect the mission lists), (b) refuse the request, (c) search all legal moves.
- Decision: (c). A null move answers nothing in a position that has legal moves. Refusing leaves the GUI with no move. Widening keeps the engine playing, and the widening is announced on stdout with `info string searchmoves names no legal move in this position; searching all legal moves` before the search starts.
- Known departure: the UCI text says `searchmoves` restricts the search. In this one case it does not. The departure is documented in README (Known limitations) and tested: `illegal_only_searchmoves_still_returns_a_legal_move` asserts the notice; `legal_searchmoves_are_respected_without_widening_notice` is the control.
- Revisit if a GUI reports a problem with widening; the alternative is option (b).

## 2026-11-20 — Output on a closed stdout ends quietly; search node cap is exact

- Question: when the GUI or reader closes stdout, should the engine panic (Rust `println!` default) or exit?
- Decision: exit with status 0 and no panic message. The `out_line!` macro is the only output path for protocol
  and CLI text. A GUI that has closed the pipe no longer needs the engine, so a panic adds only a nonzero exit
  and noise on stderr. Errors and diagnostics still go to stderr through `eprintln!`, which is unchanged.
- Question: should `go nodes N` spend exactly N nodes, or stop at the 1024-node check cadence?
- Decision: exactly N. The cap is checked on every node in search and quiescence, so UCI output and the bench
  reflect the requested limit. The cost is one comparison per node, and the bench change (`849a85bf7e8e1eba`) includes it.
- Related: S-14 colour symmetry fixed by a colour-relative move tie-break, not by disabling LMR (LMR off costs 18× the nodes).

## 2026-11-20 (late) — Batch input, stderr writes, root search with insufficient material, lock poisoning

- Question: what should `flawless moves` and `flawless hash` do with a stdin line that is not UTF-8 or is too long?
- Decision: answer that line with one `error` line and keep reading. A batch of FENs is a list of independent requests;
  one bad line must not drop the replies to the rest. Same bounded reader and 64 KiB cap as the UCI loop.
- Question: should a failed write to stderr end the process?
- Decision: no. Diagnostics go through `err_line!`, which ignores write errors, the same policy as `out_line!` for
  stdout (F-10). A failed diagnostic must never change the protocol outcome.
- Question: with insufficient material at the root, should single-PV search return at once?
- Decision: no. The root is searched like any other position, so the PV and `bestmove` come from the search. Only
  interior nodes take the insufficient-material draw (`ply > 0`). This mirrors the repetition rule, which already
  exempts the root (R-02a). Cost: the bench node total changes by 30 (2,311,437); the signature does not change.
- Question: what should a poisoned stdout-ordering mutex do?
- Decision: recover and continue. The lock guards only the order of stdout writes and holds no data. A panic elsewhere
  must not turn into a second panic at the next print.
- Note on the ponder clock (not changed): `go ponder movetime N` counts the movetime from `go`, so `ponderhit` does not
  restart it. Recorded in FAILURE_LEDGER as an open GUI-conformance question.

## 2026-11-20 (late, stretch 2) — Negative time values mean "no time left"

- Question: what should `go wtime -1000` (or `go movetime -5`) do?
- Decision: answer at once, as `wtime 0` does. A negative time is how a GUI reports that the clock has run out; treating
  it as "no limit" would search forever and lose on time. Overflow above `u64::MAX` saturates to a huge limit.
- Not changed: `go mate N` is parsed and ignored (see FAILURE_LEDGER). Unparseable values are still dropped.

## 2026-11-20 (late, stretch 3) — Memory refusal is reported, not fatal

- Question: when the allocator refuses the transposition table, or the OS refuses the search thread, should the engine
  abort?
- Decision: no. A refused table keeps the previous table (for `setoption`) or halves until the allocator accepts it (at
  start-up and in fallbacks). A refused search thread answers with the first legal move, with a stdout notice. The engine
  must stay usable for a GUI on a small machine. The notices go on stdout so a GUI can see them.
- Question: how to make a fallible allocation without `unsafe`?
- Decision: reserve the size with `try_reserve_exact` and release it, then allocate normally. The allocation that
  follows is the same size in a single-threaded process, so it normally succeeds; the lazy zeroing is kept.
  A `std::alloc::alloc_zeroed` path would be fallible too, but needs `unsafe` and a benchmark, and was not needed.

## 2026-11-21 (stretch 4) — F-20: one fallible zeroed allocation for the table (supersedes the probe decision above)

- Problem: the probe-then-allocate pattern in `try_resize` (reserve, release, then `vec![0; n]`) left a window in which
  the second allocation could be refused and abort the process. CodeRabbit and Codex both flagged it (F-20).
- Decision: `zeroed_entries` (`src/tt.rs`) calls `std::alloc::alloc_zeroed` once, checks for null, and wraps the result in
  `Box<[u64]>`. This is the only `unsafe` in `src/`. Its invariants, tests, fallback, and benchmark are written out at the
  function (see its doc comment) and in BENCHMARKING.md.
- The table is still lazily zeroed by the OS. The old `clear()` call on resize wrote every entry; it is no longer
  used, so laziness no longer depends on the compiler removing a `memset` after `calloc`. The counters are reset
  explicitly.
- Rejected alternative: eager `try_reserve` plus `resize(n, 0)`. Fallible, but it writes every page at resize (about
  1 GiB resident at Hash 1024 at the first search). That is a resource change that needs an owner's decision.

## 2026-11-21 (stretch 5) — F-23: the increment never widens the planned spend past the usable clock

- Question: with an increment larger than the remaining clock, should the engine spend the whole clock?
- Decision: no. The planned spend (soft, and hard) stays within `t - reserve`, whatever the increment. The increment
  share (`inc/2`) still counts toward the plan, but only inside the usable clock. The reserve is what protects against
  per-move overhead and a flag; spending the whole clock on one move gives the GUI nothing to absorb it.
- Effect: only when `usable/movestogo + inc/2 > usable`, i.e. `movestogo` 1 or a very large increment. Normal
  schedules (for example 40 moves in 15 minutes) are unchanged; the existing expected values still pass.
- Evidence: unit regression `clock_limits_never_plan_past_the_usable_clock_with_large_increment`; process timing in
  FAILURE_LEDGER F-23.

## 2026-11-21 (stretch 6) — F-24: a clock slice granted at ponderhit counts from the hit

- Question: when the GUI sends `ponderhit`, does our clock slice start at `go` or at the hit?
- Decision: at the hit. Our clock runs only during our own turn, so the time spent pondering is the opponent's time. The
  slice (`clock_limits`) is counted from `ponderhit` through `SearchLimits.clock_origin`. The code already said so
  ("the budget becomes a clock slice now"); the elapsed time was measured from `go`, so the slice was used up at once.
- Not changed: `go ponder movetime N` still counts from `go` (the open conformance question recorded before; the test
  `ponder_movetime_ponderhit_keeps_the_movetime_deadline` pins it). A fixed movetime is not our clock.
- Known behaviour: an iteration already running at the hit is not cut at soft; it ends at its own completion or at the
  hard limit (completed iterations are always kept). For a 20 s clock the answer after the hit took about 1.9 s (hard),
  not 0.47 s (soft). Within our clock and the designed hard limit. The owner may want the soft limit applied to that
  iteration; that would change search completion, so it is recorded here, not changed.

## 2026-11-21 (stretch 7) — FEN form: duplicated castling letters and trailing fields are refused; stale castling rights are kept

- Question: what should `position fen` do with `KK`, a seventh field, or a castling right with no rook (or the king off
  its home square)?
- Decision: refuse a duplicated castling letter and more than six FEN fields (malformed input, no contract conflicts).
- Decision kept: stale castling rights are accepted, as the contract in `tests/correctness.rs` (AUDIT-FEN-02) requires:
  they are ignored for castling, and no castling move is generated. Movegen was checked against python-chess on the
  stale and boundary cases (identical move sets). The stricter rule (refuse stale rights, as python-chess does, and as
  the en-passant check does here) is a real option; it changes AUDIT-FEN-02 and needs the owner's decision.

## 2026-11-21 (stretch 8) — Rejected or ignored UCI input is visible on stdout (F-26)

- Question: which silent UCI input cases should become visible? Rule applied: input the engine does not act on is
  reported on stdout as an `info string` (F-06), and the existing behaviour is otherwise kept.
- Decisions: (a) `position startpos` followed by tokens other than `moves` is refused (all-or-nothing, R-07), because
  the start position is not what the GUI asked for; (b) an unknown option gets an `info string`, always, on stdout;
  (c) a `go` limit with a missing or unparseable value is reported and ignored (the search is unbounded, as before), and
  a keyword is never consumed as a value. Unknown `go` tokens were already reported on stderr only; they are unchanged
  (UCI says to ignore them, and GUIs send harmless extras).
- Not changed: `go depth` with a bad value remains an unbounded search (until `stop`), not a refusal. A refusal would
  need a new `bestmove` rule; the owner may prefer it.

## 2026-11-21 (stretch 9) — The engine never blocks on stderr (F-30); UCI notices are on stdout

- Question: the engine wrote every refused `position` to stderr as well as stdout, unconditionally. A GUI that does not
  read the engine's stderr fills the pipe after a few hundred refusals, and the engine then blocks on the write and stops
  answering (reproduced: 300 refusals answered, 1,000 hung). Which channel carries UCI diagnostics?
- Decision: stdout is the channel the GUI always reads, so every notice the GUI needs is an `info string` on stdout.
  stderr carries a copy only after `debug on` (the same rule as unknown commands). The search-panic line keeps its
  stdout copy only; startup/allocation messages (table refused, fatal no memory) became stdout `info string` lines.
  The CLI one-shot commands (`perft`, `divide`, `eval`, `bench`) are unchanged: they write a bounded number of lines.
- Not changed: `debug on` still writes to stderr, so a GUI that enables debug and never drains stderr can still stall;
  that is the price of diagnostics the GUI asked for. Owner may prefer a bounded or non-blocking debug channel.
- Tests: `refused_positions_do_not_block_when_stderr_is_not_drained` (1,500 refusals, stderr piped and never read), and the
  F-13 stderr write-failure test now sends `debug on` first, so its stderr path still runs.

## 2026-11-21 — CLOCK-1: per-move floor in clock_limits (F-32 fix, owner-approved)

- Decision: owner selected "Amend ENGINE-1 and fix" for F-32 (sudden-death flags under the fixed 20 ms soft floor).
- Change: soft floor `20 ms` → `clamp(t / (4·movestogo), 1 ms, 20 ms)`. Nothing else in the budget formula changes. Hard limit, reserve, and increment cap are unchanged.
- Evidence and scope: PREREGISTRATION.md, entry CLOCK-1 (2026-11-21). Grid: 1,776 of 25,680 points changed, all with `t ≤ 1495 ms`; the 40/15 point and every `t ≥ 3200 ms` at movestogo 40 are unchanged.
- Accepted cost: shorter thinking time on clocks of 300 ms to about 1 s (about 1 ms to 17 ms per move). Strength at those clocks is expected to fall. Not measured in Elo.
- Frozen-evidence rule: the engine binary changes, so ENGINE-1 (`9663697d…`) and SEE-candidate (`168dc0ab…`) hashes no longer describe the head. No rating or screening is authorized by this entry. A new hash must be frozen and re-screened before rating use.
- Pinned test value `clock_limits_respect_remaining_time` changed from `(20, 20)` to `(1, 1)` at 250 ms. This is the owner-approved expectation change, recorded here and in the test comment. The test was not weakened.

## 2026-11-21 — audit: `go ponder movetime N` measured again (decision still open; not changed)
- Measured on release (`ad000f1`-era, reader-thread harness): `go ponder movetime 1000` with no `ponderhit` for 4 s: no bestmove (the engine does not exit in ponder mode, as the UCI spec requires). After `ponderhit`: bestmove after 0.0 s (`b1c3 ponder b8c6`), because the 1000 ms budget was spent while pondering.
- The UCI spec (wbec-ridderkerk.nl UCIProtocol, `ponder`) requires no exit in ponder mode. It does not say when a `movetime` budget starts. So this is not clearly a violation.
- Decision: unchanged. The existing decision (2026-11-21 F-24 entry) and the test `ponder_movetime_ponderhit_keeps_the_movetime_deadline` pin the current rule. Changing it would change a pinned expectation, so it is escalated to the owner in the final report instead.
- Effect on play: a GUI that ponders with `movetime` gets no extra thinking after `ponderhit`. Clock-based ponder (`wtime`/`btime`) is unaffected (F-24).

## 2026-11-21 — F-39: out-of-range `go depth` / `go nodes` values saturate (were ignored → unlimited)
- Found by audit (`go depth 4294967296` on the release binary printed `info string go depth: ... ignored` and then searched until `stop`, while `go depth 100` stops at 64). Cause: `depth` parsed as `i32` and `nodes` as a plain `u64` parse, so a digit-only overflow or a negative value failed and was dropped. With no depth, no nodes and no clock, `cmd_go` sets `infinite`.
- Decision: the rule already used for time values applies to these two as well. A digit-only value beyond the type saturates (depth to `i32::MAX`, then clamped to 64; nodes to `u64::MAX`). A negative depth saturates to `i32::MIN` (clamped to 1, as `-1` already was). A negative node count is 0, as a negative time is 0 (answers at once).
- Not changed: `go movestogo` (parsed as `u64`, overflow already saturates through the parser; it is not `Option<u32>`), `setoption` values, and the `go ponder movetime` decision above.
- Tests: `out_of_range_go_depth_and_nodes_saturate_instead_of_being_ignored`, `negative_go_depth_and_nodes_answer_at_once` (tests/protocol_regressions.rs). Both time out (20 s) on the pre-fix source and pass on the fix.

## 2026-11-21 — F-40: Hash sizes round down to a power of two (the table never exceeds the request)
- Found by audit: `try_resize` rounded the entry count up, so a non-power-of-two Hash allocated up to 2× the requested size (`Hash 513` → 1 GiB). The engine reported the requested size.
- Decision: round down. The table is at least half the requested size and never more; the 1 GiB cap and the 1024-entry floor are unchanged. Power-of-two sizes are unchanged, so the bench signature `849a85bf7e8e1eba` is unchanged.
- Cost: `Hash 100` now gives 64 MiB, not 128 MiB. A user who wants the full 100 MiB gets 64 MiB; the info string on the reduction path is not printed for this (the table is smaller than requested by design, not refused).

## 2026-11-21 — F-41: futility pruning is off while alpha is a mate score; LMR mate misses left for the owner
- Fixed: futility pruning at depth <= 2 now requires `alpha.abs() < MATE_BOUND` (as reverse futility and null-move already did). Before, a mate-in-3 alpha pruned the quiet mate in two. The bench signature (fen, depth, bestmove) is unchanged.
- Not changed, owner decision: LMR can reduce a quiet move that is the only mating move to a child at depth 0 or 1, where the mate is invisible (quiescence does not search quiet checks). Evidence and examples: FAILURE_LEDGER F-41 OPEN entry. A fix changes bestmoves and therefore the pinned bench signature `849a85bf7e8e1eba` (anchor-verify.yml). Options for the owner: (a) never reduce checking moves; (b) child depth >= 2 for reduced moves; (c) keep as is and document the depth-limited mate blindness. This is a search-strength change, not a legality issue; the engine's moves stay legal.

## 2026-11-22 — `go searchmoves` is strict (owner decision; supersedes the F-09 widening decision of 2026-11-20)
- Decision (owner, 2026-11-22): a restricted search must not widen. A named list with no legal move answers `bestmove 0000` and prints `info string searchmoves names no legal move in this position; no move searched` on stdout before the bestmove. Malformed tokens are reported on stdout. A bare `searchmoves` keeps the all-moves search and is announced.
- Consequence: a restricted search returns only a move from the named legal set. Nothing outside the list is ever returned.
- Superseded: the F-09 decision of 2026-11-20 (widening to all legal moves). The F-09 entries in FAILURE_LEDGER.md stay as history; the correction is F-46.
- Frozen-evidence rule (applies): the engine binary changed (the `searchmoves` parser and root filter; `table_entries`). Only restricted-search behaviour and the table-size clamp changed; the bench signature `849a85bf7e8e1eba` and its node count are unchanged. The frozen ENGINE-1 and SEE-candidate hashes in PREREGISTRATION.md do not describe this binary. No rating or screening is authorized by this entry. A new hash must be frozen and appended to PREREGISTRATION.md before any rating use.

## 2026-11-22 — Probe policy: a verdict other than verified is not a pass; a dead engine stops the run
- Decision: every probe that drives an engine must fail (non-zero exit) within its bound against broken engines. A protocol- or robustness-only probe must instead pass against a null-move engine (it has no move-quality check). The check for this is `scripts/failure_mode_probe.py` (manual; about 15 min).
- A mate claim the oracle cannot reach within `--limit` is INCONCLUSIVE (exit 3). It is neither a pass nor a defect; the report must say so.
- A dead or unresponsive engine ends the probe run at the first stall, not after one timeout per case.
- Not changed: committed gate deadlines (bench, time budgets, the 60 s per-position search wait). Changed only probe-internal handshake waits (`eval_symmetry_probe.py`: 120 s → 10 s). The `go ponder movetime` decision remains open and unchanged.

## 2026-11-23 — F-56: retain full-depth search for quiet checking moves

- Decision for this audit: exempt quiet checks from LMR when the move is otherwise reducible. The owner explicitly requested actual valuable bug fixes and engine improvement. The previous LMR owner-decision is superseded for this narrow class by a reproducible forced-mate failure in legal, >6-piece positions and a fresh independent holdout.
- Reason: a reduced child can miss the forcing continuation because qsearch only follows captures/promotions and does not search quiet checks. The six observed baseline misses in two independently generated legal-game samples all began with a quiet checking move; restoring full depth found the oracle-proven exact mate in all six.
- Cost/measurement: depth-10 bench nodes rise 13.1% (4,135,406 → 4,677,558) and the fixed best-move signature changes to `141943aa23b3fc68`. This accepts a measurable nodes/time trade-off for tactical correctness, without claiming a general Elo improvement. Frozen rating evidence is not reused.
- Verification before exact-head gate: the regression fails on the baseline binary and passes on the candidate; candidate resolves 6/6 baseline misses across two legal-game samples (fresh holdout: 0/83 vs baseline 2/83). Targeted release integration test, fmt, and debug/release clippy pass. Full gate is still pending.

## 2026-11-23 — F-57: stop single-PV iterations after a proven mate in one

- Trigger: the F-56 gate showed a depth-6 randomized legal position where the engine had already proven `mate 1` at depth 3, then spent more than a minute trying to complete depth 6. A mate in one is the maximum possible root score.
- Decision: end single-PV iterative deepening when a completed iteration reports at least `MATE_SCORE - 1`. Keep MultiPV searching, because its purpose is to report alternative root moves. Preserve the completed iteration and normal UCI bestmove path.
- Acceptance: independent legal-move proof for `Qbe5#`; new protocol regression requests depth 6 and requires the mate-in-one result promptly. Seed-41 TT/bestmove differential: 400/400 positions, 0 failures after the change. Formatting and both clippy profiles pass; exact-head full gate pending.
- Benchmark identity stays `141943aa23b3fc68`; node count 2,853,010 reflects early termination on forced mate-in-one positions and should not be compared as a pure speed delta against a build that always completed depth 10.

- Gate follow-up (2026-11-23 05:58 UTC): the F-57 early stop correctly invalidated a legacy test's fixed-depth-4 output expectation. Updated it to assert the latest completed iteration and exact mate score. Three targeted release regressions pass. The full gate attempt on `a4ecafc` remains `FAILS=2` (the same stale assertion in release and debug); no clean full-gate rerun fits before this task's cutoff.

## 2026-11-23 — F-58: preserve `go infinite` after a mate-in-one proof

F-57's safe finite-search early exit was also being applied to `go infinite`, which silently stopped analysis after a mate-in-one proof even though UCI mode must continue until `stop`. Keep the early exit for finite single-PV searches only (`!limits.infinite`); ponder remains active because it is represented as infinite until `ponderhit`. MultiPV remains unchanged. A UCI regression demands a depth-2 info line after the mate proof and then stops cleanly. Focused release regression, fmt, and debug/release clippy pass; full gate pending.

## 2026-11-23 — F-59 sparse forcing quiet moves

After a fresh 72-position python-chess mate-in-two sample exposed one depth-6 miss, tested a narrowly bounded LMR exception: for otherwise reducible quiet moves only, when there are at most eight occupied squares, count legal replies after the move; if there are at most two, search at full depth. It recovers the exact `Re2 Kd5 Rd3#` line at depth 6. The same isolated candidate has 0 misses on both the 83-position and 72-position samples, versus current 0/83 and 1/72 misses. An unbounded legal-reply check also recovered the mate but expanded the fixed benchmark workload and was rejected; piece-count gating preserves benchmark signature `141943aa23b3fc68` and 2,853,010 nodes. These tactical samples do not establish playing strength.

## 2026-11-23 — F-59 exact-head validation follow-up

Committed candidate `6b6479d` passed the clean exact-head comprehensive gate: `/tmp/gates/6b6479d-final/summary.txt`, `dirty-at-start 0`, `FAILS=0`. On its release binary, independent random-endgame mate-distance probe seeds 2, 3, 20 and 21 (120 oracle-proven mate-in-1/2 positions each, depth 6) had 0 score mismatches across 480 positions (107 mate in one, 373 mate in two). Seeds 20–21 are fresh samples. This improves tactical regression confidence but is not a playing-strength or Elo measurement.

## 2026-11-23 — F-60: low-reply quiet root-threat safeguard

A fourth legal-game sample uncovered verified root LMR misses in 10–11 piece positions: a quiet rook move leaving two legal replies (`Rg5`, then mate) and a quiet knight move leaving four replies (each permits the same rook mate). Full-tree low-reply detection found all cases but inflated the 272-position tactical sample from 133.9M nodes (root-only) to 241.4M. Chosen candidate only exempts otherwise-reducible late quiet root moves when there are <=11 pieces and <=4 opponent replies. On the first 272 oracle-proven mate-in-one/two positions this candidate had 0 score mismatches vs 5 for F-59 and slightly fewer aggregate nodes (133,933,543 vs 144,806,495); the fixed depth-10 bench signature/nodes remain `141943aa23b3fc68` / 2,853,010. A fresh 100-position sample had one remaining miss (13 pieces, ten replies); it is recorded as open, not claimed solved. Broad root-LMR removal and global reduction changes were rejected after major benchmark cost or new mate-distance misses. No Elo claim.

## 2026-11-23 — F-60 exact gate, F-61 low-material limit

F-60 commit `4c565be` passed the clean exact-head comprehensive gate (`/tmp/gates/4c565be-final`, `FAILS=0`); CI passed Ubuntu, Windows, MSRV 1.80, Windows artifact, anchor verification and all opponent builds. The Kilo review check is `action_required` due insufficient credits; CodeRabbit is skipped. Further seeds: root-only <=13-piece/<=10-reply safeguard fixed 3/3 F-59 misses on 71 positions (seed 2222026), and 3/4 on another 71 positions (seed 7222026); the last miss was a 14-piece mate in two found at depth 7. Root LMR-off/cap alternatives were rejected for large bench cost/signature changes. F-61 narrows the remaining scope but is not yet fixed; no strength claim.

## 2026-11-23 — F-62: extend root-threat guard to 14 pieces

A fresh seed-7222026 game sample produced a 14-piece mate-in-two false negative (`Bh3 Kh1 Qg2#`), even though the quiet root move leaves a single legal reply. Extending the low-reply root safeguard from 13 to 14 pieces recovers it at depth 6. On 443 positions across the first five samples, the candidate is exact on every oracle-proven mate in one/two (F-59 had 12 score mismatches); sample nodes rise 11.6%, but the fixed depth-10 signature and node count remain unchanged. A sixth, 68-position sample found one different residual where F-59 and F-62 both miss at depth 6; root-restricted analysis finds the mate, but disabling root LMR globally does not recover it in the unrestricted search. It is logged as an unresolved selective-search issue, not folded into a broader heuristic without diagnosis.

## 2026-11-23 — F-63: suppress null-move pruning in <=8-piece positions

The final sixth-sample mate miss was reproduced as an NMP false fail-high: on `4kr2/7p/1p5K/8/8/4P3/1N4r1/8 b - - 1 28`, disabling NMP alone changes depth 6 from cp 1221 to the oracle-proven mate in two (`Rf3`/`Rf1`). The F-62 root guard already searches these root moves unreduced. A scratch candidate disabling NMP only when <=8 pieces had 0/511 mate-score mismatches vs 1/511 on F-62, with a 0.03% aggregate-node increase across the sampled positions. Adopted with a protocol regression. Focused release/debug regression and clippy pass; release suite completed, but the combined test command hit 180s during the debug suite. Full exact-head gate/CI remains pending; no strength claim.

## 2026-11-23 — F-64: extend the root quiet-threat safeguard by one reply

A fresh 60-position capture-biased legal-game holdout (seed 6222026) found a 14-piece mate-in-two that the <=10-reply root correction still missed: `6k1/r7/2p2p2/1p2r3/3q4/N4PP1/2P4P/5K1R b - - 2 20`, `Qd2` followed by mate against every one of 11 legal replies. The old candidate reported mate in four at depth 6; an isolated threshold-11 build finds mate in two and the exact `d4d2` move. Expanded the guard only from <=10 to <=11 legal replies, still root-only and <=14 pieces. Across eight saved oracle-verified legal-game samples (631 positions), exact mate-score mismatches went 1→0, aggregate nodes +0.234%. Fixed bench signature/node count unchanged; no Elo claim. Focused release/debug regression and clippy pass; exact-head final gate pending.

## 2026-11-23 11:14 UTC — F-64 exact-head validation

Commit `97f3c0427ce6ca93f99d39803c92b3c747120a69` passed the clean exact-head comprehensive gate at `/tmp/gates/97f3c04-final` (`dirty-at-start 0`, `FAILS=0`); the release binary SHA-256 is `80b32250fe9cc7026488965190a57a5ecdd9ff2a4c93da5bd15fad4760581b25`. Hosted Ubuntu, Windows, MSRV, Windows artifact, verify-flawless, SF10 calibration and all opponent builds passed on this code head. Kilo lacks review credits; CodeRabbit skipped. No rating or release-readiness claim.

## 2026-11-23 — F-65: extend the low-material null-move exclusion to 13 pieces

A fresh seed-9222026 legal-game holdout found a 13-piece NMP false fail-high: `1n5r/3kp3/3Np3/8/6P1/1P1P4/2P5/rN2K3 b - - 0 21`. Python-chess proves `...Rh2` mates in two against all 15 replies. The prior build reported cp 1186 / `a1b1`; a selective experiment still missed with NMP disabled through 12 pieces, but the <=13 exclusion found mate 2 / `h8h2`. Extended the low-material NMP guard from <=8 to <=13 while preserving all other guards. Across nine stored legal-game oracle sets (691 positions), mate-score mismatches 1→0 and aggregate nodes fell 0.02%; fixed depth-10 bench nodes rose 2.45% (signature unchanged). Correlated tactics are not Elo evidence. Regression and focused debug/release validation pass; full gate/CI pending.

## 2026-11-23 11:49 UTC — F-65 exact-head validation

The code/test commit `8c8f8a1b3227aa3a8ba4f8d798e6ffb15911b06b` passed the clean exact-head final gate (`/tmp/gates/8c8f8a1-final`, `FAILS=0`, exit 0); release SHA-256 `137112f172882be8300c57a153c2ba0fb9fbf152298f0048b15ae0417b639ca8`. Hosted Ubuntu, Windows, MSRV, Windows artifact, verify-flawless, SF10 and all opponent-build checks passed. Fresh seed-10222026 holdout also had 0/60 mismatches for both prior and new candidates. Kilo lacks review credits; CodeRabbit skipped. No rating or readiness claim.

## 2026-11-23 — F-66: reuse the main-search move list at quiescence entry

At main-search depth<=0 and low-depth futility cutoffs, the search had just generated legal moves and qsearch regenerated them again without any intervening position mutation. Added a path for qsearch to consume that existing list; qsearch recursion still generates its own child lists. Full Rust test suites and both clippy profiles passed on an isolated scratch candidate. Depth-10 bench signature/nodes unchanged. Five interleaved A/B bench pairs in this sandbox: median 7.86s→6.86s and 379,840→435,080 nps (+14.5%); a separate five-run block gave +12.2%. This supports the optimization but is noisy, not a general speed guarantee. Exact-head gate pending.

## 2026-11-23 12:13 UTC — F-66 exact-head validation

`c4c124ec2eb9222375cebe20151430e7371fd5e2` passed the exact-head clean final gate (`/tmp/gates/c4c124e-final`, `FAILS=0`, exit 0); release SHA-256 `39fbac27cd010ec1cc623f748dfd06a40b46770bbee1a92a6cb05b1c0fd6e3ab`. Hosted Ubuntu, Windows, MSRV, Windows artifact, anchor verification, SF10 calibration and all opponent-build checks passed. Kilo review lacks credits; CodeRabbit skipped. No strength/release claim.

## 2026-11-23 12:18 UTC — F-66 behavior-preservation follow-up

Compared F-65-before-reuse (`55dac3c`) against F-66 on fresh seeds 11222026 and 12222026 (60 oracle-proven legal-game mates each, depth 6). Both binaries had zero exact mate-score mismatches on both sets and identical aggregate nodes per set (102,465,537; 32,870,468). This supports result preservation, not playing strength.

## 2026-11-23 12:22 UTC — F-66 extra equivalence check; reply-counter candidate rejected

Pre-reuse F-65 vs F-66 on 100 fresh random legal positions (seed 2112026, depth 5): exact bestmove, score and nodes matched in every position; 1,165,553 nodes each. A separate idea to early-exit legal reply counting at the root was measured in five paired fixed-bench runs and was slightly slower (median 448,818 vs 453,241 NPS, -0.98%), so it was rejected. No movegen change was made.

## 2026-11-23 12:23 UTC — F-66 extra perft/legal differential

Fresh F-66 release checks: perft random seed 12 (334 positions, 1,002 depth checks) and seed 13 (406 positions, 1,218 checks), both 0 failures vs python-chess; legal differential seed 32 (7,832 exact accepted move-set matches, seven oracle-valid rejections justified by material bounds, 622 invalid positions rejected). No movegen code change or strength claim.

## 2026-11-23 12:41 UTC — exact-head gate rerun

The complete `scripts/final_gate.sh /tmp/gates/6bfc833-final` passed from clean head `6bfc8335059e4f4090aa6c9b715ba14c04395c32` / tree `be5388ce90f2157b5bad58fb7f7d8b58107de8e4`: exit 0, dirty-at-start 0, `FAILS=0`. Release SHA-256 unchanged at `39fbac27cd010ec1cc623f748dfd06a40b46770bbee1a92a6cb05b1c0fd6e3ab`. Evidence in `/tmp/gates/6bfc833-final`.

## 2026-11-23 12:44 UTC — latest hosted CI

On `da8c37fffcc0f7a50d96eab2494ac147950799e9`, hosted Ubuntu/Windows/MSRV, mandatory Windows release artifact, verify-flawless, SF10 calibration and all 12 opponent builds passed. Kilo review failed immediately due the known account-credit block; CodeRabbit skipped. Only audit text followed the clean exact-head gate.

## 2026-11-23 12:48 UTC — saved move-list validity audit and final CI

Inspected `generate_legal` and make/unmake: each candidate is applied then undone before the returned legal `MoveList` is consumed; unmake restores piece/occupancy arrays, side, rights, ep state, clocks, hash, and the temporary repetition-history entry is popped. The cached list is passed directly to qsearch on the unchanged position, before any board mutation; list values are moves, not stale scores. No defect found and no movegen edit made. Latest hosted CI at bfbc9c3 passed every platform, MSRV, artifact, verification, calibration and opponent-build job; Kilo remains blocked on credits and CodeRabbit skipped.

## 2026-11-23 12:50 UTC — final hosted verification

All required hosted code/build checks passed on final audit head `2456223f5daf60b2cd138373b7fef6a8f13aae58`: Linux/Windows CI, Rust 1.80 MSRV, Windows x64 release artifact, verify-flawless, SF10 calibration and all 12 opponent builds. Kilo review credit block and skipped CodeRabbit are external review-status exceptions; no CI failure to fix.

## 2026-11-23 12:55 UTC — deeper F-66 A/B holdout

At depth 7 on 92 deterministic random legal positions (seed 2112026), F-65 pre-reuse and F-66 matched exact bestmove, score, and node count for every position; total nodes 5,581,590 each, both exits 0. No strength inference.

## 2026-12-02 — Unified integration: mate-band port, default-behaviour audit (branch arena/3661c211-flawlesschess)

- **Mate band (PR #2 `32ad8ab`, ported).** `eval::MAX_PLY = 128` and `eval::MATE_BOUND = MATE_SCORE - MAX_PLY`
  replace the separate `MATE_SCORE - 100` constants in `search.rs`, `tt.rs` and `uci.rs::format_score`. A mate
  100–128 plies from the root was outside the old band: the TT stored it root-relative and the UCI layer printed
  `cp`. Regressions: `tests/mate_distance.rs` (8 tests, #2's file; `probe` calls adapted to the current
  `probe(key, ply, halfmove)` signature with `halfmove = 0`, assertions unchanged). Pre-fix band is rejected by the
  compile-time assertion `the mate band is narrower than the reachable mate range`.
- **Progress gain orientation (PR #9 finding (d), default OFF module).** `progress` reads the PST through
  `worst_placed_piece`'s side-normalised square (`sq ^ 56` for Black); the gain now uses the same mirror. Regression:
  `progress_gain_uses_the_black_orientation` (fails on the raw-square code, passes on the fix). `progress` is
  `FLAWLESS_MODULES`-gated, so the default engine is unaffected.
- **Outpost blocker (PR #9 finding (e)) — NOT PORTED, owner decision required.** The outpost term is default ON.
  The defect is real: a pawn push blocked by an ENEMY piece is treated as open, so the outpost bonus is withheld.
  The fix changes default evaluation: 12-position bench nodes moved 52,972,222 → 55,078,114 (same best-move
  signature). A default-behaviour change is a new engine identity and would invalidate the registered ENGINE-7
  campaign evidence, so it was reverted in this branch. Proposed follow-up: ENGINE-8 under a new preregistered
  hypothesis.
- **Move-ordering bands (PR #2 `61dd642`) — NOT PORTED, owner decision required.** Main's quiet band is
  `50_000 + history` with `history ∈ [0, 100_000]` (`search.rs` history clamp), i.e. `[50_000, 150_000]`. That overlaps
  promotions (100_000+), sound captures (110_000+), and killers (80_000/90_000). Losing captures also take the
  promotion bonus. Fixing the layout changes default move ordering, the same identity issue as above.
- **Default-behaviour check.** After the revert and the mate-band port, the default bench reproduces `62fb30e` exactly:
  signature `4ba9e3cc338dcba7`, 52,972,222 nodes. Note that the signature is an FNV over FEN, depth and root best move
  only; it does not cover scores or node counts, so the node count is recorded as the stronger check.
- **Engine-side #8 defects.** `null_control.py` pins both engines' `FLAWLESS_MODULES` and `FLAWLESS_ABLATE` explicitly and
  fails closed on an invalid summary. `relative_benchmark.py` and the relative-benchmark workflow compare EFFECTIVE module
  configurations (`scripts/module_spec.py`) and reject an unknown term and a non-empty baseline mask in pinned mode.
  Same-commit runs refuse a non-empty `FLAWLESS_ABLATE`.
- **Confirmatory parallelism (PR #9 finding (a)).** `rating-run.yml` no longer enables `--parallel-games` for confirmatory
  shards unless `benches/diagnostics/match-parallel-validation/run-46367948837/analysis.json` records
  `verdict_accept_parallel: true`. That verdict is `false` (G2 failed, NPS ratio 0.48–0.65).

## 2026-12-02 — ENGINE-8 scope (mandate phase; supersedes the "owner decision required" notes above for these two items)

- Scope decision: the outpost enemy-blocker fix and the quiescence empty-queen-flight fix change default behaviour, so
  they are carried under a NEW engine identity, ENGINE-8, not under ENGINE-7. ENGINE-7 (`4ba9e3cc338dcba7`) stays the
  identity of its own records. ENGINE-8's identity is to be read from hosted CI output, not asserted in advance.
- Quiescence: `queen_flight_mode` requires a legal flight from an attacked queen. Stand-pat is disabled only when a flight
  exists, so a node with no flight scores its static evaluation instead of returning the alpha bound.
- Outpost: the straight-push blocker test uses all occupancy. Candidate O is unaffected and remains default OFF, REJECTED.
- Pending: move-ordering band redesign (§5.3), `WANT_SIG` update in `anchor-verify.yml`, and ENGINE-8 registration in
  PREREGISTRATION.md (append-only, parent ENGINE-7).

## 2026-12-02 — ENGINE-8 status at the code head (supersedes the pending items above)

- Identity: ENGINE-8 bench signature `cb367fdefc74746e`, verified on hosted Ubuntu (verify-flawless, run 46849198241) and
  unchanged by the all-enemy-queens scan. It differs from ENGINE-7 `4ba9e3cc338dcba7` and from the campaign engine recorded
  as ENGINE-4 (`bbf9582…`).
- Consequence for the registered rating campaign: the campaign evidence in `benches/` was produced by the ENGINE-4 binary,
  not by ENGINE-8. It cannot gate ENGINE-8. A rating-gate PASS for ENGINE-8 needs a new preregistered campaign under the
  ENGINE-8 identity, or the owner must decide the gate applies to a different identity. This is an owner decision: no
  seed, threshold or sample size was changed to make the gate pass.
- Rating-gate: last known FAIL on the earlier heads (missing committed evidence for batch A `topple-0.2.1` and batch B
  `akimbo-0.1.1`). Not rerun on the ENGINE-8 head; the integration token cannot dispatch workflows.
- Candidate O: default OFF, REJECTED (13.5/40 = 33.75%, threshold 50%). Unchanged.
- Verdict: NOT MERGE-READY. Blocking items are the rating campaign and gate for ENGINE-8 (owner decision), branch-protection
  read/write (token scope), and the manual relative benchmark (token scope). Hosted correctness, MSRV, Windows, artifact
  and anchor verification are green on the code head.

## 2026-12-02 — Execution partition and validation provenance (PR #10, review P1/P2)

- **Partition.** One counted game per shard job, derived from the harness, not hand-tuned. Inputs: the 300-move default
  cap, the 40/15 `add`-policy clock (each side's total granted time = 900 × (1 + 300 // 40) = 7200 s), a 60 s flag
  slack and a 300 s margin, which gives a 246-minute worst case per counted game. Usable time is 360 − 60 setup = 300
  minutes, so `games_per_job = 1`. Observed evidence agrees: the longest counted game is 228.5 minutes, and mean game
  length is about 48 minutes.
- **Alternatives rejected.** Four games per job (the old design) cannot be guaranteed inside 360 minutes. Changing the
  move cap or the time control would change the protocol and is not permitted. Splitting into more shards would
  change the registered schedule map and the counted slot identities. Per-slot jobs keep every identity.
- **Provenance.** The parallel decision is taken in the resolve job from this workflow's checkout, against a pinned
  digest, and it is published in the dispatch. The frozen target can no longer influence it. Confirmatory evidence is
  always serial (registered protocol). The 2026-11-29 validation rejected parallel play (`verdict_accept_parallel =
  false`, NPS ratios 0.48–0.65), and that verdict stands.
- **Not changed.** Seeds, openings, suites, hashes, thresholds, sample sizes, schedules and raw evidence. No campaign
  was dispatched or restarted. The rating gate remains fail-closed.

### Correction (2026-12-02, addendum to the entry above)

- The validation record `benches/diagnostics/match-parallel-validation/run-46367948837/analysis.json` carries no date
  field. The entry above dated it 2026-11-29 from the operational amendment, which the record does not state. The
  record is identified by its run id, and its verdict (`verdict_accept_parallel = false`) is what the policy uses.

## 2026-12-02 addendum — job partition consumers and the no-masking policy (append-only)

- Partition: one counted game per rating-run job (`job_plan.py`). The shard index comes from the declared `meta.json`
  `shard_index`, not from the job number in the shard id. Several jobs may share one index only with disjoint declared
  schedule slots. `aggregate_shards.py` already keys games by the unique per-job shard id and the
  `(shard, schedule_index, replay_depth)` triple, so it needs no change. `try_merge_confirmatory.py` and
  `rating_estimator.py` read only the merged output.
- Masking policy: no `continue-on-error`, no `|| true`, and no warning-only test failure in any workflow. A check that is
  not mandatory is removed or documented, not made advisory by a flag. This supersedes the earlier informational Windows
  bench design (`7aec91a`).
- Cancellation: a cancel request is verified by polling to a terminal state, not by one read (`633057d`).

## 2026-12-02 — ENGINE-7 identity correction (addendum)

- `141943aa23b3fc68` is ENGINE-3's pinned-baseline signature. ENGINE-7 is `4ba9e3cc338dcba7`. The two never conflict. The
  earlier "conflict" was a misreading of `anchor-verify.yml` lineage comments L228–248. Corrected in
  `docs/PR10_MERGE_READINESS_2026-12-02.md` §11.8. Design decisions are unchanged.
- The `king_danger_probe` referee comparison is corrected to use one point of view (White). It was wrong for every
  Black-to-move position. The committed report
  (`benches/diagnostics/king-danger-independent-2026-12-01/report.json`) is historical, and its values are not revised.

## 2026-12-03 — Per-term evaluation weights and display accounting (addendum)

- `eval` now has `TermWeights` (milli-units in `TERM_NAMES` order, plus tempo) and `breakdown_with`. Every total and
  display field comes from the same weighted per-term sums. The default is the identity, selected by
  `FLAWLESS_EVAL_WEIGHTS` (read once; unknown means identity). `term_vector` stays raw for the tuner.
- Display correction: the `king_safety` field printed an unconditional score that did not enter the total when the module
  was off. It now shows only contributing values. Totals are unchanged (300 FENs). The ENGINE-8 bench signature
  `cb367fdefc74746e` and node count 35,098,299 are unchanged.
- Rejected: the Texel-B table (see FAILURE_LEDGER 2026-12-03). It is opt-in only and is not a default change.
- Tuning pipeline: `scripts/texel_fit.py` (engine-faithful features, exact reconstruction on every row, game-grouped CV,
  held-out and bootstrap). Protocol and corrections: `docs/TEXEL_2026-12-03.md`.

## 2026-12-08 — Hot-path evaluation optimizations (PR #15)

Two value-identical optimizations to the evaluation leaf, both proven by an unchanged depth-10 bench signature (`a5705924fdd4b5d1`) and node count (28,293,211):

- **`king_safety` shield gating (`src/eval.rs`).** The shield score (knight/bishop/rook slider-attack lookups around the castled king) reached the position score and the breakdown solely through `add_term` → `terms[T_KING_SAFETY]`; the `ColorEval::king_safety` field it was also stored in is never read anywhere. Since `add_term` is only reached when the module is active, the shield computation was dead work whenever `king_safety` was OFF — the default. The computation is now gated on `ablation::module_active(KING_SAFETY)`; the field is still written when the module is on (preserving the documented display behavior) and the score/breakdown are byte-identical to the always-on computation. Net effect on the default build: the per-leaf slider-attack scans are removed, worth **+2.8% nps** (interleaved A/B, 3 runs each, identical nodes/signature per run).
- **`sphere_mask` precomputation (`src/king_attack.rs`).** `danger()` runs at every evaluation leaf for both colours and called `sphere_mask`, which rebuilt the Chebyshev-radius mask with a 5×5 loop each time. The mask depends only on the king square, so all 64 masks are now a compile-time `const [u64; 64]` table; `sphere_mask` is a single table load. Byte-identical, exhaustively pinned by a new test against an independent per-square loop for all 64 squares. Measured no net gain on this build (recorded so it is not re-tried expecting a win) but kept as a clean, obviously-correct refactor of a hot helper.

Design rule reinforced: an optimization is only claimed with an A/B against the frozen verified baseline showing an unchanged value signature (bench signature + node count) plus a node/nps delta; a helper that "looks hot" is not assumed to be the bottleneck without measurement (the `sphere_mask` change measured zero).

## 2026-12-08 16:22 UTC — depth-10 bestmove anchor test + caching-lever negative finding (PR #15)

### Depth-10 bestmove anchor test (`tests/depth10_bestmove_anchor.rs`)
- Design goal: the full bench-signature anchor (`a5705924fdd4b5d1`) is verified only by the
  separate `anchor-verify` workflow; a search/eval regression that changes a depth-10 bestmove
  would otherwise not fail the ordinary `cargo test` suite. This test pins the depth-10 bestmove
  AND node count for a fast subset of the fixed bench positions inside `cargo test`, so the
  regression is caught in the main suite.
- Setup replicates `cmd_bench` exactly (init_attacks, kpk warm_up, 16 MB TT, fixed SearchLimits
  at depth 10, threads=1) so node counts match the historical bench record.
- Anchors (verified, value-identical on baseline `c10379d` and optimized): startpos -> `b1c3`
  (578,884 nodes); `8/8/8/8/8/8/8/K6k` -> `a1b1` (40 nodes, reaches full depth 10);
  `6k1/8/6K1/8/8/8/8/1Q6` -> `b1b8` (67 nodes, depth-1 immediate mate). Two tests, ~1.7s.
- Value-identity premise: the king_safety gating + sphere_mask changes are value-identical, so
  depth-10 bestmoves and node counts are unchanged from the frozen baseline.

### Negative finding — per-enemy-attacker attack-set caching (NOT pursued)
- Candidate lever: cache the magic-bitboard attack sets of each enemy attacker once per
  `eval_color` pass so `king_danger` (3x3 zone, `src/eval.rs` ~:931) and `king_attack::danger`
  (5x5 sphere, `src/king_attack.rs` ~:190) do not recompute identical slider sets.
- Decision: NOT pursued. `DEFAULT_MODULES = KING_ATTACK` only (`src/ablation.rs`); `king_danger`
  is OFF by default, so in the default bench path `king_danger` is never computed and the shared
  cache would be dead. The lever only helps a non-default ablation config where BOTH modules are
  enabled, giving zero measurable default-bench gain for the added complexity/risk. Recorded to
  avoid re-investigating. No default-path value-identical optimization remains (hot-path sweep
  found no other dead work).

## 2026-12-12-08 17:20 UTC — PV-legality invariant test (correctness coverage)
- Gap identified: `SearchResult.pv` is exposed, and existing PV tests only verified the PV's first move
  equals the bestmove. A make/unmake or PV-reconstruction bug could produce a legal root bestmove with an
  illegal deeper PV move and pass every existing test.
- Added `tests/correctness.rs::searched_principal_variation_is_fully_legal`: for tactical/endgame/
  castling positions, walk the full PV forward; at each step generate legal moves and assert the PV move
  is present, then `make_move` to advance. The invariant (each PV move legal in its parent) is hard and
  order-independent, so the test is non-flaky. A checkmate FEN returns an empty PV (correct) and was
  excluded as a PV-legality case (mate handling is covered by separate tests).

## 2026-12-08 17:45 UTC — TT determinism test + bound-based TT finding (PR #15)

### Finding: a bound-based TT does NOT guarantee TT-size-independent exact results
- Investigated whether the search result is invariant to TT (Hash) size. Probe on the depth-10
  startpos: Hash=16 -> score 20 cp / bestmove b1c3; Hash=256 -> score 21 cp / bestmove g1f3.
  Both deterministic and reproducible (3x each), both bestmoves legal (Nc3/Nf3, near-equal).
- Root cause (verified in `src/search.rs` ~:1040): the TT is a BOUND-based cache. The probe cutoff
  is `BOUND_EXACT => true`, `BOUND_LOWER if score >= beta`, `BOUND_UPPER if score <= alpha`, and the
  cutoff returns the stored `score` (a bound) directly. A bound-based TT is not required to yield an
  exact, TT-size-independent minimax result: the reported root score can be a bound, and the bestmove
  among near-ties can depend on which transpositions are stored (hence TT size). This is the standard,
  correct design (documented in `docs/Search_Correctness_2026-12-03.md`), NOT a bug.
- Conclusion: exact TT-size independence is the wrong invariant to assert. Replaced the initial
  (incorrect) TT-independence test with `correctness::search_is_deterministic_for_a_fixed_tt_size`,
  which asserts the GUARANTEED invariants: a fixed configuration (position, depth, TT size) always
  returns the identical (score, depth, bestmove) - catching non-deterministic TT bugs (uninitialized
  entry memory, key/clock-context mismatch reading stale garbage) - and the bestmove is legal.
  Fixed depth 8, no node cap, single thread; non-flaky; ~5s.

## 2026-12-08 17:50 UTC — king_safety gating value-identity verified across ALL output paths
- Investigated a subtle concern: `src/main.rs:540` reads `b.king_safety` (the `eval` breakdown), so the
  `out.king_safety` field is not "never read". Re-examined the `2dc0720` diff: pre-gating, the field was
  set (`out.king_safety = kscore`) inside `if home_rank` while `add_term` was already inside the module
  check — so when the module was OFF the field could have held a non-zero value while the term was absent.
- Verified empirically (thin-shield FEN `6k1/8/8/8/8/8/6q1/6K1 w - - 0 1`, module off = default):
  BASELINE (pre-gating) `king_safety=0 total=-1113` == OPTIMIZED `king_safety=0 total=-1113`. With the
  module ON, OPTIMIZED shows `king_safety=-11 total=-915` (term added, total changes).
- Conclusion: the `breakdown` path computes king_safety independently (already module-gated), so it was
  already 0 when off before the change. The gating changed ONLY the dead `eval_color` shield/attack-unit
  work on the search hot path. The optimization is fully value-identical across BOTH the search scores
  (bench signature `a5705924fdd4b5d1` + node count) AND the `eval` breakdown output. No behavioral change
  to any output; the +2.83% nps is purely the removal of dead per-leaf work.

## 2026-12-08 18:10 UTC — extended movegen differential fuzz (no-bugs evidence)
- Strengthened the movegen correctness evidence with seeds 4-8 of scripts/fuzz_legal_differential.py
  (40 games each; placement fuzz included). 33,416 positions checked, all with full legal-move-set
  agreement with python-chess (0 mismatches). engine_rejected_valid positions are each justified by
  the documented material bound. Cumulative campaign (seeds 1-8) covers ~60k+ positions. Combined
  with the perft differential (seed 11, 30 games, PASS) and the 303-pair static eval symmetry test,
  the movegen/eval correctness evidence is broad with no verifiable bugs found.

## 2026-12-09 09:20 UTC — bench portability: dedicated 16 MB stack thread (Windows stack overflow)
- The depth-10 `bench` recurses through the root search -> quiescence -> tactical movegen. Windows
  threads default to a 1 MB stack (Linux: 8 MB), which is too small for this recursion. On
  `windows-latest` (CI run 48267069434) the bench aborted mid-run with `stack overflow, aborting`
  (SIGABRT, exit 134) right after `bench [0]`, failing the fail-closed bench step while every other
  OS passed. Reproduced deterministically on Linux via `ulimit -s 1024`.
- Design: rather than shrink the search or special-case Windows, run the bench search on a dedicated
  `std::thread::Builder` thread with an explicit, portable 16 MB stack. This is a pure portability
  fix: the search logic is unchanged, so node counts and the bench signature are byte-identical.
  Verified: signature `a5705924fdd4b5d1`, 27,995,922 nodes, exit 0 under a 1 MB ulimit. Committed
  `bb06c55`; CI green on `24cc1f2`. Generalizable principle: any deep recursion in a CLI bench/tool
  must not depend on the platform default stack size.

## 2026-12-09 12:18 UTC — quiescence in check: full evasion list; two negative optimization results

**Decision (correctness).** In quiescence, a node in check uses the full legal list (`generate_legal`)
instead of the tactical list. Reason: FAILURE_LEDGER 2026-12-09 12:14 UTC. The tactical list cannot
represent a forced evasion, and the stand-pat is disabled in check, so the score is the max over the
list. Restricting the list to captures scores a checked side as if its only options were captures.
Cost: only nodes in check inside quiescence generate the full list. Checks are rare there, and the
bench shows no measurable nps change (see below).

**Negative result 1 — reuse the enemy attack sets for `king_attack` (reverted).** The `king_attack`
term calls `king_attack::danger(pos, color)`, which regenerates the enemy's slider attack sets that
mobility already produced. I moved the pressure into the per-side piece loops (one popcount per
piece), value-identical (bench signature and node count unchanged: 27,995,922). Measured nps:
384,820 vs baseline 386,120 (single run, noise level). No measurable gain, so it was reverted rather
than merged as complexity.

**Negative result 2 — `has_legal_move` for the quiet-only terminal check (reverted).** Off check,
when no tactical move exists, the code generates and filters the full legal list only to decide
between stalemate and stand-pat. `has_legal_move` answers that by stopping at the first legal move.
Clean A/B (2 alternating runs, identical bench config), candidate with and without this change:
nps 390,351 / 388,577 (with) vs 381,809 / 388,525 (baseline, which lacked both changes). Within
noise, so it was reverted. The stalemate/mate/quiet-only regression tests stay in place.

**Where the time goes (ablation diagnostics, not shipped code).** Bench with `FLAWLESS_ABLATE=king_attack`:
402,915 nps (26,943,319 nodes), against 386,120 nps with the term on. Ablating all 12 evaluation
and search terms: 419,752 nps. The evaluator is therefore at most ~9% of per-node time. Eval-only
micro-optimizations cannot deliver a large speed-up. The large levers are in move generation (every
pseudo-legal move is made and checked with `is_attacked` in `generate_legal`, and the search repeats
legality in several places) and in the search loop itself. A pin-aware legal generator is the
recommended next step. It is a larger change and was not started here, because it needs its own
perft/differential evidence (the perft gates and the python-chess differential test are the
prerequisites).

**Verification of the claim that the fix restores the tree.** The depth-10 bench node count is
27,995,922 on the baseline and 28,293,211 with the fix. The value 28,293,211 is the count recorded in
the ENGINE-9 anchor history (DESIGN_LOG and AGENTS_LOG entries of 2026-12-07 and 2026-12-08). The bestmoves of all 12 bench positions are
unchanged (signature identical in every run).

## 2026-12-09 12:38 UTC — legal move generation: non-pinned fast path (measured +14.1% nps, value-identical)

- Before: `generate_legal` made and unmade EVERY pseudo-legal move and tested the king with
  `is_attacked`. That is the dominant cost of every legal-list request in the search and in `perft`'s leaf count.
- Change (`src/movegen.rs`): when the king is not in check, a move by a non-king piece is legal without
  being made, unless (a) the piece is pinned (computed once per call by `pinned_pieces`: enemy sliders
  on lines through the king with exactly one of our pieces between) or (b) it is an en passant
  capture (which can remove two pawns from a rank). Everything else (king moves, pinned pieces, en
  passant, all moves while in check, and a missing king) keeps the original make/unmake test.
- Correctness argument: a non-king piece that is not pinned can only expose the king if it leaves
  a line between the king and an enemy slider, which is exactly the pin definition; in check the
  full test always runs.
- Evidence:
  - Unit tests `legal_fast_path_tests` (3): the fast set equals the make/unmake reference on 14 tricky
    positions (pins on files/ranks/diagonals, pinned piece sliding along its pin, ep discovered check,
    double check, promotions, castling); the pinned mask names exactly the pinned piece; `between_mask`
    edges. Mutation check: disabling pin detection makes the reference test FAIL; removing the ep guard
    makes it FAIL.
  - `perft` depth 4 Kiwipete = 4,085,603 and startpos depth 5 = 4,865,609 (both known values); pos3 d4 = 43,238.
  - python-chess differential `scripts/diftest.py` (60 games, seed 4242): PASSED, 467 positions, 0 mismatches.
  - Bench: signature and node count identical to the previous build (28,293,211 nodes, a5705924fdd4b5d1).
  - Clean A/B, 2 alternating runs each: mean 438,943 vs 384,558 nps (+14.1%); range of the previous build
    389,057-380,058, range of this build 438,522-439,363. Wall time for the 12-position depth-10 bench: 64.4-64.5 s vs 72.7-74.4 s.
- Not done: pin-aware generation for the quiescence-only tactical list, and the has_legal shortcut
  (previously measured as no gain). Next lever: avoid `generate_pseudo_legal` allocation of the full list in quiescence.

## 2026-12-09 12:45 UTC — correction: perft timing claim (supersedes "0.200 s -> 0.094 s")

- The timing "perft 4 Kiwipete 0.200 s -> 0.094 s" in commit 6b4919e and in the 12:37 entry was not backed by a logged measurement. It is retracted.
- Measured on the same sandbox (benches/ab-2026-12-09/perft_kiwipete_ab.txt): base 715b425 0.249-0.261 s; head 346c7c3 0.111-0.115 s; identical 4,085,603 nodes.
- This is a ~2.3x perft speedup from the movegen fast path. Perft does not exercise search, so the search fix has no effect on this number.

## 2026-12-09 (2) — fast-path extension to the quiescence hot path + between table (branch `arena/b1609190-flawlesschess`)

- **Decision.** Extend the legality fast path (already proven for `generate_legal`: a move by a
  non-king, non-pinned piece that is not en passant, while the king is not in check, cannot
  expose the king) to `generate_legal_tactical` (quiescence's dominant generator, 89.8% of bench
  nodes — it still made/unmade every pseudo-tactical move), to `has_legal_move` (quiescence's
  quiet-mate predicate, the repetition-mate check, boundary-claim scans), and to
  `perft`/`perft_divide` (which skip only the post-move king-attack probe; the move is still
  made because the recursion needs the child position). The same session replaces `between_mask`'s
  scalar walk inside `pinned_pieces` (once per generated node) with a lazily built 64x64 table
  produced by the identical walk.
- **Rationale.** Profiling (docs/SEARCH_PROFILE_2026-12-04.md, re-validated in this session:
  instrumented nodes exactly 28,293,211) puts 89.8% of nodes in quiescence, whose per-node work
  is tactical movegen + stand-pat eval + ordering. The pinned-piece rule is the same one perft
  gates have been validating for `generate_legal`; extending it cannot change any generated set
  without failing those gates or the new differential tests.
- **Soundness of the rule (restated).** Removing the mover from `from` can open a slider line
  only when the piece is pinned (that is exactly what `pinned_pieces` computes: one blocker,
  ours, between king and enemy slider). The destination square stays occupied (enemy piece
  replaced by ours for captures; the destination was empty for non-capture promotions), so no
  new line opens there. En passant removes the captured pawn from a third square, so it always
  takes the tested path. King moves always take the tested path. While in check every move takes
  the tested path. A missing king takes the full test, exactly as `generate_legal` does.
- **Identity evidence.** Bench signature `a5705924fdd4b5d1` and 28,293,211 nodes unchanged in
  every run before/after; four perft gates exact; new differential tests (hand-picked pin/EP/
  king-capture/destination-shield FENs; deterministic 24-game random walk with per-node
  tactical + has-legal-move reference checks; exhaustive 64x64 between-table equivalence).
- **Measurement honesty.** Sequential unpinned before/after nps (+12.4%, +4.8%) are recorded in
  the commit messages but are noisy; the authoritative figure is the interleaved taskset-pinned
  10-pair A/B vs the pre-change binary: +3.96% mean nps, 10/10 pairwise wins, value identity in
  all 20 outputs (benches/nps-ab-2026-12-09/).
- **Rejected this session, with evidence.** Internal iterative reduction (fixed-depth nodes
  −48.1%) was implemented behind an ablation switch and measured in a pre-registered 80-game
  screen vs the pinned baseline (PREREGISTRATION.md 2026-12-09, frozen before play): pooled
  53.1% [0.438, 0.625] — INCONCLUSIVE; reverted per the frozen rule. The engine default remains
  the corrected historical engine; the anchor `a5705924fdd4b5d1` / 28,293,211 stands.

## 2026-12-09 (3) — note on the earlier "has_legal shortcut (no gain)" record

- The 12:38 entry records that a standalone `has_legal_move` shortcut previously measured as no
  gain. This session's `9f41c33` implements the same fast-path rule for `has_legal_move` anyway,
  as part of the fast-path family: the rule and its proof (the new differential/polarity tests)
  are shared with the other generators, the code gets simpler to reason about (one rule, four
  users), and the aggregate 10-pair pinned A/B covers it. No standalone strength/efficiency claim
  is made for that piece in isolation.

## 2026-12-09 (4) — quiescence fast-leaf restructure (branch `arena/bd4f1316-flawlesschess`, base `3836743`)

- **Root-cause analysis of the dominant node class.** Quiescence is 89.8% of bench nodes
  (25,439,199 / 28,293,211; profile reproduces the exact count). The default node (not in check,
  no queen-trap layer open, no inherited move list) historically (1) generated its moves BEFORE
  the stand-pat beta cutoff — so every cutoff threw a generation away — and (2) fell back to the
  FULL legal generator whenever the tactical list was empty, purely to distinguish "no captures"
  from "terminal". Both are dead work: the only questions that must be answered first are the
  draw rules, terminality and stand-pat, and each has a cheaper exact answer.
- **The restructured order is provably value-identical on this node class:**
  1. insufficient material / in-tree repetition → `DRAW_SCORE` (unchanged precedence over
     stand-pat; a bare stalemate returns `DRAW_SCORE` from the terminal and draw paths alike,
     so draw-first is order-independent);
  2. `has_legal_move` (early-exit legality probe) answers mate/stalemate exactly;
  3. stand-pat beta cutoff — now zero generation cost;
  4. the tactical generator runs only for nodes that actually search captures; its list is
     exactly the set the historical filter kept in this case (captures + promotions; queen
     flights, quiet threats and quiet mates are all inactive when `quiet_possible == false`).
  `child_flights == flights_left` throughout this path: with budget left, `queen_evasion == 0`
  (else `quiet_possible` would be true), and at budget 0 the historical step is
  `0.saturating_sub(1) == 0` either way. The in-check / queen-layer / inherited-list nodes keep
  the historical pipeline byte-for-byte (their `None` arm even keeps the old full-gen fallback
  as a defensive net, unreachable given the gate).
- **Supporting changes.** The queen-evasion scan (`is_attacked` per own queen) is skipped when
  `flights_left == 0` (all its consumers are budget-gated or inert at 0). `Position::is_repetition`
  early-exits at the second hash match (`repetition_count() >= 1` ≡ `count >= 2` in the window);
  an equivalence assertion is now part of every repetition-window test step.
- **Identity evidence.** Bench signature `a5705924fdd4b5d1` and 28,293,211 nodes in every one of
  20 A/B runs; new `fast_leaf_matches_the_historical_pipeline_on_identical_nodes` scores the same
  nodes through both pipelines (7 fixtures); two draw-precedence tests pin the check order; suite
  401/0.
- **Measurement.** Interleaved taskset-pinned 10-pair A/B vs the frozen baseline binary
  (`3836743`, SHA-256 `7aeb239f…`): **+4.98% mean nps, +5.88% median, 10/10 pairwise wins**
  (min +2.16%, max +6.98%), value identity in all 20 outputs (`benches/nps-ab-2026-12-09-2/`).
  Instrumentation (feature `profile-search`, zero production cost): 62.7% of qsearch nodes take
  the fast path; 71.4% of those (11,380,254 nodes per bench run) now return at stand-pat with no
  generation at all.
- **Why this and not a search-strength change.** The frozen policy of the 2026-12-09 (2) session
  stands: strength candidates must survive a pre-registered match screen; this milestone removes
  provably dead work instead, which cannot change strength by construction (identical tree).

## 2026-12-10 — lazy has_legal_move + mailbox + order-key precompute (branch `arena/3f17ca39-flawlesschess`)

- **Attribution first.** New cumulative wall-clock timers under `profile-search`
  (`prof::timers`: eval / has_legal_move / make+unmake, relaxed atomics, compiled out of the
  production build) measured the baseline hot path directly: make+unmake 22.8% of the
  instrumented run (366,959,319 makes at 66 ns/pair), `has_legal_move` 18.8% (19,793,008 calls
  at 1012 ns/call), eval 11.6% (19,779,394 calls at 625 ns/call). The 1012 ns legality probe
  cost is dominated by materialising the ENTIRE pseudo-legal list before the early-exit filter.
- **Lazy `has_legal_move` (value-identical).** Candidates are probed as they are enumerated
  (pawns → knights → bishops → rooks → queens → king moves → castling) and the probe returns at
  the first legal move; the full pseudo-legal list is never materialised. The legality rule is
  exactly `generate_legal`'s (fast-path predicate + make/unmake for king moves, pinned pieces,
  en passant and in-check nodes; `check_all`/`pinned` computed once per call as before).
  Existence is order-independent, so the enumeration order may differ from the generator's. One
  promotion representative (queen) suffices: all four variants are occupancy-identical before
  and after the move, so both the fast-path predicate and the make/unmake king-attack test give
  the same verdict for every variant. Castling preconditions (copied verbatim from
  `generate_pseudo_legal`) precede the probe — the probe makes the move, so it must only run for
  candidates the full generator would have produced.
- **Position mailbox (value-identical).** `board: [u8; 64]` mirrors the bitboards
  (`NO_PIECE = 255`), maintained exclusively by `add_piece`/`remove_piece` (the only mutation
  paths: FEN setup, make/unmake, castling). `make_move`'s moving-piece and captured-piece
  identification and `piece_on`/`captured_piece` (unmake, move ordering, delta pruning) become
  O(1) lookups. `debug_check_invariants` now verifies the mirror against the bitboards square by
  square; debug builds additionally assert piece-ownership at the identification sites.
- **Ordering (value-identical).** `order_and_score` precomputes the colour-relative tie key per
  move (the insertion sort previously recomputed BOTH keys on every score-tied comparison; quiet
  histories tie heavily at 0, per the profiler's correlation buckets i≥5). Same primary score,
  same tie rule — byte-identical final order. The quiescence enemy-queen square scan is gated on
  `flights_left > 0`: every consumer (`threat_mode`, quiet layers, flight budget) is
  conjunctively inert with no budget left.
- **Identity evidence.** Bench signature `a5705924fdd4b5d1` and 28,293,211 nodes in every one of
  20 A/B runs; perft(5) 4,865,609, perft(6) 119,060,324, Kiwipete perft(4) 4,085,603; the
  existing random-walk differential (24 games × 120 steps, every node) now exercises the lazy
  probe against the make/unmake reference; two new tests pin promotion-only and
  capture-promotion/castling polarity. Suite 403/0.
- **Measurement.** Interleaved taskset-pinned 10-pair A/B vs the frozen baseline binary
  (`f2e2fe0`, SHA-256 `68beb576…`): **+18.50% mean nps, +17.49% median, 10/10 pairwise wins**
  (min +12.99%, max +29.07%), value identity in all 20 outputs (`benches/nps-ab-2026-12-10/`).
  The largest measured single-session speedup of the project so far; eval (11.6% instrumented)
  is untouched and remains the largest known headroom.
- **Why this and not a search-strength change.** The frozen policy stands: strength candidates
  must survive a pre-registered match screen; this milestone removes provably dead work and
  caches provably invariant lookups, which cannot change strength by construction (identical
  tree, identical best moves).

## 2026-12-10 (2) — MOVE_LIST_CAPACITY 512 → 336 and the final A/B (branch `arena/3f17ca39-flawlesschess`)

- **Capacity derivation tightened.** The pseudo-legal move count is maximised over the material
  configurations `from_fen` accepts (≤ 16 pieces/side, promoted ≤ missing pawns): 9 queens +
  2R/2B/2N + king is the mobility-maximal split (243 + 70 + 10 = ≤ 323); trading a queen for a
  promoting pawn (≤ 12 moves) strictly lowers the total, because the promoted queen costs one.
  512 was 54% above the bound; every `MoveList::new()` zero-fills ~7 B/entry on the stack
  (~3.6 KB per list, ≥ 14M lists per bench run — measured 195–250 ns per fresh list when the
  list escapes, which generator callees do). 336 is the smallest provably sufficient capacity;
  `push` keeps the hard overflow assert as the fail-loud guard, and the existing
  maximum-mobility regression test (211 pseudo-legal moves, 9-queen fixture) pins the bound.
  Interim 4-pair pinned probe vs the 512 build: +7.4% mean nps, 4/4 pairwise wins.
- **Final merge-gating A/B** (10 pairs, protocol identical to `benches/nps-ab-2026-12-10/`):
  final tree `04699ec` (all five optimizations) vs frozen `f2e2fe0` = **+28.08% mean nps,
  +28.35% median, 10/10 pairwise wins** (min +25.32%, max +29.51%), value identity in all 20
  runs (`benches/nps-ab-2026-12-10-2/`). Combined with the first 10-pair run on the
  intermediate tree (+18.50%, also 10/10, value identity in all 20), the session holds
  value identity in 40/40 runs.
- The largest measured single-session speedup of the project so far. eval (12.8% instrumented)
  and make/unmake (24.4% instrumented) remain the known headroom; both are documented in
  `benches/nps-ab-2026-12-10/SUMMARY.md` and reserved for future gated work.

## 2026-12-10 (3) — run-table boundary resolved over the runs' own lineage (CI green)

- **Root cause of the PR #22 ubuntu failure (runs 48500045421 / 48500918315), finally proven:**
  the sandbox clone was **shallow** — `git rev-parse --is-shallow-repository` = true, merge base
  `f2e2fe0`'s parents grafted away — while CI's `fetch-depth: 0` clone is full. The old
  tip-rooted `git log --full-history <tip> -- src/` walks are environment-sensitive twice over:
  (a) clone depth — the grafts truncate the ancestry that holds the primary run group's
  introducer `98e5cd9` (2026-11-25, an arena branch the tip does not contain), so the sandbox
  returned None and labelled the row "**no engine change**" while CI's full clone saw the commit
  and labelled it "**last `src/` change**"; (b) ref set / merge shape — the 2026-12-01 flip.
  Every local "fix" (regenerating the table) shipped CI's own answer back to a shallow sandbox,
  which regenerated the shallow answer again — the loop that made the failure look
  un-reproducible. Proof: after `git fetch --unshallow`, the UNCHANGED old tool reproduced CI's
  output byte-for-byte; git version (2.39.5 vs 2.43) was ruled out by the same experiment.
- **Fix (`b9ccd00`).** `boundary_for_tree(tree, seeds)` searches the union of the primary
  group's own commit lineages — the seeds are the runs' own SHAs, content-addressed, identical
  in every clone — still `--full-history`, with the newest match picked by (committer UNIX
  time, SHA) instead of walk order (committer timezone `+07:00` in `f2e2fe0` sorted wrong
  lexicographically as ISO). `last_src_change()` gets the same deterministic ordering.
  `_ensure_full_history()` refuses to run on a shallow clone — fail loudly instead of silently
  drifting (it caught the sandbox re-shallowing during this session's restore).
- **Verification.** Regenerated block at the branch head is byte-identical to regenerating at
  GitHub's actual PR merge ref (`7ef04b5`) in a separate worktree; `test_run_table.py` 135/135;
  `test_refresh_run_table.py` 32/32 (two new tests: the seed-lineage search with a tip that
  does not contain the introducer; the shallow-clone refusal, via `file://` clone — local-path
  clones ignore `--depth`); all 42 harness suites pass; CI **all four jobs green on `b9ccd00`**.
- **Review finding (CodeRabbit, the only substantive one across all reviewers).** The lazy-probe
  capture-promotion test fixture (`1n4k1/.../K6R`) also allowed the quiet push a7-a8, so
  `has_legal_move` accepted before testing the capture-promotion branch. Replaced with
  `r6k/1P6/8/8/8/8/1r6/K1b5 w - - 0 1` (python-chess-verified: in check from Ra8, legal set is
  exactly bxa8=Q/R/B/N) so the probe must take the branch (`027151e`, test-only). qodo and the
  two Codex reviews were billing/usage-blocked with no findings; copilot was quota-blocked.
- **Treadmill documented.** The banner names the branch's last `src/` change by design, and a
  test-only `src/` touch is still a `src/` change, so `027151e` moved it; regenerated in
  `13cd566`. No hosted quick runs exist on any of these heads (they are not benchmarks); the
  measured candidate and the +28.08% A/B are unchanged (`04699ec` tree).

## 2026-12-10 (5) — per-node search restructure: what the profile actually said

Branch `arena/8916e2f0-flawlesschess`, baseline `b4ca652` (`main` tip). Full record:
`docs/SEARCH_PROFILE_2026-12-10.md` (attribution), `benches/nps-ab-2026-12-10-3/SUMMARY.md`
(measurement). Everything below is value-identical: bench signature `a5705924fdd4b5d1` and
28,293,211 nodes before and after, verified in every A/B run.

- **Instrumentation caveat first.** The `profile-search` timers wrap each call in
  `Instant::now()`, which on this sandbox costs ~200 ns — the same order as the code being
  measured. The timers therefore *overstate* small hot functions (`evaluate` reads 436–492 ns under
  the timer against ~220–320 ns timed externally) and are unusable for per-call cost. Only the
  call counts are used from that tool; per-call costs come from separate pinned microbenchmarks.
  This is recorded because the 2026-12-04 profile's per-call ratios inherit the same bias.
- **The shape of the work per node.** 12.96 make/unmake pairs per node. Of those, 215 M per bench
  run are legality filtering: 147.7 M in the tactical generator's filter and 67.2 M in the
  `has_legal_move` probes. `evaluate` runs 0.70 times per node at ~220–250 ns, i.e. it is the
  largest single per-call cost even though its call count is small.
- **In-check evasions are mostly provably illegal.** Of 149.8 M filtered candidates, 108.6 M are
  under a single check, and 92.5 M of those (85.4%) are non-king moves that neither capture the
  checker nor block it. Those moves cannot pass the test, so making and unmaking them is wasted
  work by construction. `keeps_legal` now drops them before the position is touched.
- **The en-passant exception is the subtle part.** The prefilter tests the destination square, but
  an ep capture removes the captured pawn from the square *beside* the destination — so `f5g6` in
  `4k3/8/8/5Pp1/5K2/8/8/8 w - g6 0 1` resolves a check from the pawn on g5 whose square is not the
  destination. Skipping ep moves would be wrong, so `m.ep` destinations are exempt from the
  prefilter and take the exact post-move test. The first implementation omitted this and the
  depth-10 bench moved by 27 nodes; the value-identity gate caught it. The fixture is now pinned
  with the legal set taken from python-chess 1.11.2.
- **The eval's per-term vector is bookkeeping on the search path.** `eval_color` accumulates a
  12-entry `(mg, eg)` term vector for every piece of every term. Under the shipped identity weights
  each term is multiplied by 1000/1000 and summed, so the vector cannot influence the total; only
  the tuner (`term_vector`) and the CLI (`breakdown`) need it. `search_total` computes the same
  `mg`/`eg` totals without it and falls back to the full breakdown under any non-identity weight
  set. The `ColorEval.track` flag keeps one implementation, so the two paths cannot drift.
- **Geometry that is a function of a square is a table.** `file_mask`, `ahead_ranks_mask` and the
  passed-pawn span are evaluated per pawn per side per node. They are pure functions of
  (colour, square), so they are precomputed once from the same scalar formulas and pinned by
  exhaustive equivalence tests. Notably the doubled-pawn test (`pawns & file_mask & ahead`) is
  **not** redundant with the isolated test: an earlier attempt to drop it changed the
  `pawn_structure_doubled_penalty` fixture from −18 to −8, which is exactly the negative signal
  that fixture exists for; the branch was restored.
- **Measurement honesty.** In the same protocol an eval-only binary measured median +9.96% (6/6)
  over the baseline, while the full tree measured +9.78% over baseline and −1.22% over eval-only
  (2/6). The move-generation changes are therefore shipped as a *work reduction with a correctness
  proof*, not as a demonstrated speedup. The reported +15.49% (median +15.87%, 8/8) for the final tree comes from
  the 8-pair run; both numbers are reported rather than the flattering one alone.

## 2026-12-10 (6) — the evasion prefilter's second home, and a harness that graded itself

Follow-up to (5) on the same branch. Baseline for this step is the (5) tree `e2af65b` — the
immediately preceding run, not `b4ca652` — because (5) had already landed.

- **Same rule, one place.** `has_legal_move` answers the existence question with its own lazy
  enumeration and carried a private `HasLegalCtx` holding only the pin/king/en-passant rule. That
  meant it re-tested 67,230,060 candidates per bench run that both legal generators had already
  been proven to reject without touching the position — the evasion knowledge the prefilter encodes
  was simply absent from the probe. It now shares `keeps_legal`, and `HasLegalCtx` is deleted, so
  there is exactly one statement of the legality rule in the crate. +2.65% nps (8/8 pairs).
- **Double check is the other side of the same coin.** With two independent attackers no single
  capture or block answers both, so only the king can move. The fact is already available from the
  `attackers_to` scan that computes the single-check ray, so it costs one `count_ones` per position
  and rejects every non-king candidate in those nodes. Only 0.3M candidates per run — the honest
  description is a work reduction with a test, not a speedup.
- **The differential harness had a generator bug, not an engine bug.** `fuzz_legal_differential.py`
  built random material and asked python-chess to adjudicate it; roughly 1 in 10 such placements has
  the side *not* to move in check or more material than the pawns allow, which python-chess reports
  as `IMPOSSIBLE_CHECK` / `TOO_MUCH_MATERIAL`. The harness counted the engine's correct answer as a
  mismatch, so its verdict moved with the seed: the pre-branch binary failed the same way on the
  same seeds, which is how the defect was identified as pre-existing rather than caused here. A
  corpus filter (`STATUS_VALID`, after repairing the collided-king placement) makes the fixture set
  mean what the test's name claims. `scripts/test_fuzz_legal_corpus.py` pins both the source guards
  and the end-to-end result, and was verified to FAIL against the old generator.
- **Measurement discipline note.** The first pass of this A/B (`…-4`) produced one negative pair
  (−1.89%) in a pair where *both* arms were the slowest of the run (620k / 636k nps against a ~710k
  median): the machine stalled for both, and within-pair ordering is sequential, so the arm measured
  second eats the drift. The second pass (`…-5`) had no negative pair. Both are reported.

## 2026-12-10 (7) — a test that could not fail, a repair that could not run

CodeRabbit review of PR #23, three findings, all real.

- **The passer test was vacuous.** It claimed to prove `passed_pawn_bits` over all 2^16 (own,
  enemy) placements, but it placed both sets on the *same ranks*: for a friendly pawn on its own
  rank, no enemy pawn can be "ahead" of it, so every span was enemy-free by construction and the
  expected value was always "all friendly pawns". The test would have passed for any implementation
  that returned its input. Repaired by moving the enemy set ahead of the friendly one (rank 4 for
  White, rank 0 for Black), and the fixture now asserts that at least one placement puts an enemy
  pawn ahead, so the exhaustive loop cannot silently become vacuous again. Verified by mutation:
  replacing the span test with "return every friendly pawn" now fails two tests.
  This is the second time this branch has caught a test that measured nothing (the first was the
  ep-only evasion fixture, which does not exist in the natural corpus) — both were caught by asking
  what the failure would look like, not by reading the assertion.
- **The generator's repair was unreachable and wrong.** The earlier fix filtered `STATUS_VALID`
  first and then had a `board.turn = not board.turn` branch "repairing" an idle king in check. The
  filter had already removed exactly those positions, so the branch was dead; and had it been
  reachable it would have turned a legal in-check position into an illegal one (the reviewer's
  `k3r3/8/8/8/8/8/8/4K3 w` example is valid, and flipping it is not). Deleted. `STATUS_VALID` is
  the only rule, which is also what makes `oracle_invalid=0` achievable.
- **The self-test validated a copy.** `test_fuzz_legal_corpus.py` reproduced the generator in its own
  file, so it asserted things about a transcription. The harness now supports `--dump-corpus` (the
  same generation path, printing the FENs it would send, then exiting) and the suite validates the
  emitted corpus line by line, including one `--dump-corpus` run per check. Both the static guards
  and the emitted corpus are checked, so neither a source edit nor a behaviour change can slip past.

## 2026-12-11 — mate-gate prefilter + space rank table (value-identical hot-path work)

**Goal.** After the 2026-12-10 per-node restructure, `make_move`/`unmake_move` (20.4%) and eval
(21.1%) were the top costs. Two value-identical rewrites attack the dominant make site and the
dominant eval sub-term.

**`quiet_move_gives_check` mate-gate prefilter (search.rs).** `quiet_move_delivers_mate` made and
unmade every legal quiet move to test whether the move delivers mate, and that one site was 59% of
all `make_move` calls (125.2M of 211.98M per bench run). The prefilter relocates the moved piece in
a *virtual* occupancy (`occ = (occ_all & !from) | to`) and runs the same attack scan
`Position::is_attacked` uses (pawn/knight/king/bishop/rook-queen tables). A quiet move that gives no
check cannot deliver mate, so it is rejected before the make/unmake. The scan handles king-move
*discovered* checks correctly: the king is not special-cased out of the slider ray scan, so a slider
whose ray to the king passed through the vacated `from` square now sees the king. Value identity is
exact (same bestmove + score at fixed depth); the pin test
`quiet_move_gives_check_matches_make_unmake_reference` covers king-discovered rook and bishop checks,
startpos, rook+king, en-passant and knight-check positions. Result: make calls 211.98M → 90.58M
(−57%); the `quiet_move_delivers_mate` site 125.2M → 3.8M; make+unmake 20.4% → 12.7%.

**Space rank table (eval.rs).** The fused mobility/space block walked each attacked square through an
`lsb` loop to accumulate `SPACE_WEIGHT`, which dominated the block on dense slider attack sets (a
queen's ~27 attacked squares walked one at a time, twice — once for mg, once for eg half). A
per-rank 256-entry lookup table (`sum[r][mask]` and `half[r][mask]`, the latter the sum of per-square
`w/2`) replaces the loop; integer addition is associative, so the reordered sum is exactly the same.
The table is served to both colours by absolute square, which is correct only because `SPACE_WEIGHT`
is vertically symmetric — that invariant is pinned at compile time (`_SPACE_WEIGHT_VERTICAL_SYMMETRY`)
and re-checked by `space_rank_table_matches_weight_reference` at runtime. Eval 21.1% → 17.9%.

**Rejected / not taken.** (1) Skipping `& !own_occ` in the mobility popcount for sliders — rejected:
the magic-bitboard attack set *includes* the first blocker (own or enemy), so the mask is load-bearing
and removing it would change mobility. (2) Geometric pre-filters in `king_attack::danger` for distant
knights/pawns — rejected: the expensive part is slider magic-bitboard generation, which cannot be
geometrically pre-filtered (blockers matter), so the pre-filter would save only the cheap
table-lookup attacks. (3) Further move-ordering additions — the ordering already carries TT, SEE-
banded captures, capture/continuation/butterfly history, killers, counters and progress; no clean
value-identical addition was identified. The eval's remaining terms are O(pieces) bitboard scans at
their floor.

## 2026-12-11 — KING_ZONE_MASKS + SEE empty-slider skip (branch arena/eeb142c3-flawlesschess)

### Decision: precompute the king_safety zone mask as a [u64;64] table
The `king_safety` term built its 3x3 attack-zone mask with a 9-iteration nested `df`/`dr` loop on
every eval leaf (2x per leaf, ~40M builds per bench run). The mask is a pure function of the king's
square, so all 64 are precomputed at compile time with the same const-fn table style already used for
the sphere and space tables (`build_king_zone_masks`). The loop becomes `KING_ZONE_MASKS[king_sq]`.
The mask is the identical set of squares, so the term is value-identical. Verified: bench signature
`a5705924fdd4b5d1` / 28,293,211 unchanged; cumulative A/B vs the frozen `dc3fee40` baseline +13.95%
mean nps, 8/8 wins (`benches/nps-ab-2026-12-11-kingzone/`).

### Decision: SEE empty-slider skip (value-identical, benchmark-neutral)
`see_least_attacker` computes bishop and rook attack sets via magic tables every call. When the side
has no diagonal/orthogonal sliders (endgame positions), the `& piece_set` is zero, so the lookup can
be skipped. The common case (middlegame with sliders) always takes the lookup; the only added cost is
two well-predicted branches. Value-identical (signature unchanged, 412/0 tests, 40/0 search-diff).
Isolated A/B vs the pre-SEE commit: mean +1.0%, median +0.1%, within noise — the benchmark positions
all have sliders, so the skip path is rarely exercised. Kept because it is value-identical and
theoretically correct for endgames; no speed claim made for the middlegame benchmark.

### Decision: clippy needless_range_loop fix in move ordering
The pre-existing `for i in 0..moves.len` indexing `keys[i]`/`moves.*[i]` was flagged by local
clippy 1.99.0 (CI's pinned 1.100.1 does not flag it). Refactored to
`moves.moves.iter().copied().enumerate().take(moves.len)` — same order, same keys, value-identical.
`cargo clippy --all-targets` is now clean on both toolchains.

### Rejected alternatives (recorded, not pursued)
- Geometric pre-filters in `king_attack::danger` for distant knights/pawns: the expensive part is
  slider magic-bitboard generation, which cannot be geometrically pre-filtered (blockers matter).
- Further eval term fusion: mobility/space/pawn/positional are already O(pieces) bitboard scans on
  magic tables; the remaining "other" bucket is dominated by profiling-timer overhead and the
  two-call `eval_color_mode` structure, neither of which is cleanly reducible without risk.

### Decision: `selfcheck` audits the shipped artifact, not just the test harness

`tests/correctness.rs` proves eval colour symmetry and the legality differential, but it needs the
Rust harness, the fixture file and (for the fixture's provenance) python-chess. `flawless
selfcheck` re-derives three of those verdicts from data compiled into the binary — the 302 mirror
pairs of `tests/data/eval_symmetry_fens.tsv`, four literal classical perft counts, and a
`generate_legal` vs filter-`generate_pseudo_legal`-with-make/unmake differential on all 302
positions. CI runs it fail-closed next to the bench, so the released artifact is audited by the
same binary that is uploaded.

### Decision: `hashfull` samples the first 1000 entries, current generation only

Full-table occupancy would be a megabyte-scale scan inside the iterative-deepening report. The
conventional 1000-entry sample is what GUIs expect. Because this table ages by generation
(`new_search`) and clears on wrap, an entry counts only when its bound is real AND its generation
is current: stale entries are precisely the slots the replacement scheme overwrites first, so
counting them would overstate saturation. The sample is capped at the table length (a table under
1000 entries reports its own occupancy) and an empty table returns 0.


## 2026-12-13 — `go mate N`, PGN reader, FEN en-passant field, runaway-qsearch finding

### `go mate N`: the stop condition and its soundness

`go mate N` asks for a forced mate in at most `N` moves. The search reports a positive mate score
`MATE_SCORE - 2d + 1` for a mate in `d` moves, so `d <= N` is exactly
`score >= MATE_SCORE - (2N - 1)`. The early stop is applied only for `multi_pv == 1` and
`!infinite`: a MultiPV search must fill every line, and an `infinite`/`ponder` search is held for
an external signal. `N` is clamped by the parser to `1..=MAX_PLY` (128) — a longer mate cannot be
represented by the ply-relative mate scores — so `2N - 1` cannot overflow. A negative score means
the opponent mates us and never satisfies the test. The book shortcut and the bare-`go`
auto-infinite rule both exclude `mate_in`, so `go mate N` always searches.

### PGN reader: replay with the engine's own movegen

`parse_games` splits a file into games on blank-line-separated header/movetext blocks, parses
`[Key "Value"]` headers (with escaped quotes), and tokenizes the movetext. Comments (`;` to
end-of-line, `{...}` incl. nested), variations (`(...)` incl. nested), NAGs (`$n`), move numbers,
results and `0-0`/`0-0-0` are stripped. `replay` then plays the main line on a `Position` using
`normalize_san`/`san_base` and the engine's legal-move list, so an illegal or ambiguous SAN is an
error naming the token and the FEN. No external crate; the reader is `std`-only.

### FEN en-passant: one rule for the hash and the string

`Position::ep_included` already implements the FIDE "same position" rule for the Zobrist key
(`hash_ep` returns `None` unless a legal en-passant capture exists). `to_fen` now uses the same
predicate, so the engine's FEN, its hash and its repetition semantics agree. The old behaviour
wrote the target after any double push, advertising a capture the position did not have.

### Finding: the queen-flight quiescence layers are unbounded in breadth

The quiet-reply queen-trap layers (`queen_flight_mode`, `threat_mode`, `quiet_mates`) keep quiet
moves in quiescence so a queen-trap line is visible at the leaf. Their depth is bounded by
`QUEEN_FLIGHT_BUDGET`, but their **branching** is not: a node with an attacked queen keeps every
move from that queen square (up to ~27) plus every quiet move that attacks an enemy queen. In a
dense queen-rich position with a cornered king, checks beget checks and the tree grows
geometrically. Measured on `4NQ2/NP3n1P/1NP2q1b/Qq1rp1N1/r2b2k1/1p3p2/6N1/bK6 b q - 0 1`:
`go depth 1` exceeds 300 s / >500M nodes; the quiescence ply histogram peaks at plies 15–21 and
still has nodes at ply 38. Disabling `queen_flight_mode` fixes it (0.06 s) but cuts the depth-10
bench from 49,989,600 to 15,687,551 nodes; a ply cap of 16 gives 46 s at 36,199,424 nodes. Both are
strength changes, so the finding is recorded rather than changed. A future fix must bound the
branching (e.g. keep only the attacked queen's safe flights plus a bounded number of threats) and
carry its own bench-identity/A-B evidence.

## 2026-12-13 — per-entry quiet-layer budget (branch `arena/4200f794-flawlesschess`)

**Problem (F-2026-12-13-a).** The quiescence quiet layers are individually bounded
(`QUEEN_FLIGHT_BUDGET` = 2 consumes only on flight/threat moves; captures and in-check
evasions pass the budget through unchanged), so the budget bounds each PATH but not the
TREE: in a queen-rich position the layers re-open at every queen-attacked node reached
through a non-consuming move and the tree grows geometrically. Measured: one entry of the
finding FEN visited 2,668,443 quiet-layer nodes; `go depth 1` never answered within 60 s.

**Design choice.** Bound the NUMBER of quiet-layer nodes per quiescence entry with a shared
counter on the `Searcher` (`quiet_used`, reset at each main-search → quiescence entry,
`quiet_used_max` monotone for tests), gated at `QUIET_LAYER_BUDGET` = 65,536. Three
rejected alternatives, with reasons:
- *passed-down remaining budget*: only bounds each root-to-leaf path; sibling subtrees each
  receive the full remainder, so the total is still geometric (the bug itself);
- *quiet-layer ply cap*: the OPEN entry measured caps 12..32 — every cap that tamed the
  pathology also moved the bench (cap 32: bench 49,987,695 ≠ 49,989,600), i.e. a strength
  change with no value-identity evidence;
- *safe-flight-only branching bound* (the OPEN entry's recommendation): semantically
  attractive but unmeasured against the bench; the budget achieves the robustness goal with
  exact value identity first, and can be layered later if profiling shows real games
  approach the cap.

**Why 65,536.** Measured envelope before choosing: bench global per-entry maximum 22,301
(Kiwipete depth 10; startpos 824; the other ten positions ≤ 19,708). 65,536 = 2.94× that
maximum — large enough that the deterministic bench can never reach it (verified: signature
`3bf8b925538adbe2` AND 49,989,600 nodes byte-identical), small enough to cap the pathology
(54 root entries × ≤65,536 quiet nodes + capture tails ⇒ 9.57 M nodes total, 8.4 s).
`tests/quiescence_budget.rs` pins the exact per-entry maxima, so any future quiet-layer
growth fails loudly before the headroom erodes.

**Fallback semantics.** Past the cap a entry behaves exactly like pre-ENGINE-5
capture-only quiescence (stand-pat returns, tactical generator, no quiet keeps). That is a
deliberate, documented strength trade for pathological trees only; normal search is
unaffected because it never reaches the cap.

## 2026-12-13 — `go perft`, external book file, UCI option compliance (same branch)

- **`go perft <depth>`**: routed by an early `args.contains("perft")` in `cmd_go` so ANY
  mixed or malformed perft request fails closed (`bestmove 0000`) instead of falling through
  to a search — the same fail-closed rule PR #28 established, re-derived here on current
  `main`. The divide runs on a position clone; the protocol thread is blocked for the
  duration, hence the 64 M visit cap (measured 2.9 M interior visits/s on the reference
  sandbox ⇒ ~22 s worst case; startpos perft 6 needs 5.1 M visits, Kiwipete perft 5 needs
  4.2 M; deeper exact divides stay available through the uncapped CLI `divide`).
  `perft_budgeted` mirrors `perft` node-for-node plus one budget check, so unlimited-budget
  results are identical by construction (unit-pinned against `perft` and `perft_divide`).
- **`Book File`**: FEN-keyed text format rather than Polyglot — Polyglot's Zobrist constants
  are entangled with third-party licensing (python-chess is GPL and may not be copied into
  this Apache-2.0 crate), and the FEN form reuses the engine's own `from_fen`/`hash` with no
  new constant tables. Strict load: the file is all-or-nothing and the previous book stays
  active on rejection, so a path typo can never leave a GUI with no book.
- **`Clear Hash` / `Ponder`**: pure spec compliance. Clear Hash joins the running search
  first (mirroring a Hash resize, which already does `stop_and_join`); Ponder is
  acknowledged but not enforced because the GUI already decides when to send `go ponder`.

## 2026-12-14 — Standard UCI book and clock options (follow-up candidate)

- **Audit findings and root causes.** UCI advertised the engine's book toggle only as the
  non-standard `Book` name, so GUIs/scripts expecting the conventional `OwnBook` option could not
  discover or control it. Clock budgeting had no configurable reserve for GUI/network latency,
  which can consume the time planned for search even though the existing planner only accounts for
  engine think time.
- **`OwnBook` compatibility.** Advertise `OwnBook` as the canonical UCI check option and keep
  `Book` accepted as a setter alias for existing clients. Both names mutate the same book-enabled
  state; default remains true, preserving the previous behavior.
- **`Move Overhead`.** Add a bounded 0–5000 ms option, default 0. Reserve it with saturating
  subtraction from only the side-to-move engine clock before normal clock planning. Explicit
  `movetime` stays exact. Snapshot the overhead alongside the original `go` clock fields so a
  `ponderhit` cannot pick up a later option value or double-subtract the reserve.
- **Regression coverage.** Unit tests pin zero-value clock-plan identity, white/black clock choice,
  saturation, bounds/rejection retention, explicit-movetime behavior, and the `ponderhit` snapshot.
  Real-process UCI tests verify the advertised option, invalid-value diagnostics, and
  `OwnBook` disable/re-enable; existing `Book=false` coverage pins the compatibility alias.
- **Baseline.** Before source edits, the exact `efb5dfb4b0bc4ceba0103767fe71f090eca9f6d6` / tree
  `15f090bdf49cc5527dcddef07a337545b6bb0362` release binary (SHA-256
  `6ad8809640e65bcebfbf281275d187d9a0ffe75aacd0f3667f1ee31ac92e1b36`) was run five times pinned
  to CPU 0. Signature and 49,989,600 nodes matched every time; mean 966,783 NPS. Raw data and exact
  configuration are in `benches/nps-ab-2026-12-14-followup-baseline/`.
- **Validation checkpoint (2026-12-14 UTC).** Format check, default/all-feature release Clippy,
  focused UCI tests, and full release + debug `cargo test --locked --no-fail-fast` all pass. The
  candidate's exact-head final gate and post-change pinned A/B are still pending; no performance or
  strength claim is made. Existing canonical rating evidence is incomplete and unrelated to these
  UCI settings.

## 2026-12-14 — UCI follow-up pinned A/B result (source `a5bfd282`)

- Compared the frozen `efb5dfb4b0bc4ceba0103767fe71f090eca9f6d6` release binary
  (SHA-256 `6ad8809640e65bcebfbf281275d187d9a0ffe75aacd0f3667f1ee31ac92e1b36`) against the
  candidate source `a5bfd28202f562c90cd586e3aed414529e10c836` release binary (SHA-256
  `c8d1ce9dd7f6356c7abb6e2ad4785f55b2a35b707ebba6520574462f34d92099`). Five taskset-pinned
  pairs alternated execution order, Rust 1.100.1, 12 positions/d10/one thread/16 MiB TT.
- Every run matched signature `3bf8b925538adbe2` and 49,989,600 nodes. Baseline mean 976,447 NPS,
  median 966,468; candidate mean 968,441, median 975,628. Ratio of means −0.82%, median ratio
  +0.95%, candidate wins 2/5. This is **inconclusive / no demonstrated throughput change**; no
  performance-regression, speedup, strength, or Elo claim is supported by five noisy samples.
- Raw stdout and TSV: `benches/nps-ab-2026-12-14-followup-candidate/README.md`. Full exact pre-change
  reference: `benches/nps-ab-2026-12-14-followup-baseline/`.
- Comprehensive exact-head local gate, hosted CI, and CodeRabbit review are still pending at this
  point; the previous PR checks do not validate this candidate.

## 2026-12-15 — PGN text move numbering follows the FEN start position

The PGN text formatter must not infer move number or side-to-move from the index of the SAN token:
that assumes a standard initial position and mislabels games that begin from a custom FEN. The
renderer now starts from the parsed FEN (or standard start position), emits `N...` for an initial
Black move, emits `N.` for White, and advances the fullmove counter after Black. FEN fullmove zero
is rejected because the counter is one-based. Regression coverage pins both sides at move 42,
a subsequent Black-to-move line, and the zero boundary. This only changes PGN presentation/FEN
input validation; no search behavior or strength claim is involved.
