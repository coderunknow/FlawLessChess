//! Temporary move probes and perft traversal must not mutate game repetition history.

use flawless::movegen;
use flawless::position::Position;
use flawless::types::Move;

#[test]
fn legal_generation_and_perft_leave_game_history_unchanged() {
    let mut pos = Position::startpos();
    let e4 = Move::from_uci("e2e4").expect("parse e4");
    pos.make_move(e4);
    let before = pos.history.clone();
    let fen = pos.to_fen();
    let hash = pos.hash;

    let _ = movegen::generate_legal(&mut pos);
    assert_eq!(pos.history, before, "legality probes are not game plies");
    assert_eq!(pos.to_fen(), fen);
    assert_eq!(pos.hash, hash);

    let _ = movegen::perft(&mut pos, 3);
    let _ = movegen::perft_divide_limited(&mut pos, 3, u64::MAX);
    assert_eq!(
        pos.history, before,
        "perft traverses paths, not game history"
    );
    assert_eq!(pos.to_fen(), fen);
    assert_eq!(pos.hash, hash);
}

#[test]
fn en_passant_and_castling_probes_preserve_history() {
    for fen in [
        "k7/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
        "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
    ] {
        let mut pos = Position::from_fen(fen).expect("legal probe position");
        let before = pos.history.clone();
        let original_fen = pos.to_fen();
        let hash = pos.hash;
        let legal = movegen::generate_legal(&mut pos);
        if pos.ep_included {
            assert!(legal.iter().any(|m| m.to_uci() == "e5d6"));
        } else {
            assert!(legal.iter().any(|m| m.to_uci() == "e1g1"));
            assert!(legal.iter().any(|m| m.to_uci() == "e1c1"));
        }
        assert_eq!(pos.history, before);
        let _ = movegen::perft(&mut pos, 2);
        let _ = movegen::perft_divide_limited(&mut pos, 2, u64::MAX);
        assert_eq!(pos.history, before);
        assert_eq!(pos.to_fen(), original_fen);
        assert_eq!(pos.hash, hash);
    }
}
