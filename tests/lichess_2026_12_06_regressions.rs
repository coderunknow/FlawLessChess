//! Regressions for the 2026-12-06 Lichess failure analysis
//! (`benches/diagnostics/lichess-2026-12-06/`).
//!
//! Evidence chain:
//!  - `phase1-findings.md` — both engine losses of 2026-12-06 reconstructed move by move;
//!  - `phase2-root-causes.md` — RC1 (king-attack mispricing + root-vs-context instability),
//!    RC2 (activity bleed + clock exhaustion), RC3 (position-blind time management);
//!  - `repro-sweeps.md` — the verbatim clean-room sweeps below are pinned to.
//!
//! Every test fails against the pre-fix source:
//!  - the `king_attack` eval term is off by default there (so the breakdown field is 0
//!    and the depth-10 search misses the mating move), and
//!  - the adaptive time-management helpers do not exist there.

use flawless::position::Position;
use flawless::search::{SearchLimits, Searcher};
use flawless::tt::TranspositionTable;
use flawless::types::Move;
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, Mutex};

/// Game SQYGYC2X after 29...Rh4?? — White to move has a mate-in-7 attack that the
/// pre-fix evaluation prices at only +0.64 static (`flawless eval`: mg −92/eg −21).
/// The depth matrix (`repro-sweeps.md` §5) shows the pre-fix search finding the
/// mating move `Re1` only at depth 11+, while blitz play runs depth 9–11.
const RH4_FEN: &str = "6k1/p1R4p/8/1p1q1rp1/n2B3r/7Q/5PPP/5RK1 w - - 2 30";

/// Game hjuZPsZx after 39...Rd2 — the position where 40.Qe1! was forced and the net
/// around the white king (Rd2 + Bb3 pin, then Rc2/Rd4/Bc7) had already started the
/// activity bleed of moves 33–37 (`phase2-root-causes.md` RC2).
const HJU_NET_FEN: &str = "6k1/5p1p/3P2p1/1p3q2/p3R3/PbP2PQ1/1P1r2PP/1K6 w - - 11 40";

fn breakdown(fen: &str) -> flawless::eval::EvalBreakdown {
    let pos = Position::from_fen(fen).expect("test FEN");
    flawless::eval::breakdown(&pos)
}

fn search_best_move(fen: &str, depth: i32) -> (Move, i32) {
    let mut pos = Position::from_fen(fen).expect("test FEN");
    let mut tt = TranspositionTable::new(16);
    let stop = AtomicBool::new(false);
    let limits = Arc::new(Mutex::new(SearchLimits {
        max_depth: depth,
        ..SearchLimits::default()
    }));
    let mut hist = flawless::history::Histories::new();
    let mut searcher = Searcher::new(&mut tt, &stop, limits, &mut hist);
    let result = searcher.search_root(&mut pos, None, 1, &mut |_| {});
    (result.best_move, result.score_cp)
}

// ---------------------------------------------------------------------------
// RC1 — king-attack mispricing (eval side)
// ---------------------------------------------------------------------------

/// The `king_attack` term ships enabled by default (the registered composite-block
/// regression that made it opt-in is superseded for this term by the 2026-12-06
/// evidence; see `src/ablation.rs::DEFAULT_MODULES`). On the SQYGYC2X collapse
/// position the term must actually contribute — pre-fix it is 0 there and the
/// mating net is priced at +0.64.
#[test]
fn rh4_king_attack_term_is_active_by_default() {
    assert!(
        flawless::ablation::module_active(flawless::ablation::KING_ATTACK),
        "king_attack must be part of the default module mask"
    );
    assert_ne!(
        breakdown(RH4_FEN).king_attack,
        0,
        "the Rh4 mating-net position must carry a king-attack signal \
         (it was 0 before the fix; measured field: -16 cp)"
    );
}

/// The hjuZPsZx net (Rd2 + Bb3 pin bearing on the b1 king, classical king_safety/
/// king_danger both 0 there) must read as danger for White: the field is
/// white_danger − black_danger, so a pressed white king gives a negative value.
#[test]
fn hju_net_geometry_is_priced_as_danger() {
    let b = breakdown(HJU_NET_FEN);
    assert_ne!(b.king_attack, 0, "the Rd2/Bb3 net must carry a signal");
    assert!(
        b.king_attack < 0,
        "White's b1 king is the pressed side here; the field must be negative (measured: -27)"
    );
}

// ---------------------------------------------------------------------------
// RC1 — tactical reliability (search side)
// ---------------------------------------------------------------------------

/// At blitz depth (9–11) the pre-fix search plays `Rg7+` (+158 at depth 10) and
/// only finds the mating `Re1` at depth 11+ — too late against a 180+2 clock.
/// With the king-attack term priced in, depth 10 must already play `Re1`
/// (measured: `f1e1`, +924; `repro-sweeps.md` §5).
#[test]
fn rh4_mating_move_is_found_at_blitz_depth() {
    let (best, score) = search_best_move(RH4_FEN, 10);
    assert_eq!(
        best,
        Move::new(5, 4),
        "depth 10 must find Re1 (the mate-in-7 attack), not Rg7+"
    );
    assert!(
        score >= 500,
        "the attack must be priced decisively (measured +924), got {score}"
    );
}
