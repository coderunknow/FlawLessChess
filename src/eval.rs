//! Classical (handcrafted) evaluation.
//!
//! Design goals: reasonable strength, deterministic, fast, zero allocation, tapered
//! midgame/endgame interpolation, side-to-move relative centipawn output.
//!
//! The `Evaluator` trait is the seam for a future NNUE evaluator (intentionally NOT
//! the default and not implemented in v1).

use crate::attack;
use crate::king_attack;
use crate::position::Position;
use crate::types::*;
use std::sync::LazyLock;

pub const MATE_SCORE: i32 = 30_000;
pub const INF_SCORE: i32 = 31_000;
pub const DRAW_SCORE: i32 = 0;

/// Maximum search ply. The search returns a static evaluation at `ply >= MAX_PLY`
/// before it looks for mate, so the deepest checkmate node the search can reach is
/// at `MAX_PLY - 1` and the longest mate it can report is `MAX_PLY` plies from the root.
pub const MAX_PLY: i32 = 128;

/// Lower edge of the mate-score band.
///
/// A mate score is `MATE_SCORE - d`, where `d` is the number of plies to mate
/// measured from the root. Because `d <= MAX_PLY`, every reachable mate score is
/// at or above `MATE_SCORE - MAX_PLY`, so this is the widest band that still
/// classifies every reachable mate score as a mate score.
///
/// A narrower band is a correctness bug, not a tuning choice (it was `MATE_SCORE - 100`):
/// a mate 100+ plies away fell outside it, so the transposition table did not normalise
/// it to a ply-independent form and the UCI layer printed it as a centipawn score.
pub const MATE_BOUND: i32 = MATE_SCORE - MAX_PLY;

pub const PIECE_VALUE_MG: [i32; 6] = [100, 320, 330, 500, 900, 0];
pub const PIECE_VALUE_EG: [i32; 6] = [100, 300, 340, 500, 900, 0];
const PHASE_WEIGHT: [i32; 6] = [0, 1, 1, 2, 4, 0];
/// Total game phase value (a full set of pieces). The phase interpolates middlegame and
/// endgame scores: `phase == TOTAL_PHASE` is a pure middlegame position.
pub const TOTAL_PHASE: i32 = 24;
/// Tempo bonus awarded to the side to move, in centipawns.
pub const TEMPO: i32 = 12;
/// Middlegame value of a knight standing on an outpost square, in centipawns.
pub const OUTPOST_KNIGHT_MG: i32 = 30;
/// Endgame value of a knight standing on an outpost square, in centipawns.
pub const OUTPOST_KNIGHT_EG: i32 = 15;
/// Middlegame value of a bishop standing on an outpost square, in centipawns.
pub const OUTPOST_BISHOP_MG: i32 = 15;
/// Endgame value of a bishop standing on an outpost square, in centipawns.
pub const OUTPOST_BISHOP_EG: i32 = 8;

// Piece-square tables, White's perspective, a1 = 0. Handcrafted for this project.
#[rustfmt::skip]
const PST_PAWN_MG: [i32; 64] = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10,-15,-15, 10, 10,  5,
     5,  5, 10, 20, 20, 10,  5,  5,
     0,  0,  0, 25, 25,  0,  0,  0,
     5, 10, 15, 25, 25, 15, 10,  5,
    15, 20, 25, 30, 30, 25, 20, 15,
    40, 45, 50, 55, 55, 50, 45, 40,
     0,  0,  0,  0,  0,  0,  0,  0,
];
#[rustfmt::skip]
const PST_PAWN_EG: [i32; 64] = [
     0,  0,  0,  0,  0,  0,  0,  0,
    90, 90, 90, 90, 90, 90, 90, 90,
    55, 55, 55, 55, 55, 55, 55, 55,
    35, 35, 35, 35, 35, 35, 35, 35,
    20, 20, 20, 20, 20, 20, 20, 20,
    10, 10, 10, 10, 10, 10, 10, 10,
     5,  5,  5,  5,  5,  5,  5,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
];
#[rustfmt::skip]
const PST_KNIGHT_MG: [i32; 64] = [
   -40,-25,-15,-10,-10,-15,-25,-40,
   -30,-15,  0,  5,  5,  0,-15,-30,
   -20,  0, 10, 15, 15, 10,  0,-20,
   -15,  5, 15, 20, 20, 15,  5,-15,
   -10, 10, 20, 22, 22, 20, 10,-10,
   -15,  5, 15, 20, 20, 15,  5,-15,
   -20,  0, 10, 15, 15, 10,  0,-20,
   -30,-15,-10, -5, -5,-10,-15,-30,
];
#[rustfmt::skip]
const PST_KNIGHT_EG: [i32; 64] = [
   -30,-15,-10,-10,-10,-10,-15,-30,
   -20,-10,  0,  0,  0,  0,-10,-20,
   -10,  0,  5, 10, 10,  5,  0,-10,
   -10,  0, 10, 12, 12, 10,  0,-10,
   -10,  0, 10, 12, 12, 10,  0,-10,
   -10,  0,  5, 10, 10,  5,  0,-10,
   -20,-10,  0,  0,  0,  0,-10,-20,
   -30,-15,-10,-10,-10,-10,-15,-30,
];
#[rustfmt::skip]
const PST_BISHOP_MG: [i32; 64] = [
   -15,-10,-10,-10,-10,-10,-10,-15,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5, 10, 10,  5,  0,-10,
   -10,  5, 10, 10, 10, 10,  5,-10,
   -10,  0, 10, 10, 10, 10,  0,-10,
   -10, 10, 10, 10, 10, 10, 10,-10,
   -10,  5,  0,  0,  0,  0,  5,-10,
   -15,-10,-10,-10,-10,-10,-10,-15,
];
#[rustfmt::skip]
const PST_BISHOP_EG: [i32; 64] = [
   -15,-10,-10,-10,-10,-10,-10,-15,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  5, 10, 10, 10, 10,  5,-10,
   -10,  5, 15, 15, 15, 15,  5,-10,
   -10,  5, 15, 15, 15, 15,  5,-10,
   -10,  0, 10, 10, 10, 10,  0,-10,
   -10,  5,  0,  0,  0,  0,  5,-10,
   -15,-10,-10,-10,-10,-10,-10,-15,
];
#[rustfmt::skip]
const PST_ROOK_MG: [i32; 64] = [
     0,  0,  2,  5,  5,  2,  0,  0,
     2,  5,  8, 10, 10,  8,  5,  2,
     5,  8, 10, 12, 12, 10,  8,  5,
     5,  8, 10, 12, 12, 10,  8,  5,
     5,  8, 10, 12, 12, 10,  8,  5,
     5,  8, 10, 12, 12, 10,  8,  5,
     8, 12, 15, 18, 18, 15, 12,  8,
    25, 25, 25, 25, 25, 25, 25, 25,
];
#[rustfmt::skip]
const PST_ROOK_EG: [i32; 64] = [
     5,  5,  5,  5,  5,  5,  5,  5,
     5,  8, 10, 10, 10, 10,  8,  5,
     0,  2,  5,  5,  5,  5,  2,  0,
     0,  2,  5,  5,  5,  5,  2,  0,
     0,  2,  5,  5,  5,  5,  2,  0,
     0,  2,  5,  5,  5,  5,  2,  0,
     5,  8, 12, 12, 12, 12,  8,  5,
    10, 12, 15, 15, 15, 15, 12, 10,
];
#[rustfmt::skip]
const PST_QUEEN_MG: [i32; 64] = [
   -10, -5, -2,  0,  0, -2, -5,-10,
    -5,  0,  2,  2,  2,  2,  0, -5,
    -2,  2,  5,  5,  5,  5,  2, -2,
     0,  2,  5,  5,  5,  5,  2,  0,
     0,  2,  5,  5,  5,  5,  2,  0,
    -2,  2,  5,  5,  5,  5,  2, -2,
    -5,  0,  2,  2,  2,  2,  0, -5,
   -10, -5, -2,  0,  0, -2, -5,-10,
];
#[rustfmt::skip]
const PST_QUEEN_EG: [i32; 64] = [
   -10, -5, -2,  0,  0, -2, -5,-10,
    -5,  0,  5,  5,  5,  5,  0, -5,
    -2,  5, 10, 10, 10, 10,  5, -2,
     0,  5, 10, 12, 12, 10,  5,  0,
     0,  5, 10, 12, 12, 10,  5,  0,
    -2,  5, 10, 10, 10, 10,  5, -2,
    -5,  0,  5,  5,  5,  5,  0, -5,
   -10, -5, -2,  0,  0, -2, -5,-10,
];
#[rustfmt::skip]
const PST_KING_MG: [i32; 64] = [
    25, 35, 25,  0, -5,  5, 40, 25,
    20, 25,  5,-15,-20,-10, 15, 15,
    -5, 10,-10,-25,-30,-25, -5, -5,
   -15,-10,-20,-30,-35,-30,-15,-15,
   -25,-20,-30,-35,-40,-35,-25,-25,
   -25,-20,-30,-35,-35,-30,-25,-25,
   -20,-15,-25,-30,-30,-25,-15,-20,
   -10, -5,-15,-20,-15,-20, -5,-10,
];
#[rustfmt::skip]
const PST_KING_EG: [i32; 64] = [
   -55,-35,-25,-15,-15,-25,-35,-55,
   -30,-20,-10,  0,  0,-10,-20,-30,
   -20,-10,  5, 10, 10,  5,-10,-20,
   -10,  0, 10, 15, 15, 10,  0,-10,
    -5,  5, 12, 18, 18, 12,  5, -5,
    -5,  5, 12, 18, 18, 12,  5, -5,
    -10,  0, 10, 15, 15, 10,  0,-10,
   -20,-10,  5, 10, 10,  5,-10,-20,
];

const PST_MG: [&[i32; 64]; 6] = [
    &PST_PAWN_MG,
    &PST_KNIGHT_MG,
    &PST_BISHOP_MG,
    &PST_ROOK_MG,
    &PST_QUEEN_MG,
    &PST_KING_MG,
];
const PST_EG: [&[i32; 64]; 6] = [
    &PST_PAWN_EG,
    &PST_KNIGHT_EG,
    &PST_BISHOP_EG,
    &PST_ROOK_EG,
    &PST_QUEEN_EG,
    &PST_KING_EG,
];

#[inline]
fn mirror_sq(sq: Square) -> Square {
    sq ^ 56
}
const PASSED_MG: [i32; 6] = [0, 10, 20, 38, 65, 100];
const PASSED_EG: [i32; 6] = [0, 25, 45, 80, 140, 220];

fn file_mask(file: i32) -> u64 {
    FILE_A << (file as u64)
}

// ---------- precomputed masks ----------
//
// Three tables used by the pawn-structure and passer terms on every evaluation. They are built
// once from the scalar formulas in this file (dedicated tests pin each table against its scalar
// twin, exhaustively over its whole input domain), so replacing a call site with a lookup cannot
// change a single value.

/// `file_mask(f-1) | file_mask(f+1)`, clipped to the board: the squares on the **neighbouring**
/// files of `f` only (the isolation test asks whether a friendly pawn stands beside the pawn, so
/// the pawn's own file is excluded).
static ADJACENT_FILES: LazyLock<[u64; 8]> = LazyLock::new(|| {
    let mut t = [0u64; 8];
    for (f, slot) in t.iter_mut().enumerate() {
        let f = f as i32;
        let mut m = 0u64;
        if f > 0 {
            m |= file_mask(f - 1);
        }
        if f < 7 {
            m |= file_mask(f + 1);
        }
        *slot = m;
    }
    t
});

/// `ahead_ranks_mask(white, rank)`, indexed `[white as usize]`.
static AHEAD_RANKS: LazyLock<[[u64; 8]; 2]> = LazyLock::new(|| {
    let mut t = [[0u64; 8]; 2];
    for rank in 0..8u8 {
        t[0][rank as usize] = ahead_ranks_mask(false, rank);
        t[1][rank as usize] = ahead_ranks_mask(true, rank);
    }
    t
});

/// The squares a pawn of one colour must keep free of enemy pawns to count as passed: every square
/// strictly ahead of it on its own and the two adjacent files. This is the *bitboard* form of the
/// `enemy_pawns & (files in f-1..f+1) & ahead(rank)` test the passer loop performs, so the loop
/// becomes one AND and one comparison per pawn.
static PASSED_SPAN: LazyLock<[[u64; 64]; 2]> = LazyLock::new(|| {
    let mut t = [[0u64; 64]; 2];
    for (white, table) in t.iter_mut().enumerate() {
        for (sq, slot) in table.iter_mut().enumerate() {
            let sq = sq as Square;
            let f = file_of(sq) as i32;
            let mut files = file_mask(f);
            if f > 0 {
                files |= file_mask(f - 1);
            }
            if f < 7 {
                files |= file_mask(f + 1);
            }
            *slot = files & ahead_ranks_mask(white == 1, rank_of(sq));
        }
    }
    t
});

