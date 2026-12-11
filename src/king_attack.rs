//! Attacker-weighted king-sphere danger (registered follow-up engineering).
//!
//! # Why this exists
//!
//! The registered audit (`docs/DEEP_AUDIT_2026-11-29-30.md` §13 and
//! `benches/diagnostics/needle-adjudication-2026-11-29.md`) records an open
//! evaluation weakness: the classical `king_safety` term prices a king that
//! stands under heavy fire at almost nothing. In the adjudicated reference
//! position the king on d1 is attacked by a queen, two rooks, two bishops and a
//! knight, yet `king_safety` contributes only −56 cp while the material term
//! contributes +200 cp, so the engine believes it is comfortably ahead in a
//! position the reference engine scores at roughly −145 cp. The bias is not
//! uniform (it is +69 cp on a healthy root and +296 cp on the exposed-king
//! root), which is the signature of a *missing* danger signal rather than of a
//! mis-scaled one.
//!
//! The root cause is the shape of the existing model: `king_safety` asks "does
//! this enemy piece touch the 3×3 block around the king?" and charges a fixed
//! per-piece unit count (2 for a knight or bishop, 3 for a rook) regardless of
//! the material the attacker carries or of how much of the king's
//! neighbourhood it actually bears on. Two things are missing:
//!
//! 1. **The weight of the attacker.** A queen and a knight both contribute
//!    `2` units regardless of the material they carry.
//! 2. **How much of the king's neighbourhood is actually pressed.** The unit
//!    count asks "does this piece touch the king's neighbourhood?", not "what
//!    does this piece bear on?".
//!
//! # The model
//!
//! For the side that owns the king, with the king on square `K`:
//!
//! * The **king's sphere** is the block of squares within Chebyshev distance
//!   [`SPHERE_RADIUS`] of `K` (5×5 around the king, clipped to the board).
//!   Danger is local: a heavy piece bearing on the far wing of the board is
//!   not a threat to the king.
//! * For every enemy attacker (pawn, knight, bishop, rook, queen) the **real**
//!   attack set is computed with the same magic-bitboard geometry the move
//!   generator uses, so blockers are respected and a piece behind its own
//!   pawn does not count.
//! * `hits` is the number of squares of the king's sphere that this attacker
//!   bears on. A slider that is blocked contributes only the squares it can
//!   really see.
//! * The attacker's **material value** weights its hits, so the term is
//!   *attacker-weighted*: `units = Σ attacker_value × hits`, in centipawns.
//! * The response is **quadratic** — danger compounds with the number and the
//!   weight of the attackers — and is scaled by [`DANGER_DIVISOR`].
//!
//! The king's own square *is* part of the sphere: an attacker that bears on
//! the king's square bears on the king. (The search prices checks separately
//! through check extensions and the mate-proof tests; this term prices the
//! *positional* danger of the king standing in a pressed neighbourhood, which
//! no search feature replaces.)
//!
//! The term is **not** a duplicate of `king_safety`: `king_safety` is a
//! home-rank pawn-shelter score with a crude per-piece contact count, while
//! this term measures the real, block-aware attack pressure of the enemy's
//! material on the king's neighbourhood wherever the king stands.
//!
//! # No fitted constants
//!
//! The single scale constant is *declared*, not fitted: it is derived from the
//! engine's own piece value and one stated design target, and it is never
//! tuned against a position fixture. See [`DANGER_DIVISOR`].
//!
//! # Ship status
//!
//! The term ships **enabled by default** since the 2026-12-06 evidence-driven
//! upgrade (`src/ablation.rs::DEFAULT_MODULES`): the Lichess game SQYGYC2X
//! collapsed through a mating net that the default evaluation prices at +0.64
//! static, and this term makes the engine find the mating move `Re1` at depth
//! 10 (`benches/diagnostics/lichess-2026-12-06/phase2-root-causes.md` RC1).
//! Bench identity with the term on: `a5705924fdd4b5d1` / 28,293,211 nodes at
//! depth 10. It can be switched off per process with `FLAWLESS_ABLATE=king_attack`,
//! which restores the pre-2026-12-06 eval byte-exactly (bench signature
//! `cb367fdefc74746e` / 27,295,392 nodes).

