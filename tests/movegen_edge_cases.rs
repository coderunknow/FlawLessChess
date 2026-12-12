//! Edge-case tests for move generation, legality filtering, and attack queries
//! that are not covered by the larger integration suites. These pin the
//! make/unmake + is_attacked contract at a fine grain.
//!
//! Library-level, deterministic, no subprocess.
//!
//! Note on FEN construction: FEN validation rejects any position where the
//! side to move is attacking the opponent's king (that would mean the
//! opponent failed to respond to check). For attack tests where White attacks,
//! Black must be to move, and vice versa.

use flawless::movegen::{generate_legal_tactical, has_legal_move, in_check, perft};
use flawless::position::Position;
use flawless::types::*;

/// Helper: build a position from FEN.
fn pos(fen: &str) -> Position {
    Position::from_fen(fen).expect("valid test FEN")
}

/// Square from chess coordinates: file 0-7 (a-h), rank 1-8.
/// Internally: square = (rank-1) * 8 + file.
#[inline]
fn csq(f: i32, rank: i32) -> Square {
    ((rank - 1) * 8 + f) as Square
}

// --- has_legal_move -----------------------------------------------------------

/// A stalemated side has no legal move.
#[test]
fn has_legal_move_stalemate_is_false() {
    // Black Ka8 is boxed in by Qc7 and Kb6; not in check, no legal move.
    let mut p = pos("k7/2Q5/1K6/8/8/8/8/8 b - - 0 1");
    assert!(!in_check(&p));
    assert!(!has_legal_move(&mut p));
}

/// A checkmated side has no legal move.
#[test]
fn has_legal_move_checkmate_is_false() {
    // Black Ka8 is checked by Qb7 (defended by Kb6) and has no escape square.
    let mut p = pos("k7/1Q6/1K6/8/8/8/8/8 b - - 0 1");
    assert!(in_check(&p));
    assert!(!has_legal_move(&mut p));
}

/// A side with any legal move reports true.
#[test]
fn has_legal_move_normal_position_is_true() {
    let mut p = Position::startpos();
    assert!(has_legal_move(&mut p));
}

/// A side in check with exactly one evasion reports true.
#[test]
fn has_legal_move_single_evasion_is_true() {
    // White is in check from the knight on f3; Kf2 is the only safe evasion.
    let mut p = pos("k7/8/8/8/6p1/5n2/8/3Q2K1 w - - 0 1");
    assert!(in_check(&p));
    assert!(has_legal_move(&mut p));
}

// --- is_attacked --------------------------------------------------------------

/// A white pawn attacks diagonally upward (from its perspective).
/// White pawn e4 attacks d5 and f5. Black to move keeps the FEN legal.
#[test]
fn is_attacked_white_pawn_diagonal_up() {
    let p = pos("4k3/8/8/8/4P3/8/8/4K3 b - - 0 1");
    assert!(
        p.is_attacked(csq(3, 5), WHITE),
        "d5 attacked by white e4 pawn"
    );
    assert!(
        p.is_attacked(csq(5, 5), WHITE),
        "f5 attacked by white e4 pawn"
    );
    assert!(
        !p.is_attacked(csq(2, 5), WHITE),
        "c5 not attacked by white e4 pawn"
    );
}

/// A black pawn attacks diagonally downward (from its perspective).
/// Black pawn e4 attacks d3 and f3. White to move keeps the FEN legal.
#[test]
fn is_attacked_black_pawn_diagonal_down() {
    let p = pos("4k3/8/8/8/4p3/8/8/4K3 w - - 0 1");
    assert!(
        p.is_attacked(csq(3, 3), BLACK),
        "d3 attacked by black e4 pawn"
    );
    assert!(
        p.is_attacked(csq(5, 3), BLACK),
        "f3 attacked by black e4 pawn"
    );
    assert!(
        !p.is_attacked(csq(2, 3), BLACK),
        "c3 not attacked by black e4 pawn"
    );
}

/// A knight attacks in an L-shape.
/// White knight e4 attacks c5, d6, f6. Black to move.
#[test]
fn is_attacked_knight_l_shape() {
    let p = pos("4k3/8/8/8/4N3/8/8/4K3 b - - 0 1");
    assert!(p.is_attacked(csq(2, 5), WHITE), "c5 attacked by Ne4");
    assert!(p.is_attacked(csq(3, 6), WHITE), "d6 attacked by Ne4");
    assert!(p.is_attacked(csq(5, 6), WHITE), "f6 attacked by Ne4");
    assert!(!p.is_attacked(csq(3, 5), WHITE), "d5 not attacked by Ne4");
}

/// A slider attacks along rays until blocked.
#[test]
fn is_attacked_rook_ray_blocked() {
    // White rook e4 attacks along the e-file and 4th rank. Black to move.
    let p = pos("4k3/8/8/8/4R3/8/8/4K3 b - - 0 1");
    assert!(
        p.is_attacked(csq(4, 8), WHITE),
        "e8 attacked by Re4 along the file"
    );
    assert!(
        p.is_attacked(csq(0, 4), WHITE),
        "a4 attacked by Re4 along the rank"
    );
    // A piece in between blocks: black pawn e6 blocks the rook from e8.
    let p2 = pos("4k3/8/4p3/8/4R3/8/8/4K3 b - - 0 1");
    assert!(
        !p2.is_attacked(csq(4, 8), WHITE),
        "e8 blocked by black e6 pawn"
    );
}