/// Exact scalar reference for the [`ADJACENT_FILES`] table (kept for the equivalence test).
#[cfg(test)]
fn adjacent_files_scalar(f: i32) -> u64 {
    let mut m = 0u64;
    if f > 0 {
        m |= file_mask(f - 1);
    }
    if f < 7 {
        m |= file_mask(f + 1);
    }
    m
}

/// Exact scalar reference for the [`PASSED_SPAN`] table (kept for the equivalence test).
#[cfg(test)]
fn passed_span_scalar(white: bool, sq: Square) -> u64 {
    let f = file_of(sq) as i32;
    let mut files = file_mask(f);
    if f > 0 {
        files |= file_mask(f - 1);
    }
    if f < 7 {
        files |= file_mask(f + 1);
    }
    files & ahead_ranks_mask(white, rank_of(sq))
}

fn ahead_ranks_mask(us_white: bool, rank: u8) -> u64 {
    let mut m = 0u64;
    if us_white {
        for rr in (rank + 1)..8 {
            m |= RANK_1 << (rr * 8);
        }
    } else {
        for rr in 0..rank {
            m |= RANK_1 << (rr * 8);
        }
    }
    m
}

/// Bitboard of pawns on `pawns` that are passed against `enemy_pawns`.
fn passed_pawn_bits(pawns: u64, enemy_pawns: u64, us_white: bool) -> u64 {
    let span = &PASSED_SPAN[us_white as usize];
    let mut out = 0u64;
    let mut p = pawns;
    while p != 0 {
        let sq = lsb(p);
        p &= p - 1;
        if enemy_pawns & span[sq as usize] == 0 {
            out |= 1u64 << sq;
        }
    }
    out
}

#[derive(Default, Clone, Copy)]
pub struct EvalBreakdown {
    pub material: i32,
    pub pst: i32,
    pub mobility: i32,
    /// Passed-pawn rank bonuses (classic term, always on).
    pub pawns: i32,
    /// Pawn-structure analysis: isolated + doubled penalties and the free-path
    /// refinement for passers (feature-gated by the `pawn_structure` ablation bit).
    pub pawn_structure: i32,
    pub king_safety: i32,
    /// Attacker-weighted king-zone danger (module `king_danger`; default off).
    pub king_danger: i32,
    /// Attacker-material-weighted pressure on the 5x5 sphere around the king
    /// (module `king_attack`; enabled by default since the 2026-12-06 upgrade).
    ///
    /// Like every other field of this struct this is the COLOUR-NORMALISED
    /// difference: the danger to White's king minus the danger to Black's king.
    /// The one-sided value (the danger to a single king) is what
    /// `king_attack::danger(pos, color)` returns; a position whose two kings
    /// are under different amounts of fire therefore prints a DIFFERENCE, not
    /// the raw danger of either side. The CLI prints this field, so a raw
    /// one-side computation must not be compared against it directly.
    pub king_attack: i32,
    pub bishop_pair: i32,
    pub rook_file: i32,
    pub space: i32,
    pub outpost: i32,
    /// Fortress clamp applied to the tapered score (ROADMAP_DESIGN §2.2).
    pub fortress: i32,
    /// Tempo bonus for the side to move, in centipawns. Always [`TEMPO`].
    pub tempo: i32,
    /// Middlegame score from White's point of view, before phase interpolation.
    pub mg: i32,
    /// Endgame score from White's point of view, before phase interpolation.
    pub eg: i32,
    /// Game phase used for the middlegame/endgame interpolation, in `0..=TOTAL_PHASE`.
    /// `phase == TOTAL_PHASE` means a pure middlegame position.
    pub phase: i32,
    /// Final score from the side to move's point of view:
    /// `(+/- tapered) + tempo`.
    pub total: i32,
}

pub trait Evaluator {
    fn evaluate(&mut self, pos: &Position) -> i32;
    fn breakdown(&mut self, pos: &Position) -> EvalBreakdown;
}

/// The classical hand-crafted evaluator.
///
/// The KPK overlay mode is **frozen at construction** (2026-12-05, UCI/KPK
/// lifecycle review): `evaluate` must not silently switch evaluator semantics
/// when `kpk::warm_up()` completes while a search is in flight. A search
/// constructs its evaluator once ([`ClassicalEvaluator::frozen`]) and keeps
/// that mode for every node; TT bounds produced under one generation are
/// invalidated at the UCI layer when the engine initializes (see `uci`), so no
/// stored score can mix evaluator semantics.
#[derive(Clone, Copy)]
pub struct ClassicalEvaluator {
    /// Whether this evaluator may consult the KPK overlay. Captured at
    /// construction from the overlay's availability and never re-read.
    overlay: bool,
}

impl ClassicalEvaluator {
    /// Freeze the evaluator for one search (or one CLI run): the KPK overlay
    /// mode is captured now and never changes afterwards.
    pub fn frozen() -> Self {
        Self {
            overlay: crate::kpk::is_ready(),
        }
    }

    #[cfg(test)]
    pub(crate) fn with_overlay_for_test(overlay: bool) -> Self {
        Self { overlay }
    }

    /// The overlay mode this evaluator was frozen with (diagnostics/tests).
    pub fn overlay_frozen(&self) -> bool {
        self.overlay
    }
}

impl Default for ClassicalEvaluator {
    fn default() -> Self {
        Self::frozen()
    }
}

impl Evaluator for ClassicalEvaluator {
    fn evaluate(&mut self, pos: &Position) -> i32 {
        // Exact KPK endgame overlay (2026-12-03): a game-theoretic verdict, not
        // a heuristic term. `breakdown` (the tuner's view of the HCE) stays
        // pure; only the search-facing score is overlaid. See
        // `kpk::search_score` for the safety contract (rule-based draws are
        // decided before the evaluator runs, and the fifty-move clock is
        // enforced on the way to promotion). The overlay is consulted only when
        // this evaluator was frozen with it active (2026-12-05): an in-flight
        // search never changes evaluator semantics mid-search.
        if self.overlay {
            #[cfg(feature = "profile-search")]
            let t0_kpk = std::time::Instant::now();
            if let Some(score) = crate::kpk::search_score(pos) {
                #[cfg(feature = "profile-search")]
                crate::prof::timers::EVAL_KPK_NS.fetch_add(
                    t0_kpk.elapsed().as_nanos() as u64,
                    std::sync::atomic::Ordering::Relaxed,
                );
                return score;
            }
            #[cfg(feature = "profile-search")]
            crate::prof::timers::EVAL_KPK_NS.fetch_add(
                t0_kpk.elapsed().as_nanos() as u64,
                std::sync::atomic::Ordering::Relaxed,
            );
        }
        search_total(pos)
    }
    fn breakdown(&mut self, pos: &Position) -> EvalBreakdown {
        breakdown(pos)
    }
}

/// Square weights for space evaluation. Higher for central squares, symmetric
/// both horizontally and vertically so that colour mirroring preserves value.
const SPACE_WEIGHT: [i32; 64] = [
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 1, 2, 2, 2, 2, 1, 0, 1, 2, 3, 4, 4, 3, 2, 1,
    1, 2, 3, 4, 4, 3, 2, 1, 0, 1, 2, 2, 2, 2, 1, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
];

/// Compile-time guard: the space rank table (below) is built from [`SPACE_WEIGHT`] indexed by the
/// absolute square and is served to both colours. The historical code read `SPACE_WEIGHT[asq ^ 56]`
/// for Black; that equals `SPACE_WEIGHT[asq]` only because the table is vertically symmetric. If a
/// future edit breaks that symmetry, the space term would silently diverge for Black, so the
/// invariant is checked at compile time rather than left to a runtime test.
const _SPACE_WEIGHT_VERTICAL_SYMMETRY: () = {
    let mut i = 0usize;
    while i < 64 {
        if SPACE_WEIGHT[i] != SPACE_WEIGHT[i ^ 56] {
            panic!("SPACE_WEIGHT must be vertically symmetric for the space rank table");
        }
        i += 1;
    }
};

/// Per-rank lookup tables for the space term. `packed[r][mask]` is the sum of [`SPACE_WEIGHT`] over
/// the set bits of an 8-bit rank mask, with the sum of the per-square half-weights (`w / 2`, summed
/// per square, not `sum / 2`) packed alongside it: the full sum in the low 32 bits and the half sum
/// in the high 32 bits. Summing per rank instead of iterating set bits is value-identical: integer
/// addition is associative, so the reordered sum is exactly the same. The table replaces a
/// per-square `lsb` loop that dominated the space term on dense slider attack sets (a queen's
/// ~27 attacked squares were walked one at a time); it costs eight lookups per attack set regardless
/// of density.
///
/// The two fields are non-negative (every weight is in 0..=4, checked at compile time below), and
/// the totals over a whole position stay far below 2^31, so adding packed words never carries from
/// the low field into the high one. The hot path therefore does eight lookups per attack set instead
/// of sixteen and splits the two totals once at the end. This is exact integer arithmetic, not an
/// approximation: `space_rank_table_matches_weight_reference` checks both fields for every mask.
struct SpaceRankTables {
    packed: [[u64; 256]; 8],
}

/// Compile-time guard for the packed layout: every weight must be non-negative, or the low field
/// would borrow from the high field.
const _SPACE_WEIGHT_NON_NEGATIVE: () = {
    let mut i = 0usize;
    while i < 64 {
        if SPACE_WEIGHT[i] < 0 {
            panic!("SPACE_WEIGHT must be non-negative for the packed space table");
        }
        i += 1;
    }
};

const fn build_space_rank_tables() -> SpaceRankTables {
    let mut packed = [[0u64; 256]; 8];
    let mut r = 0usize;
    while r < 8 {
        let mut m = 0usize;
        while m < 256 {
            let mut s = 0i32;
            let mut h = 0i32;
            let mut f = 0usize;
            while f < 8 {
                if m & (1usize << f) != 0 {
                    let sq = r * 8 + f;
                    s += SPACE_WEIGHT[sq];
                    h += SPACE_WEIGHT[sq] / 2;
                }
                f += 1;
            }
            packed[r][m] = (s as u32 as u64) | ((h as u32 as u64) << 32);
            m += 1;
        }
        r += 1;
    }
    SpaceRankTables { packed }
}

static SPACE_RANK: SpaceRankTables = build_space_rank_tables();