use crate::attack;
use crate::eval::{PIECE_VALUE_MG, TEMPO};
use crate::position::Position;
use crate::types::*;

/// Chebyshev radius of the king's sphere: the squares within this distance of
/// the king in which an enemy attack counts as a threat to the king's safety.
pub const SPHERE_RADIUS: i32 = 2;

/// Divisor of the quadratic danger response.
///
/// `units` is the attack pressure in centipawns (the sum over enemy attackers
/// of their material value × the number of squares of the king's sphere they
/// bear on). The response is quadratic, so the penalty grows faster than the
/// pressure — two attackers are far worse than one, three are worse still.
///
/// The scale is a *declared design target*, not a fitted coefficient:
///
/// ```text
/// one enemy queen (900 cp) bearing on THREE squares of the king's
/// neighbourhood is priced at FIVE tempos (5 * 12 = 60 cp):
///     units = 3 * 900 = 2700
///     2700² / 121_500 = 60 cp
/// ```
///
/// i.e. "a single heavy attacker pressing a third of the king's neighbourhood
/// is a five-tempo positional penalty", and every extra attacker or extra
/// pressed square compounds quadratically from there. The constant is derived
/// from two in-tree constants (`PIECE_VALUE_MG[QUEEN]` and `TEMPO`) and is
/// never tuned against a position fixture (PREREGISTRATION: no
/// fixture-fitting). The term ships **enabled by default** since the
/// 2026-12-06 evidence-driven upgrade (`src/ablation.rs::DEFAULT_MODULES`);
/// it is switched off per process with `FLAWLESS_ABLATE=king_attack`. Any
/// change to the scale requires its own registered screen.
pub const DANGER_DIVISOR: i32 = {
    // The declared anchor: 3 pressed squares by a queen, priced at 5 tempos.
    let pressure = 3 * PIECE_VALUE_MG[QUEEN];
    pressure * pressure / (5 * TEMPO)
};

/// The squares within [`SPHERE_RADIUS`] of `king_sq` (Chebyshev distance),
/// clipped to the board.
///
/// The mask depends only on the king's square, so all 64 masks are precomputed
/// once at compile time. `danger` runs at every evaluation leaf for both colours,
/// so the previous per-call 5×5 loop (up to 25 iterations × 2 sides × every leaf)
/// is replaced by a single table load with a byte-identical result.
const fn build_sphere_masks() -> [u64; 64] {
    let mut t = [0u64; 64];
    let mut sq = 0usize;
    while sq < 64 {
        let kf = (sq & 7) as i32;
        let kr = (sq >> 3) as i32;
        let mut mask = 0u64;
        let mut df = -SPHERE_RADIUS;
        while df <= SPHERE_RADIUS {
            let mut dr = -SPHERE_RADIUS;
            while dr <= SPHERE_RADIUS {
                let nf = kf + df;
                let nr = kr + dr;
                if nf >= 0 && nf < 8 && nr >= 0 && nr < 8 {
                    mask |= 1u64 << make_square(nf as u8, nr as u8);
                }
                dr += 1;
            }
            df += 1;
        }
        t[sq] = mask;
        sq += 1;
    }
    t
}

static SPHERE_MASKS: [u64; 64] = build_sphere_masks();

/// The squares within [`SPHERE_RADIUS`] of `king_sq` (Chebyshev distance),
/// clipped to the board.
pub fn sphere_mask(king_sq: Square) -> u64 {
    SPHERE_MASKS[king_sq as usize]
}

/// The king's sphere for `color`, or `0` when that side has no king. Used by the fused search
/// evaluation, which accumulates the enemy attackers' units against this sphere while it computes
/// their mobility sets (see `eval::search_total`).
pub fn king_sphere(pos: &Position, color: usize) -> u64 {
    let king_sq = king_square(pos, color);
    if king_sq == INVALID_SQUARE {
        0
    } else {
        sphere_mask(king_sq)
    }
}

/// The square of `color`'s king, or [`INVALID_SQUARE`] when the side has none.
fn king_square(pos: &Position, color: usize) -> Square {
    let mut bits = pos.pieces[color * 6 + KING];
    let mut sq = INVALID_SQUARE;
    while bits != 0 {
        sq = lsb(bits);
        bits &= bits - 1;
    }
    sq
}

