//! Context-aware move-ordering histories: butterfly, continuation, and capture
//! history with bounded gravity-style updates.
//!
//! The butterfly history (`[side][from * 64 + to]`) treats every move as
//! independent. Two contexts materially sharpen ordering:
//!
//! * **Continuation history** — how well a move works *as a reply to* the
//!   previous move. Keyed by the previous moving piece/destination and the
//!   current moving piece/destination (the same pair-of-pairs representation in
//!   both halves), so the table learns "after the opponent's rook went to e8,
//!   our knight to f5 tends to cause cutoffs". The previous mover's piece type
//!   is read back from `prev.to` in the position the move created (the promoted
//!   piece for a promotion — a quiet promotion is banded separately and never
//!   queries this table; the pawn-vs-promoted distinction is documented and
//!   consistent between read and write).
//! * **Capture history** — how well a capture works in context, beyond its
//!   static exchange value. Keyed by the attacking piece type, the destination
//!   square, and the captured piece type (en passant captures the bypassed
//!   pawn; a promotion capture is keyed by the attacking pawn and its
//!   destination). SEE keeps its tactical role: capture history only refines
//!   ordering *inside* the SEE bands, and the bands are enforced by
//!   `search.rs`.
//!
//! All updates use a bounded gravity step (`gravity`) instead of raw
//! accumulation: the step shrinks as the value approaches the cap, so values
//! saturate asymptotically and can never overflow or escape their documented
//! ranges. `decay` ages every table between searches (`value /= 2`, truncating
//! toward zero, so negative entries age symmetrically).
//!
//! Memory: one flat `i32` block per table, allocated once at construction —
//! no per-node allocations. Continuation is `2 * 384 * 384` entries
//! (≈ 1.13 MiB); capture history is `2 * 384 * 6` (≈ 18 KiB).

use crate::position::Position;
use crate::types::{Move, Square, KING};

/// Butterfly-history cap (and the ordering range: `[0, BUTTERFLY_CAP]`).
pub const BUTTERFLY_CAP: i32 = 100_000;

/// Continuation-history cap. Ordering contribution is the raw value, so a
/// continuation entry can move a quiet move's score by at most ± this bound.
pub const CONT_CAP: i32 = 20_000;

/// Capture-history cap. Ordering contribution is clamped well below the cap
/// (see `search.rs`), so history refines — but never dominates — SEE.
pub const CAPTURE_CAP: i32 = 8_000;

/// Key space of one (moving piece type, destination) pair: six piece types ×
/// 64 destination squares. Keys are `piece_type * 64 + to`.
pub const CONT_KEYS: usize = 6 * 64;

/// Captured-piece dimension of capture history (piece types 0..=5).
pub const CAPTURE_PIECES: usize = 6;

/// Bounded gravity-style update: `value += delta - value * |delta| / cap`.
///
/// Properties (unit-tested below):
/// * the step shrinks as `|value|` approaches `cap`, so repeated updates
///   converge to `±cap` without ever exceeding it;
/// * the result is hard-clamped to `[−cap, cap]` as an overflow backstop,
///   and the intermediate arithmetic is done in `i64`, so any `i32` inputs
///   are safe;
/// * `delta = 0` is the identity.
#[inline]
pub fn gravity(value: i32, delta: i32, cap: i32) -> i32 {
    debug_assert!(cap > 0);
    let v = value as i64;
    let d = delta as i64;
    let c = cap as i64;
    let g = v + d - v * d.abs() / c;
    g.clamp(-(cap as i64), cap as i64) as i32
}

/// (moving piece type, destination) key shared by both context tables.
#[inline]
pub fn move_key(piece_type: usize, to: Square) -> usize {
    debug_assert!(piece_type <= KING);
    piece_type * 64 + to as usize
}

/// The continuation key of the *previous* move: its moving piece type read
/// back from the destination square of the position it created. `None` when no
/// previous move exists, or when the destination is somehow empty (a stale or
/// synthetic `prev_move` in tests) — such a move simply contributes no
/// continuation context.
pub fn prev_move_key(pos: &Position, pm: Move) -> Option<usize> {
    pos.piece_on(pm.to).map(|(_c, pt)| move_key(pt, pm.to))
}