/// Precomputed 3×3 king-zone masks (Chebyshev radius 1) for the `king_safety` term. The zone is
/// the same set of squares the per-eval nested loop built, so replacing the loop with a table load
/// is value-identical; the mask depends only on the king's square, so all 64 are built once.
const fn build_king_zone_masks() -> [u64; 64] {
    let mut t = [0u64; 64];
    let mut sq = 0usize;
    while sq < 64 {
        let kf = (sq & 7) as i32;
        let kr = (sq >> 3) as i32;
        let mut mask = 0u64;
        let mut df = -1i32;
        while df <= 1 {
            let mut dr = -1i32;
            while dr <= 1 {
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

static KING_ZONE_MASKS: [u64; 64] = build_king_zone_masks();

/// Classical king-attack unit weights for the `king_danger` module, indexed by
/// piece type (pawn, knight, bishop, rook, queen, king). These are the
/// long-standing classical king-attack units shared by classical engines
/// (pawn contact 1, knight/bishop 2, rook 3, queen 5); the same weights drive
/// the `king_safety` attack-unit score above, so no new hand-fitted numbers
/// enter the eval. The enemy king is never an attacker (kings cannot attack
/// into the zone); the friendly king defends its zone with weight 1.
const KING_ATTACK_UNIT: [i32; 6] = [1, 2, 2, 3, 5, 1];

/// Centipawns per king-attack unit aimed at (or defending) one zone square.
/// Anchored to [`TEMPO`], the eval's own declared positional unit: one
/// attacker unit pressed onto one square of the king zone is worth one tempo.
/// Derived constants only — the scale is never fitted to the trap fixtures
/// (PREREGISTRATION: no fixture-fitting).
const KING_DANGER_UNIT_CP: i32 = TEMPO;

/// Number of separately reported evaluation terms (the linear features of the HCE).
pub const NTERMS: usize = 12;

/// Names of the evaluation terms, in the order of [`term_vector`]. Every term is linear in its
/// own parameters before tapering, which is what makes a Texel-style fit over them well defined.
pub const TERM_NAMES: [&str; NTERMS] = [
    "material",
    "pst",
    "mobility",
    "passed",
    "pawn_structure",
    "rook_file",
    "space",
    "outpost",
    "bishop_pair",
    "king_safety",
    "king_danger",
    "king_attack",
];
/// Per-term weights in milli-units (1000 = 1.0), in [`TERM_NAMES`] order, plus the tempo weight.
///
/// Weights scale each term's middlegame and endgame contribution before tapering, so every
/// weighted term stays linear in its own parameter. The default is the identity, which leaves the
/// shipped evaluation byte-identical. Alternative weight sets are selected by the read-once
/// environment variable `FLAWLESS_EVAL_WEIGHTS`; an unknown value selects the default.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct TermWeights {
    pub terms: [i32; NTERMS],
    pub tempo: i32,
}

/// Identity weights: the shipped evaluation.
pub const WEIGHTS_DEFAULT: TermWeights = TermWeights {
    terms: [1000; NTERMS],
    tempo: 1000,
};

impl TermWeights {
    /// True for the shipped weight set, where every term scales by exactly 1.0.
    pub fn is_identity(&self) -> bool {
        self.tempo == 1000 && self.terms.iter().all(|&t| t == 1000)
    }
}

/// Texel variant B, fitted on benches/evidence outcomes (docs/TEXEL_2026-12-03.md). Material is
/// anchored at 1.0, and the other weights are box-bounded to [0, 3]. Terms that are identically
/// zero in the corpus (`pawn_structure`, `king_safety`, `king_danger`, `king_attack`) are left at
/// 1.0 because the data cannot identify them.
pub const WEIGHTS_TEXEL_B: TermWeights = TermWeights {
    terms: [
        1000, 0, 3000, 594, 1000, 3000, 799, 0, 1102, 1000, 1000, 1000,
    ],
    tempo: 2105,
};

/// Maps a weight-set name to its weights. Unknown names select the identity weights.
pub fn weights_from_spec(spec: &str) -> &'static TermWeights {
    match spec.trim() {
        "texel-b" => &WEIGHTS_TEXEL_B,
        _ => &WEIGHTS_DEFAULT,
    }
}

/// The process-wide weights, read once from `FLAWLESS_EVAL_WEIGHTS`.
pub fn active_weights() -> &'static TermWeights {
    static W: std::sync::OnceLock<&'static TermWeights> = std::sync::OnceLock::new();
    W.get_or_init(|| weights_from_spec(&std::env::var("FLAWLESS_EVAL_WEIGHTS").unwrap_or_default()))
}

/// Applies a milli-unit weight to a term value. Integer division truncates toward zero.
#[inline]
fn scale_milli(v: i32, w: i32) -> i32 {
    (v * w) / 1000
}

const T_MATERIAL: usize = 0;
const T_PST: usize = 1;
const T_MOBILITY: usize = 2;
const T_PASSED: usize = 3;
const T_PAWN_STRUCTURE: usize = 4;
const T_ROOK_FILE: usize = 5;
const T_SPACE: usize = 6;
const T_OUTPOST: usize = 7;
const T_BISHOP_PAIR: usize = 8;
const T_KING_SAFETY: usize = 9;
const T_KING_DANGER: usize = 10;
const T_KING_ATTACK: usize = 11;

/// Adds one term's middlegame and endgame contribution. The per-term record and the running
/// totals are updated together, so the term decomposition always sums to `mg` and `eg`.
#[inline]
fn add_term(out: &mut ColorEval, t: usize, mg: i32, eg: i32) {
    out.mg += mg;
    out.eg += eg;
    if out.track {
        out.terms[t].0 += mg;
        out.terms[t].1 += eg;
    }
}

struct ColorEval {
    /// Whether the per-term vector is recorded (only the tuner/`breakdown` needs it).
    track: bool,
    /// Per-term (mg, eg) contributions, indexed by the `T_*` constants.
    terms: [(i32, i32); NTERMS],
    mg: i32,
    eg: i32,
    material: i32,
    pst: i32,
    mobility: i32,
    pawns: i32,
    pawn_structure: i32,
    king_safety: i32,
    king_danger: i32,
    king_attack: i32,
    bishop_pair: i32,
    rook_file: i32,
    space: i32,
    outpost: i32,
    /// Attacker units this side's pieces bring against the enemy king's sphere. Filled only in the
    /// deferred king-attack mode (`search_total`); the king-attack term is then applied by the caller.
    ka_units: i64,
}

fn eval_color(pos: &Position, color: usize, is_white: bool) -> ColorEval {
    eval_color_mode(pos, color, is_white, true, None)
}

/// Evaluates one side. `deferred_ka_sphere` selects how the king-attack term is priced:
///
/// * `None`: the term is computed inline with `king_attack::danger` (the breakdown and tuner path).
/// * `Some(sphere)`: the enemy king's sphere is supplied, and this side's attacker units against it
///   are accumulated into `ka_units` while its attack sets are computed anyway. The caller then
///   applies `king_attack::danger_from_units` to the other side's total. This removes a second
///   generation of every enemy attack set; the sum is exact integer arithmetic over the same sets.
fn eval_color_mode(
    pos: &Position,
    color: usize,
    is_white: bool,
    track: bool,
    deferred_ka_sphere: Option<u64>,
) -> ColorEval {
    let base = color * 6;
    let them = 1 - color;
    let defer_ka = deferred_ka_sphere.is_some();
    let ka_sphere = deferred_ka_sphere.unwrap_or(0);
    // Ablation mask, read once per side so the hot path costs one atomic load and a bit test.
    let ablate = crate::ablation::mask();
    let mut out = ColorEval {
        track,
        terms: [(0, 0); NTERMS],
        mg: 0,
        eg: 0,
        material: 0,
        pst: 0,
        mobility: 0,
        pawns: 0,
        pawn_structure: 0,
        king_safety: 0,
        king_danger: 0,
        king_attack: 0,
        bishop_pair: 0,
        rook_file: 0,
        space: 0,
        outpost: 0,
        ka_units: 0,
    };
    let mut king_sq: Square = 0;
    let mut king_found = false;
    let mut bishops = 0u32;

    // material + PST
    #[cfg(feature = "profile-search")]
    let t0_mat = std::time::Instant::now();
    for piece in 0..6 {
        let mut bits = pos.pieces[base + piece];
        while bits != 0 {
            let sq = lsb(bits);
            bits &= bits - 1;
            let tsq = if is_white { sq } else { mirror_sq(sq) } as usize;
            out.material += PIECE_VALUE_MG[piece];
            out.pst += PST_MG[piece][tsq];
            add_term(
                &mut out,
                T_MATERIAL,
                PIECE_VALUE_MG[piece],
                PIECE_VALUE_EG[piece],
            );
            add_term(&mut out, T_PST, PST_MG[piece][tsq], PST_EG[piece][tsq]);
            if piece == BISHOP {
                bishops += 1;
            } else if piece == KING {
                king_sq = sq;
                king_found = true;
            }
        }
    }

    // mobility + space (fused). Each piece's attack set is generated ONCE and reused for both
    // the mobility count and the space-weight sum. The sliding attack generation
    // (bishop/rook/queen) is the dominant cost of the evaluation, and the previous code generated
    // these sets twice (once in the mobility block, once in the space block). The arithmetic
    // performed on each attack set is identical and accumulated in the same order, so the result
    // is value-identical to the two-block form. Pawns and the king contribute to space only
    // (mobility counts pieces, not pawns/kings); their attack sets are generated only when the
    // space term is active, so disabling space leaves the mobility path byte-for-byte unchanged.
    #[cfg(feature = "profile-search")]
    crate::prof::timers::EVAL_MATERIAL_NS.fetch_add(
        t0_mat.elapsed().as_nanos() as u64,
        std::sync::atomic::Ordering::Relaxed,
    );
    #[cfg(feature = "profile-search")]
    let t0_mob = std::time::Instant::now();
    let own_occ = pos.occ[color];
    let occ = pos.occ_all;
    let space_on = (ablate & crate::ablation::SPACE) == 0;
    let mut mob_mg = 0i32;
    let mut mob_eg = 0i32;
    // Packed accumulator: low 32 bits = middlegame space sum, high 32 bits = endgame (see
    // `SpaceRankTables`). Split once after the last attack set is added.
    let mut space_acc = 0u64;
    let mut add_space = |att: u64| {
        if !space_on {
            return;
        }
        // Per-rank table sum. Same total as the per-square `lsb` loop it replaces (integer
        // addition is associative), so the space term is value-identical. The table is indexed by
        // absolute square; `SPACE_WEIGHT`'s vertical symmetry (pinned at compile time above) makes
        // it correct for both colours without the historical `asq ^ 56` mirror.
        let p = &SPACE_RANK.packed;
        space_acc += p[0][(att & 0xFF) as usize]
            + p[1][((att >> 8) & 0xFF) as usize]
            + p[2][((att >> 16) & 0xFF) as usize]
            + p[3][((att >> 24) & 0xFF) as usize]
            + p[4][((att >> 32) & 0xFF) as usize]
            + p[5][((att >> 40) & 0xFF) as usize]
            + p[6][((att >> 48) & 0xFF) as usize]
            + p[7][((att >> 56) & 0xFF) as usize];
    };
    // Pawns: space, and (deferred mode) king-attack units. Each pawn's attack set is generated once.
    let mut ka_units = 0i64;
    if space_on || defer_ka {
        let mut p = pos.pieces[base + PAWN];
        while p != 0 {
            let sq = lsb(p);
            let att = attack::pawn_attacks_lookup(color, sq);
            add_space(att);
            if defer_ka {
                ka_units += king_attack::attacker_units(PAWN, att, ka_sphere);
            }
            p &= p - 1;
        }
    }
    // Knights: mobility (per=4, baseline=4) + space.
    let mut knights = pos.pieces[base + KNIGHT];
    while knights != 0 {
        let sq = lsb(knights);
        knights &= knights - 1;
        let att = attack::KNIGHT_ATTACKS[sq as usize];
        let n = popcount(att & !own_occ) as i32 - 4;
        mob_mg += n * 4;
        mob_eg += n * 4;
        add_space(att);
        if defer_ka {
            ka_units += king_attack::attacker_units(KNIGHT, att, ka_sphere);
        }
    }
    // Bishops: mobility (per=3, baseline=3) + space.
    let mut bishops_b = pos.pieces[base + BISHOP];
    while bishops_b != 0 {
        let sq = lsb(bishops_b);
        bishops_b &= bishops_b - 1;
        let att = attack::bishop_attacks(sq, occ);
        let n = popcount(att & !own_occ) as i32 - 3;
        mob_mg += n * 3;
        mob_eg += n * 3;
        add_space(att);
        if defer_ka {
            ka_units += king_attack::attacker_units(BISHOP, att, ka_sphere);
        }
    }
    // Rooks: mobility (per=2, baseline=5) + space.
    let mut rooks_b = pos.pieces[base + ROOK];
    while rooks_b != 0 {
        let sq = lsb(rooks_b);
        rooks_b &= rooks_b - 1;
        let att = attack::rook_attacks(sq, occ);
        let n = popcount(att & !own_occ) as i32 - 5;
        mob_mg += n * 2;
        mob_eg += n * 2;
        add_space(att);
        if defer_ka {
            ka_units += king_attack::attacker_units(ROOK, att, ka_sphere);
        }
    }
    // Queens: mobility (per=1, baseline=9) + space.
    let mut queens_b = pos.pieces[base + QUEEN];
    while queens_b != 0 {
        let sq = lsb(queens_b);
        queens_b &= queens_b - 1;
        let att = attack::queen_attacks(sq, occ);
        let n = popcount(att & !own_occ) as i32 - 9;
        mob_mg += n;
        mob_eg += n;
        add_space(att);
        if defer_ka {
            ka_units += king_attack::attacker_units(QUEEN, att, ka_sphere);
        }
    }
    // King: space only.
    if space_on && king_found {
        add_space(attack::KING_ATTACKS[king_sq as usize]);
    }
    out.mobility = mob_mg;
    add_term(&mut out, T_MOBILITY, mob_mg, mob_eg);
    let space_mg = (space_acc & 0xFFFF_FFFF) as i32;
    let space_eg = (space_acc >> 32) as i32;
    out.space = space_mg;
    if space_on {
        add_term(&mut out, T_SPACE, space_mg, space_eg);
    }
    #[cfg(feature = "profile-search")]
    crate::prof::timers::EVAL_MOBILITY_NS.fetch_add(
        t0_mob.elapsed().as_nanos() as u64,
        std::sync::atomic::Ordering::Relaxed,
    );

    // pawn structure
    #[cfg(feature = "profile-search")]
    let t0_pawn = std::time::Instant::now();
    let pawns = pos.pieces[base + PAWN];
    let enemy_pawns = pos.pieces[them * 6 + PAWN];
    // Pawn-structure analysis (module: docs/ROADMAP_DESIGN_2026-11-30.md §2.1),
    // feature-gated by the `pawn_structure` ablation bit: isolated-pawn and
    // doubled-pawn penalties and the free-path refinement for passers. The
    // classic passed-pawn rank table below stays always on. The scan is
    // O(pawns) on bitboards — no hash table needed (measured: bench node
    // count unchanged, see docs/ABLATIONS.md).
    let mut struct_mg = 0i32;
    let mut struct_eg = 0i32;
    if crate::ablation::module_active(crate::ablation::PAWN_STRUCTURE) {
        let ahead_table = &AHEAD_RANKS[is_white as usize];
        let mut p = pawns;
        while p != 0 {
            let sq = lsb(p);
            p &= p - 1;
            let f = file_of(sq) as i32;
            // Neighbouring-file mask from the precomputed table (exactly the f-1/f+1 mask).
            if pawns & ADJACENT_FILES[f as usize] == 0 {
                struct_mg -= 12;
                struct_eg -= 16;
            }
            // Doubled: another OWN pawn stands ahead on the same file. Not redundant with the
            // isolation test above -- that one only looks at the neighbouring files, so a rear
            // pawn in a doubled pair is isolated (penalised) *and* doubled (penalised again),
            // which the `pawn_structure_doubled_penalty` fixture pins.
            if pawns & file_mask(f) & ahead_table[rank_of(sq) as usize] != 0 {
                struct_mg -= 10;
                struct_eg -= 14;
            }
        }
    }
    let mut pscore_mg = 0i32;
    let mut pscore_eg = 0i32;
    let passers = passed_pawn_bits(pawns, enemy_pawns, is_white);
    let free_path = crate::ablation::module_active(crate::ablation::PAWN_STRUCTURE);
    let span = &PASSED_SPAN[is_white as usize];
    let mut pp = passers;
    while pp != 0 {
        let sq = lsb(pp);
        pp &= pp - 1;
        let r_idx = (if is_white {
            rank_of(sq)
        } else {
            7 - rank_of(sq)
        }) as usize;
        if r_idx >= 2 {
            pscore_mg += PASSED_MG[r_idx - 1];
            pscore_eg += PASSED_EG[r_idx - 1];
        }
        // Free-path refinement: a passer with no enemy pawn on the adjacent files ahead is much
        // harder to stop (classic free-passed term). `PASSED_SPAN` is exactly the old
        // `adjacent-files & ahead-ranks` mask, so the predicate is unchanged.
        if free_path && enemy_pawns & span[sq as usize] == 0 {
            struct_mg += 8;
            struct_eg += 14;
        }
    }
    out.pawns = pscore_mg;
    out.pawn_structure = struct_mg;
    add_term(&mut out, T_PASSED, pscore_mg, pscore_eg);
    add_term(&mut out, T_PAWN_STRUCTURE, struct_mg, struct_eg);
    #[cfg(feature = "profile-search")]
    crate::prof::timers::EVAL_PAWN_NS.fetch_add(
        t0_pawn.elapsed().as_nanos() as u64,
        std::sync::atomic::Ordering::Relaxed,
    );

    // rooks: open/semi-open files, 7th rank
    #[cfg(feature = "profile-search")]
    let t0_pos = std::time::Instant::now();
    let mut rfile_mg = 0i32;
    let mut rfile_eg = 0i32;
    let mut rr = pos.pieces[base + ROOK];
    while rr != 0 {
        let sq = lsb(rr);
        rr &= rr - 1;
        let f = file_of(sq) as i32;
        let own_pawn = pawns & file_mask(f) != 0;
        let enemy_pawn = enemy_pawns & file_mask(f) != 0;
        if !own_pawn && !enemy_pawn {
            rfile_mg += 16;
            rfile_eg += 12;
        } else if !own_pawn {
            rfile_mg += 8;
            rfile_eg += 6;
        }
        let on_seventh = if is_white {
            rank_of(sq) == 6
        } else {
            rank_of(sq) == 1
        };
        if on_seventh {
            rfile_mg += 12;
            rfile_eg += 22;
        }
    }
    out.rook_file = rfile_mg;
    add_term(&mut out, T_ROOK_FILE, rfile_mg, rfile_eg);

    // The space term (reward for controlling important squares, colour-mirrored, full weight in
    // the middlegame and half in the endgame) is now computed together with mobility in the fused
    // block above: each piece's attack set is generated once and feeds both terms. That fusion is
    // value-identical to the previous separate space block (same per-square weights, same
    // accumulation order) while eliminating a duplicate set of sliding-attack generations.

    // outpost: minor pieces standing on a protected square in the opponent's camp that no enemy
    // pawn can attack. Knights benefit most; bishops get a smaller bonus.
    // Tapered: full value in middlegame, reduced in endgame.
    //
    // Classical definition of an outpost square:
    //   * it lies in the opponent's half of the board,
    //   * it is defended by one of our own pawns, so the piece cannot simply be chased away, and
    //   * no enemy pawn attacks it now and no enemy pawn can step forward to attack it.
    // The file must not be an edge file, otherwise no pawn could defend the square at all.
    // For White that is ranks 5 and 6 (index 4 and 5), for Black ranks 3 and 4 (index 2 and 3).
    // Ranks 7 and 8 (White) and ranks 1 and 2 (Black) are deliberately excluded: no enemy pawn
    // can ever stand on the rank in front of them, so "cannot be attacked by an enemy pawn"
    // would be vacuously true there and the term would reward pieces that are merely deep in
    // enemy territory (a knight on d8 is not an outpost, it is a piece that is about to be
    // captured). The back rank of the opponent is therefore never an outpost.
    // Pawn attack direction differs per side so mirroring is NOT used here.
    if (ablate & crate::ablation::OUTPOST) == 0 {
        let mut outpost_mg = 0i32;
        let mut outpost_eg = 0i32;

        // White outposts: ranks 5-6 (index 4-5). A white pawn defends from one rank below the
        // piece (a pawn on d4 defends c5) and the enemy black pawn attacks from one rank above.
        // Black outposts: ranks 3-4 (index 2-3), mirrored.
        let (min_rank, max_rank, defend_delta, attack_delta): (u8, u8, i32, i32) = if is_white {
            (4, 5, -1, 1)
        } else {
            (2, 3, 1, -1)
        };

        macro_rules! outpost_piece {
            ($piece:ident, $mg:expr, $eg:expr) => {
                let mut p = pos.pieces[base + $piece];
                while p != 0 {
                    let sq = lsb(p);
                    p &= p - 1;
                    let r = rank_of(sq);
                    let f = file_of(sq) as i32;
                    if r >= min_rank && r <= max_rank && (1..=6).contains(&f) {
                        // Defended by one of our own pawns: the pawn stands on an adjacent file,
                        // one rank behind the piece.
                        let mut defended = false;
                        for df in [-1, 1] {
                            let nf = f + df;
                            let nr = r as i32 + defend_delta;
                            if (0..8).contains(&nf) && (0..8).contains(&nr) {
                                let sq_def = make_square(nf as u8, nr as u8);
                                if pawns & (1u64 << sq_def) != 0 {
                                    defended = true;
                                    break;
                                }
                            }
                        }
                        if defended {
                            let mut safe = true;
                            for df in [-1, 1] {
                                let nf = f + df;
                                // The enemy pawn that attacks the piece stands one rank in front.
                                let nr = r as i32 + attack_delta;
                                if !(0..8).contains(&nf) || !(0..8).contains(&nr) {
                                    continue;
                                }
                                let attack_sq = make_square(nf as u8, nr as u8);
                                if enemy_pawns & (1u64 << attack_sq) != 0 {
                                    safe = false;
                                    break;
                                }
                                // An enemy pawn two ranks in front can push one square onto
                                // `attack_sq` and then attack the piece. Its only route to
                                // `attack_sq` is that straight push (a pawn cannot reach a
                                // square on the adjacent file without capturing), and a straight
                                // push is blocked by a piece of EITHER colour standing on the
                                // destination. Testing only our own pieces ignored enemy
                                // blockers and withheld the outpost bonus (ENGINE-8).
                                let nr2 = r as i32 + 2 * attack_delta;
                                if (0..8).contains(&nr2) {
                                    let ahead_sq = make_square(nf as u8, nr2 as u8);
                                    let blocked = pos.occ_all & (1u64 << attack_sq) != 0;
                                    if enemy_pawns & (1u64 << ahead_sq) != 0 && !blocked {
                                        safe = false;
                                        break;
                                    }
                                }
                            }
                            if safe {
                                outpost_mg += $mg;
                                outpost_eg += $eg;
                            }
                        }
                    }
                }
            };
        }

        // Knights
        outpost_piece!(KNIGHT, OUTPOST_KNIGHT_MG, OUTPOST_KNIGHT_EG);

        // Bishops
        outpost_piece!(BISHOP, OUTPOST_BISHOP_MG, OUTPOST_BISHOP_EG);

        out.outpost = outpost_mg;
        add_term(&mut out, T_OUTPOST, outpost_mg, outpost_eg);
    }
    #[cfg(feature = "profile-search")]
    crate::prof::timers::EVAL_POS_NS.fetch_add(
        t0_pos.elapsed().as_nanos() as u64,
        std::sync::atomic::Ordering::Relaxed,
    );

    // bishop pair
    if bishops >= 2 {
        out.bishop_pair = 22;
        add_term(&mut out, T_BISHOP_PAIR, 22, 44);
    }

    // king safety (midgame only, castled-side kings). The shield score is computed only when
    // the `king_safety` module is active: its value reaches the total (and the breakdown) solely
    // through `add_term` below, and the `ColorEval::king_safety` field it is stored in is never
    // read anywhere. When the module is off (the default) the slider-attack lookups below are
    // pure waste on the hot evaluation path, so the whole computation is gated on the module.
    // The result is byte-identical to the always-on computation whenever the module is on.
    let kf = file_of(king_sq) as i32;
    let kr = rank_of(king_sq) as i32;
    let home_rank = if is_white { kr <= 2 } else { kr >= 5 };
    if home_rank && crate::ablation::module_active(crate::ablation::KING_SAFETY) {
        let mut kscore = 0i32;
        let shield_rank = if is_white { kr + 1 } else { kr - 1 };
        if (0..8).contains(&shield_rank) {
            for df in [-1, 0, 1] {
                let nf = kf + df;
                if !(0..8).contains(&nf) {
                    continue;
                }
                let sq = make_square(nf as u8, shield_rank as u8);
                if pawns & (1u64 << sq) != 0 {
                    kscore += 12;
                } else {
                    kscore -= 18;
                }
            }
        }
        // enemy attack units near our king
        let zone = KING_ZONE_MASKS[king_sq as usize];
        let ebase = them * 6;
        let mut units = 0i32;
        let mut e = pos.pieces[ebase + KNIGHT];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            if attack::KNIGHT_ATTACKS[sq as usize] & zone != 0 {
                units += 2;
            }
        }
        let mut e = pos.pieces[ebase + BISHOP] | pos.pieces[ebase + QUEEN];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            if attack::bishop_attacks(sq, occ) & zone != 0 {
                units += 2;
            }
        }
        let mut e = pos.pieces[ebase + ROOK] | pos.pieces[ebase + QUEEN];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            if attack::rook_attacks(sq, occ) & zone != 0 {
                units += 3;
            }
        }
        kscore -= units * units / 14 + units * 2;
        out.king_safety = kscore;
        add_term(&mut out, T_KING_SAFETY, kscore, kscore / 4);
    }

    // king danger (module `king_danger`; ROADMAP follow-up to the documented
    // king-attack attribution weakness). Attacker-weighted, geometry-based:
    // every enemy piece pressing the 3x3 king zone is counted per zone square
    // it covers, weighted by the classical king-attack units; friendly pieces
    // defending the same squares subtract at the same scale. The net pressure
    // (floored at zero — over-defence earns no bonus, avoiding double counting
    // with the shield term above) is priced at one tempo per unit
    // ([`KING_DANGER_UNIT_CP`]). Applies wherever the king stands (unlike the
    // home-rank shield term above), tapered like `king_safety` (mg full, eg
    // quarter). Default OFF: with the module disabled the default eval path is
    // byte-for-byte unchanged.
    if crate::ablation::module_active(crate::ablation::KING_DANGER) && king_found {
        let kf = file_of(king_sq) as i32;
        let kr = rank_of(king_sq) as i32;
        let mut zone = 0u64;
        for df in -1..=1 {
            for dr in -1..=1 {
                let nf = kf + df;
                let nr = kr + dr;
                if (0..8).contains(&nf) && (0..8).contains(&nr) {
                    zone |= 1u64 << make_square(nf as u8, nr as u8);
                }
            }
        }
        let ebase = them * 6;
        let ubase = color * 6;
        let mut attack_units = 0i32;
        let mut defense_units = 0i32;
        // Enemy attackers (block-aware sliders; contact attacks for pawns).
        let mut e = pos.pieces[ebase + PAWN];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::pawn_attacks_lookup(them, sq) & zone) as i32;
            attack_units += KING_ATTACK_UNIT[PAWN] * hits;
        }
        let mut e = pos.pieces[ebase + KNIGHT];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::KNIGHT_ATTACKS[sq as usize] & zone) as i32;
            attack_units += KING_ATTACK_UNIT[KNIGHT] * hits;
        }
        let mut e = pos.pieces[ebase + BISHOP];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::bishop_attacks(sq, occ) & zone) as i32;
            attack_units += KING_ATTACK_UNIT[BISHOP] * hits;
        }
        let mut e = pos.pieces[ebase + ROOK];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::rook_attacks(sq, occ) & zone) as i32;
            attack_units += KING_ATTACK_UNIT[ROOK] * hits;
        }
        let mut e = pos.pieces[ebase + QUEEN];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::queen_attacks(sq, occ) & zone) as i32;
            attack_units += KING_ATTACK_UNIT[QUEEN] * hits;
        }
        // Friendly defenders at the same per-square scale (pawns, pieces, king).
        let mut e = pos.pieces[ubase + PAWN];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::pawn_attacks_lookup(color, sq) & zone) as i32;
            defense_units += KING_ATTACK_UNIT[PAWN] * hits;
        }
        let mut e = pos.pieces[ubase + KNIGHT];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::KNIGHT_ATTACKS[sq as usize] & zone) as i32;
            defense_units += KING_ATTACK_UNIT[KNIGHT] * hits;
        }
        let mut e = pos.pieces[ubase + BISHOP];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::bishop_attacks(sq, occ) & zone) as i32;
            defense_units += KING_ATTACK_UNIT[BISHOP] * hits;
        }
        let mut e = pos.pieces[ubase + ROOK];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::rook_attacks(sq, occ) & zone) as i32;
            defense_units += KING_ATTACK_UNIT[ROOK] * hits;
        }
        let mut e = pos.pieces[ubase + QUEEN];
        while e != 0 {
            let sq = lsb(e);
            e &= e - 1;
            let hits = popcount(attack::queen_attacks(sq, occ) & zone) as i32;
            defense_units += KING_ATTACK_UNIT[QUEEN] * hits;
        }
        let kdef = popcount(attack::KING_ATTACKS[king_sq as usize] & zone) as i32;
        defense_units += KING_ATTACK_UNIT[KING] * kdef;
        let danger_units = (attack_units - defense_units).max(0);
        let danger = -danger_units * KING_DANGER_UNIT_CP;
        out.king_danger = danger;
        add_term(&mut out, T_KING_DANGER, danger, danger / 4);
    }

    // king attack (module `king_attack`; second, independent follow-up to the
    // documented king-attack attribution weakness). Unlike `king_danger`
    // (classical unit count over the pressed 3x3 zone) this term measures the
    // attacker's MATERIAL weight and uses a wider, clipped 5x5 sphere around
    // the king, with a quadratic response:
    //   units  = sum over enemy attackers of (piece value x pressed squares)
    //   danger = -(units^2 / DANGER_DIVISOR)
    // The attack sets are the real, block-aware magic-bitboard sets, so a
    // piece hidden behind its own blocker contributes nothing. Default ON
    // since the 2026-12-06 evidence-driven upgrade (src/ablation.rs::
    // DEFAULT_MODULES): it prices the SQYGYC2X mating net that the default
    // evaluation scored at +0.64 static. `FLAWLESS_ABLATE=king_attack` restores
    // the pre-2026-12-06 eval byte-exactly (bench signature cb367fdefc74746e,
    // 27,295,392 nodes at depth 10). Tapered like the other king terms (mg
    // full, eg quarter).
    out.ka_units = ka_units;
    if !defer_ka && crate::ablation::module_active(crate::ablation::KING_ATTACK) {
        #[cfg(feature = "profile-search")]
        let t0_ka = std::time::Instant::now();
        let ka = crate::king_attack::danger(pos, color);
        #[cfg(feature = "profile-search")]
        crate::prof::timers::EVAL_KINGATTACK_NS.fetch_add(
            t0_ka.elapsed().as_nanos() as u64,
            std::sync::atomic::Ordering::Relaxed,
        );
        out.king_attack = ka;
        add_term(&mut out, T_KING_ATTACK, ka, ka / 4);
    }

    out
}

