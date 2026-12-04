//! Dump the KPK table for independent verification against a reference
//! implementation (python-chess). Not part of the shipped binary; used by
//! `scripts/kpk_verify.py` and by the exhaustive test in `src/kpk.rs`.
//!
//! Output: one line per legal state, `wk bk pawn stm pawn_black outcome plies`.
use flawless::kpk;
use flawless::position::Position;

fn fen_of(wk: u8, bk: u8, p: u8, side: usize, pawn_black: bool) -> String {
    let mut board = ['.'; 64];
    board[wk as usize] = 'K';
    board[bk as usize] = 'k';
    board[p as usize] = if pawn_black { 'p' } else { 'P' };
    let mut out = String::new();
    for r in (0..8).rev() {
        let mut empty = 0;
        for f in 0..8 {
            let c = board[r * 8 + f];
            if c == '.' {
                empty += 1;
            } else {
                if empty > 0 {
                    out.push_str(&empty.to_string());
                    empty = 0;
                }
                out.push(c);
            }
        }
        if empty > 0 {
            out.push_str(&empty.to_string());
        }
        if r > 0 {
            out.push('/');
        }
    }
    out.push(' ');
    out.push(if side == 0 { 'w' } else { 'b' });
    out
}

fn main() {
    // The dump must come from the exact table the oracle compares against: build
    // it up front and fail loudly when the build is refused (a dump of `U` rows
    // from an uninitialized table would silently "verify" garbage).
    kpk::warm_up();
    if !kpk::is_ready() {
        eprintln!("kpk table initialization failed (memory refused); cannot dump");
        std::process::exit(1);
    }
    let mut n = 0u64;
    let mut bad = 0u64;
    for wk in 0..64u8 {
        for bk in 0..64u8 {
            for p in 8..56u8 {
                for side in [0usize, 1] {
                    for pawn_black in [false, true] {
                        let fen = format!("{} - - 0 1", fen_of(wk, bk, p, side, pawn_black));
                        let pos = match Position::from_fen(&fen) {
                            Ok(p) => p,
                            Err(_) => {
                                bad += 1;
                                if bad < 4 {
                                    eprintln!("parse fail: {fen}");
                                }
                                continue;
                            }
                        };
                        if !kpk::is_supported(&pos) {
                            continue;
                        }
                        let r = kpk::probe(&pos);
                        let tag = match r.outcome {
                            kpk::KpkOutcome::Win => "W",
                            kpk::KpkOutcome::Draw => "D",
                            kpk::KpkOutcome::Unsupported => "U",
                        };
                        println!(
                            "{wk} {bk} {p} {side} {} {tag} {}",
                            pawn_black as u8, r.plies
                        );
                        n += 1;
                    }
                }
            }
        }
    }
    eprintln!("states: {n} bad: {bad}");
}
