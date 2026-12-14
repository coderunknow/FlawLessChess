//! Per-entry quiet-layer budget regressions (F-2026-12-13-a, runaway quiescence).
//!
//! The quiet queen-trap layers (flights / quiet threats / quiet mates) used to re-open at every
//! queen-attacked node reached through a non-consuming move, so a queen-rich position grew a
//! geometric quiescence tree: the position below answered `go depth 1` only after >300 s /
//! ~348 M nodes on the pre-fix engine (FAILURE_LEDGER F-2026-12-13-a). The fix caps the number
//! of quiet-layer nodes per quiescence entry at `QUIET_LAYER_BUDGET`; the fallback is the
//! capture-only quiescence the engine used before the layers existed.
//!
//! These tests pin both sides of the contract:
//! 1. the pathological position now finishes fast, deterministically, with the mate in 2 that
//!    python-chess proves (b5d3, only reply b1c1, then mate) and consumes exactly the budget;
//! 2. the fixed depth-10 bench positions never come near the budget, so the bench tree, node
//!    count and signature are unchanged by the fix (the exact per-entry maxima are pinned —
//!    if a future search change doubles quiet-layer usage, this suite fails loudly BEFORE the
//!    budget can silently weaken quiescence).

use flawless::history::Histories;
use flawless::position::Position;
use flawless::search::{SearchLimits, Searcher, QUIET_LAYER_BUDGET};
use flawless::tt::TranspositionTable;
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, Mutex};

/// The queen-rich fuzz finding (F-2026-12-13-a): legal, python-chess `is_valid()`, 54 moves.
const PATHOLOGY_FEN: &str = "4NQ2/NP3n1P/1NP2q1b/Qq1rp1N1/r2b2k1/1p3p2/6N1/bK6 b q - 0 1";

fn search_depth(fen: &str, depth: i32) -> (String, u64, u32) {
    flawless::attack::init_attacks();
    flawless::kpk::warm_up();
    let mut pos = Position::from_fen(fen).expect("valid fen");
    let stop = Arc::new(AtomicBool::new(false));
    let limits = Arc::new(Mutex::new(SearchLimits {
        max_depth: depth,
        max_nodes: u64::MAX,
        soft_ms: u64::MAX,
        hard_ms: u64::MAX,
        bank_ms: 0,
        infinite: false,
        ponder: false,
        endless: false,
        fixed_time: false,
        clock_origin: None,
        rebase_nodes_on_hit: false,
        mate_in: None,
        skill_level: flawless::uci::SKILL_FULL_LEVEL,
    }));
    let mut tt = TranspositionTable::new(16);
    let mut hist = Histories::new();
    let mut searcher = Searcher::new(&mut tt, &stop, limits, &mut hist);
    let result = searcher.search_root(&mut pos, None, 1, &mut |_| {});
    (
        result.best_move.to_uci(),
        result.nodes,
        searcher.quiet_used_max,
    )
}

/// The runaway case: `go depth 1` must answer quickly and deterministically, find the
/// python-chess-proven mate in 2, and consume exactly the per-entry budget (the first
/// quiescence entry wants far more than the cap, so the cap is reached and never exceeded).
#[test]
fn pathological_queen_rich_depth1_is_bounded_and_finds_the_mate_in_two() {
    let (best, nodes, used_max) = search_depth(PATHOLOGY_FEN, 1);
    assert_eq!(
        best, "b5d3",
        "depth-1 bestmove must be the proven mate in 2 (python-chess: b5d3, white's only \
         reply b1c1, then d4b2/d3c2/a1b2/b3b2#)"
    );
    assert_eq!(
        nodes, 9_572_710,
        "node count must stay at the post-fix pinned value: the pre-fix engine spent \
         348,439,803 nodes here without answering (F-2026-12-13-a). A change means the \
         quiet-layer budget or the quiescence tree changed — re-measure and re-pin."
    );
    assert_eq!(
        used_max, QUIET_LAYER_BUDGET,
        "the pathological entry must consume exactly the budget (cap engaged, never exceeded)"
    );
}

/// Headroom guard for the fixed bench: Kiwipete at depth 10 is the most quiet-layer-heavy
/// bench position (measured 2026-12-13: 22,301 quiet-layer nodes in one entry, the global
/// bench maximum). The search must never get close to `QUIET_LAYER_BUDGET`; the exact pin
/// turns any future quiet-layer growth into a test failure instead of a silent budget hit.
#[test]
fn kiwipete_depth10_stays_far_below_the_quiet_layer_budget() {
    let (_best, _nodes, used_max) = search_depth(
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        10,
    );
    assert_eq!(
        used_max, 22_301,
        "Kiwipete depth-10 per-entry quiet-layer maximum changed: got {used_max}, expected \
         22_301 (budget {QUIET_LAYER_BUDGET}). If it grew, the headroom to the capture-only \
         fallback shrank — re-measure the bench envelope before raising the budget."
    );
    assert!(
        used_max < QUIET_LAYER_BUDGET / 2,
        "bench must keep at least 2x headroom under the budget"
    );
}

/// Startpos (the anchor test's position) — a second, independent envelope pin so the budget
/// invariant is not carried by a single FEN.
#[test]
fn startpos_depth10_quiet_layer_usage_is_pinned() {
    let (_best, nodes, used_max) = search_depth(
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        10,
    );
    assert_eq!(nodes, 3_899_671, "startpos depth-10 node count changed");
    assert_eq!(
        used_max, 824,
        "startpos depth-10 per-entry quiet-layer maximum changed: got {used_max}, expected 824"
    );
}