/// The continuation key of a move about to be made in `pos`: the piece type on
/// `m.from` (the pre-move piece — promotions are keyed by the moving pawn) and
/// the destination square.
pub fn move_key_of(pos: &Position, m: Move) -> Option<usize> {
    pos.piece_on(m.from).map(|(_c, pt)| move_key(pt, m.to))
}

/// The capture-history key parts of a move about to be made in `pos`:
/// (attacking piece type, destination, captured piece type). `None` when the
/// move is not a capture. En passant is recognised as a capture of the
/// bypassed pawn (see `search::captured_piece` semantics).
pub fn capture_key(pos: &Position, m: Move, captured: usize) -> Option<usize> {
    pos.piece_on(m.from)
        .map(|(_c, pt)| capture_key_raw(pt, m.to, captured))
}

/// Capture-history key from raw parts (used for updates where the parts were
/// captured while the move was still on the board).
#[inline]
pub fn capture_key_raw(attacker: usize, to: Square, captured: usize) -> usize {
    debug_assert!(attacker <= KING && captured <= KING);
    (attacker * 64 + to as usize) * CAPTURE_PIECES + captured
}

/// Bounded history tables with gravity updates and aging.
pub struct Histories {
    /// Butterfly history `[side][from * 64 + to]`, values in `[0, BUTTERFLY_CAP]`.
    pub(crate) butterfly: [[i32; 64 * 64]; 2],
    /// Continuation history, flat `[side][prev_key][curr_key]`, values in
    /// `[−CONT_CAP, CONT_CAP]`. Prev keys describe the opponent's last move;
    /// current keys the side to move's candidate.
    cont: Box<[i32]>,
    /// Capture history, flat `[side][capture_key]`, values in
    /// `[−CAPTURE_CAP, CAPTURE_CAP]`.
    capture: Box<[i32]>,
}

impl Histories {
    pub fn new() -> Self {
        Histories {
            butterfly: [[0; 64 * 64]; 2],
            cont: vec![0i32; 2 * CONT_KEYS * CONT_KEYS].into_boxed_slice(),
            capture: vec![0i32; 2 * CONT_KEYS * CAPTURE_PIECES].into_boxed_slice(),
        }
    }

    // -- butterfly ---------------------------------------------------------

    #[inline]
    pub fn butterfly_get(&self, side: usize, idx: usize) -> i32 {
        self.butterfly[side][idx]
    }

    #[inline]
    pub fn butterfly_update(&mut self, side: usize, idx: usize, delta: i32) {
        // The butterfly contract is `[0, BUTTERFLY_CAP]`: gravity toward the
        // cap, floored at zero so maluses cannot push a quiet score below its
        // band base.
        let v = gravity(self.butterfly[side][idx], delta, BUTTERFLY_CAP);
        self.butterfly[side][idx] = v.max(0);
    }

    // -- continuation ------------------------------------------------------

    #[inline]
    fn cont_index(side: usize, prev_key: usize, curr_key: usize) -> usize {
        (side * CONT_KEYS + prev_key) * CONT_KEYS + curr_key
    }

    #[inline]
    pub fn cont_get(&self, side: usize, prev_key: usize, curr_key: usize) -> i32 {
        self.cont[Self::cont_index(side, prev_key, curr_key)]
    }

    #[inline]
    pub fn cont_update(&mut self, side: usize, prev_key: usize, curr_key: usize, delta: i32) {
        let i = Self::cont_index(side, prev_key, curr_key);
        self.cont[i] = gravity(self.cont[i], delta, CONT_CAP);
    }

    // -- capture -----------------------------------------------------------

    #[inline]
    fn capture_index(side: usize, key: usize) -> usize {
        side * CONT_KEYS * CAPTURE_PIECES + key
    }

