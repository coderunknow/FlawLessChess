# MERGE_READINESS — PR #33 status and historical gate ledger

> **Fresh audit follow-up (2026-12-15 UTC; source commit `811e8465700a05c6063d60331162257025f066a1`):**
> PGN text move-numbering from custom FENs was found and fixed; zero FEN fullmove is now rejected.
> Focused PGN tests and the generated quick-run table's 135-check suite pass. The exact-head gate on
> `e5445c2` returned `FAILS=1` only because the FEN fuzz oracle disagreed with the intentional
> one-based FEN rule; the oracle correction was validated by a clean exact-head gate on `1b7bbd5`
> (`FAILS=0`). Hosted checks on `1b7bbd5` passed except `windows-latest`, where a protocol regression
> asserted wall time (50 ms) and observed 284.1 µs after the ponder hit. CodeRabbit's review of `997805d`
> found the first node-count replacement used a stale progress sample and could false-pass; that finding
> was fixed with deterministic search/UCI tests, replied to, and resolved. Hosted run `49507910105` on
> `a7182a9` then failed only the generated STATUS quick-run table check on both Ubuntu and Windows:
> the source-change attribution still said `811e846`. The table has now been refreshed to `a7182a9`,
> and its 135-check suite passes. The local gate on `a7182a9` was stopped before completion; a clean
> exact-head gate, hosted checks, and fresh review on the post-refresh commit remain pending. PR #33
> remains the sole existing PR, OPEN/DRAFT/MERGEABLE. V1 rating gate remains **NOT
> PASSED**; do not merge while registered evidence is incomplete. See `STATUS.md`, `AGENTS_LOG.md`, and
> `docs/audit/2026-12-15-pgn-text-move-numbering.md` for the audit trail.
>
> **Previous completed audit checkpoint (2026-12-15 UTC; PR head `29e1f133f70fd5756edfad08dc290bd2413b7db3`):**
> PR #33 was open/draft and mergeable on `arena/957159a7-flawlesschess`; its benchmarked source head
> was `e85a122a635520d5232f282404d2fa3552a42bd9`. The audit commit added documentation/evidence only.
> The exact-head consolidated local final gate completed with `FAILS=0` and a clean end check; all
> hosted checks passed, and CodeRabbit completed with zero annotations. The fresh baseline and
> five-pair A/B evidence are recorded in `benches/nps-ab-2026-12-15-mission-{baseline,ab}/`. The
> strict V1 rating gate remains **NOT PASSED**: Batch A/topple-0.2.1 shard 5 and Batch B/akimbo-0.1.1
> confirmatory evidence are missing, and prospective power is blocked. Do not merge while required
> evidence is incomplete. Historical PR-specific checklists below are not the current candidate's
> detailed gate report; see `STATUS.md`, `AGENTS_LOG.md`, and PR #33 for the latest audit state.

Policy (mission §7): an item is checked ONLY with verifiable evidence. Unmet items stay
unchecked; the mission stays `ACTIVE / INCOMPLETE` until every applicable item is verified.
Never merge/tag/release without explicit user authorization (§9).

Current PR head: query PR #33 with `gh pr view 33 --json headRefOid`.

## PR #15 — `arena/a3e3704b-flawlesschess` (perf: quiesce tactical-movegen + king_safety gating + sphere_mask table)

- **Primary performance win — quiescence tactical-movegen (value-identical, +28.73% mean nps).**
  Quiescence previously called the full `generate_legal` move generator (all pseudo-legal moves, each
  legally filtered via make/unmake) at every recursive quiesce node, even though quiescence only needs
  captures and promotions. A new tactical move generator (`generate_pseudo_tactical` /
  `generate_legal_tactical` in `src/movegen.rs`) produces exactly captures (incl. en passant) and
  non-capture promotions, in the same per-piece order as `generate_pseudo_legal`, so the
  legality-filtered set is **set-identical** to filtering the full legal list by
  `is_capture || promo != NONE` (verified by a direct set-equivalence differential over 12 positions:
  0 mismatches). `quiesce_core` computes the queen-evasion/threat preconditions (pure geometry, no
  movegen) before movegen and selects the tactical generator by default, falling back to full
  `generate_legal` only when the tactical list is empty (exact mate/stalemate detection) and when a
  queen-flight/threat quiet layer is active (needs quiet moves). **Clean CPU-pinned interleaved A/B,
  6 runs each** (`taskset`-pinned, 1 thread, depth 10): baseline mean 296,405 nps → optimized mean
  381,530 nps (**mean +28.73%, median +28.67%, 6/6 runs positive**, range +27.23% to +30.69%).
  Value-identity intact in every run: bench signature `a5705924fdd4b5d1` unchanged, depth-14
  `score`/`bestmove` match the baseline exactly on 5 varied FENs. Evidence:
  `benches/evidence/quiesce-tactical-movegen-ab-2026-12-08.md`.
- [x] Value-identity proven — depth-10 bench signature `a5705924fdd4b5d1` **unchanged** in every A/B
      run (frozen baseline `c10379d…`); depth-14 `score`/`bestmove` match the baseline exactly on 5
      varied FENs. The startpos depth-10 node count is intentionally lower (575,914 vs 578,884) because
      fewer moves are generated at quiesce leaves; the bestmove and all search values are unchanged.
      Release binary is byte-identical to the benched optimized binary, so the CI signature anchor is intact.
- [x] Measurable improvement with reliable evidence — **quiesce tactical-movegen: +28.73% mean nps**
      (6-run pinned interleaved A/B, all 6 positive, all value-identical). **king_safety gating:
      +2.83% mean** (7-run pinned A/B, all 7 positive). Both proven under identical conditions
      (`taskset`-pinned, 1 thread, depth 10). An earlier 3-run A/B for king_safety (+2.81%) was
      superseded: its run 1 was contaminated by concurrent CPU load and discarded. Root causes:
      (1) quiescence generated and legally filtered all quiet moves it never searched; (2)
      `ColorEval::king_safety` is written but never read — the value reaches the total solely through
      `add_term` → `terms[T_KING_SAFETY]`, so the shield + magic-bitboard lookups were dead work with
      the module OFF (the default). Evidence:
      `benches/evidence/quiesce-tactical-movegen-ab-2026-12-08.md`,
      `benches/evidence/king-safety-gating-ab-2026-12-08.md`.