/// Per-term middlegame and endgame values, White minus Black, before phase interpolation,
/// the fortress clamp and the tempo bonus. Under any module setting these satisfy
/// `sum(mg) == breakdown(pos).mg` and `sum(eg) == breakdown(pos).eg` exactly, because they are
/// accumulated by the same `add_term` calls that build the totals.
pub fn term_vector(pos: &Position) -> [(i32, i32); NTERMS] {
    let w = eval_color(pos, WHITE, true);
    let b = eval_color(pos, BLACK, false);
    let mut out = [(0i32, 0i32); NTERMS];
    for (t, slot) in out.iter_mut().enumerate() {
        *slot = (w.terms[t].0 - b.terms[t].0, w.terms[t].1 - b.terms[t].1);
    }
    out
}

/// Middlegame PST gain of moving `ptype` from `from` to `to` (colour-normalized
/// by the caller). Exposed for the positional-progress ordering heuristic.
pub fn pst_gain_mg(ptype: usize, from: Square, to: Square) -> i32 {
    PST_MG[ptype][to as usize] - PST_MG[ptype][from as usize]
}

/// The side's worst-placed piece: the non-king piece with the lowest
/// colour-normalized middlegame PST value. `None` when the side has no pieces
/// besides the king. Used by the positional-progress ordering heuristic
/// (ROADMAP_DESIGN §2.3).
pub fn worst_placed_piece(pos: &Position, us: usize) -> Option<(Square, usize)> {
    let mut worst: Option<(Square, usize, i32)> = None;
    for (ptype, pst) in PST_MG.iter().enumerate().take(5) {
        let mut bb = pos.pieces[us * 6 + ptype];
        while bb != 0 {
            let sq = lsb(bb);
            bb &= bb - 1;
            let norm = if us == WHITE { sq } else { sq ^ 56 };
            let v = pst[norm as usize];
            if worst.map_or(true, |(_, _, w)| v < w) {
                worst = Some((sq, ptype, v));
            }
        }
    }
    worst.map(|(sq, ptype, _)| (sq, ptype))
}

