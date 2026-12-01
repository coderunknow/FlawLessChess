# Architecture status — KPK, Syzygy, SMP, NNUE (2026-12-01)

The mandate requires an explicit, honest inspection of KPK, Syzygy, SMP, and optional NNUE:
what exists, completeness, integration, dependencies, performance, tests, and fallbacks. This
document is that inspection. Nothing here is a strength claim.

## 1. KPK (KP v K) — NOT IMPLEMENTED (registered future work)

* **What exists:** `src/endgame.rs` ships (a) the tablebase-probe integration seam (below) and
  (b) fortress recognition (F1/F2, `src/eval.rs`), which is about opposite-colour bishop draws,
  not KPK. There is no KPK bitbase, no key-square/Réti/Svenni solver, no KPK classification
  anywhere in the codebase.
* **Completeness:** 0%. KPK positions are handled by ordinary search + the HCE (passed-pawn
  terms). `insufficient_material()` correctly does NOT claim KPvK is dead.
* **Integration/dependencies/perf:** none; nothing to integrate with yet.
* **Tests:** none for KPK outcomes. The regression suite's mate proofs cover KQK/KRK-style
  mates, not KPvK classification.
* **Fallbacks:** search is the fallback and the current behaviour.
* **Risk if added later:** a wrong-win claim would mis-steer ROOT moves; the registered bar
  (`docs/ENDGAME_SURVEY_2026-11-30.md` §3-4) is a curated >= 20-position textbook battery plus
  property tests before any use. Out of scope for the current change set; kept as registered
  future work, ranked separately from the P0 defects that were fixed.

## 2. Syzygy — integration seam only, no format reader

* **What exists:** `src/endgame.rs`: `FLAWLESS_TABLEBASE_PATH` read once per process
  (`OnceLock`), root-only WDL classification of root moves, every failure path returns
  `ProbeResult::Unavailable`. The `Evaluator`/search sides do not consume probes at all today.
* **Completeness:** the SKELETON only. The Syzygy format reader is deliberately absent: the
  build environment cannot reach crates.io (allow-listed hosts only) and a from-scratch Huffman
  reader is a multi-thousand-line project (`docs/ENDGAME_SURVEY_2026-11-30.md` §1).
* **Dependencies:** none (no tablebase crate, no bundled data; tablebases are external user data).
* **Performance:** one env read per process; `probe()` on the current build is a directory check
  then `Unavailable` — negligible, and never on the hot path.
* **Tests:** the seam's safety properties are pinned (unset/missing/unreadable/unknown-format all
  end at `Unavailable`; the engine plays exactly as without the seam).
* **Fallbacks:** fail-closed by construction — a wrong or unreadable tablebase can never crash,
  hang, or corrupt a search. This is the honest current state; the PR must not claim tablebase
  support.

## 3. SMP — single-threaded by design (v1)

* **What exists:** `src/search.rs` documents "Single-threaded by design. `Threads` is capped at
  1 in v1; search state lives entirely in `Searcher` so a future parallel search can instance
  per thread." UCI `setoption Threads` reports the cap; there is no shared search state, no
  lazy SMP, no transposition-table contention.
* **Completeness:** the single-threaded engine IS complete and is the registered architecture to
  preserve (mandate: preserve the single-threaded fallback).
* **Integration/dependencies:** none; no thread pool, no atomics on the hot path beyond the
  one-time ablation-mask load.
* **Performance:** the game-level harness can run several games concurrently on several cores;
  the registered serial-vs-parallel study (PREREGISTRATION, G2 FAIL) shows per-engine NPS bias
  under parallel-clock play, so the confirmatory campaign runs games SERIAL per shard.
* **Tests:** determinism suite (fixed-depth searches identical), C1 panic-freedom under Threads
  0/1/9, and the harness contract tests.
* **Fallbacks:** not applicable — the single-threaded path is the only path.

## 4. NNUE — evaluator trait seam only, NOT implemented

* **What exists:** `src/eval.rs` documents "`The Evaluator trait is the seam for a future NNUE
  evaluator (intentionally NOT the default and not implemented in v1)`". The only evaluator is
  `ClassicalEvaluator` (HCE: material, PST, mobility, passed pawns, optional modules).
* **Completeness:** 0% NNUE; the HCE is complete, deterministic, and is the required fallback.
* **Integration/dependencies:** no NNUE crate, no network, no training pipeline, no weights
  file. A future NNUE must plug into the `Evaluator` trait and, per the registered scope and the
  mandate, must NEVER silently replace the HCE — it would be opt-in and separately validated.
* **Performance:** not applicable (no implementation); the classical eval is the benched hot
  path (bench signature `4ba9e3cc338dcba7` covers exactly this code).
* **Tests:** the classical eval has symmetry, phase-bound, corner-regression, fortress, and
  module tests; there are no NNUE tests because there is no NNUE.
* **Fallbacks:** the classical evaluator is the fallback and the default.

## Summary

| area | ships today | claim allowed in the PR |
|---|---|---|
| KPK | nothing (registered future work) | none |
| Syzygy | fail-closed root-only probe seam, no reader | "integration seam with safe fallback"; NOT "tablebase support" |
| SMP | single-threaded search (Threads capped at 1) | "single-threaded by design, preserved" |
| NNUE | `Evaluator` trait seam, classical eval only | "NNUE-ready seam"; NOT "NNUE" |