- [x] Regression tests added — the tactical generator is covered by the movegen/perft fuzz
      differentials (seeds 1-8 PASS) and the depth-10 bestmove anchor (updated to the new verified
      startpos node count 575,914 with an explanatory comment). `eval::king_safety_term_is_gated_on_its_module`,
      `eval::king_safety_is_zero_for_an_uncastled_king_even_when_module_on`,
      `king_attack::sphere_mask_table_matches_the_reference_loop_for_every_square` (exhaustive 64-square
      check), `tests/depth10_bestmove_anchor.rs` (depth-10 bestmove + node-count anchor for a fast subset
      of the fixed bench positions — startpos `b1c3`/575,914 nodes, `K6k` `a1b1`/40, Q-mate `b1b8`/67 —
      replicating `cmd_bench`'s exact setup), and `correctness::searched_principal_variation_is_fully_legal`
      (walks the full searched PV, asserting each PV move is legal in its parent position).

- [x] Value-identity proven — depth-10 bench signature `a5705924fdd4b5d1` and nodes_total 28,293,211
      **unchanged** in every A/B run (frozen baseline `ce210ec4…` vs optimized `495a9054…`); release
      binary is byte-identical to the benched optimized binary, so the CI signature anchor is intact.
- [x] Measurable improvement with reliable evidence — **clean CPU-pinned interleaved A/B**, `taskset`
      pinned to one core, 1 thread, depth 10, identical node count/signature every run. Two independent
      studies agree: a 7-run A/B (baseline mean 288,218 / median 286,170 → optimized mean 296,367 /
      median 296,743; **mean +2.83%, median +3.69%, all 7 runs positive**) and a 10-run confirmation
      re-run on a restored sandbox (baseline mean 307,470 / median 306,978 → optimized mean 316,526 /
      median 315,650; **mean +2.95%, median +2.82%, 9/10 runs positive**, one within-noise outlier at
      -1.29%). Both converge on ~+3% mean nps with value-identity intact in every run. An earlier 3-run
      A/B (+2.81%) was superseded: its run 1 was contaminated by concurrent `cargo test` stealing CPU and
      is discarded. Root cause documented: `ColorEval::king_safety` is written but never read; the value
      reaches the total solely through `add_term` → `terms[T_KING_SAFETY]`, so the shield + magic-bitboard
      attack-unit lookups were dead work with the module OFF (the default). Evidence:
      `benches/evidence/king-safety-gating-ab-2026-12-08.md`.
- [x] Regression tests added — `eval::king_safety_term_is_gated_on_its_module` (term exactly zero + total =
      active-term sum when OFF; present/wired when ON),
      `eval::king_safety_is_zero_for_an_uncastled_king_even_when_module_on` (home-rank edge case),
      `king_attack::sphere_mask_table_matches_the_reference_loop_for_every_square` (exhaustive 64-square check),
      and `tests/depth10_bestmove_anchor.rs` — a **depth-10 bestmove + node-count anchor** for a fast subset
      of the fixed bench positions (startpos `b1c3`/578,884 nodes, `K6k` `a1b1`/40, Q-mate `b1b8`/67),
      replicating `cmd_bench`'s exact setup, so any search/eval regression that changes a depth-10 bestmove
      fails the ordinary `cargo test` suite (the full-signature anchor otherwise runs only in `anchor-verify`);
      and `correctness::searched_principal_variation_is_fully_legal` — walks the full searched PV,
      asserting each PV move is legal in its parent position (a hard, non-flaky invariant catching
      make/unmake or PV-reconstruction bugs where the root bestmove is legal but a deeper PV move is not).
- [x] `cargo fmt --check`, `cargo clippy --all-targets --all-features -D warnings`, `cargo test --release`
      (363/0), `--features profile-search` build — all green on the PR head.
- [x] Hosted CI green on the final head SHA `24cc1f2` (runs 861 main + 798 anchor-verify): ubuntu-latest,
      windows-latest, msrv (rust 1.80) and windows x64 release artifact all **SUCCESS**; `anchor-verify`
      Deliberate-verify gate **SUCCESS** (bench signature `a5705924fdd4b5d1` anchor preserved — value-identity
      verified by CI). A Windows-only `Bench` failure (run 48267069434, head `5552fba`) — the depth-10 search
      overflowed Windows' 1 MB default thread stack (reproduced on Linux via `ulimit -s 1024`: SIGABRT, exit
      134) — was fixed by running the bench search on a dedicated 16 MB-stack thread (`bb06c55`), value-identical
      (sig `a5705924fdd4b5d1`, 27,995,922 nodes, exit 0 under 1 MB). The depth-10 anchor test and the
      PV-legality test run inside the ordinary `cargo test` step on both OSes.
      The depth-10 anchor test and the PV-legality test run inside the ordinary `cargo test` step on both OSes.
      A pre-existing, environment-only `test_run_table.py` failure (the generated quick-run table drifted from
      the fixture; it also needs full history, which CI's `fetch-depth: 0` provides) was fixed by regenerating
      the table with `scripts/refresh_run_table.py --write` against the full clone; all 42 Python-harness suites
      then pass. The `98e5cd9` engine-change-boundary label is history-depth dependent — the table now matches
      the full-history computation CI performs.
- [x] CodeRabbit review — **COMPLETED and PASSED** (check `pass`, 4m22s, 2026-12-08 19:18 UTC). CodeRabbit
      returned **no actionable comments** ("No actionable comments were generated in the recent review")
      and rated the change **Merge Risk: Minimal** (up to `3d1ff84`). No inline findings; nothing to fix.
      The earlier `qodo:billing-blocked` block (Qodo trial ended) resolved itself; the review completed via
      usage-based billing. Requirement satisfied.

## Correctness & reliability

- [x] Project correctness and reliability audit complete — engine audit pass recorded in
      DESIGN_LOG.md (2026-11-14 adversarial review entry + TT clock-unsafety verification);
      differential perft 76,240 positions 0 mismatches (BENCHMARKING.md / AGENTS_LOG.md);
      full Rust suite 35/35, match.py 104/104, rating_estimator 65/65 at `2e46fc9`
      (evidence-push regression 10/10; ENGINE-1 clock regression included; bench signature
      unchanged fc907eba40b7869f).
- [x] Critical/major findings fixed or technically dispositioned — CodeRabbit review 5903125228
      (13 findings) dispositioned in AGENTS_LOG.md; TT halfmove-clock finding verified FIXED in
      src/tt.rs (clock-safe flag + probe suppression + regression test
      `clock_unsafe_entries_suppress_score_but_keep_move`).
- [x] Regression tests added for repaired defects — TT clock test (src/tt.rs), clock smoke
      (tests/clock_smoke.rs), shard partition + e2e manifest (scripts/test_match.py),
      estimator degenerate-Σ_m + covariances (scripts/test_rating_estimator.py).
- [ ] Full CI matrix green on the exact FINAL head SHA — new sample, recovery and SEE tests have not yet run on the implementation commit; final-head CI remains pending.
- [ ] No known unresolved correctness or security blockers — the earlier audit findings remain dispositioned, but the new SEE ordering candidate and RATING-100 workflow/recovery code still require hosted CI and exact-head review. Prior 5 review findings remain dispositioned; all 5 previously-open PR review
      threads verified against current code, replied with evidence and resolved 2026-11-14:
      covariance-between-anchors = valid/fixed (§9.6–8 + joint-cluster-bootstrap GLS estimator,
      46/46), match.py Windows pipe reader = valid/fixed (reader-thread + Event, no select on
      pipes), search.rs TT halfmove = valid/fixed (src/tt.rs clock-safe flag + probe suppression
      + regression test), uci.rs:433 hold/output race = invalid as described (worker
      hold-check+send and ponderhit clear+try_recv share one flush mutex; proven by analysis and
      locked in by new jittered stress regression
      `ponderhit_or_stop_racing_search_end_emits_exactly_one_bestmove`, 30 trials), uci_smoke
      wait robustness = valid/fixed (post-exit `drain_reader` through channel disconnection +
      full-line panic-marker scan in both tests).

## Rating methodology (docs/RATING_PROTOCOL.md §9)

- [x] Rating methodology fully implemented and independently tested — scripts/rating_estimator.py
      (65/65 re-run locally 2026-11-16) + scripts/aggregate_shards.py + match.py harness v2 (104/104).
- [x] Official anchor provenance verified — CCRL 40/15 list 2026-11-13 captured with HTTP 200,
      3,912,738 bytes, SHA-256 ce365c55b2869502de6addeada4c261d3bd2f50a5a9aef484db9f571aabe15f0;
      uncertainty convention = 95% CI (list text); record in benches/anchor-research-20261114.md.
- [x] ≥3 exact-version anchor binaries rebuilt and hash-verified on hosted runners — 6/6 anchors
      in anchor-verify.yml run 43597866181 (image ubuntu24 20261111.370.1, gcc 13.3.0):
      Wowl 1.3.7, Topple 0.1.1, Topple 0.2.1, akimbo 0.1.1, WyldChess 1.2, WyldChess 1.1.
- [x] Real `benches/anchor-pool.json` frozen and verified — 6 anchors, span 1849–2474, all
      runner SHA-256 + source SHA-256 + licenses + ci95 conventions; passes match.py
      fail-closed schema validation; exclusions recorded with reasons in the pool file.
- [x] SF10 hardware calibration complete — SF10 (official sf_10) bench on ubuntu-24.04 runner:
      3 runs 1998/1984/1996 ms vs i7-4770K reference 2054 ms for 3,939,338 nodes
      (Tors3/CCRL_ScirptsTests ccrl_bench.py) → factor k=1.0291, equivalent TC 40/14.58 min;
      batches play 40/15 wall-clock with the ~3% deviation documented (pool `calibration` block).
- [x] Throughput pilots complete — PILOT-1 (run 43602273258) + duplicate pilot (43603558950)
      both executed and RECOVERED: raw evidence committed via evidence-bridge rev 3
      (run 43683839993 SUCCESS, commit 2ec762e) and independently re-aggregated from the
      original shard artifacts (byte-identical, merged_sha256 aeb4d5a0… / a811d9d1…).
      Throughput re-verified from committed per-game records: 29.43 / 29.53 min/game
      (8-game batch shard ≈ 236 min < 330-min cap). Exploratory only, never gate evidence.
- [ ] Both null controls pass for the gate candidate (ENGINE-1, engine_sha256 9663697d…). CTRL-1 PASS (candidate-independent; −10.32 Elo calibration error within ±75; 240/240 counted). CTRL-2 PASS applies only to the pre-fix binary. CTRL-2-R run 43820392119 completed resolver + 120/120 successful shard jobs, but aggregate-and-commit-evidence was SKIPPED; no self-match estimate is available.
- [ ] Anchor selection finalized on ENGINE-1 candidate — SCREEN-2R remains selection-only (2176.8 / 2236.4 / mean 2206.6). SCREEN-3 run 43820645420 completed resolver + 60/60 successful shard jobs, but aggregate-and-commit-evidence was SKIPPED; no canonical third-anchor estimate or gate plan exists.
- [ ] RATING-100 prospective power gate — BLOCKED. The proposed design is 100 counted games/anchor/batch over 50 disjoint opening clusters; near 2,100 Elo sensitivity power for all three lower-bound decisions is insufficient under reasonable variance stress, and third-anchor / Batch-B covariance is unmeasured. No confirmatory dispatch is permitted until a reviewed, evidence-backed PASS exists.
- [ ] Batch A and Batch B independently pass the strict rating gate — NOT RUN.
- [ ] Combined calibrated 95% CI independently passes — NOT RUN.
- [ ] Every lower bound is strictly greater than 2,000, without rounding — NOT MEASURED.
- [ ] Exactly 100 counted games over 50 registered openings per eligible anchor/batch, committed and reproducible — NOT COLLECTED.
- [ ] Raw tournament evidence committed and reproducible — SCREEN-3 and CTRL-2-R shard artifacts have not been aggregated into canonical evidence; Batch A/B have not been run.

## Reviews & repository integrity

- [ ] CodeRabbit completed review on the exact final head SHA — last substantive review
      5903125228 at f07c4633; manual re-review at final head to be requested (path previously
      rate-limited: "manual review required for this OSS repository").
- [x] All relevant CodeRabbit findings dispositioned — 13/13 of review 5903125228 dispositioned
      (AGENTS_LOG.md) and all 11 of its review threads now carry evidence-based replies and are
      resolved (6 earlier + 5 on 2026-11-14; per-thread dispositions in the checklist above).
      Findings of the pending final-head review will be dispositioned the same way before merge.
- [ ] Documentation and PR description match the final implementation — sample-size amendment, exact-slot recovery and blocked power analysis documented; final-head PR body refresh and review remain pending.
- [ ] All mandatory GitHub branch-protection and review conditions satisfied — verify at merge
      time (repository rules; required checks where permitted, else documented privileged action).
- [ ] PR is no longer a draft and is genuinely ready for review/merge — PR #1 is currently
      **Draft** by policy until every checklist item is verified.

## 2026-11-25 — PR #6 iteration checkpoint (branch `arena/247fe7df-flawlesschess`)

**Verdict for this head: NOT MERGE-READY.** Nothing is technically blocked; the remaining gaps are the
rating gate, the pooled extended benchmark and an independent review, and they are listed below.

**Tested revision.** The full local gate suite (`scripts/final_gate.sh`) was run on commit
`c6ef5bbbfe16a6433d5ccd597b17266c93977b45` (tree `f83b722295a0717d695c5bed2e490e8e7dd7d1e6`): **51 of 51
steps passed, FAILS=0**, including the final check that the head, the tree and the working tree were
unchanged during the run. The release binary digest was
`284fdd226d65f8b366d59bf933e3c37d57450091e9df222a4808e675f31a4893`. A byte digest is not a stable
engine identity across build environments (it moves with the linker); the stable identity is the bench
signature `141943aa23b3fc68`, which `anchor-verify.yml` pins and CI re-checks at every head. The raw
output of that run — the summary and the log of every step — is retained in the repository under
`benches/gate-c6ef5bb/`, and `benches/gate-c6ef5bb/summary.txt` names the commit and the tree it ran on. The commit that follows
this one changes only these records and the retained evidence; it does not touch `src/` or any script
the gate covers, so the engine that produced the numbers is the engine on this branch.

What this iteration added and verified:

- [x] Outpost evaluation corrected to the classical definition (White ranks 5-6, Black ranks 3-4, files
      b-g, pawn-defended, safe from an enemy pawn that could step forward to attack) with boundary,
      symmetry, half-board and pawn-direction tests. The previous zone included the opponent's back rank
      and the rank where no enemy pawn can exist, and the term rewarded undefended pieces.
- [x] Tempo semantics resolved and pinned: the score is `+/- tapered + TEMPO` for the side to move, verified
      against the rustc parser source and by a dedicated regression test for both colours and the mirror.
- [x] The quick regression screen runs on every pull request of this repository (fork pull requests
      are excluded, because the job runs the pull request's own code with a `pull-requests: write`
      token). It remains a screen and not a strength measurement.
- [x] Local gate suite on the exact head `c6ef5bb`, with the raw output retained under
      `benches/gate-c6ef5bb/`: **51/51 steps, FAILS=0** (fmt, clippy debug and
      release, release and debug builds, release and debug test suites, every Python harness suite,
      the perft and legal-move differentials, the UCI protocol and fuzz probes, the clock and
      time-budget probes, the self-play probes, the full-game probe, and the head/tree/clean-tree
      check). Within it: `cargo test --release --locked` 183/183, difftest 2,275 positions d=2 with 0
      mismatches, perft(6) 119,060,324, match harness 112/112, benchmark suite 37/37, the
      weakness-diagnostic suite 31/31, the benchmark-request resolver suite 33/33, the run-table
      suite 105/105, release binary digest
      `284fdd226d65f8b366d59bf933e3c37d57450091e9df222a4808e675f31a4893` (this build environment;
      the stable engine identity is the bench signature `141943aa23b3fc68`).

  The definitive gate on `fc7407c` (the previous head) is retained in the session log rather than in
  the repository: its substantive 50 steps passed, and its only failure was the end-of-run clean-tree
  check, which caught this session's own mid-run refresh of `benches/quick-run-summaries.json` and
  `STATUS.md` (the fixture gained the `fc7407c` quick-run row while the gate was running). The run
  was repeated on the next committed head (`c6ef5bb`, above) with a clean tree and passed 51/51.
- [x] The 20 CodeRabbit review findings from the previous head are **dispositioned**: 19 were fixed in
      `67bee13` (workflow seed handling, PR scope, `SEED_BASE`, the rustfmt annotation encoding, the
      manifest ablation field, the aggregation rules, and the diagnostic/tactic harness defects), and
      the reported advancing-pawn defect in `src/eval.rs` was reproduced as a **false positive** — the
      cited position scores outpost 0 because the piece is not pawn-defended, and the defended variant
      with the same b7 pawn also scores 0. The algorithm is unchanged and the b7 case, its mirror and
      the undefended case are added as regressions.
- [x] The tactical diagnostic was re-run against the refined engine: **6/6**, recorded under
      `benches/tactic-test-20261124/` with the binary digest of the binary that produced it.
- [x] Hosted CI on the same head: Ubuntu and Windows format/clippy/test jobs, the MSRV 1.80 job and the
      Windows release artifact job are green, and the quick paired benchmark job completes and publishes its
      summary.
- [x] Relative screening evidence exists and was **read back**, three times. The first hosted
      three-replicate extended profile (600 real UCI games, 100 opening clusters, candidate `78f42ca`,
      run `45426475825`) finished **217 W / 164 D / 219 L**, score **49.8%**, relative Elo **-23.2 to
      +21.5** (95% CI), classification **INCONCLUSIVE**. The second, on the refined head (candidate
      `5be7d7b`, run `45529006866`), finished **227 W / 156 D / 217 L**, score **50.8%**, relative Elo
      **-19.7 to +31.4** (95% CI), classification **INCONCLUSIVE**. The third, on the final head
      (candidate `13f8162`, run `45546563480`, independent seed), finished **229 W / 163 D / 208 L**,
      score **51.7%**, relative Elo **-11.0 to +35.4** (95% CI), classification **INCONCLUSIVE**. Every
      interval straddles 50%: the candidate is **not** measurably different from the pinned baseline.
      Recorded as screening evidence only; it is not a strength claim.
- [x] The ablation study was run and **read back** (hosted run `45529550258`, candidate `d306cbc`,
      `screen` profile, seed `20261130`, 200 games per variant): `full` 53.5%, `no-space` 53.8%,
      `no-counter-move` 47.8%, `no-new-terms` 46.8%. **Every variant is INCONCLUSIVE with overlapping
      intervals**, so the study does not measure the contribution of any of the three terms at this
      sample size. The ablation switch itself is verified; the magnitude of each term's contribution
      is not. This is a diagnostic, not a strength claim.
- [x] The 40-game quick screen is **not** usable as a strength signal: the hosted runs of the
      identical profile on heads with a **byte-identical release binary** (the last change to `src/`
      on the branch is the outpost refinement `98e5cd9`, and every head from it on has the identical
      `src/` tree and identical `Cargo.toml`, `Cargo.lock` and `rust-toolchain.toml`) have ranged from
      **38.8% to 67.5%** — **28.7 points on code that did not change** — and the same unchanged engine
      has produced both the label `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY` and plain `INCONCLUSIVE`.
      The generated table in `STATUS.md` carries every row and the current counts; the number of runs
      grows on every push, so no fixed count is repeated here. Every row was transcribed from the published hosted summary and re-checked
      against the scoring formula `(wins + draws / 2) / games`; an earlier transcription had the wrong
      W/D/L in six rows and had missed two runs, and the correction is appended to `AGENTS_LOG.md`. The
      table is now generated from the published summaries by `scripts/refresh_run_table.py`, with
      `scripts/test_run_table.py` failing on drift. A fixed 100 ms movetime makes the played games machine- and
      jitter-dependent, so the seed fixes the opening order but not the games. The quick screen stays a
      regression screen. The three runs below `98e5cd9` (40.0%, 42.5%, 36.2%) are on a different engine
      and are not part of that range.
- [ ] **Absolute V1 rating gate: NOT MET.** Still UNKNOWN / NOT MEASURED. The relative screening result above
      is not an absolute rating and cannot be used as one. **Campaign state (2026-11-27):** the ENGINE-3
      (PR #6 candidate) hosted binary hash `733de4e5…` is frozen from the `verify-flawless` annotation;
      its campaign evidence is COMPLETE and verified (CTRL-3 self-match 240/240 PASS, CI contains 0.5;
      SCREEN-E3 batch A 360 games + batch B 360 games, one registered unadjudicated attempt disposed of
      by complete-case cluster exclusion, PREREGISTRATION 2026-11-26/27). The ENGINE-3 prospective power
      assessment is a computed PASS (`benches/rating-100-power-assessment.json`, design `rating-240-v1`,
      power_all_three 0.944 at true 2,100 / 1.5x inflation) with `approval: null` - the confirmatory
      batches remain blocked until that approval block is granted, and the ENGINE-4 (current head)
      per-engine campaign evidence is closing out in parallel (its own controls/screening/reviewed power
      must PASS independently; per-engine evidence never transfers).
- [x] **Pooled extended benchmark.** Dispatched through `benches/benchmark-request.json`, executed and read
      back (see the item above). The result is INCONCLUSIVE, so it does not support a strength claim.
- [x] **Pooled extended benchmark on the refined head.** The revision-2 extended run on the refined head
      finished and was read back (see the item above): 227/156/217, 50.8%, relative Elo -19.7 to +31.4,
      INCONCLUSIVE. **Attribution (corrected per review 2026-11-27):** this is an ENGINE-3 measurement.
      Its engine source (`src/`) is byte-identical to the ENGINE-3 refined candidate `5be7d7b`, and only
      the harness, the workflow and the records changed within that engine's development line; the
      candidate SHA that was actually built and measured is recorded in `AGENTS_LOG.md`. It is NOT a
      measurement of the current ENGINE-4 head (`dd3dff2`): `src/search.rs` differs between the two
      engines (the ENGINE-4 queen-pin fix), so this benchmark cannot be cited as ENGINE-4 strength.
- [x] **Pooled extended benchmark on the final engine.** Revision 6 of the request marker dispatched
      the three-replicate extended profile with an independent seed (20261201/02/03). It finished and
      was read back: **229 W / 163 D / 208 L** of 600, score **51.7%**, relative Elo **-11.0 to +35.4**
      (95% CI), **INCONCLUSIVE** (hosted run `45546563480`). This is likewise an ENGINE-3 measurement
      of `13f8162`, not of the ENGINE-4 head.
- [ ] **Pooled extended benchmark on the exact head commit.** The run above measured the commit
      `13f8162`, **not** the commit that is the head. The two are not the same revision, and
      identical engine source does not make them one: the item is therefore left unchecked. What
      carries over is the engine identity, which is checked by hash rather than by assertion — the
      `src/` tree of `13f8162` is `daa6be83ad991ee16eb86986e9eaa676c9eea460`, the same tree as the
      head's, and `Cargo.toml`, `Cargo.lock` and `rust-toolchain.toml` are identical too, so the
      release binary that was measured is byte-for-byte the head's binary. The extended profile has
      **not** been re-run on the exact head commit, and it cannot be: every commit that records the
      result moves the head again. The three extended runs read 49.8%, 50.8% and 51.7%, every
      interval straddling 50%: the point estimates drift while the interval keeps covering the
      baseline. That is what small underlying effects look like, and reading the drift as a strength
      signal would be reading noise. No strength difference is measurable.
- [ ] **Fresh independent review at the final head SHA** (CodeRabbit or equivalent). Three review rounds
      have been read back and dispositioned on this branch: the first (20 findings) in `67bee13`, the
      second (14 findings, 9 still valid) in `25d7d66`, and the third, whose findings were all confirmed
      resolved by the reviewer itself. The last of those rounds was against `c428d66`, and this branch
      has moved on since, so a review of the exact final head still has to be requested and read back
      before this item can be checked.
- [x] **PR #2 audited read-only** and left untouched: 49 commits, 12,971 insertions, 66 files, draft and
      conflicting with `main`. The two classical outpost conditions that this branch was missing were found
      there and ported into this branch's own implementation; nothing of PR #2 was merged or cherry-picked.
- [ ] PR #6 stays a **draft**. No merge, tag or release has been performed; those require explicit user
      authorization (mission §9).

## Authorization record

- No merge, tag, or release has been performed. Those require explicit user authorization
  separate from merge-readiness (mission §9).

## 2026-11-17 validation checkpoint

The first CI run for the SEE + RATING-100 implementation passed Rust formatting, Clippy and unit tests on Linux and Windows and passed all five Python test suites; both jobs were rejected by the newly added opening-subset verifier. This was a real selector-generation defect, caught before any confirmatory dispatch. Corrected suites, hashes, CI assertions and append-only preregistration/protocol notes are prepared for the next commit. The exact-head CI checklist remains UNCHECKED until both OS jobs pass after that correction.


## 2026-11-17 — exact-head validation (commit 5b63e27)

CI run 44066217195 passed on Ubuntu + Windows + Rust 1.80, including the corrected suite selector, all Python/Rust tests, power smoke, release, UCI and perft checks. Anchor verification run 44066217113 passed 13/13 and recorded the exact source-tree binary SHA-256. This check describes commit 5b63e27; a follow-up commit adds the engine-provenance guard and must receive its own exact-head CI before any readiness item is checked. Fresh CodeRabbit review at the eventual final HEAD remains pending. PR stays Draft.

## 2026-11-17 — provenance test follow-up

The first CI run after adding engine-SHA isolation (44067364552) failed the new power-manifest suite on one overly specific expected-error message; production code rejected the non-SCREEN-2 hash at the earlier allowlist. The test expectation is corrected in the next commit. Exact-head CI remains unchecked until the follow-up run is green. Anchor verification itself passed 13/13.

## 2026-11-17 — Windows newline portability issue

The c564c5c exact-head CI was not green: Ubuntu and MSRV passed, but Windows failed the power-report smoke because of CRLF checkout conversion of committed raw evidence. A targeted cross-platform JSONL hash normalization and tamper test are prepared. Keep full CI unchecked until the follow-up commit is green on Linux and Windows.

## 2026-11-28 — mission Phases A–K checkpoint (branch `arena/247fe7df-flawlesschess`)

**Verdict for this head: NOT MERGE-READY.** The ENGINE-4 confirmatory campaign and its
registered recovery protocol are still executing on hosted runners; the absolute rating gate
cannot be recomputed until that evidence is committed. Nothing below claims an unverified
pass. Engine identities in use: **E4** = the frozen confirmatory candidate
(`bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329` at freeze target
`cb7242c`), **E3** = the previous engine generation (bench `141943aa23b3fc68`), **E5** = the
queen-trap successor that does not exist in `src/` yet and must complete its own
preregistered chain (dispatch-analysis-2026-11-27.md) before it can become a merge
candidate. Evidence produced under one identity is never reused for another.

### ENGINE-4 campaign + recovery (Phase B) — IN FLIGHT

- A / wowl-1.3.7: run 45998977117 = FAILURE with 236/240 counted games committed under
  `benches/evidence/confirmatory/batchA/wowl-1.3.7/run-45998977117/`; missing slots 124–127
  (shard 31, diagnosed `aborted_engine_errors`). Recovery dispatch rev 57 (pushed as
  `f4a0ba4`, rating-run 46111280732) will replay exactly those four slots.
- A / topple-0.1.1: run 45999016751 = CANCELLED with 58 complete shards and partial 31/37;
  evidence not yet committed — evidence-bridge request rev 7 (run-45999016751, `evidence_out`)
  is queued (46111148534 / 46111280738). Recovery of slots 124–127 + 148–151 must be
  dispatched (rev 58) only after that bridge commit exists, because the resolve gate requires
  prior committed run evidence for a recovery dispatch.
- A / wyldchess-1.1: run 45999052791 completed 60 shard jobs with shard 17 failed and the
  aggregate job queued; recovery of slots 68–71 only after the run resolves (aggregate
  commits 236 games; else bridge first).
- B / wowl-1.3.7: 60/60 shards succeeded, aggregate job queued (45999096409).
- B / topple-0.1.1: running (45999142482; ~3.2 h per 4-game shard on hosted runners).
- B / wyldchess-1.1: 60 shards queued (45999195004).
- `gh run rerun` is not a permitted recovery path (artifact-name collisions; replays counted
  slots). Only genuinely missing schedule indices are ever dispatched.

### What was completed and verified in this checkpoint

- [x] Phase E — all five registered findings fixed with regression suites, plus the review
      corrections: refresh_run_table paginated `--slurp` parse (`3e7a7d0`); en-passant captured
      square in adjudicate_traps (`a9a276c`); pinned pseudo-attacker exclusion via
      `legal_attackers()` (`a9a276c`); exact source-record flag identity `(rec, fen, ply, move)`
      with a duplicate-key 2-not-4 regression (`a9a276c`); engine failures abort with exit
      code 3 distinct from ply-cap truncation, child reaped (`ada9fc2`); batch A/B color-pair
      seating fixture (`c0c6306`); reversed `check()` arguments in test_run_table fixed — the
      real conditions pass (`851bfc2`). Full harness battery: **18/18 suites green** at
      `851bfc2` (each output inspected).
- [x] CI suite list complete: `.github/workflows/ci.yml` now runs all 18 Python suites at the
      exact head (`c0c6306`) — historical green on other SHAs is not claimed as current.
- [x] Phase G review debt: all 51 PR review threads re-fetched from GitHub; 5 fixed threads
      replied with fix evidence and resolved; the remaining open thread
      (relative_benchmark saved opening-order digest) is deliberately scheduled for Phase F
      after the campaign closes. The 10 named review items verified against source:
      evidence-bridge latest-attempt + completed-only artifact collection ✓;
      power_analysis_v2 skipped/excluded-row accounting + exclusion completeness + one-AB/one-BA
      colour reversal ✓; PREREGISTRATION wording "strictly > 2,000" ✓ (append-only, unchanged);
      candidate/player-color consistency ✓; recovery schedule validation ✓ (7/7 tests);
      manifest provenance checks ✓; focus-player handling ✓; queen-defence legality ✓.
- [x] Phase H adversarial audit complete — all ten areas: (1) pruning: search.rs diff coherent
      (EXT_BUDGET-bounded check extensions with per-line accounting through null-move;
      counter-move behind the ablation mask; soft-budget stop; LMR/NMP conditions unchanged);
      (2) legality: make/unmake restores the full state (castling, ep, clocks, hash,
      ep-inclusion) and the perft/legal differentials cover it in CI; (3) TT: clock-safe
      contextual keys, depth-preferred replacement with generation aging, key16 verification;
      (4) qsearch: terminal-before-stand-pat, fifty-move claim wrapper, mate-score margin
      exemption (F-42), SEE ordering-only; (5) UCI lifecycle: unchanged in this diff, prior
      race dispositions hold; (6) manifests: match.py records threads and `flawless_ablate`
      before the first game; read_committed_runs verifies identities/counts/duplicates;
      (7) recovery: the deliberate-dispatch marker gate and read_committed_runs missing-slot
      recomputation verified end-to-end (7/7 tests); (8) estimator: strict unrounded gate
      design verified in rating_estimator (65/65); (9) workflow injection: scan clean — no
      `${{ }}` reaches any `run:` body in any workflow (env-var indirection only);
      (10) silent failures: the Phase-E fixes (engine-failure abort, pagination crash,
      false-green check args) and fail-closed resolve/aggregate paths. Fresh full-diff pass
      covered src (5 files), workflows (6), scripts (23), tests/correctness.rs and the
      campaign control files (dispatch rev 57 / evidence-request rev 7 fields verified).

### Open gates (each must be verified before any merge)

- [ ] Phase B: recovery dispatches run and their evidence is committed; every shard verified
      by job conclusion AND committed evidence; aggregates independently recomputed.
- [ ] Phase C: absolute V1 gate recomputed from the committed raw records —
      unrounded `ci95_calibrated[0] > 2000` strictly, for Batch A, Batch B and combined,
      plus both null controls (CTRL-3 ±75, CTRL-4 self-match 0.5∈CI), 240 counted games per
      anchor/batch, every counted game reproducible, identities matching the freeze.
      Tooling ready: `scripts/rating_estimator.py gate` with `--exact-games 240
      --required-openings 60 --games-per-opening 4 --suite-a --suite-b`.
- [ ] Phase D: probe v6 (46110985046, `710100e`) read back and adjudicated; then ENGINE-5
      implemented with its FULL own chain (binary hash, anchor verification, controls,
      screening, own power assessment + independent review + approval, own confirmatory +
      rating). The queen-trap fix is NOT applied to `src/` in this checkpoint.
- [ ] Phase F: relative_benchmark missing-digest strictness + its regression (after the
      campaign closes, per plan).
- [ ] Phase G: fresh independent full-diff review of the final head.
- [ ] Phase I: full hosted CI matrix green on the exact final head (Ubuntu/Windows/MSRV,
      all 18 suites, perft/differential, UCI/clock/perf).
- [ ] Phase J: final docs reconciliation including PR description; no checklist item checked
      without evidence at that head.
- [ ] Phase K: gate checklist and final report with the verdict for the final head.

### Authorization record (unchanged)

- No merge, tag, or release has been performed. Per the 2026-11-28 mission instruction, PR #6
  must be left OPEN and merge-ready for an explicitly authorized merge; nothing here merges it.

### Session checkpoint (2026-12-01, branch `arena/e4bd9f0c-flawlesschess` fast-forwarded onto PR #6 head `9e92db9`, session commits pushed to the PR branch)

**Verdict at this checkpoint: NOT MERGE-READY — the registered §8.3 campaign is the single open
gate; its remaining work is in flight on hosted runners.** Everything below is verified against
the cited run/job IDs, not assumed.

Verified this session:

1. **ENGINE-7 identity intact at the session head.** `cargo build --release --locked` +
   `./target/release/flawless bench` at `e9f7a0e`: signature **`4ba9e3cc338dcba7`**,
   52,972,222 nodes — the pinned ENGINE-7 value (hosted `anchor-verify` green at this head,
   run 46638797598, all 13 anchor builds + verify-flawless + sf10-calibration pass).
2. **Full local validation battery green at the session head**: `cargo fmt --all -- --check`,
   `cargo clippy --release --all-targets -- -D warnings`, `cargo test --release --locked`
   (89+3+3+3+45+12+51+11 = 217 tests), all 23 Python suites on disk (each listed in ci.yml, including the new
   evidence-request suite), UCI protocol/malformed/extreme-args/bestmove probes, perft d3,
   diftest (2287 positions, 0 mismatches), perft-random differential, legal-differential fuzz
   (8360/8360), FEN-extremes fuzz, UCI-grammar fuzz, interleave fuzz, tt_bestmove 400/0,
   mate1 120/0, multipv 30/0, negative_mate 12/0, searchmoves 299/0, pv_legality 588 lines/0,
   clock sweep 24/24, time_budget 8/8, selfplay, en-passant full-game probe, resource probe,
   eval-symmetry probe (0 mismatches).
3. **Parallel-games study CLOSED with a registered verdict** (see PREREGISTRATION append-only
   entry 2026-12-01): G1 pass, **G2 FAIL in both modes** (per-engine median-NPS ratios
   0.48–0.65 vs the registered [0.85, 1.15] band; four concurrent games = eight engine
   processes on four vCPUs). Committed evidence at
   `benches/diagnostics/match-parallel-validation/run-46367948837/`. Confirmatory execution
   stays serial for the whole campaign; no set, threshold, or identity is affected. The study
   workflow's revs-1-7 plumbing failure (push without `persist-credentials`) is fixed.
4. **Campaign recovery state corrected and dispatched.** Run 46573997411 (dispatch rev 68's
   execution) played shards 5+11 (8 games) before shard 35 hit the shard job's registered
   350-minute timeout; the two completed artifacts were bridge-collected (evidence-request
   rev 15→17 after the missing-`run_id` defect, which now preflights through
   `scripts/validate_evidence_request.py` + a 27-check adversarial suite) and committed as
   `benches/evidence/confirmatory/batchA/akimbo-0.1.1/run-46573997411/` (8 games, slots
   20-23/44-47, identities verified). Remaining sets, all dispatched serially per the
   registered sequencing and the study verdict: **rev 71** A/akimbo-0.1.1 shard 35 (slots
   140-143; run 46635890642 executing), **rev 73** B/akimbo-0.1.1 full 60-shard set (run
   46636069617 queued), **rev 72** A/topple-0.2.1 shards 5+9 (run 46636999827 queued). The
   rev-72 numbering replaces the never-dispatched rev-69/70 placeholders (the generator
   enforces monotonic revisions; no registered content changed).
5. **Failure-propagation hardening (P1).** evidence-bridge: every fail-closed exit now emits
   `::error::bridge:` annotations (run logs are unreachable from the sandbox) and dumps a
   per-artifact classification on completed-shard count mismatches; match-parallel-validation
   gained the deliberate-dispatch top-commit gate (fail-open on shallow git context).
6. **Probe fix (P1).** `scripts/eval_symmetry_probe.py` crashed on decided positions (a
   mate-in-1 early-exits iterative deepening so the requested depth is never printed; the
   default seed hits a real mate-in-1 FEN). Now compares highest-completed-depth scores with
   a `decided_by_mate` counter and a 7-check parsing suite. The engine behavior was verified
   CORRECT (d8h4# verified with python-chess); the defect was the probe's contract.

Open gates (unchanged in substance): Phase B/C evidence completion via the three dispatched
runs above + the estimator gate; Phase D king-attack danger attribution remains registered
follow-up engineering — **deliberately NOT implemented in this window**: any `src/` change
invalidates the accepted ENGINE-7 identity (`4ba9e3cc338dcba7` pinned in anchor-verify) and
requires its own preregistered chain; the campaign holds the heavy queue. Phase G/I/J/K
re-run at the final head after the campaign closes.

---

# PR #6 merge-readiness checklist (mandate 2026-12-01; evidence-closed items only)

Policy unchanged: an item is checked ONLY with verifiable evidence. HEAD at last
update: `ede5831`. PR stays OPEN and UNMERGED.

**2026-12-01 ~23:58Z addendum — CORRECTED 2026-12-02 00:02Z.** An earlier
version of this addendum claimed nothing had been assigned a runner since
18:22:57Z and that the campaign was blocked. That was wrong: rev 75's 60 shards
were running at 22:29Z and rev 74 had executed at 16:39Z. The error came from
reading `status=`-filtered run lists (the parameter is ignored on this repo, so
every value returns the same two runs) and from treating an empty `runner_name`
on a transitioning run as proof of no assignment. Both mistakes and the
retraction are recorded in `docs/ACTIONS_HALT_2026-12-01.md`. What stands: row
3's suite count is 31, not the stale 28. Row 5 remains unproven until the CI
runs actually finish on the final head — unproven, but for the ordinary reason
that it is queued, not because anything is broken.

**2026-12-02 ~00:20Z addendum — reconciliation onto the upstream PR #6 tip.** The
local work was reconciled onto the upstream head with a THREE-WAY merge (the
earlier wholesale rebase was aborted on broad add/add conflicts): upstream tip
`570dad0` on branch `arena/247fe7df-flawlesschess` (note: the PR #6 head branch
is NOT `pr6`), local delta 9 files / +601 −60, local tip `ec59000`.

* **Row 3's suite count is 35, not 32.** Upstream registers 33; the reconciled
  `ci.yml` registers the UNION of upstream's 33 and the two local suites
  (`test_workflow_injection.py`, `test_probe_deadlines.py`) — one list does not
  replace the other.
* **Full local gate `FAILS=0`** at the EXACT pushed head `a928732` / tree
  `b8f21e7`, **71/71 steps `rc=0`, gate exit 0**: fmt, strict Clippy (release +
  debug), release/debug builds and test suites, all 35 Python suites, the
  perft/legal/search differentials, the UCI protocol/malformed/extreme-args/
  grammar probes, the interleave/resource/FEN extremes probes, BOTH `tt_bestmove`
  probes (400 positions each, 0 failures), the searchmoves/PV-legality/mate-1/
  multipv/negative-mate probes, the clock sweep, time-budget, the three
  self-play clock probes, both full-game en-passant/castling/promotion probes,
  and `head_unchanged_at_end` (clean). Release binary SHA-256 `2e6fe779…6588d12`
  — byte-identical to the registered binary, so the merge changed no engine
  behaviour.
* The deadline work is CALIBRATION, not a performance fix and not a replacement
  for ENGINE-5 (`82db83f`), which remains the registered and accepted semantic
  correction; ENGINE-5's substantially larger tree is NOT solved by a timeout.
  The local probe deadline is a bounded 300 s with the measured worst cases
  (73.0 s seed 41, 98.9 s seed 43) recorded beside it; the local Rust search
  waits are profile-scaled, and upstream's independent flat 240 s raise
  (`822a3ea`) is preserved in the history.
* Row 5 (hosted CI green on the exact final head) is **still PENDING**, and the
  hosted evidence is recorded PER HEAD because the runs are per-commit:
  * head `40e6da4` — run `46784375019`: **msrv green, ubuntu-latest green,
    windows x64 release artifact green, windows-latest FAILED**. The failure
  is in `scripts/test_ci_encoding.py`, a suite UPSTREAM added in `315cd93` whose
  empirical half asserted a **Linux-specific** property (that the encoding-
  sensitive suites must FAIL without UTF-8 mode under `LC_ALL=C`). On windows-
  latest the locale codec is cp1252, which renders the em-dashes as mojibake
  instead of raising, so the suites legitimately pass there and the assertion
  failed. Upstream's CI had not completed a run since 2026-12-01T17:50:50Z, so
  that suite had never executed on a runner; it fails identically on upstream's
    own branch and is not caused by this branch. The fix asserts the platform-
    independent properties (the flag pins stdout to UTF-8; the sensitive suites
    pass with it and emit valid UTF-8) and keeps upstream's "must FAIL" requirement
    exactly where the default codec is ASCII-only. A/B under a simulated
    windows-latest codec environment reproduces the real failure exactly for
    upstream's file (9 passed / 4 failed, the same four checks) and passes 15/15
    for the fixed file.
  * head `1331dd7` and later — no `pull_request` run has been created yet. The
    push carrying the fix produced check suites from other apps but no GitHub
    Actions suite, and the `synchronize`/`reopened` activity types have not
    produced runs either; run creation for the repository as a whole paused in
    the same window, so this is a GitHub-side eventing condition, not a defect
    in this branch. PR #9 is healthy (`mergeable_state: clean`).
  * The full local gate was re-run at the head carrying the fix (`1331dd7`,
    tree `f991037`): **71/71 steps `rc=0`, `FAILS=0`, gate exit 0**, tree clean,
    release binary SHA-256 `2e6fe779…6588d12` (unchanged, byte-identical to the
    registered binary).
* PR **#9** is open from `arena/1175a2a2-flawlesschess` into upstream's
  `arena/247fe7df-flawlesschess` branch, so its diff is exactly the local
  reconciliation rather than a copy of PR #6's content. Nothing is merged,
  tagged, released, or published.

## Definition-of-done ledger

| # | item | state | evidence |
|---|---|---|---|
| 1 | P0 chess/protocol/evidence blockers fixed | **DONE** | replay-audit P0: `4a131ad` (reason/clock/flag contract) + `d1d070f` (uncounted-hiding) + `e559ddf` (book-line + counted contradictions), corpus 7,319 counted/47 files/0 failures at `7183ac1`; evidence-integrity set `a5038f5` (merge = ONE schedule on documented hardware), `7ce7987` (seating), `da40f0e`+line (CRLF-safe digests incl. `verify_suite_digest`, `merge_batch_runs` canonical LF bytes); chess-correctness P0s (EVAL-2, tempo, F-52, F-64/EXT_BUDGET) fixed in earlier sessions and re-validated |
| 2 | In-scope changes implemented or justified | **DONE** | candidate M ACCEPTED (`1451d8a`, ENGINE-7 `4ba9e3cc338dcba7`); candidate N `king_danger` shipped default-OFF (`51d06ae`+fmt), preregistered before screening, classification INCONCLUSIVE (no claim); queen-flight/quiet-queen-threat qsearch retained per adjudication; trap-geometry narrowing on the rejection ledger |
| 3 | Regression tests for every repaired defect | **DONE** | 32/32 Python suites green at `232843e` (replay-verify, verify-seating, merge-identity, refresh-run-table, screen-gate, audit-terminations, …); `test_merge_identity.py` digest sites platform-matched to the verifier; king_danger unit tests (formula pins, monotonicity, relief, mirror) on independent positions |
| 4 | Mandatory validation suites run | **DONE (code state)** | `cargo fmt/clippy/test/build` green on hosted CI at `dd9bee7` (ubuntu+windows+msrv+artifact; zero src/tests/Cargo/scripts changes dd9bee7→f74a624 — diff is dispatch markers + one workflow timeout + docs); all 32 Python suites green locally at `232843e`; `refresh_run_table.py --check` OK |
| 5 | Hosted CI green on the exact FINAL head | **DONE (CI); gate still fails closed on incomplete evidence** | `CI` run **46810488346** at tip `c5b45d2`: **all four jobs success** — `ubuntu-latest`, `windows-latest` (the Windows UTF-8 harness failure at `133a468` was fixed by `075bca5` and is green since `075bca5d`/`8e26666c`/`79ea88ee`/`a64aacd`/`f97cc8c`/`c5b45d2`), `msrv (rust 1.80)` and `windows x64 release artifact`; `evidence-bridge`, `anchor-research`, `concurrency-smoke` also success on that sha. `rating-gate` **fails closed exactly as registered** (`verify_evidence --plan benches/gate-plan.json` -> `batch-A/topple-0.2.1: missing .../games.jsonl`), which is the incomplete-evidence state, not a code defect. **How it was unblocked:** the earlier blockers were real and are fixed — the drainer was fail-open (every cancellation a silent no-op) and then queued behind its own queue; the heavy queue was full (86 pending vs the cap of 100) so dispatches were rejected at the door; and revision 80's recovery was rejected and never re-created. The marker is now derived from the live queue (`scripts/build_cancel_marker.py`) and the drainer is group-free: 13 pending heavy runs -> cancel 12, keep the live dispatch, and the queue went 76 -> 7. Revision 81 (`a64aacd`, run `46810190148`) re-issued the four uncounted games and was accepted. Remaining: rev 75's B/akimbo set (41/60 shard jobs complete, 19 in progress) and revision 81's single shard — hosted wall clock, no agent decision |
| 6 | Review findings resolved | **DONE** | 51/51 GraphQL review threads resolved (re-verified 23:52Z); 19 dispositioned threads in `docs/REVIEW_DISPOSITION_2026-12-01.md` |
| 7 | Historical identities intact | **DONE** | ENGINE-7 bench pin `4ba9e3cc338dcba7` unchanged by the default-off `king_danger` term (anchor-verify holds); ENGINE-4 campaign identity (`bbf9582…`/`cb7242c`) + recorded hashes untouched; no rebase/force-push on shared history |
| 8 | Experimental claims honest | **DONE** | candidate ledger in `PREREGISTRATION.md` (P REJECTED / M ACCEPTED / N INCONCLUSIVE-screening-pending); no inconclusive result presented as improvement |
| 9 | Docs reconciled with implementation | **DONE** | PR body updated (candidate N, campaign state, architecture honesty); `docs/ABLATIONS.md` registry synced; `docs/ARCHITECTURE_STATUS_2026-12-01.md` (KPK none / Syzygy seam-only / SMP single-threaded / NNUE seam-only); AGENTS_LOG/STATUS/INDEPENDENT_VERIFICATION current |
| 10 | Coherent, reviewable diff pushed | **DONE** | PR #6 tip `232843e`, 310+ file diff vs `6ab5b33`, mergeable; both session + integration refs pushed |
| 11 | PR open and unmerged | **DONE** | `gh pr view 6` = OPEN; no merge/tag/release created |
| 12 | §8.3 rating campaign + gate | **IN PROGRESS (externally bounded)** | see campaign ledger below; gate rule unchanged (`ci95_calibrated[0] > 2000` + both null controls + ≥3 eligible; eligible sets = topple-0.1.1, wyldchess-1.1, topple-0.2.1, akimbo-0.1.1 once both pending sets land) |

**State measured 2026-12-02 04:58Z (independent, from the API and committed bytes):**

| question | answer |
|---|---|
| Hosted CI on the tip | **green** — run `46810488346` at `c5b45d2` (all four jobs) and the tip `01b47cc` are success |
| `rating-gate` | fails closed on `batch-A/topple-0.2.1: missing .../games.jsonl` — registered incomplete-evidence state |
| heavy queue depth | 15 pending for both heavy workflows combined, against a cap of 100 per group — no rejections since the drain |
| revision 81 (A/topple-0.2.1 shard 5) | accepted, run `46810190148`, still `pending` — waiting behind rev 75 |
| rev 75 (B/akimbo-0.1.1, 60 shards) | 41 completed success, 0 failed, **19 `in_progress`** |
| committed evidence | 236 of 240 for `batchA/topple-0.2.1`; 48 files / 7,323 counted games audited, 0 problems |

**Honest note on the ETA.** Rev 75's 19 running shards were started at **01:30–02:23Z**, so the most recent ones are
already 2h35m into a 600-minute job; the next completions are expected within the hour, and rev-75 will conclude when
its last shard finishes (all 60 are either done or running — nothing is queued for a runner). Revision 81 then runs a
single 4-game shard (≈2.5h by the measured pace), its evidence is committed by the bridge, and the canonical merge plus
the gate re-run are automatic. The earlier 05:00–06:30Z estimate for rev-75 was optimistic: no shard has completed
since 02:23Z even though 19 have started, which is consistent with the measured ~2.4h/shard at 40/15 and not with a
stall (their jobs are in the `match.py` step, not waiting on anything).


## Campaign ledger (2026-12-02 00:30Z)

**Correction recorded 2026-12-02.** The earlier ledger listed shard 9 as complete and
bridge-collected. That was wrong and is retracted: the evidence-request revision that
asked for its collection named a `run-*` directory that was never committed, and nothing
checked. `git log --all --diff-filter=A -- '*46686639799*'` returns no commit, and the
only directory under the canonical path is `run-46216998860` (58 distinct shards).
The recovery was therefore 4 games short of completing the set, and revision 77 would
have executed and left the gate permanently at 236/240. Recomputing the missing slots
from the committed, hash-verified per-run manifests with
`make_batch_dispatch.py --recovery` yields shards [5, 9]; revision 78 dispatches both.
The dispatch gate now refuses any recovery that leaves a still-missing shard out, so
this class of error cannot silently execute again (`scripts/test_workflow_concurrency.py`).

**Why shard 9 is re-measured rather than collected.** Shard 9's artifact from run
46686639799 still exists and is not expired (`rating-confirmatory-A-topple-0.2.1-shard9-46686639799`,
id 15535458535), so collecting it remains possible in principle. It is re-measured anyway,
for two reasons. (1) The collection never ran: all eleven `evidence-bridge` runs are
unfinished, and the last completed one predates the revision-18 request (22:52Z), so the
collection is queued, not rejected. (2) Collecting it *as well as* dispatching shard 9
would create two sources for schedule slots 36-39, and `read_committed_runs` dies on
duplicate counted indices — a permanent block on the canonical merge. Choosing one path
is mandatory; both must not happen. Re-measuring costs no wall-clock time: revision 78
dispatches shards 5 and 9 in the same matrix, so they run concurrently (`max-parallel: 64`)
and finish in the same wave one shard alone would have taken. Evidence-request revision 19
therefore carries no runs, so the old artifact can never be collected on top.

| set | state | mechanism |
|---|---|---|
| batchA/topple-0.1.1, wyldchess-1.1, wowl-1.3.7 | canonical (240 each) | earlier recoveries, verified |
| batchA/akimbo-0.1.1 (240) | canonical, verified | rev 71 (run 46635890642) + merge identity audit |
| batchA/topple-0.2.1 shard 9 (4 games) | **NOT COLLECTED — claim corrected 2026-12-02** | rev 74's execution run 46686639799 was to be collected as `run-46686639799` by evidence-request rev 18 (`e8d2b73`), but **no such directory exists in the tree or its history**. Canonical holds **58 of 60 shards (232 of 240 games)**; missing shards are exactly 5 and 9 |
| batchA/topple-0.2.1 shards 5 + 9 (8 games) | **queued** | dispatch rev 78 (`--recovery` recomputed from committed evidence: shards [5, 9]); supersedes rev 77, which dispatched shard 5 alone on the false shard-9-collected premise. 600-min shard job timeout (`885078d`) |
| batchB/akimbo-0.1.1 (240; 60×4) | **executing** | rev 75 (run 46686668405): 40 shards in flight since 22:29:54Z, 20 queued behind the hosted-runner ceiling (~4 h/shard wave → wave 1 ≈ 02:20Z, wave 2 ≈ 06:10Z) |

Gate verification currently fails closed exactly on `missing
benches/evidence/batchA/topple-0.2.1/games.jsonl` (recorded 23:53Z; the fail-closed
contract is the expected incomplete-evidence state, not a defect).

Completion mechanics (registered, automatic per `docs/INDEPENDENT_VERIFICATION_2026-12-01.md`
§5): each evidence push re-runs `rating-gate.yml` (verify_evidence with
provenance/replay/seating/schedule-identity, then the registered estimator); when both
sets are canonical the gate re-run decides. The remaining compute is hosted-runner
wall-clock (~6.5 h of shard time from 23:55Z), not agent work.

**That estimate assumes runners are being assigned.** At 23:58Z none were: the
repository had zero running jobs and the campaign's shard runs had never started.
So the wall-clock estimate above is the *lower* bound once execution resumes, not a
schedule that is currently in progress. See `docs/ACTIONS_HALT_2026-12-01.md`.

## 2026-12-02 02:35Z — verification-lane checkpoint (Phase K state at the deadline-minus-85-minutes)

This entry supersedes the campaign table above where the two disagree; the earlier text is
left standing as the record of what was believed at 00:30Z. Two corrections of fact:

1. **Shard 9 IS collected.** The evidence-bridge run 46761083460 (evidence-request rev 18)
   was already queued when rev 19 tried to withdraw the request, so the withdrawal could not
   stop it: the collection landed at `c73cc0a` as
   `benches/evidence/confirmatory/batchA/topple-0.2.1/run-46686639799/` — 4 counted games
   (schedule slots 36–39), engine `bbf9582d…`, `merged_sha256` verified against the tree,
   all four games decisive (checkmate). Slots 36–39 are therefore COUNTED evidence, and the
   "NOT COLLECTED" row above is stale.
2. **Dispatch rev 78 is withdrawn; rev 80 is the live request.** Re-dispatching shard 9 on
   top of the landed collection would re-run counted slots and collide with
   `run-46686639799` at the canonical merge (duplicate schedule index — the merge's
   self-test proves the overlap fatal). The dispatch-coverage gate's snapshot check was
   corrected to recompute "still missing" from committed evidence (`6acf32e`, 502/502
   checks), the ninth cancel pass swept the superseded rev-78 screen (`89c7963`), and the
   live request is **dispatch rev 80 = shard 5 only** (run `46795858623` at `119f853`,
   accepted into the heavy queue; the earlier rev-79/80 attempts were queue-rejected while
   the retained queue was full and are recorded in the dispatch description).

Corrected campaign state at 02:35Z:

| set | state | mechanism |
|---|---|---|
| batchA/topple-0.1.1, wyldchess-1.1, wowl-1.3.7 | canonical (240 each) | earlier recoveries, verified |
| batchA/akimbo-0.1.1 (240) | canonical, verified | rev 71 (run 46635890642) + merge identity audit |
| batchA/topple-0.2.1 (240 target) | **236/240 counted** — base `run-46216998860` (232) + `run-46686639799` (4, shard 9); shard 5 (slots 20–23) queued | dispatch rev 80 (run `46795858623`), 600-min shard timeout |
| batchB/akimbo-0.1.1 (240; 60×4) | **executing** | rev 75 (run `46686668405`): 27 of 60 shards concluded at 02:35Z (~2h25m/shard) |

Remaining mechanical chain (nothing agent-side is outstanding): rev 75 concludes (est.
04:30–05:30Z) → its aggregate commits the B/akimbo run dir (canonical B/akimbo-0.1.1 if
240/240 covered) → heavy group frees → rev-80 run plays shard 5 (est. 3–10 h, the slowest
registered set; 600-min job budget) → its aggregate commits `run-*` → canonical merge of
A/topple-0.2.1 (232+4+4) → `rating-gate` re-runs on each evidence push and decides.
Gate green is therefore expected **well after the 04:00Z mandate deadline**; the honest
verdict at 04:00Z is NOT MERGE-READY-pending-this-chain, with every non-gate lane verified
(see the final report in the session log and `docs/INDEPENDENT_VERIFICATION_2026-12-01.md`).

Hazard closed this session: the bridge-vs-rev-78 shard-9 double source (recorded in
`AGENTS_LOG.md` 2026-12-02 segment 3) — resolved by the landing collection + rev 80.

## 2026-12-02 — PR #10 mandate checkpoint (head b06d488)

Verdict at this checkpoint: **NOT MERGE-READY**. Full record: `docs/PR10_MERGE_READINESS_2026-12-02.md`.

* Hosted CI on `b06d488` (run 46868745255) is green on ubuntu, windows, msrv and the windows artifact.
* The earlier Windows harness failure (`aede696`) was caused by a CRLF checkout changing a digest-pinned record. Fixed
  by a `-text` rule and a regression check (`b06d488`).
* Canonical rating evidence still FAILS `verify_evidence.py` (`topple-0.2.1` A, `akimbo-0.1.1` B). That is an
  ENGINE-4 campaign gate. It is not a PR #10 merge requirement under the latest mandate.
* Branch protection: classic endpoints return 403 to this token. Owner action is recorded in the checkpoint document.
* Advisory relative benchmark 46868510958: pending in the heavy queue. No result or classification yet.
* Legacy PRs #2, #6, #7, #8, #9 remain open.

## 2026-12-02 addendum — final-head state (append-only; supersedes the earlier verdict text in this file)

- Head progression: `45cc937` (Windows binary path, hosted 46876523314 all four jobs success) → `bafffaf` (PVS
  regression guards) → `4f9b5ac` (collector, per-game partitions) → `e2a543f` and `78b57e5` and `99c57e3` (docs) →
  `633057d` (cancel polling) → `7aec91a` and `349bc6a` (fail-closed bench, no-masking workflows).
- Local verification at `349bc6a`: see AGENTS_LOG addendum. Python 41/41; fmt; clippy; `cargo test` 262/0; bench signature
  `cb367fdefc74746e`.
- Still open: advisory quick benchmark `46868510958` pending in the heavy queue (not cancelled, NOT RUN); branch protection
  owner action (docs/PR10_MERGE_READINESS_2026-12-02.md §6); legacy PR closure after verification; the PR #9 outpost
  revert decision (owner).
- Final hosted CI on the verified head: recorded in the PR #10 description, which is the verdict record.

## 2026-12-10 — PR #22 checkpoint (branch `arena/3f17ca39-flawlesschess`, head `13cd566`)

Verdict at this checkpoint: **MERGE-READY — CI verified on the exact head.**

- [x] Value identity — bench signature `a5705924fdd4b5d1` / 28,293,211 nodes unchanged in all
      20 A/B outputs of each run; session total **40/40 value-identical runs**.
- [x] Measurable improvement with reliable evidence — **+28.08% mean nps, +28.35% median,
      10/10 pairwise wins** (min +25.32%, max +29.51%) vs the frozen verified baseline `f2e2fe0`
      (binary SHA-256 `68beb576…`), identical pinned protocol (`benches/nps-ab-2026-12-10-2/`).
- [x] Correctness batteries at the final engine tree `04699ec` — suite 403/0; perft(5)
      4,865,609, perft(6) 119,060,324, Kiwipete perft(4) 4,085,603; diftest 2321/0;
      fuzz-legal 8351/8351; UCI 12/12; fuzz-uci 100/0; fen-extremes 200/0; perft-random 1044/0;
      fmt + clippy `-D warnings` clean.
- [x] Python harness — all 42 suites pass (135/135 checks in the run-table suite;
      32/32 in the tool suite).
- [x] CI root-cause fix verified — the ubuntu `test_run_table.py` failure was the sandbox's
      SHALLOW clone vs CI's full clone (grafted merge base hid the primary group's introducer
      `98e5cd9`); boundary resolution now runs over the measured runs' own lineages with
      deterministic (committer time, SHA) ordering and refuses shallow clones; regenerated
      output proven byte-identical to CI's at the real PR merge ref; **CI all four jobs green
      on `b9ccd00`**.
- [x] Reviews addressed — CodeRabbit's single actionable finding (lazy-probe capture-promotion
      fixture) fixed in `027151e` with a python-chess-verified fixture; qodo/Codex/Copilot were
      billing/usage/quota-blocked with no findings.
- [x] Docs synchronized — PLAN.md, DESIGN_LOG.md (2026-12-10 (3)), CHANGELOG.md (Fixed),
      STATUS.md (integrity addendum), AGENTS_LOG.md, this file.
- [x] Final CI on the exact merge head (`e7fa5b0`) — hosted run **48531235044: completed
      success, all four jobs** (ubuntu-latest, windows-latest, msrv rust 1.80, windows x64
      release artifact). Local gates at `e7fa5b0` re-verified before merging: fmt + clippy
      `-D warnings` clean, cargo tests 403/0, all 42 Python harness suites pass (test_run_table
      135/135, test_refresh_run_table 32/32). Next: merge, then re-verify post-merge (CI on the
      merge commit on `main`, fresh-clone gates, docs final).


## PR — `arena/f1ef0dd4-flawlesschess` (audit: `go mate N` + PGN reader + FEN ep fix)

- **Scope.** Full-phase audit (search, eval, movegen, position/FEN, UCI/CLI, history, book, TT,
  scripts, CI) with two features and one correctness fix. Every change is value-identical on the
  fixed depth-10 bench: signature `3bf8b925538adbe2`, 49,989,600 nodes, unchanged from the frozen
  baseline `a19dd5c`.
- [x] Tests pass — `cargo test --release --locked` **453/0**; `cargo fmt --check` clean;
  `cargo clippy --release --all-targets --all-features -- -D warnings` clean.
- [x] End-to-end works — `flawless pgn` replays a real game and prints the python-chess-matching
  final FEN; `go mate 2` stops at the proven mate distance; `go mate 1` does not stop on a mate in
  two; malformed `go mate` values are reported and ignored.
- [x] Bench identity preserved — `3bf8b925538adbe2` / 49,989,600 nodes (baseline `a19dd5c`).
- [x] Differential batteries — diftest 2321/0; `scripts/final_gate.sh` on this PR head:
      **FAILS=0**, 80/80 steps `rc=0`, `head_unchanged_at_end` clean (exact commit and release
      binary SHA-256 recorded in `AGENTS_LOG.md`).
- [x] Python harnesses — all 44 CI suites pass.
- [x] New tests harden the features (go-mate regressions, PGN unit + python-chess suite, FEN ep).
- [ ] **Open finding (documented, owner decision):** runaway quiescence in queen-rich positions
  (`FAILURE_LEDGER.md` F-2026-12-13-a). Pre-existing on the baseline; every candidate fix changes
  the bench, so it is not a free win. Not a regression from this PR.
- **No strength claim.** The features are protocol/tooling additions; the bench node count and
  signature are unchanged, and no Elo/rating evidence is produced here.