/// Reduced-material fortress recognition (ROADMAP_DESIGN §2.2), bounded subset:
///
/// * **Class F1 — one minor per side, no pawns, no rooks/queens**
///   (K+N v K+N, K+B v K+B any colours, K+N v K+B): drawn in practice; mate
///   needs help and neither side can make progress.
/// * **Class F2 — fully locked pawn chains, no rooks/queens**: every pawn on
///   the board has a pawn directly ahead of it, so all pawn advances are
///   blocked; with heavy pieces absent the position is fortress-like.
///
/// The recognition is an **evaluation claim only**: every legal move is still
/// searched and the FIDE draw rules in the search are untouched. The claim is
/// capped at ±30cp so it can never overrule a real material or tactical
/// signal. Feature switch: `FLAWLESS_ABLATE=fortress`.
fn is_fortress(pos: &Position) -> bool {
    let white_pawns = pos.pieces[WHITE * 6 + PAWN];
    let black_pawns = pos.pieces[BLACK * 6 + PAWN];
    let pawns = white_pawns | black_pawns;
    let rooks = pos.pieces[WHITE * 6 + ROOK] | pos.pieces[BLACK * 6 + ROOK];
    let queens = pos.pieces[WHITE * 6 + QUEEN] | pos.pieces[BLACK * 6 + QUEEN];
    if (rooks | queens) != 0 {
        return false;
    }
    let wn = popcount(pos.pieces[WHITE * 6 + KNIGHT]) as i32;
    let wb = popcount(pos.pieces[WHITE * 6 + BISHOP]) as i32;
    let bn = popcount(pos.pieces[BLACK * 6 + KNIGHT]) as i32;
    let bb = popcount(pos.pieces[BLACK * 6 + BISHOP]) as i32;
    // F1: exactly one minor per side, nothing else but kings.
    if pawns == 0 && wn + wb == 1 && bn + bb == 1 {
        return true;
    }
    // F2: every pawn has a pawn directly ahead of it (fully locked chains).
    if pawns != 0 && (wn + wb + bn + bb) <= 2 {
        let mut all = pawns;
        while all != 0 {
            let sq = lsb(all) as i32;
            all &= all - 1;
            let is_white_pawn = (white_pawns >> (sq as u64)) & 1 == 1;
            let ahead = if is_white_pawn { sq + 8 } else { sq - 8 };
            if !(0..64).contains(&ahead) || (pawns >> (ahead as u64)) & 1 == 0 {
                return false;
            }
            // A locked chain has no pawn capture. An enemy pawn diagonally ahead is a
            // legal capture that changes the structure, so it is not a fortress (review fix:
            // the file-wrap-safe test below rejects such a position).
            let enemy_pawns = if is_white_pawn {
                black_pawns
            } else {
                white_pawns
            };
            let file = sq % 8;
            for df in [-1i32, 1] {
                let f = file + df;
                if (0..8).contains(&f) {
                    let diag = ahead + df;
                    if (enemy_pawns >> (diag as u64)) & 1 == 1 {
                        return false;
                    }
                }
            }
        }
        return true;
    }
    false
}

/// Clamp `total` toward 0 within the ±30cp fortress corridor when the position
/// is a recognized fortress and the feature is enabled. Returns the adjusted
/// score and the applied delta for the breakdown.
/// True when the fortress clamp applies to this position (the module is enabled and the
/// position is a recognised fortress). The tuner needs this flag because the clamp is not linear.
pub fn fortress_recognized(pos: &Position) -> bool {
    crate::ablation::module_active(crate::ablation::FORTRESS) && is_fortress(pos)
}

fn fortress_adjust(pos: &Position, total: i32) -> (i32, i32) {
    if !crate::ablation::module_active(crate::ablation::FORTRESS) {
        return (total, 0);
    }
    if !is_fortress(pos) {
        return (total, 0);
    }
    let clamped = total.clamp(-30, 30);
    (clamped, clamped - total)
}

pub fn breakdown(pos: &Position) -> EvalBreakdown {
    breakdown_with(pos, active_weights())
}

/// The search-facing score only: identical to `breakdown(pos).total`, computed without the
/// per-term bookkeeping when the identity weights are active.
///
/// The per-term vector exists so the tuner can see each linear feature's contribution; it does
/// not influence the total under identity weights, because `scale_milli(v, 1000) == v` and the
/// total is the plain sum of the terms. Under a non-identity weight set the terms ARE scaled
/// before summation, so that case keeps the full `breakdown` path. This is a pure restructure:
/// every intermediate value, the phase, the fortress clamp and the tempo addition are the ones
/// `breakdown_with` computes.
pub fn search_total(pos: &Position) -> i32 {
    let wt = active_weights();
    if !wt.is_identity() {
        return breakdown_with(pos, wt).total;
    }
    #[cfg(feature = "profile-search")]
    let t0_phase = std::time::Instant::now();
    let mut phase = 0i32;
    for color in 0..2 {
        for (piece, &pw) in PHASE_WEIGHT.iter().enumerate() {
            phase += pw * popcount(pos.pieces[color * 6 + piece]) as i32;
        }
    }
    let phase = phase.min(TOTAL_PHASE);
    #[cfg(feature = "profile-search")]
    crate::prof::timers::EVAL_PHASE_NS.fetch_add(
        t0_phase.elapsed().as_nanos() as u64,
        std::sync::atomic::Ordering::Relaxed,
    );
    // King-attack term (module `king_attack`, on by default). Each side's attackers are priced
    // against the OTHER side's king sphere while their attack sets are generated for mobility, so
    // no set is generated twice. The term is then added exactly as `eval_color_mode` adds it inline
    // (`mg += ka`, `eg += ka / 4`), so the totals are identical to `breakdown_with`.
    let ka_on = crate::ablation::module_active(crate::ablation::KING_ATTACK);
    let (white_sphere, black_sphere) = if ka_on {
        (
            Some(king_attack::king_sphere(pos, BLACK)),
            Some(king_attack::king_sphere(pos, WHITE)),
        )
    } else {
        (None, None)
    };
    let mut w = eval_color_mode(pos, WHITE, true, false, white_sphere);
    let mut b = eval_color_mode(pos, BLACK, false, false, black_sphere);
    if ka_on {
        // Danger to WHITE's king comes from BLACK's attackers, and the reverse. Only this pricing
        // is timed as king attack; the attacker accumulation is inside the mobility timer.
        #[cfg(feature = "profile-search")]
        let t0_ka = std::time::Instant::now();
        let ka_white = king_attack::danger_from_units(b.ka_units);
        let ka_black = king_attack::danger_from_units(w.ka_units);
        w.mg += ka_white;
        w.eg += ka_white / 4;
        b.mg += ka_black;
        b.eg += ka_black / 4;
        #[cfg(feature = "profile-search")]
        crate::prof::timers::EVAL_KINGATTACK_NS.fetch_add(
            t0_ka.elapsed().as_nanos() as u64,
            std::sync::atomic::Ordering::Relaxed,
        );
    }
    let tapered = ((w.mg - b.mg) * phase + (w.eg - b.eg) * (TOTAL_PHASE - phase)) / TOTAL_PHASE;
    let relative = if pos.side == WHITE { tapered } else { -tapered };
    #[cfg(feature = "profile-search")]
    let t0_for = std::time::Instant::now();
    let (fortressed, _) = fortress_adjust(pos, relative);
    #[cfg(feature = "profile-search")]
    crate::prof::timers::EVAL_FORT_NS.fetch_add(
        t0_for.elapsed().as_nanos() as u64,
        std::sync::atomic::Ordering::Relaxed,
    );
    fortressed + TEMPO
}