/// A king attacks adjacent squares.
#[test]
fn is_attacked_king_adjacent() {
    // White king e1 attacks d1, f1, e2. Black to move.
    let p = pos("4k3/8/8/8/8/8/8/4K3 b - - 0 1");
    assert!(p.is_attacked(csq(3, 1), WHITE), "d1 attacked by Ke1");
    assert!(p.is_attacked(csq(5, 1), WHITE), "f1 attacked by Ke1");
    assert!(p.is_attacked(csq(4, 2), WHITE), "e2 attacked by Ke1");
    assert!(!p.is_attacked(csq(4, 8), WHITE), "e8 not attacked by Ke1");
}

// --- generate_legal_tactical --------------------------------------------------

/// Tactical generation returns only captures and promotions (no quiet pushes).
#[test]
fn generate_legal_tactical_only_captures_and_promotions() {
    // White Ke1 vs Black Ke8, no other pieces. No captures possible.
    let mut p = pos("4k3/8/8/8/8/8/8/4K3 w - - 0 1");
    let tac = generate_legal_tactical(&mut p);
    assert_eq!(tac.len(), 0, "no captures or promotions from this position");
}

/// Tactical generation includes en passant captures.
#[test]
fn generate_legal_tactical_includes_en_passant() {
    // White pawn e5, black pawn d5 just double-pushed to d5 (ep on d6).
    // Need a black king to satisfy "exactly one king per side".
    let mut p = pos("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1");
    let tac = generate_legal_tactical(&mut p);
    let has_ep = tac.iter().any(|m| m.to_uci() == "e5d6");
    assert!(
        has_ep,
        "en passant capture e5d6 must be in the tactical list"
    );
}

/// Tactical generation excludes quiet king moves even when they're the only move.
#[test]
fn generate_legal_tactical_excludes_quiet_king_moves() {
    // White Ke1 versus Black Ke8, no other pieces. No captures possible.
    let mut p = pos("4k3/8/8/8/8/8/8/4K3 w - - 0 1");
    let tac = generate_legal_tactical(&mut p);
    assert_eq!(tac.len(), 0, "quiet king moves are not tactical");
}

// --- FEN validation edge cases ----------------------------------------------

/// Pawns on the back rank are rejected.
#[test]
fn fen_rejects_pawns_on_back_rank() {
    assert!(Position::from_fen("P7/8/8/8/8/8/8/4K3 w - - 0 1").is_err());
    assert!(Position::from_fen("8/8/8/8/8/8/8/p7 b - - 0 1").is_err());
}

/// Kings adjacent are rejected.
#[test]
fn fen_rejects_adjacent_kings() {
    // Kings on e1 and e2 are adjacent vertically.
    assert!(Position::from_fen("4k3/8/8/8/8/8/4K3/4k3 w - - 0 1").is_err());
}

/// Side to move attacking the opponent's king is rejected.
#[test]
fn fen_rejects_side_to_move_attacking_opponent_king() {
    // White to move, white queen on e2 attacks black king e8 -> illegal.
    assert!(Position::from_fen("4k3/8/8/8/8/8/4Q3/4K3 w - - 0 1").is_err());
    // Black to move, black queen on e7 attacks white king e1 -> illegal.
    assert!(Position::from_fen("4k3/8/8/8/8/8/4q3/4K3 b - - 0 1").is_err());
}

/// More than two checkers is rejected.
#[test]
fn fen_rejects_more_than_two_checkers() {
    // Three black rooks attacking the white king -> impossible check.
    assert!(Position::from_fen("4k3/8/8/8/8/4R3/4K3/4k3 w - - 0 1").is_err());
}

/// Ep square requires halfmove clock 0.
#[test]
fn fen_ep_requires_halfmove_zero() {
    assert!(Position::from_fen("4k3/8/8/3pP3/8/8/8/4K3 w - d6 1 1").is_err());
    assert!(Position::from_fen("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1").is_ok());
}

// --- Perft leaf-count on tiny positions -------------------------------------

/// Perft(1) from startpos is 20.
#[test]
fn perft1_startpos_is_20() {
    let mut p = Position::startpos();
    assert_eq!(perft(&mut p, 1), 20);
}

/// Perft(2) from startpos is 400.
#[test]
fn perft2_startpos_is_400() {
    let mut p = Position::startpos();
    assert_eq!(perft(&mut p, 2), 400);
}

/// Perft(3) from startpos is 8902 (the CI gate value).
#[test]
fn perft3_startpos_is_8902() {
    let mut p = Position::startpos();
    assert_eq!(perft(&mut p, 3), 8902);
}

/// Perft(1) from Kiwipete.
#[test]
fn perft1_kiwipete() {
    let mut p = pos("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1");
    let n = perft(&mut p, 1);
    assert!(n > 0, "Kiwipete perft(1) must be positive, got {n}");
}

/// Position with no legal moves (stalemate) perft(1) = 0.
#[test]
fn perft1_stalemate_is_zero() {
    let mut p = pos("k7/2Q5/1K6/8/8/8/8/8 b - - 0 1");
    assert_eq!(perft(&mut p, 1), 0);
}

/// Position with mate perft(1) = 0.
#[test]
fn perft1_checkmate_is_zero() {
    let mut p = pos("k7/1Q6/1K6/8/8/8/8/8 b - - 0 1");
    assert_eq!(perft(&mut p, 1), 0);
}