/// The attacker-weighted king danger for `color`, in centipawns.
///
/// The value is **negative** when the enemy presses the king and **zero** when
/// nothing bears on the king's sphere. The function is colour-symmetric by
/// construction: the same code path runs for both sides, so a mirrored
/// position produces the negated score.
///
/// This is the ONE-SIDED value: the danger to `color`'s king alone. The
/// `king_attack` field of `eval::breakdown` (and therefore the number the CLI
/// prints) is the colour-normalised difference of the two sides, so a raw
/// value from this function must not be compared against the printed field
/// without subtracting the other side's danger.
pub fn danger(pos: &Position, color: usize) -> i32 {
    let them = 1 - color;
    let king_sq = king_square(pos, color);
    if king_sq == INVALID_SQUARE {
        return 0;
    }
    let sphere = sphere_mask(king_sq);
    let occ = pos.occ_all;

    let mut units: i64 = 0;
    for ptype in [PAWN, KNIGHT, BISHOP, ROOK, QUEEN] {
        let value = PIECE_VALUE_MG[ptype] as i64;
        if value == 0 {
            continue;
        }
        let mut bits = pos.pieces[them * 6 + ptype];
        while bits != 0 {
            let sq = lsb(bits);
            bits &= bits - 1;
            let attacked = match ptype {
                PAWN => attack::pawn_attacks_lookup(them, sq),
                KNIGHT => attack::KNIGHT_ATTACKS[sq as usize],
                BISHOP => attack::bishop_attacks(sq, occ),
                ROOK => attack::rook_attacks(sq, occ),
                _ => attack::queen_attacks(sq, occ),
            };
            let hits = popcount(attacked & sphere) as i64;
            if hits > 0 {
                units += hits * value;
            }
        }
    }

    danger_from_units(units)
}

/// The quadratic danger response for a total of `units` (see [`danger`]). Shared with the fused
/// search evaluation so both paths apply the identical formula.
pub fn danger_from_units(units: i64) -> i32 {
    if units == 0 {
        return 0;
    }
    // Quadratic response, computed in 64 bits so an absurd position (fuzz
    // positions may hold many queens) cannot overflow the centipawn score.
    let scaled = -((units * units) / DANGER_DIVISOR as i64);
    scaled.clamp(i32::MIN as i64, i32::MAX as i64) as i32
}