/// The evaluation under an explicit weight set. [`breakdown`] calls this with the active weights.
pub fn breakdown_with(pos: &Position, wt: &TermWeights) -> EvalBreakdown {
    let mut phase = 0i32;
    for color in 0..2 {
        for (piece, &pw) in PHASE_WEIGHT.iter().enumerate() {
            phase += pw * popcount(pos.pieces[color * 6 + piece]) as i32;
        }
    }
    phase = phase.min(TOTAL_PHASE);

    let w = eval_color(pos, WHITE, true);
    let b = eval_color(pos, BLACK, false);

    // Weighted per-term (mg, eg), White minus Black. The weighted terms are the single source of
    // every total and display field below, so the sums and the breakdown cannot disagree.
    let mut tv = [(0i32, 0i32); NTERMS];
    for (t, slot) in tv.iter_mut().enumerate() {
        let k = wt.terms[t];
        *slot = (
            scale_milli(w.terms[t].0 - b.terms[t].0, k),
            scale_milli(w.terms[t].1 - b.terms[t].1, k),
        );
    }
    let mg: i32 = tv.iter().map(|x| x.0).sum();
    let eg: i32 = tv.iter().map(|x| x.1).sum();
    let tapered = (mg * phase + eg * (TOTAL_PHASE - phase)) / TOTAL_PHASE;
    // Side-relative score. The tempo bonus belongs to the side to move, so it is added after
    // the sign flip; writing it as a separate statement keeps that explicit and independent of
    // how `+` binds to the `if` expression.
    let relative = if pos.side == WHITE { tapered } else { -tapered };
    // Fortress claim (ROADMAP_DESIGN §2.2) applies to the side-relative score,
    // before tempo: tempo is a real (small) advantage and stays outside the corridor.
    let (fortressed, fortress_delta) = fortress_adjust(pos, relative);
    let tempo = scale_milli(TEMPO, wt.tempo);
    let total = fortressed + tempo;

    EvalBreakdown {
        material: tv[T_MATERIAL].0,
        pst: tv[T_PST].0,
        mobility: tv[T_MOBILITY].0,
        pawns: tv[T_PASSED].0,
        pawn_structure: tv[T_PAWN_STRUCTURE].0,
        king_safety: tv[T_KING_SAFETY].0,
        king_danger: tv[T_KING_DANGER].0,
        king_attack: tv[T_KING_ATTACK].0,
        bishop_pair: tv[T_BISHOP_PAIR].0,
        rook_file: tv[T_ROOK_FILE].0,
        space: tv[T_SPACE].0,
        outpost: tv[T_OUTPOST].0,
        fortress: fortress_delta,
        tempo,
        mg,
        eg,
        phase,
        total,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// [`PASSED_SPAN`] must equal its scalar formula for all 128 (colour, square) pairs, and the
    /// rewritten `passed_pawn_bits` must return exactly the same set it did before: every pawn
    /// whose span is enemy-free, over all 2^16 (own, enemy) pawn placements on one rank pair.
    #[test]
    fn passed_span_table_matches_scalar_reference() {
        for white in [false, true] {
            for sq in 0..64u8 {
                assert_eq!(
                    PASSED_SPAN[white as usize][sq as usize],
                    passed_span_scalar(white, sq),
                    "pawn span white={white} sq={sq}"
                );
            }
        }
        // The enemy pawns must be able to stand AHEAD of the friendly ones, so the two sets are
        // built on different ranks: friendly pawns on rank 2, enemy pawns on rank 5 (above them
        // for White) and rank 1 (below them for Black). Building both on the same rank -- the
        // earlier version did -- makes every span enemy-free by construction, so the test could
        // never distinguish a real passer from a blocked or doubled pawn and would pass even if
        // `passed_pawn_bits` returned "all friendly pawns".
        for white in [false, true] {
            for own in 0..256u64 {
                for enemy in 0..256u64 {
                    let mut own_bb = 0u64;
                    let mut enemy_bb = 0u64;
                    let own_rank = 1u8;
                    let enemy_rank = if white { 4u8 } else { 0u8 };
                    for i in 0..8 {
                        let i = i as u8;
                        if own & (1 << i) != 0 {
                            own_bb |= 1u64 << (own_rank * 8 + i);
                        }
                        if enemy & (1 << i) != 0 {
                            enemy_bb |= 1u64 << (enemy_rank * 8 + i);
                        }
                    }
                    let mut want = 0u64;
                    let mut bits = own_bb;
                    while bits != 0 {
                        let sq = lsb(bits);
                        bits &= bits - 1;
                        if enemy_bb & passed_span_scalar(white, sq) == 0 {
                            want |= 1u64 << sq;
                        }
                    }
                    assert_eq!(
                        passed_pawn_bits(own_bb, enemy_bb, white),
                        want,
                        "white={white} own={own:#010b} enemy={enemy:#010b} (enemy rank {enemy_rank})"
                    );
                }
            }
        }
        // Sanity check on the fixture itself: with the ranks of the test above, at least one
        // (own, enemy) pair must place an enemy pawn ahead of a friendly one, otherwise the
        // exhaustive loop above is vacuous again.
        let mut any_enemy_ahead = false;
        for own in 0..256u64 {
            for enemy in 0..256u64 {
                let mut own_bb = 0u64;
                let mut enemy_bb = 0u64;
                for i in 0..8u8 {
                    if own & (1 << i) != 0 {
                        own_bb |= 1u64 << (8 + i);
                    }
                    if enemy & (1 << i) != 0 {
                        enemy_bb |= 1u64 << (32 + i);
                    }
                }
                if own_bb != 0 && enemy_bb & ahead_ranks_mask(true, 1) != 0 {
                    any_enemy_ahead = true;
                }
            }
        }
        assert!(
            any_enemy_ahead,
            "the passer fixture must place enemy pawns ahead of friendly ones"
        );
    }

    /// The three precomputed mask tables must equal the scalar formulas they replaced
    /// **exhaustively over their whole input domain**: every file for the neighbouring-file mask,
    /// every rank for both colours for the ahead mask, and all 128 (colour, square) pairs for the
    /// passed span. A single wrong entry would silently
    /// reprice a pawn term, so sampling is not enough.
    #[test]
    fn precomputed_pawn_masks_match_scalar_references() {
        for f in 0..8 {
            assert_eq!(
                ADJACENT_FILES[f],
                adjacent_files_scalar(f as i32),
                "file {f}"
            );
        }
        for rank in 0..8u8 {
            assert_eq!(AHEAD_RANKS[0][rank as usize], ahead_ranks_mask(false, rank));
            assert_eq!(AHEAD_RANKS[1][rank as usize], ahead_ranks_mask(true, rank));
        }
        for white in [false, true] {
            for sq in 0..64u8 {
                assert_eq!(
                    PASSED_SPAN[white as usize][sq as usize],
                    passed_span_scalar(white, sq),
                    "passed span white={white} sq={sq}"
                );
            }
        }
    }

    /// The passed-span table must also reproduce `passed_pawn_bits` itself, which the passer loop
    /// still calls: a passer found by the scalar walk must have an entirely enemy-pawn-free span.
    #[test]
    fn passed_span_agrees_with_passed_pawn_bits() {
        // The enemy pawns must be able to stand AHEAD of the friendly ones, so the two sets are
        // built on different ranks: friendly pawns on rank 2, enemy pawns on rank 5 (above them
        // for White) and rank 1 (below them for Black). Building both on the same rank -- the
        // earlier version did -- makes every span enemy-free by construction, so the test could
        // never distinguish a real passer from a blocked or doubled pawn and would pass even if
        // `passed_pawn_bits` returned "all friendly pawns".
        for white in [false, true] {
            for own in 0..256u64 {
                for enemy in 0..256u64 {
                    let mut own_bb = 0u64;
                    let mut enemy_bb = 0u64;
                    let own_rank = 1u8;
                    let enemy_rank = if white { 4u8 } else { 0u8 };
                    for i in 0..8 {
                        let i = i as u8;
                        if own & (1 << i) != 0 {
                            own_bb |= 1u64 << (own_rank * 8 + i);
                        }
                        if enemy & (1 << i) != 0 {
                            enemy_bb |= 1u64 << (enemy_rank * 8 + i);
                        }
                    }
                    let scalar = passed_pawn_bits(own_bb, enemy_bb, white);
                    let mut table = 0u64;
                    let mut bits = own_bb;
                    while bits != 0 {
                        let sq = lsb(bits);
                        bits &= bits - 1;
                        if enemy_bb & PASSED_SPAN[white as usize][sq as usize] == 0 {
                            table |= 1u64 << sq;
                        }
                    }
                    assert_eq!(scalar, table, "white={white} own={own} enemy={enemy}");
                }
            }
        }
    }

    /// The term decomposition must reproduce the engine's own middlegame and endgame totals
    /// exactly, under the default module setting and with every module enabled. The tuner
    /// depends on this identity: a term that is in the total but not in the vector (or the
    /// reverse) would fit a different function from the one that plays.
    #[test]
    fn term_vector_sums_to_breakdown_totals() {
        let fens = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
            "4k3/8/8/8/8/pp6/PP6/4K3 w - - 0 1",
            "6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1",
        ];
        for all in [false, true] {
            let _guard = if all {
                Some(crate::ablation::ModuleTestGuard::enable_all())
            } else {
                None
            };
            for fen in fens {
                let pos = Position::from_fen(fen).expect("fen");
                let b = breakdown_with(&pos, &WEIGHTS_DEFAULT);
                let terms = term_vector(&pos);
                let mg: i32 = terms.iter().map(|t| t.0).sum();
                let eg: i32 = terms.iter().map(|t| t.1).sum();
                assert_eq!(mg, b.mg, "mg sum mismatch (all={all}) for {fen}");
                assert_eq!(eg, b.eg, "eg sum mismatch (all={all}) for {fen}");
            }
        }
    }

    const WEIGHT_TEST_FENS: [&str; 5] = [
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
        "4k3/8/8/8/8/pp6/PP6/4K3 w - - 0 1",
        "6k1/5ppp/8/8/8/8/5PPP/3R2K1 b - - 0 1",
    ];

    /// Each breakdown display field must be the middlegame value of the term it names. The
    /// weighted fields are built from the term indices, so a swapped index would silently
    /// mis-attribute every fitted weight.
    #[test]
    fn display_fields_map_to_their_term_indices() {
        for fen in WEIGHT_TEST_FENS {
            let pos = Position::from_fen(fen).expect("fen");
            let b = breakdown_with(&pos, &WEIGHTS_DEFAULT);
            let t = term_vector(&pos);
            assert_eq!(b.material, t[T_MATERIAL].0, "material {fen}");
            assert_eq!(b.pst, t[T_PST].0, "pst {fen}");
            assert_eq!(b.mobility, t[T_MOBILITY].0, "mobility {fen}");
            assert_eq!(b.pawns, t[T_PASSED].0, "passed {fen}");
            assert_eq!(
                b.pawn_structure, t[T_PAWN_STRUCTURE].0,
                "pawn_structure {fen}"
            );
            assert_eq!(b.rook_file, t[T_ROOK_FILE].0, "rook_file {fen}");
            assert_eq!(b.space, t[T_SPACE].0, "space {fen}");
            assert_eq!(b.outpost, t[T_OUTPOST].0, "outpost {fen}");
            assert_eq!(b.bishop_pair, t[T_BISHOP_PAIR].0, "bishop_pair {fen}");
            assert_eq!(b.king_safety, t[T_KING_SAFETY].0, "king_safety {fen}");
            assert_eq!(b.king_danger, t[T_KING_DANGER].0, "king_danger {fen}");
            assert_eq!(b.king_attack, t[T_KING_ATTACK].0, "king_attack {fen}");
        }
    }

    /// Regression for the king-safety hot-path gating: the shield score (slider-attack
    /// lookups) is computed only when the `king_safety` module is active, because its value
    /// reaches the total solely through `add_term` and the `ColorEval::king_safety` field is
    /// never read. When the module is off (the default) the term must be exactly zero and the
    /// total must equal the sum of the active terms; when it is on the term must be present
    /// and the total must reflect it. This pins that the gate neither drops the term when it is
    /// enabled nor adds it (or its cost) when it is disabled.
    #[test]
    fn king_safety_term_is_gated_on_its_module() {
        // A white king on g1 with a black queen pressing the king's zone: the shield score is
        // negative (measured -11 cp with the module on), so the term is clearly non-zero.
        let fen = "6k1/8/8/8/8/8/6q1/6K1 w - - 0 1";
        let pos = Position::from_fen(fen).expect("fen");

        // Default (module off): the term is absent and the field is zero.
        let off_b = breakdown_with(&pos, &WEIGHTS_DEFAULT);
        let off_t = term_vector(&pos);
        assert_eq!(
            off_t[T_KING_SAFETY],
            (0, 0),
            "king_safety must be off by default"
        );
        assert_eq!(
            off_b.king_safety, 0,
            "breakdown king_safety must be 0 when off"
        );

        // Module on: the term is present, matches the breakdown field, and changes the total.
        let _guard =
            crate::ablation::ModuleTestGuard::enable(crate::ablation::term_bit("king_safety"));
        let on_b = breakdown_with(&pos, &WEIGHTS_DEFAULT);
        let on_t = term_vector(&pos);
        assert_eq!(
            on_b.king_safety, on_t[T_KING_SAFETY].0,
            "king_safety mg term must match the breakdown field when on"
        );
        assert_ne!(
            on_t[T_KING_SAFETY],
            (0, 0),
            "the king_safety term must be non-zero for this thin-shield position"
        );
        assert_ne!(
            on_b.total, off_b.total,
            "enabling king_safety must change the total (term is wired, not dead)"
        );
        // Note: `ModuleTestGuard::enable(bits)` *replaces* the module mask, so enabling only
        // `king_safety` also disables the default-on `king_attack` term — the total delta is not a
        // clean king_safety-only delta, and `term_vector` is a white-minus-black difference (so a
        // taper assertion on the difference is invalid). The valid invariants are above.
        // The identity still holds with the module on: the total is the tapered sum of terms.
        let mg: i32 = on_t.iter().map(|t| t.0).sum();
        let eg: i32 = on_t.iter().map(|t| t.1).sum();
        assert_eq!(on_b.mg, mg, "mg identity with king_safety on");
        assert_eq!(on_b.eg, eg, "eg identity with king_safety on");
    }

    /// The king-safety shield is computed only for a castled-side king on its home rank
    /// (the gate is `home_rank && module_active`). With the module ON but the king NOT on
    /// the home rank (an uncastled/exposed king), the term must still be exactly zero: the
    /// shield lookups are skipped, so no shield score is manufactured for a king that has no
    /// home-rank pawn shelter to evaluate. Pins the `home_rank` half of the gate independently
    /// of the module half.
    #[test]
    fn king_safety_is_zero_for_an_uncastled_king_even_when_module_on() {
        // Both kings off their home ranks and not adjacent: white king e4 (rank index 3, home is
        // <= 2) and black king a5 (rank index 4, home is >= 5). With the module ON the shield
        // lookups are still skipped for both (the gate is home_rank AND module_active), so the
        // white-minus-black king_safety term must be exactly zero: no home-rank pawn shelter to
        // score for either exposed king.
        let fen = "8/8/8/k7/4K3/8/8/8 w - - 0 1";
        let pos = Position::from_fen(fen).expect("fen");

        let _guard =
            crate::ablation::ModuleTestGuard::enable(crate::ablation::term_bit("king_safety"));
        let b = breakdown_with(&pos, &WEIGHTS_DEFAULT);
        let t = term_vector(&pos);
        assert_eq!(
            t[T_KING_SAFETY],
            (0, 0),
            "king_safety must be zero for a king off the home rank even with the module on"
        );
        assert_eq!(
            b.king_safety, 0,
            "breakdown king_safety must be 0 for an uncastled king"
        );
    }

    /// Under the Texel weights each term's raw contribution is scaled by exactly its own weight
    /// before tapering, and tempo by the tempo weight. Checked against the raw term vector.
    #[test]
    fn texel_weights_scale_each_term_by_its_own_weight() {
        for fen in WEIGHT_TEST_FENS {
            let pos = Position::from_fen(fen).expect("fen");
            let raw = term_vector(&pos);
            let got = breakdown_with(&pos, &WEIGHTS_TEXEL_B);
            let mut mg = 0;
            let mut eg = 0;
            for (t, &(m, e)) in raw.iter().enumerate() {
                let k = WEIGHTS_TEXEL_B.terms[t];
                mg += scale_milli(m, k);
                eg += scale_milli(e, k);
            }
            assert_eq!(got.mg, mg, "weighted mg {fen}");
            assert_eq!(got.eg, eg, "weighted eg {fen}");
            assert_eq!(
                got.tempo,
                scale_milli(TEMPO, WEIGHTS_TEXEL_B.tempo),
                "tempo {fen}"
            );
            assert_eq!(got.tempo, 25, "tempo 12 * 2.105 truncates to 25");
        }
    }

    /// Weight-set selection: named sets resolve, and anything else is the identity.
    #[test]
    fn weight_set_selection_defaults_to_identity() {
        assert_eq!(*weights_from_spec("texel-b"), WEIGHTS_TEXEL_B);
        assert_eq!(*weights_from_spec(" texel-b "), WEIGHTS_TEXEL_B);
        assert_eq!(*weights_from_spec(""), WEIGHTS_DEFAULT);
        assert_eq!(*weights_from_spec("texel-z"), WEIGHTS_DEFAULT);
        assert_eq!(WEIGHTS_DEFAULT.terms, [1000; NTERMS]);
        assert_eq!(WEIGHTS_DEFAULT.tempo, 1000);
    }

    /// ENGINE-8 outpost regression. A knight on d5 is defended by a c4 pawn. The black
    /// pawn on e7 could reach e6 and attack d5 only by pushing, and a straight push is
    /// blocked by ANY piece on e6. A black piece on e6 must therefore neutralise the threat
    /// and award the outpost; the defective check (own pieces only) withheld it.
    #[test]
    fn outpost_blocked_by_enemy_piece_is_an_outpost() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        // White N d5, white P c4, black P e7, black N e6 (the blocker).
        let blocked = Position::from_fen("k7/4p3/4n3/3N4/2P5/8/8/K7 w - - 0 1").expect("fen");
        let open = Position::from_fen("k7/4p3/8/3N4/2P5/8/8/K7 w - - 0 1").expect("fen");
        assert!(
            breakdown(&blocked).outpost > 0,
            "enemy piece on e6 blocks the push"
        );
        assert_eq!(
            breakdown(&open).outpost,
            0,
            "open e6: e7-e6 attacks d5, no outpost"
        );
    }

    /// Fortress class F1: exactly one minor per side with no pawns or heavy
    /// pieces is recognized (K+N v K+N here).
    #[test]
    fn fortress_recognizes_one_minor_each() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let pos =
            crate::position::Position::from_fen("kn6/8/8/8/8/8/8/K1N5 w - - 0 1").expect("fen");
        assert!(is_fortress(&pos), "K+N v K+N is class F1");
        let mixed =
            crate::position::Position::from_fen("kb6/8/8/8/8/8/8/K1N5 w - - 0 1").expect("fen");
        assert!(is_fortress(&mixed), "K+N v K+B is class F1");
    }

    /// Fortress negatives: heavy pieces, a passer pawn, or two minors on one
    /// side are not fortresses.
    #[test]
    fn fortress_rejects_non_fortress_material() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let rook =
            crate::position::Position::from_fen("kn6/8/8/8/8/8/8/K1NR4 w - - 0 1").expect("fen");
        assert!(!is_fortress(&rook), "rooks break F1");
        let passer =
            crate::position::Position::from_fen("kn6/8/8/8/8/8/4P3/K1N5 w - - 0 1").expect("fen");
        assert!(
            !is_fortress(&passer),
            "an unblocked pawn breaks both classes"
        );
        let two =
            crate::position::Position::from_fen("kn6/8/8/8/8/8/8/KNN5 w - - 0 1").expect("fen");
        assert!(
            !is_fortress(&two),
            "two minors on one side is not a fortress claim"
        );
    }

    /// Fortress class F2: fully locked pawn chains with no heavy pieces.
    /// Review fix (PR #10, fortress F2): a pawn with an enemy pawn diagonally ahead has a legal
    /// capture, so the chain is not locked. `4k3/8/8/8/8/pp6/PP6/4K3 w` had every pawn blocked
    /// (a2 by a3, b2 by b3) yet White can capture on a3 and b3. The old code classed it as a
    /// fortress and clamped the score.
    #[test]
    fn fortress_rejects_a_chain_with_a_legal_pawn_capture() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let capturable =
            crate::position::Position::from_fen("4k3/8/8/8/8/pp6/PP6/4K3 w - - 0 1").expect("fen");
        assert!(
            !is_fortress(&capturable),
            "a pawn capture is available, so the chain is not locked"
        );
    }

    #[test]
    fn fortress_recognizes_locked_chains() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        // Review fix (PR #10): the former positive case `k7/8/8/8/8/ppp5/PPP5/K7` had four legal
        // pawn captures, so it is not a locked chain. A genuinely locked a-file pair replaces it:
        // each pawn is blocked and no pawn can capture.
        let locked =
            crate::position::Position::from_fen("k7/8/8/8/8/p7/P7/K7 w - - 0 1").expect("fen");
        assert!(is_fortress(&locked), "every pawn has a pawn directly ahead");
        let broken =
            crate::position::Position::from_fen("k7/8/8/8/8/1pp5/PPP5/K7 w - - 0 1").expect("fen");
        assert!(!is_fortress(&broken), "the a2 pawn is unblocked");
    }

    /// The fortress corridor clamps toward 0 within ±30cp and records the
    /// delta; totals inside the corridor and non-fortress positions pass
    /// through untouched.
    #[test]
    fn fortress_clamp_corridor() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let pos =
            crate::position::Position::from_fen("kn6/8/8/8/8/8/8/K1N5 w - - 0 1").expect("fen");
        assert_eq!(fortress_adjust(&pos, 150), (30, -120));
        assert_eq!(fortress_adjust(&pos, -90), (-30, 60));
        assert_eq!(fortress_adjust(&pos, 20), (20, 0));
        let not_fortress =
            crate::position::Position::from_fen("kn6/8/8/8/8/8/4P3/K1N5 w - - 0 1").expect("fen");
        assert_eq!(fortress_adjust(&not_fortress, 150), (150, 0));
    }

    /// Pawn-structure module (ROADMAP_DESIGN §2.1): an isolated passer is
    /// penalised and a free-path passer is rewarded. White e2 with no other
    /// pawns: isolated -12 mg, doubled 0, free-path +8 mg => struct -4. The
    /// pawn sits on rank 2 (r_idx 1), so the classic passed table adds 0.
    #[test]
    fn pawn_structure_isolated_and_free_path() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let pos =
            crate::position::Position::from_fen("k7/8/8/8/8/8/4P3/K7 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.pawn_structure, -4, "isolated -12 + free-path +8");
        assert_eq!(b.pawns, 0, "rank-2 passer earns no classic rank bonus");
    }

    /// Doubled pawns: d3+d2 both isolated (-12 each) and the d2 pawn is
    /// doubled behind d3 (-10), both free passers (+8 each) => struct -18;
    /// classic rank bonus only for d3 (r_idx 2 => PASSED_MG[1] = 10).
    #[test]
    fn pawn_structure_doubled_penalty() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let pos =
            crate::position::Position::from_fen("k7/8/8/8/8/3P4/3P4/K7 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(
            b.pawn_structure, -18,
            "-12 -12 isolated, -10 doubled, +8 +8 free"
        );
        // r_idx (0-based rank) 2 => PASSED_MG[1] = 10 for d3; d2 (r_idx 1) gets none.
        assert_eq!(b.pawns, 10, "classic rank bonus for the d3 pawn only");
    }

    /// Edge case: an a-file pawn has no left-adjacent file; the isolation test
    /// must only look at the b-file. a5: isolated -12, free +8 => struct -4,
    /// r_idx 4 => PASSED_MG[3] = 38.
    #[test]
    fn pawn_structure_a_file_edge() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let pos = crate::position::Position::from_fen("k7/8/8/P7/8/8/8/K7 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.pawn_structure, -4);
        // r_idx 4 => PASSED_MG[3] = 38.
        assert_eq!(b.pawns, 38);
    }

    /// Edge case: a pawnless position contributes exactly zero.
    #[test]
    fn pawn_structure_pawnless_is_zero() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let pos = crate::position::Position::from_fen("k7/8/8/8/8/8/8/K7 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.pawn_structure, 0);
        assert_eq!(b.pawns, 0);
    }

    /// Regression: the space term gates the king's attack squares on a found-flag.
    /// A king on a1 has square index 0; the previous `king_sq != 0` sentinel skipped it.
    /// With only the two kings on a1/a8, both sides' king-space contributions are
    /// SPACE_WEIGHT[a2]+SPACE_WEIGHT[b1]+SPACE_WEIGHT[b2] = 0+0+1 = 1 (a8 mirrors to
    /// the same weights), so the net `space` breakdown must be 0 — with the old
    /// sentinel it was −1 (white skipped, black counted).
    #[test]
    fn space_counts_the_king_on_a1() {
        let pos = crate::position::Position::from_fen("k7/8/8/8/8/8/8/K7 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(
            b.space, 0,
            "white king on a1 must contribute its space squares"
        );
    }

    // ---- king_danger module tests (module `king_danger`, DEFAULT OFF) ----
    // Independent positions only: none of these FENs come from the trap-fixture
    // needle set; the term is validated by formula pins, monotonicity, relief,
    // and colour symmetry — never fitted to fixtures (PREREGISTRATION).

    /// With the module mask forced to zero the term contributes exactly
    /// nothing, even for a king under heavy fire.
    #[test]
    fn king_danger_is_silent_when_disabled() {
        let _guard = crate::ablation::ModuleTestGuard::enable(0);
        let fen = "2rqr2k/8/8/6b1/6b1/6n1/8/3K4 w - - 0 1";
        let pos = crate::position::Position::from_fen(fen).expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.king_danger, 0, "default-off term must stay at zero");
    }

    /// Formula pin on a quiet start position: no piece presses either king
    /// zone, so the term is zero for both sides even when enabled.
    #[test]
    fn king_danger_is_zero_in_the_start_position() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let pos = crate::position::Position::startpos();
        let b = breakdown(&pos);
        assert_eq!(b.king_danger, 0, "no attackers in the opening position");
    }

    /// Attacker-weighted monotonicity + exact formula pin. A black queen on
    /// a4 presses c2/d1 (2 zone squares x 5 units = 10 attack units) against
    /// the white king's own 5 defending units: net 5 units x TEMPO = 60 cp.
    /// Adding a black rook on d8 (d2/d1: 2 x 3 = 6 more units) must deepen
    /// the penalty to net 11 units x TEMPO = 132 cp.
    #[test]
    fn king_danger_counts_attackers_monotonically() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let f1 = "7k/8/8/8/q7/8/8/3K4 w - - 0 1";
        let queen_only = crate::position::Position::from_fen(f1).expect("fen");
        let b1 = breakdown(&queen_only);
        assert_eq!(b1.king_danger, -5 * TEMPO, "net 5 units against the king");
        let f2 = "3r3k/8/8/8/q7/8/8/3K4 w - - 0 1";
        let queen_rook = crate::position::Position::from_fen(f2).expect("fen");
        let b2 = breakdown(&queen_rook);
        assert_eq!(b2.king_danger, -11 * TEMPO, "net 11 units against the king");
        assert!(
            b2.king_danger < b1.king_danger,
            "one more attacker must deepen the danger"
        );
    }

    /// A friendly rook recapturing zone squares (c2/d1 from c1) relieves the
    /// danger at exactly the same per-unit scale.
    #[test]
    fn king_danger_defense_relief_at_same_scale() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let fu = "3r3k/8/8/8/q7/8/8/3K4 w - - 0 1";
        let undefended = crate::position::Position::from_fen(fu).expect("fen");
        let fd = "3r3k/8/8/8/q7/8/8/2RK4 w - - 0 1";
        let defended = crate::position::Position::from_fen(fd).expect("fen");
        let bu = breakdown(&undefended);
        let bd = breakdown(&defended);
        assert_eq!(bu.king_danger, -11 * TEMPO);
        assert_eq!(bd.king_danger, -5 * TEMPO, "rook defends c2 and d1");
        assert!(
            bd.king_danger > bu.king_danger,
            "defenders must relieve danger at the same scale"
        );
    }

    /// Colour symmetry: mirroring the board flips the sign of the term.
    #[test]
    fn king_danger_is_mirror_symmetric() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let fw = "7k/8/8/8/q7/8/8/3K4 w - - 0 1";
        let white_exposed = crate::position::Position::from_fen(fw).expect("fen");
        let fb = "3k4/8/8/Q7/8/8/8/7K b - - 0 1";
        let black_exposed = crate::position::Position::from_fen(fb).expect("fen");
        let bw = breakdown(&white_exposed);
        let bb = breakdown(&black_exposed);
        assert_eq!(
            bw.king_danger, -bb.king_danger,
            "mirrored danger must be the negation"
        );
    }

    /// Heavy-assault formula pin: black Q+2R+2B+N pressing the d1 zone
    /// (gross 32 units: queen 2x5, rooks 2x(2x3), bishops 2x2 + 2x2, knight 1x2)
    /// against the king's 5 defending units = 27 net units x TEMPO = 324 cp.
    /// The magnitude lands in the classical exposed-king band but was derived
    /// from the unit weights and TEMPO alone, never fitted to fixtures.
    #[test]
    fn king_danger_heavy_assault_formula_pin() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let fen = "2rqr2k/8/8/6b1/6b1/6n1/8/3K4 w - - 0 1";
        let pos = crate::position::Position::from_fen(fen).expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.king_danger, -27 * TEMPO, "net 27 units x TEMPO");
    }

    // ---- king_attack module tests (module `king_attack`, default ON) ----
    // Independent positions only (none of them come from the trap-fixture
    // needle set); the term is validated by formula pins, attacker weighting,
    // blocker awareness and colour symmetry — never fitted to fixtures
    // (PREREGISTRATION: no fixture-fitting).

    /// The term is zero in the start position even when the module is on: no
    /// enemy piece bears on either king's sphere.
    #[test]
    fn king_attack_is_zero_in_the_start_position() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_ATTACK);
        let pos = crate::position::Position::startpos();
        let b = breakdown(&pos);
        assert_eq!(b.king_attack, 0, "no attackers in the opening position");
    }

    /// Formula pin: a black rook on h2 presses three squares of the white
    /// king's (clipped) sphere -> 3 x 500 = 1500 units ->
    /// 1500^2 / 121500 = 18 cp.
    #[test]
    fn king_attack_formula_pin() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_ATTACK);
        let pos = crate::position::Position::from_fen("7k/8/8/8/8/8/7r/K7 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.king_attack, -18);
    }

    /// Attacker weighting: the same pressed geometry costs strictly more when
    /// a queen presses it than when a rook does.
    #[test]
    fn king_attack_is_attacker_weighted() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_ATTACK);
        let rook =
            crate::position::Position::from_fen("7k/8/8/8/8/8/7r/K7 w - - 0 1").expect("fen");
        let queen =
            crate::position::Position::from_fen("7k/8/8/8/8/8/7q/K7 w - - 0 1").expect("fen");
        let br = breakdown(&rook);
        let bq = breakdown(&queen);
        assert!(
            bq.king_attack < br.king_attack,
            "a queen must weigh more than a rook: {} vs {}",
            bq.king_attack,
            br.king_attack
        );
    }

    /// Blockers are respected end to end: the same rook, blocked by a pawn,
    /// contributes nothing.
    #[test]
    fn king_attack_respects_blockers() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_ATTACK);
        let open =
            crate::position::Position::from_fen("7k/8/8/8/8/8/7r/K7 w - - 0 1").expect("fen");
        let blocked =
            crate::position::Position::from_fen("7k/8/8/8/8/8/4p2r/K7 w - - 0 1").expect("fen");
        assert!(breakdown(&open).king_attack < 0);
        assert_eq!(breakdown(&blocked).king_attack, 0);
    }

    /// The printed field is the COLOUR-NORMALISED DIFFERENCE of the two sides,
    /// not the raw danger of one side. White's king is pressed by a rook
    /// (-18 cp) while Black's king is pressed harder by a queen (-240 cp), so
    /// the breakdown prints -18 - (-240) = +222. A raw one-side computation
    /// (king_attack::danger) must not be compared against this field without
    /// the other side's danger.
    #[test]
    fn king_attack_field_is_the_two_sided_difference() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_ATTACK);
        let pos =
            crate::position::Position::from_fen("7k/8/7Q/8/8/8/7r/K7 b - - 0 1").expect("fen");
        let white_side = crate::king_attack::danger(&pos, crate::types::WHITE);
        let black_side = crate::king_attack::danger(&pos, crate::types::BLACK);
        assert_eq!(
            white_side, -18,
            "the rook presses three squares of White's sphere"
        );
        assert_eq!(
            black_side, -240,
            "the queen presses six squares of Black's sphere"
        );
        assert_eq!(
            breakdown(&pos).king_attack,
            white_side - black_side,
            "the printed field is the difference of the two sides"
        );
        assert_eq!(breakdown(&pos).king_attack, 222);
    }

    /// Colour symmetry: mirroring the board flips the sign of the term.
    #[test]
    fn king_attack_is_mirror_symmetric() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_ATTACK);
        let white =
            crate::position::Position::from_fen("7k/8/8/8/8/8/7r/K7 w - - 0 1").expect("fen");
        let mirrored =
            crate::position::Position::from_fen("7k/R7/8/8/8/8/8/K7 b - - 0 1").expect("fen");
        assert_eq!(
            breakdown(&white).king_attack,
            -breakdown(&mirrored).king_attack,
            "mirrored danger must be the negation"
        );
    }

    /// UCI/KPK lifecycle (2026-12-05): an evaluator frozen before the KPK
    /// overlay is built must keep evaluating under cold semantics after
    /// `kpk::warm_up()` completes — an in-flight search must never switch
    /// evaluator semantics halfway through.
    #[test]
    fn frozen_evaluator_keeps_its_overlay_mode() {
        let mut cold = ClassicalEvaluator::frozen();
        let before = cold.overlay_frozen();
        crate::kpk::warm_up();
        assert_eq!(
            cold.overlay_frozen(),
            before,
            "the frozen overlay mode must not change when the overlay becomes ready"
        );
        let pos =
            crate::position::Position::from_fen("8/4P1k1/8/8/8/8/8/K7 w - - 0 1").expect("fen");
        let score_before = cold.evaluate(&pos);
        crate::kpk::warm_up(); // idempotent; the point is evaluating AFTER readiness
        assert_eq!(
            cold.evaluate(&pos),
            score_before,
            "a frozen evaluator scores identically before and after warm-up"
        );
        if !crate::kpk::is_ready() {
            return; // overlay disabled in this process; mode stability is all we can check
        }
        // With the overlay live, a cold-frozen evaluator must NOT consult it,
        // while a warm-frozen one must.
        let mut cold = ClassicalEvaluator { overlay: false };
        assert_eq!(
            cold.evaluate(&pos),
            breakdown(&pos).total,
            "a cold-frozen evaluator answers with the HCE score even when the overlay is live"
        );
        let mut warm = ClassicalEvaluator::frozen();
        assert!(warm.overlay_frozen(), "the overlay is live");
        assert_eq!(
            warm.evaluate(&pos),
            crate::kpk::search_score(&pos).expect("supported KPK position"),
            "a warm-frozen evaluator answers with the overlay score"
        );
        assert_ne!(
            cold.evaluate(&pos),
            warm.evaluate(&pos),
            "the two frozen modes must disagree on a won KPK position"
        );
    }

    /// The packed space rank table must equal the per-square `SPACE_WEIGHT` sum it replaces, for
    /// every rank mask, in both fields: the full sum (low 32 bits) and the half (per-square `w / 2`)
    /// accumulation (high 32 bits). This guards the rank-table rewrite of the space term: the table
    /// is served to both colours and indexed by absolute square, so it is only correct because
    /// `SPACE_WEIGHT` is vertically symmetric (the compile-time invariant above). If that invariant
    /// ever breaks, this test fails too.
    #[test]
    fn space_rank_table_matches_weight_reference() {
        for (r, rank_table) in SPACE_RANK.packed.iter().enumerate() {
            for (m, &packed) in rank_table.iter().enumerate() {
                let mut s = 0i32;
                let mut h = 0i32;
                for f in 0..8usize {
                    if m & (1usize << f) != 0 {
                        let sq = r * 8 + f;
                        s += SPACE_WEIGHT[sq];
                        h += SPACE_WEIGHT[sq] / 2;
                    }
                }
                assert_eq!(
                    packed,
                    (s as u64) | ((h as u64) << 32),
                    "space packed rank={r} mask={m:#010x}"
                );
            }
        }
        // The vertical symmetry the table relies on, checked at runtime too so a future edit that
        // the compile-time check would catch still has an explicit test assertion.
        for sq in 0..64usize {
            assert_eq!(
                SPACE_WEIGHT[sq],
                SPACE_WEIGHT[sq ^ 56],
                "SPACE_WEIGHT vertical symmetry broken at square {sq}"
            );
        }
    }

    /// The search-facing score (`search_total`, which defers the king-attack term and reuses the
    /// enemy attack sets) must equal the breakdown total (which prices the term inline) on every
    /// position. Checked on deterministic legal random walks from positions that stress the king
    /// sphere: open files, batteries, queens near the king, pawn storms and endgames.
    #[test]
    fn search_total_matches_breakdown_on_random_walks() {
        const STARTS: [&str; 8] = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
            "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
            "2kr3r/ppp2ppp/2n5/2bqp3/2B5/2N2Q2/PPP2PPP/R3R1K1 b - - 0 12",
            "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1",
            "4k3/8/8/3q4/8/2n5/3B4/4K2R w K - 0 1",
            "3rk3/ppp2ppp/8/8/8/8/PPP2PPP/3RK3 b - - 0 1",
        ];
        let mut state: u64 = 0x2545_F491_4F6C_DD1D;
        let mut next = move || {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            state
        };
        // Three module sets: the default mask, every module on (the king-attack term is then
        // deferred and every extra term is live), and every module off (no king-attack term).
        let module_sets: [Option<u32>; 3] = [None, Some(u32::MAX), Some(0)];
        let mut checked = 0usize;
        for modules in module_sets {
            let _guard = modules.map(crate::ablation::ModuleTestGuard::enable);
            for fen in STARTS {
                let mut pos = Position::from_fen(fen).expect("fixture FEN");
                for _ply in 0..40 {
                    assert_eq!(
                        search_total(&pos),
                        breakdown(&pos).total,
                        "search/breakdown divergence at {} (modules {modules:?})",
                        pos.to_fen()
                    );
                    checked += 1;
                    let moves = crate::movegen::generate_legal(&mut pos);
                    if moves.is_empty() {
                        break;
                    }
                    let m = moves.move_at((next() % moves.len() as u64) as usize);
                    pos.make_move(m);
                }
            }
        }
        assert!(checked > 600, "walk too short to be meaningful: {checked}");
    }
}