    #[inline]
    pub fn capture_get(&self, side: usize, key: usize) -> i32 {
        self.capture[Self::capture_index(side, key)]
    }

    #[inline]
    pub fn capture_update(&mut self, side: usize, key: usize, delta: i32) {
        let i = Self::capture_index(side, key);
        self.capture[i] = gravity(self.capture[i], delta, CAPTURE_CAP);
    }

    // -- aging -------------------------------------------------------------

    /// Age every table by one search generation: all values are halved toward
    /// zero (Rust integer division truncates toward zero, so negative
    /// continuation/capture entries age symmetrically). Keeps knowledge from a
    /// previous `go` from dominating a fresh search without discarding it.
    pub fn decay(&mut self) {
        for side in 0..2 {
            for v in self.butterfly[side].iter_mut() {
                *v /= 2;
            }
        }
        for v in self.cont.iter_mut() {
            *v /= 2;
        }
        for v in self.capture.iter_mut() {
            *v /= 2;
        }
    }
}

impl Default for Histories {
    fn default() -> Self {
        Self::new()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::position::Position;
    use crate::types::{BISHOP, BLACK, KNIGHT, PAWN, ROOK, WHITE};

    #[test]
    fn gravity_saturates_at_the_cap() {
        let mut v = 0;
        for _ in 0..200 {
            v = gravity(v, 64, 1_000);
            assert!(v <= 1_000, "gravity escaped the cap: {v}");
        }
        assert!(v >= 900, "gravity did not converge to the cap: {v}");
        let mut v = 0;
        for _ in 0..200 {
            v = gravity(v, -64, 1_000);
            assert!(v >= -1_000, "gravity escaped the negative cap: {v}");
        }
        assert!(
            v <= -900,
            "gravity did not converge to the negative cap: {v}"
        );
    }

    #[test]
    fn gravity_never_overflows_on_extreme_inputs() {
        for value in [i32::MIN, -100_000, 0, 100_000, i32::MAX] {
            for delta in [i32::MIN, -50_000, -1, 0, 1, 50_000, i32::MAX] {
                for cap in [1, 1_000, 100_000] {
                    let g = gravity(value, delta, cap);
                    assert!(
                        (-cap..=cap).contains(&g),
                        "gravity({value}, {delta}, {cap}) = {g} escaped the clamp"
                    );
                }
            }
        }
    }

    #[test]
    fn gravity_zero_delta_is_the_identity() {
        assert_eq!(gravity(123, 0, 1_000), 123);
        assert_eq!(gravity(-456, 0, 1_000), -456);
    }

    #[test]
    fn butterfly_updates_stay_in_contract() {
        let mut h = Histories::new();
        h.butterfly_update(WHITE, 3, 10_000);
        assert_eq!(h.butterfly_get(WHITE, 3), 10_000);
        for _ in 0..100 {
            h.butterfly_update(WHITE, 3, 100_000);
        }
        assert!(h.butterfly_get(WHITE, 3) <= BUTTERFLY_CAP);
        assert!(h.butterfly_get(WHITE, 3) >= 0);
        // Maluses floor at zero: the butterfly contract is non-negative.
        for _ in 0..100 {
            h.butterfly_update(WHITE, 3, -100_000);
        }
        assert_eq!(h.butterfly_get(WHITE, 3), 0);
    }

    #[test]
    fn continuation_indexing_covers_both_contexts() {
        let mut h = Histories::new();
        // After Black's rook to e8 (key ROOK * 64 + e8), our knight to f5.
        let prev = move_key(ROOK, 60); // e8 = 60
        let curr = move_key(KNIGHT, 53); // f5 = 53
        h.cont_update(WHITE, prev, curr, 5_000);
        assert_eq!(h.cont_get(WHITE, prev, curr), 5_000);
        // Symmetric keys are distinct slots.
        assert_eq!(h.cont_get(WHITE, curr, prev), 0);
        // Black's table is a separate slot.
        assert_eq!(h.cont_get(BLACK, prev, curr), 0);
    }

    #[test]
    fn capture_indexing_separates_victim_and_destination() {
        let mut h = Histories::new();
        let k1 = capture_key_raw(KNIGHT, 27, PAWN); // knight takes pawn on d4
        let k2 = capture_key_raw(KNIGHT, 27, ROOK); // knight takes rook on d4
        let k3 = capture_key_raw(KNIGHT, 28, PAWN); // knight takes pawn on e4
        let k4 = capture_key_raw(BISHOP, 27, PAWN); // bishop takes pawn on d4
        h.capture_update(WHITE, k1, 4_000);
        assert_eq!(h.capture_get(WHITE, k1), 4_000);
        assert_eq!(h.capture_get(WHITE, k2), 0);
        assert_eq!(h.capture_get(WHITE, k3), 0);
        assert_eq!(h.capture_get(WHITE, k4), 0);
        assert_eq!(h.capture_get(BLACK, k1), 0);
    }

    #[test]
    fn en_passant_and_promotion_capture_keys() {
        // White pawn e5, Black pawn d5 just played (ep square d6). e5xd6 e.p.
        let pos = Position::from_fen("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1").expect("fen");
        let m = Move::from_uci("e5d6").expect("parse");
        let victim = crate::search::captured_piece(&pos, m).expect("ep captures");
        assert_eq!(victim, PAWN, "en passant captures the bypassed pawn");
        let key = capture_key(&pos, m, victim).expect("attacker");
        assert_eq!(
            key,
            capture_key_raw(PAWN, 43, PAWN),
            "pawn on e5 to d6, victim pawn"
        );

        // Promotion capture: c7xd8=Q — keyed by the attacking pawn and d8.
        let pos = Position::from_fen("3n4/2P5/8/8/8/8/8/4K2k w - - 0 1").expect("fen");
        let m = Move::from_uci("c7d8q").expect("parse");
        let victim = crate::search::captured_piece(&pos, m).expect("promo captures");
        assert_eq!(victim, KNIGHT);
        let key = capture_key(&pos, m, victim).expect("attacker");
        assert_eq!(
            key,
            capture_key_raw(PAWN, 59, KNIGHT),
            "the attacking pawn and the destination define the key"
        );
    }

    #[test]
    fn prev_and_current_move_keys_read_the_board() {
        // After h7-h5 the black pawn sits on h5.
        let pos = Position::from_fen("rnbqkbnr/ppppppp1/8/7p/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 2")
            .expect("fen");
        let pm = Move::from_uci("h7h5").expect("parse");
        assert_eq!(prev_move_key(&pos, pm), Some(move_key(PAWN, 39)));
        // The white pawn on e2 keys as (PAWN, e4 destination) for e2e4.
        let m = Move::from_uci("e2e4").expect("parse");
        assert_eq!(move_key_of(&pos, m), Some(move_key(PAWN, 28)));
        // A stale prev move (its destination is empty in this position) yields
        // no context instead of a wrong one.
        let stale = Move::from_uci("a7a6").expect("parse");
        assert_eq!(prev_move_key(&pos, stale), None);
    }

    #[test]
    fn decay_ages_every_table_toward_zero() {
        let mut h = Histories::new();
        h.butterfly_update(WHITE, 10, 1_000);
        h.cont_update(BLACK, 1, 2, -900);
        h.capture_update(WHITE, capture_key_raw(ROOK, 0, PAWN), 700);
        h.decay();
        assert_eq!(h.butterfly_get(WHITE, 10), 500);
        assert_eq!(h.cont_get(BLACK, 1, 2), -450);
        assert_eq!(h.capture_get(WHITE, capture_key_raw(ROOK, 0, PAWN)), 350);
        h.decay();
        h.decay();
        assert_eq!(h.butterfly_get(WHITE, 10), 125);
        assert_eq!(
            h.cont_get(BLACK, 1, 2),
            -112,
            "negative entries age symmetrically"
        );
        assert_eq!(h.capture_get(WHITE, capture_key_raw(ROOK, 0, PAWN)), 87);
    }
}
