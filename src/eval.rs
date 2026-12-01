//! Classical (handcrafted) evaluation.
//!
//! Design goals: reasonable strength, deterministic, fast, zero allocation, tapered
//! midgame/endgame interpolation, side-to-move relative centipawn output.
//!
//! The `Evaluator` trait is the seam for a future NNUE evaluator (intentionally NOT
//! the default and not implemented in v1).

use crate::attack;
use crate::position::Position;
use crate::types::*;

pub const MATE_SCORE: i32 = 30_000;
pub const INF_SCORE: i32 = 31_000;
pub const DRAW_SCORE: i32 = 0;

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
    let mut out = 0u64;
    let mut p = pawns;
    while p != 0 {
        let sq = lsb(p);
        p &= p - 1;
        let f = file_of(sq) as i32;
        let r = rank_of(sq);
        let ahead = ahead_ranks_mask(us_white, r);
        let mut files = file_mask(f);
        if f > 0 {
            files |= file_mask(f - 1);
        }
        if f < 7 {
            files |= file_mask(f + 1);
        }
        if enemy_pawns & files & ahead == 0 {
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
    /// Research term `king_danger` (PREREGISTRATION.md "D1"): the
    /// attacker-weighted danger score contributed by the opt-in research term,
    /// or 0 when it is not enabled. Kept separate from `king_safety` so the two
    /// danger models can be adjudicated independently.
    pub king_danger: i32,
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

#[derive(Default)]
pub struct ClassicalEvaluator;

impl Evaluator for ClassicalEvaluator {
    fn evaluate(&mut self, pos: &Position) -> i32 {
        self.breakdown(pos).total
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

struct ColorEval {
    mg: i32,
    eg: i32,
    material: i32,
    pst: i32,
    mobility: i32,
    pawns: i32,
    pawn_structure: i32,
    king_safety: i32,
    king_danger: i32,
    bishop_pair: i32,
    rook_file: i32,
    space: i32,
    outpost: i32,
}

fn eval_color(pos: &Position, color: usize, is_white: bool) -> ColorEval {
    let base = color * 6;
    let them = 1 - color;
    // Ablation mask, read once per side so the hot path costs one atomic load and a bit test.
    let ablate = crate::ablation::mask();
    let mut out = ColorEval {
        mg: 0,
        eg: 0,
        material: 0,
        pst: 0,
        mobility: 0,
        pawns: 0,
        pawn_structure: 0,
        king_safety: 0,
        king_danger: 0,
        bishop_pair: 0,
        rook_file: 0,
        space: 0,
        outpost: 0,
    };
    let mut king_sq: Square = 0;
    let mut king_found = false;
    let mut bishops = 0u32;

    // material + PST
    for piece in 0..6 {
        let mut bits = pos.pieces[base + piece];
        while bits != 0 {
            let sq = lsb(bits);
            bits &= bits - 1;
            let tsq = if is_white { sq } else { mirror_sq(sq) } as usize;
            out.material += PIECE_VALUE_MG[piece];
            out.pst += PST_MG[piece][tsq];
            out.mg += PIECE_VALUE_MG[piece] + PST_MG[piece][tsq];
            out.eg += PIECE_VALUE_EG[piece] + PST_EG[piece][tsq];
            if piece == BISHOP {
                bishops += 1;
            } else if piece == KING {
                king_sq = sq;
                king_found = true;
            }
        }
    }

    // mobility
    let own_occ = pos.occ[color];
    let occ = pos.occ_all;
    let mut mob_mg = 0i32;
    let mut mob_eg = 0i32;
    let mut mobility_piece = |_sq: Square, att: u64, per: i32, baseline: i32| {
        let n = popcount(att & !own_occ) as i32 - baseline;
        mob_mg += n * per;
        mob_eg += n * per;
    };
    let mut knights = pos.pieces[base + KNIGHT];
    while knights != 0 {
        let sq = lsb(knights);
        knights &= knights - 1;
        mobility_piece(sq, attack::KNIGHT_ATTACKS[sq as usize], 4, 4);
    }
    let mut bishops_b = pos.pieces[base + BISHOP];
    while bishops_b != 0 {
        let sq = lsb(bishops_b);
        bishops_b &= bishops_b - 1;
        mobility_piece(sq, attack::bishop_attacks(sq, occ), 3, 3);
    }
    let mut rooks_b = pos.pieces[base + ROOK];
    while rooks_b != 0 {
        let sq = lsb(rooks_b);
        rooks_b &= rooks_b - 1;
        mobility_piece(sq, attack::rook_attacks(sq, occ), 2, 5);
    }
    let mut queens_b = pos.pieces[base + QUEEN];
    while queens_b != 0 {
        let sq = lsb(queens_b);
        queens_b &= queens_b - 1;
        mobility_piece(sq, attack::queen_attacks(sq, occ), 1, 9);
    }
    out.mobility = mob_mg;
    out.mg += mob_mg;
    out.eg += mob_eg;

    // pawn structure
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
        let mut p = pawns;
        while p != 0 {
            let sq = lsb(p);
            p &= p - 1;
            let f = file_of(sq) as i32;
            let mut neighbors = 0u64;
            if f > 0 {
                neighbors |= file_mask(f - 1);
            }
            if f < 7 {
                neighbors |= file_mask(f + 1);
            }
            if pawns & neighbors == 0 {
                struct_mg -= 12;
                struct_eg -= 16;
            }
            let ahead = ahead_ranks_mask(is_white, rank_of(sq));
            if pawns & file_mask(f) & ahead != 0 {
                struct_mg -= 10;
                struct_eg -= 14;
            }
        }
    }
    let mut pscore_mg = 0i32;
    let mut pscore_eg = 0i32;
    let passers = passed_pawn_bits(pawns, enemy_pawns, is_white);
    let mut pp = passers;
    while pp != 0 {
        let sq = lsb(pp);
        pp &= pp - 1;
        let f = file_of(sq) as i32;
        let r_idx = (if is_white {
            rank_of(sq)
        } else {
            7 - rank_of(sq)
        }) as usize;
        if r_idx >= 2 {
            pscore_mg += PASSED_MG[r_idx - 1];
            pscore_eg += PASSED_EG[r_idx - 1];
        }
        // Free-path refinement: a passer with no enemy pawn on the adjacent
        // files ahead is much harder to stop (classic free-passed term).
        if crate::ablation::module_active(crate::ablation::PAWN_STRUCTURE) {
            let ahead = ahead_ranks_mask(is_white, rank_of(sq));
            let mut adj = 0u64;
            if f > 0 {
                adj |= file_mask(f - 1);
            }
            if f < 7 {
                adj |= file_mask(f + 1);
            }
            if enemy_pawns & adj & ahead == 0 {
                struct_mg += 8;
                struct_eg += 14;
            }
        }
    }
    out.pawns = pscore_mg;
    out.pawn_structure = struct_mg;
    out.mg += pscore_mg + struct_mg;
    out.eg += pscore_eg + struct_eg;

    // rooks: open/semi-open files, 7th rank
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
    out.mg += rfile_mg;
    out.eg += rfile_eg;

    // space: reward control of important squares, especially in the centre.
    // Squares are mirrored for black so the score is colour-symmetric.
    // Space matters more in the middlegame (full weight) than the endgame (half weight).
    if (ablate & crate::ablation::SPACE) == 0 {
        let mut space_mg = 0i32;
        let mut space_eg = 0i32;
        let mut add_space = |att: u64| {
            let mut a = att;
            while a != 0 {
                let asq = lsb(a);
                a &= a - 1;
                let w = if is_white {
                    SPACE_WEIGHT[asq as usize]
                } else {
                    SPACE_WEIGHT[(asq ^ 56) as usize]
                };
                space_mg += w;
                space_eg += w / 2;
            }
        };
        // Pawns
        let mut p = pos.pieces[base + PAWN];
        while p != 0 {
            add_space(attack::pawn_attacks_lookup(color, lsb(p)));
            p &= p - 1;
        }
        // Knights
        let mut n = pos.pieces[base + KNIGHT];
        while n != 0 {
            add_space(attack::KNIGHT_ATTACKS[lsb(n) as usize]);
            n &= n - 1;
        }
        // Bishops
        let mut b = pos.pieces[base + BISHOP];
        while b != 0 {
            add_space(attack::bishop_attacks(lsb(b), occ));
            b &= b - 1;
        }
        // Rooks
        let mut r = pos.pieces[base + ROOK];
        while r != 0 {
            add_space(attack::rook_attacks(lsb(r), occ));
            r &= r - 1;
        }
        // Queens
        let mut q = pos.pieces[base + QUEEN];
        while q != 0 {
            add_space(attack::queen_attacks(lsb(q), occ));
            q &= q - 1;
        }
        // King
        // A king on a1 has square index 0; gate on a found-flag, never on the square value
        // (the old `king_sq != 0` sentinel silently dropped the king's space on a1).
        if king_found {
            add_space(attack::KING_ATTACKS[king_sq as usize]);
        }
        out.space = space_mg;
        out.mg += space_mg;
        out.eg += space_eg;
    }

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
        // Every one of our own pieces, used to decide whether an enemy pawn push is blocked.
        let own_pieces = own_occ;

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
                                // An enemy pawn two ranks in front can step forward and then
                                // attack the piece. The push is blocked only by one of our own
                                // pieces standing on the square it would move to.
                                let nr2 = r as i32 + 2 * attack_delta;
                                if (0..8).contains(&nr2) {
                                    let ahead_sq = make_square(nf as u8, nr2 as u8);
                                    let blocked = own_pieces & (1u64 << attack_sq) != 0;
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
        out.mg += outpost_mg;
        out.eg += outpost_eg;
    }

    // bishop pair
    if bishops >= 2 {
        out.bishop_pair = 22;
        out.mg += 22;
        out.eg += 44;
    }

    // King danger & shelter. The registered `king_safety` module (opt-in) adds
    // the pawn-shelter score and the historical attack-unit danger score, for
    // home-rank kings only. The research term `king_danger` (opt-in by explicit
    // name, PREREGISTRATION.md "D1") supersedes the DANGER component with a
    // fixture-independent attacker-weighted model and applies wherever the king
    // stands. With both enabled the shelter score is kept and the danger score
    // comes from `king_danger` only — the two danger models never add up. With
    // both terms off (the shipped default) this block computes exactly the
    // historical `king_safety` breakdown value and contributes nothing to the
    // totals, so the ENGINE-7 identity is untouched.
    let kf = file_of(king_sq) as i32;
    let kr = rank_of(king_sq) as i32;
    let home_rank = if is_white { kr <= 2 } else { kr >= 5 };
    let king_danger_on = crate::ablation::module_active(crate::ablation::KING_DANGER);
    if home_rank {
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
        // enemy attack units near our king (the historical danger model; skipped
        // when the `king_danger` research term supersedes it)
        if !king_danger_on {
            let mut zone = 0u64;
            for df in [-1, 0, 1] {
                for dr in [-1, 0, 1] {
                    let nf = kf + df;
                    let nr = kr + dr;
                    if (0..8).contains(&nf) && (0..8).contains(&nr) {
                        zone |= 1u64 << make_square(nf as u8, nr as u8);
                    }
                }
            }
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
        }
        out.king_safety = kscore;
        if crate::ablation::module_active(crate::ablation::KING_SAFETY) {
            out.mg += kscore;
            out.eg += kscore / 4;
        }
    }
    if king_danger_on {
        let danger = king_danger_cp(pos, them, occ, king_sq, king_found);
        out.king_danger = danger;
        out.mg += danger;
        out.eg += danger / 4;
    }

    out
}

/// Research term `king_danger` (PREREGISTRATION.md "D1"): a fixture-independent,
/// attacker-weighted king-danger score in centipawns (0 or negative).
///
/// Model — every constant is derived from the engine's own material values or
/// from pure geometry; nothing is fitted to test fixtures:
///
/// * zone `Z` = the 3x3 block around our king, clipped to the board;
///   `z = |Z|` (4..9).
/// * attacker weight `w_p = round(PIECE_VALUE_MG[p] / 100)` in pawn units
///   (P=1, N=3, B=3, R=5, Q=9). The king's value constant is 0, so it
///   contributes neither danger nor defense.
/// * geometry `a_p = popcount(attacks(p) & Z)` — the number of DISTINCT zone
///   squares the piece actually attacks on the current occupancy (a blocked
///   slider counts only what it really attacks; a piece attacking three zone
///   squares counts triple).
/// * `attack = Σ w_p·a_p` over enemy pieces and pawns; `defense = Σ w_d·a_d`
///   over our own pieces and pawns. `net = (attack − defense)⁺` — a defused
///   attack scores exactly zero.
/// * danger in centipawns: `−(net²/(4·z) + net/2)`. With `f = net/z` (mean net
///   attack force per zone square, pawn units) this is `−(z/4)(f² + 2f)`: the
///   classical quadratic-concentration shape scaled by the zone size, anchored
///   at exactly 0 for `net = 0` with a first-marginal of ½ cp per pawn-unit of
///   net attack (unit analysis: one pawn-unit of net attack per zone square is
///   worth at least half a centipawn of danger). Both constants are frozen in
///   the preregistration BEFORE any match result.
/// * tapering: full weight in the middlegame total, one quarter in the
///   endgame — the same tapering the registered `king_safety` term applies.
///
/// The term follows the king wherever it stands (no home-rank gate: a king
/// caught in the open is in MORE danger, not less).
fn king_danger_cp(pos: &Position, them: usize, occ: u64, king_sq: Square, king_found: bool) -> i32 {
    if !king_found {
        return 0;
    }
    let kf = file_of(king_sq) as i32;
    let kr = rank_of(king_sq) as i32;
    let mut zone = 0u64;
    for df in [-1, 0, 1] {
        for dr in [-1, 0, 1] {
            let nf = kf + df;
            let nr = kr + dr;
            if (0..8).contains(&nf) && (0..8).contains(&nr) {
                zone |= 1u64 << make_square(nf as u8, nr as u8);
            }
        }
    }
    let z = popcount(zone) as i32;
    if z == 0 {
        return 0;
    }
    // Attacker/defender weight in pawn units, derived from the engine's own
    // material constants (round-half-up of PIECE_VALUE_MG/100).
    let w = |piece: usize| (PIECE_VALUE_MG[piece] + 50) / 100;

    // Distinct attacked zone squares per piece type, weighted.
    let side_units = |color: usize| -> i32 {
        let base = color * 6;
        let mut units = 0i32;
        let mut add = |att: u64, piece: usize| {
            units += w(piece) * popcount(att & zone) as i32;
        };
        let mut bb = pos.pieces[base + PAWN];
        while bb != 0 {
            let sq = lsb(bb);
            bb &= bb - 1;
            add(attack::pawn_attacks_lookup(color, sq), PAWN);
        }
        let mut bb = pos.pieces[base + KNIGHT];
        while bb != 0 {
            let sq = lsb(bb);
            bb &= bb - 1;
            add(attack::KNIGHT_ATTACKS[sq as usize], KNIGHT);
        }
        let mut bb = pos.pieces[base + BISHOP];
        while bb != 0 {
            let sq = lsb(bb);
            bb &= bb - 1;
            add(attack::bishop_attacks(sq, occ), BISHOP);
        }
        let mut bb = pos.pieces[base + ROOK];
        while bb != 0 {
            let sq = lsb(bb);
            bb &= bb - 1;
            add(attack::rook_attacks(sq, occ), ROOK);
        }
        let mut bb = pos.pieces[base + QUEEN];
        while bb != 0 {
            let sq = lsb(bb);
            bb &= bb - 1;
            add(attack::queen_attacks(sq, occ), QUEEN);
        }
        units
    };

    let attack_units = side_units(them);
    let defense_units = side_units(1 - them);
    let net = (attack_units - defense_units).max(0);
    if net == 0 {
        return 0;
    }
    -(net * net / (4 * z) + net / 2)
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
        }
        return true;
    }
    false
}

/// Clamp `total` toward 0 within the ±30cp fortress corridor when the position
/// is a recognized fortress and the feature is enabled. Returns the adjusted
/// score and the applied delta for the breakdown.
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
    let mut phase = 0i32;
    for color in 0..2 {
        for (piece, &pw) in PHASE_WEIGHT.iter().enumerate() {
            phase += pw * popcount(pos.pieces[color * 6 + piece]) as i32;
        }
    }
    phase = phase.min(TOTAL_PHASE);

    let w = eval_color(pos, WHITE, true);
    let b = eval_color(pos, BLACK, false);

    let mg = w.mg - b.mg;
    let eg = w.eg - b.eg;
    let tapered = (mg * phase + eg * (TOTAL_PHASE - phase)) / TOTAL_PHASE;
    // Side-relative score. The tempo bonus belongs to the side to move, so it is added after
    // the sign flip; writing it as a separate statement keeps that explicit and independent of
    // how `+` binds to the `if` expression.
    let relative = if pos.side == WHITE { tapered } else { -tapered };
    // Fortress claim (ROADMAP_DESIGN §2.2) applies to the side-relative score,
    // before tempo: tempo is a real (small) advantage and stays outside the corridor.
    let (fortressed, fortress_delta) = fortress_adjust(pos, relative);
    let total = fortressed + TEMPO;

    EvalBreakdown {
        material: w.material - b.material,
        pst: w.pst - b.pst,
        mobility: w.mobility - b.mobility,
        pawns: w.pawns - b.pawns,
        pawn_structure: w.pawn_structure - b.pawn_structure,
        king_safety: w.king_safety - b.king_safety,
        king_danger: w.king_danger - b.king_danger,
        bishop_pair: w.bishop_pair - b.bishop_pair,
        rook_file: w.rook_file - b.rook_file,
        space: w.space - b.space,
        outpost: w.outpost - b.outpost,
        fortress: fortress_delta,
        tempo: TEMPO,
        mg,
        eg,
        phase,
        total,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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
    #[test]
    fn fortress_recognizes_locked_chains() {
        let _guard = crate::ablation::ModuleTestGuard::enable_all();
        let locked =
            crate::position::Position::from_fen("k7/8/8/8/8/ppp5/PPP5/K7 w - - 0 1").expect("fen");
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

    // ---- research term `king_danger` (PREREGISTRATION.md "D1") --------------------
    // Pinned values for the fixture-independent attacker-weighted model:
    // w_p = round(PIECE_VALUE_MG/100) pawn units (N=3, B=3, R=5, Q=9), geometry =
    // distinct attacked zone squares, danger = −(net²/(4z) + net/2).

    /// The shipped default (no modules) must compute exactly the historical
    /// values: the research term contributes nothing and the registered
    /// `king_safety` breakdown value is unchanged. In this position White's
    /// king safety is −54 shelter − 6 units = −60 and Black's is −54 shelter,
    /// so the white-minus-black breakdown field is −6.
    #[test]
    fn king_danger_default_path_is_historically_unchanged() {
        // Explicit mask 0 (not "no guard"): the override lock serializes this
        // against the module-enabling tests, so a concurrent guard can never
        // leak its mask into the default-path assertions.
        let _guard = crate::ablation::ModuleTestGuard::enable(0);
        let pos =
            crate::position::Position::from_fen("4k3/8/8/8/3r4/8/8/4K3 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.king_danger, 0, "research term off by default");
        assert_eq!(
            b.king_safety, -6,
            "the historical attack-unit value must be computed unchanged"
        );
    }

    #[test]
    fn king_danger_pins_attacker_weighted_geometry() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        // Bare kings: nothing attacks the zone.
        let bare = crate::position::Position::from_fen("4k3/8/8/8/8/8/8/4K3 w - - 0 1").expect("fen");
        assert_eq!(breakdown(&bare).king_danger, 0, "no attackers, no danger");

        // Black rook d5 attacks d2+d1 of the e1 zone (z=6): w=5, a=2 => attack=10,
        // net=10 => −(100/24 + 5) = −9.
        let rook = crate::position::Position::from_fen("4k3/8/8/8/3r4/8/8/4K3 w - - 0 1").expect("fen");
        assert_eq!(breakdown(&rook).king_danger, -9, "rook geometry pin");

        // Black knight d4 attacks exactly e2 of the zone: w=3, a=1 => net=3
        // => −(9/24 + 1) = −1. The old units model counted this the same as a
        // knight attacking two zone squares; the geometry term does not.
        let knight =
            crate::position::Position::from_fen("4k3/8/8/8/3n4/8/8/4K3 w - - 0 1").expect("fen");
        assert_eq!(breakdown(&knight).king_danger, -1, "knight geometry pin");
    }

    /// Defenders subtract at the same (weight × geometry) measure: a bishop
    /// defending exactly one zone square removes 3 of the rook's 10 attack
    /// units => net=7 => −(49/24 + 3) = −5.
    #[test]
    fn king_danger_subtracts_defenders() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let defended =
            crate::position::Position::from_fen("4k3/8/8/8/3r4/8/2B5/4K3 w - - 0 1").expect("fen");
        assert_eq!(breakdown(&defended).king_danger, -5, "defender pin");
    }

    /// No home-rank gate: a king caught in the open is in MORE danger. White
    /// king e4 (z=9) with a black rook on a4 attacking d4+e4: attack=10, net=10
    /// => −(100/36 + 5) = −7. The historical units model scores 0 here (the
    /// king is not on a home rank).
    #[test]
    fn king_danger_follows_a_walking_king() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let walking =
            crate::position::Position::from_fen("4k3/8/8/8/r3K3/8/8/8 w - - 0 1").expect("fen");
        assert_eq!(breakdown(&walking).king_danger, -7, "walking-king pin");
    }

    /// With both terms enabled the research model SUPERSEDES the historical
    /// danger units — the two danger models never add up. Shelter (the
    /// `king_safety` module's other component) is kept. Black's pawn shield
    /// makes the arithmetic visible: old = (−54−6) − (+36) = −96, superseded =
    /// (−54) − (+36) = −90, i.e. exactly the units term (−6) is replaced by the
    /// research danger (−9, recorded separately).
    #[test]
    fn king_danger_supersedes_the_historical_units_model() {
        let rook =
            crate::position::Position::from_fen("4k3/3ppp2/8/8/3r4/8/8/4K3 w - - 0 1").expect("fen");
        {
            let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_SAFETY);
            let b = breakdown(&rook);
            assert_eq!(b.king_safety, -96, "(shelter -54, units -6) minus (shelter +36)");
            assert_eq!(b.king_danger, 0);
        }
        {
            let _guard = crate::ablation::ModuleTestGuard::enable(
                crate::ablation::KING_SAFETY | crate::ablation::KING_DANGER,
            );
            let b = breakdown(&rook);
            assert_eq!(b.king_safety, -90, "shelter only: the units model is superseded");
            assert_eq!(b.king_danger, -9, "the research model supplies the danger");
        }
    }

    /// The term is colour-symmetric: the rank-flipped, colour-swapped mirror
    /// produces exactly the negated danger score and an equal side-relative
    /// total.
    #[test]
    fn king_danger_is_colour_symmetric() {
        let _guard = crate::ablation::ModuleTestGuard::enable(crate::ablation::KING_DANGER);
        let a = crate::position::Position::from_fen("4k3/8/8/8/3r4/8/8/4K3 w - - 0 1").expect("fen");
        let b = crate::position::Position::from_fen("4k3/8/8/8/3R4/8/8/4K3 b - - 0 1").expect("fen");
        let ea = breakdown(&a);
        let eb = breakdown(&b);
        assert_eq!(ea.king_danger, -9);
        assert_eq!(eb.king_danger, 9, "mirror negates the danger score");
        assert_eq!(ea.total, eb.total, "king_danger breaks colour symmetry");
    }
}
