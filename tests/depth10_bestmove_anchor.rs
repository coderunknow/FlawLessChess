//! Depth-10 bestmove anchor (regression guard for the search + evaluation).
//!
//! The hosted `anchor-verify` workflow checks the full bench signature
//! (`a5705924fdd4b5d1`) over all 12 positions, but that runs as a separate
//! workflow. This test pins the depth-10 bestmove (and node count) for a fast
//! subset of the same fixed bench positions inside `cargo test`, so any change
//! to the search or evaluation that alters a depth-10 bestmove fails the ordinary
//! test suite, not just the special anchor workflow.
//!
//! The expected bestmoves are the verified output of the frozen baseline. The node counts track
//! the current search tree. The quiesce tactical-movegen optimization (captures + promotions only
//! at quiescence leaves) lowered the node count, because in-check quiescence nodes also used the
//! tactical list and skipped the king's evasions. That was a search bug (FAILURE_LEDGER
//! 2026-12-09); the fix searches every legal evasion in check, which raises the startpos count
//! from 575,914 to 578,884 without changing the bestmove. The bestmove remains the invariant;
//! the node count is a secondary guard that tracks the current movegen path. The setup replicates
//! `cmd_bench` exactly (init_attacks, kpk warm_up, 16 MB TT, fixed SearchLimits
//! at depth 10) so the node counts are reproducible.

use flawless::history::Histories;
use flawless::position::Position;
use flawless::search::{SearchLimits, Searcher};
use flawless::tt::TranspositionTable;
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, Mutex};

const DEPTH: i32 = 10;

/// (fen, expected bestmove uci, expected nodes) for a fast subset of the bench positions.
/// Position indices refer to `BENCH_POSITIONS` in `src/main.rs`.
const ANCHORS: [(&str, &str, u64); 3] = [
    // index 0: startpos. Node count 3,899,671 (2026-12-12, singular-extension commit). The
    // singular extension re-searches the dominant root TT move at depth+1; at depth 10 it
    // extends e2e4 to depth 11 and finds it genuinely better than b1c3: a depth-11 search of
    // e2e4 scores cp 25 in BOTH the baseline and the SE build (identical PV), while the baseline
    // depth-11 b1c3 scores cp 21. The baseline depth-10 comparison (b1c3 cp 20 > e2e4 cp 19) is
    // simply too shallow to see e2e4's advantage; SE reveals it one ply earlier. This is the
    // intended, verified strength change — not a regression. The two trivial anchors below are
    // unaffected (SE never triggers: king-only position has no TT move, Qb8 mates at depth 1).
    (
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "e2e4",
        3_899_671,
    ),
    // index 9: K6k, both kings far apart; the search is trivial (40 nodes).
    ("8/8/8/8/8/8/8/K6k w - - 0 1", "a1b1", 40),
    // index 10: 6k1/8/6K1/8/8/8/8/1Q6; Qb8 is immediate mate, found at depth 1 (67 nodes).
    ("6k1/8/6K1/8/8/8/8/1Q6 w - - 0 1", "b1b8", 67),
];

fn search_depth(fen: &str) -> (String, u64, i32) {
    flawless::attack::init_attacks();
    flawless::kpk::warm_up();
    let mut pos = Position::from_fen(fen).expect("valid fen");
    let stop = Arc::new(AtomicBool::new(false));
    let limits = Arc::new(Mutex::new(SearchLimits {
        max_depth: DEPTH,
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
    let result = Searcher::new(&mut tt, &stop, limits, &mut Histories::new()).search_root(
        &mut pos,
        None,
        1,
        &mut |_| {},
    );
    (result.best_move.to_uci(), result.nodes, result.depth)
}

#[test]
fn depth10_bestmoves_match_the_verified_anchor() {
    for (fen, expected_move, expected_nodes) in ANCHORS {
        let (bm, nodes, depth) = search_depth(fen);
        assert_eq!(
            bm, expected_move,
            "depth-10 bestmove changed for {fen}: got {bm}, expected {expected_move}"
        );
        assert_eq!(
            nodes, expected_nodes,
            "depth-10 node count changed for {fen}: got {nodes}, expected {expected_nodes} \
             (a node-count change with the same bestmove still indicates a search/eval change)"
        );
        assert!(
            depth >= 1,
            "search did not reach depth 1 for {fen} (depth {depth})"
        );
    }
}

/// The two trivial anchors must reach the full requested depth (10) for the
/// king-only position, proving the search is not short-circuiting.
#[test]
fn king_only_position_reaches_full_depth() {
    let fen = "8/8/8/8/8/8/8/K6k w - - 0 1";
    let (_bm, _nodes, depth) = search_depth(fen);
    assert_eq!(
        depth, DEPTH,
        "king-only position must search to depth {DEPTH}"
    );
}