/// The attacker units one piece contributes against a king sphere: its material value times the
/// number of sphere squares it attacks. Same term as the `hits * value` sum in [`danger`].
#[inline]
pub fn attacker_units(ptype: usize, attacked: u64, sphere: u64) -> i64 {
    let value = PIECE_VALUE_MG[ptype] as i64;
    value * popcount(attacked & sphere) as i64
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::position::Position;

    fn pos_from_fen(fen: &str) -> Position {
        Position::from_fen(fen).expect("valid FEN")
    }

    /// The reference positions all use a white king on a1, whose 5×5 sphere is
    /// clipped to the 3×3 block a1..c3.
    ///
    /// White king a1, black rook h2: the rook bears on c2, b2 and a2 (three
    /// sphere squares) along the second rank.
    const ROOK_FEN: &str = "7k/8/8/8/8/8/7r/K7 w - - 0 1";
    /// The same position with a queen instead of the rook: the same three
    /// sphere squares are pressed, by a heavier piece.
    const QUEEN_FEN: &str = "7k/8/8/8/8/8/7q/K7 w - - 0 1";
    /// The rook position with a black pawn on e2 blocking the second rank: the
    /// rook now sees g2 and f2 only, both outside the king's sphere.
    const BLOCKED_FEN: &str = "7k/8/8/8/8/8/4p2r/K7 w - - 0 1";
    /// A second black rook on c8 presses c3, c2 and c1 — the other half of the
    /// sphere.
    const TWO_ROOKS_FEN: &str = "2r4k/8/8/8/8/8/7r/K7 w - - 0 1";
    /// A black queen on a3 bears on the whole a-file and the diagonals out of
    /// it: a2, a1 (the king's own square), b3, c3, b2 and c1 — six sphere
    /// squares.
    const QUEEN_NEAR_FEN: &str = "7k/8/8/8/8/q7/8/K7 w - - 0 1";

    /// The sphere is the 5x5 block around the king, clipped to the board.
    #[test]
    fn sphere_is_the_five_by_five_block() {
        // King on d1 -> files b..f, ranks 1..3.
        let m = sphere_mask(make_square(3, 0));
        assert_eq!(popcount(m), 5 * 3);
        assert_ne!(m & (1u64 << make_square(1, 0)), 0); // b1 is inside
        assert_ne!(m & (1u64 << make_square(5, 2)), 0); // f3 is inside
        assert_eq!(m & (1u64 << make_square(6, 0)), 0); // g1 is outside
        assert_eq!(m & (1u64 << make_square(3, 3)), 0); // d4 is outside
    }

    /// The sphere must be clipped at the board edge (a corner king has a
    /// 3x3 sphere, not 5x5).
    #[test]
    fn sphere_is_clipped_at_the_edges() {
        assert_eq!(popcount(sphere_mask(make_square(0, 0))), 9); // a1
        assert_eq!(popcount(sphere_mask(make_square(7, 7))), 9); // h8
        assert_eq!(popcount(sphere_mask(make_square(7, 0))), 9); // h1
        assert_eq!(popcount(sphere_mask(make_square(3, 3))), 25); // d4
    }

    /// The precomputed `SPHERE_MASKS` table must agree with an independent
    /// per-square loop for every one of the 64 king squares. The table is the
    /// hot path (one load per `danger` call, which runs at every evaluation
    /// leaf for both colours), so a mis-built entry would silently misprice
    /// every position whose king sits on that square. This exhaustive check
    /// pins the table against the obvious reference computation.
    #[test]
    fn sphere_mask_table_matches_the_reference_loop_for_every_square() {
        fn reference(king_sq: Square) -> u64 {
            let kf = file_of(king_sq) as i32;
            let kr = rank_of(king_sq) as i32;
            let mut mask = 0u64;
            for df in -SPHERE_RADIUS..=SPHERE_RADIUS {
                for dr in -SPHERE_RADIUS..=SPHERE_RADIUS {
                    let nf = kf + df;
                    let nr = kr + dr;
                    if (0..8).contains(&nf) && (0..8).contains(&nr) {
                        mask |= 1u64 << make_square(nf as u8, nr as u8);
                    }
                }
            }
            mask
        }
        for sq in 0u32..64 {
            let sq = sq as Square;
            assert_eq!(
                sphere_mask(sq),
                reference(sq),
                "sphere mask mismatch for king square {sq}"
            );
            // The table entry and the accessor must agree.
            assert_eq!(SPHERE_MASKS[sq as usize], sphere_mask(sq));
        }
        // Symmetry: the sphere of a square and of its 180-degree rotation have
        // the same population (clipping is symmetric under rotation).
        for sq in 0u32..64 {
            let sq = sq as Square;
            assert_eq!(
                popcount(sphere_mask(sq)),
                popcount(sphere_mask(sq ^ 56)),
                "sphere population not rotation-symmetric at {sq}"
            );
        }
    }

    /// No enemy attacker reaches the sphere -> no danger.
    #[test]
    fn no_attackers_means_no_danger() {
        let pos = pos_from_fen("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1");
        assert_eq!(danger(&pos, 0), 0);
        assert_eq!(danger(&pos, 1), 0);
    }

    /// One rook pressing three sphere squares: 3 x 500 = 1500 cp of pressure
    /// -> 1500^2 / 121500 = 18 cp of danger.
    #[test]
    fn one_rook_pressing_three_squares_is_eighteen_centipawns() {
        let pos = pos_from_fen(ROOK_FEN);
        let units = 3 * 500;
        assert_eq!(danger(&pos, 0), -(units * units / DANGER_DIVISOR));
        assert_eq!(danger(&pos, 0), -18);
    }

    /// One queen pressing the same three squares: 3 x 900 = 2700 cp of
    /// pressure -> 2700^2 / 121500 = 60 cp = five tempos. This is the declared
    /// design scale.
    #[test]
    fn one_queen_pressing_three_squares_is_five_tempos() {
        let pos = pos_from_fen(QUEEN_FEN);
        let units = 3 * 900;
        assert_eq!(danger(&pos, 0), -(units * units / DANGER_DIVISOR));
        assert_eq!(danger(&pos, 0), -5 * TEMPO);
    }

    /// The term is attacker-weighted: with the same geometry (the same three
    /// pressed squares) a heavier attacker must cost more.
    #[test]
    fn danger_is_attacker_weighted() {
        let rook = pos_from_fen(ROOK_FEN);
        let queen = pos_from_fen(QUEEN_FEN);
        assert!(
            danger(&queen, 0) < danger(&rook, 0),
            "a queen must weigh more than a rook: {} vs {}",
            danger(&queen, 0),
            danger(&rook, 0)
        );
    }

    /// Blockers are respected: a black pawn between the rook and the king's
    /// neighbourhood removes the attack entirely.
    #[test]
    fn blockers_are_respected() {
        let open = pos_from_fen(ROOK_FEN);
        let blocked = pos_from_fen(BLOCKED_FEN);
        assert!(danger(&open, 0) < 0);
        assert_eq!(
            danger(&blocked, 0),
            0,
            "the e2 blocker stops the rook from reaching the king's sphere"
        );
    }

    /// An attacker whose reach never enters the king's sphere contributes
    /// nothing.
    #[test]
    fn distant_attackers_do_not_count() {
        // Black rook h8, black king g8: neither reaches a1..c3.
        let pos = pos_from_fen("6kr/8/8/8/8/8/8/K7 w - - 0 1");
        assert_eq!(danger(&pos, 0), 0);
    }

    /// The king's own square is part of the sphere: the queen on a3 bears on
    /// a2, a1, b3, c3, b2 and c1 — six sphere squares including the king's
    /// own square. (Excluding the king's square would give five hits and
    /// −200 cp instead of −240 cp, so this pin also fixes the king's square
    /// inside the sphere.)
    #[test]
    fn the_king_square_is_part_of_the_sphere() {
        let pos = pos_from_fen(QUEEN_NEAR_FEN);
        let units = 6 * 900;
        assert_eq!(danger(&pos, 0), -(units * units / DANGER_DIVISOR));
        assert_eq!(danger(&pos, 0), -240);
    }

    /// Two attackers compound: the response is quadratic, so the sum of two
    /// attackers is worse than either alone and worse than the sum.
    #[test]
    fn danger_compounds_quadratically() {
        let one = pos_from_fen(ROOK_FEN);
        let two = pos_from_fen(TWO_ROOKS_FEN);
        let d1 = -danger(&one, 0);
        let d2 = -danger(&two, 0);
        assert!(
            d2 > d1,
            "two attackers must be worse than one: {d2} vs {d1}"
        );
        assert!(
            d2 > 2 * d1,
            "the response must be super-linear: {d2} vs {}",
            2 * d1
        );
    }

    /// Mirroring the board and swapping the colours preserves the danger of
    /// the corresponding side.
    #[test]
    fn danger_is_colour_symmetric() {
        let pos = pos_from_fen(ROOK_FEN);
        // 180-degree mirror of ROOK with the colours swapped: white king a1 ->
        // black king h8, black rook h2 -> white rook a7, black king h8 ->
        // white king a1.
        let mirrored = pos_from_fen("7k/R7/8/8/8/8/8/K7 b - - 0 1");
        assert_eq!(danger(&pos, 0), danger(&mirrored, 1));
    }

    /// The term is independent of the classical home-rank shield: it fires
    /// where `king_safety` is silent (the king is exposed but not on its home
    /// rank) and it is a different quantity (attacker-material weighted
    /// pressure instead of a pawn-shelter score).
    #[test]
    fn term_sees_an_exposed_king_off_the_home_rank() {
        // White king on e4 (not the home rank), black queen on a4 bearing on
        // the sphere around e4 (files c..g, ranks 2..6).
        let pos = pos_from_fen("4k3/8/8/8/q3K3/8/8/8 w - - 0 1");
        assert!(danger(&pos, 0) < 0, "the term must see an exposed king");
    }
}
