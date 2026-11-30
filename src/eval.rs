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
    pub bishop_pair: i32,
    pub rook_file: i32,
    pub space: i32,
    pub outpost: i32,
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
    if (ablate & crate::ablation::PAWN_STRUCTURE) == 0 {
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
        if (ablate & crate::ablation::PAWN_STRUCTURE) == 0 {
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

    // king safety (midgame only, castled-side kings)
    let kf = file_of(king_sq) as i32;
    let kr = rank_of(king_sq) as i32;
    let home_rank = if is_white { kr <= 2 } else { kr >= 5 };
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
        // enemy attack units near our king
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
        out.king_safety = kscore;
        out.mg += kscore;
        out.eg += kscore / 4;
    }

    out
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
    let total = relative + TEMPO;

    EvalBreakdown {
        material: w.material - b.material,
        pst: w.pst - b.pst,
        mobility: w.mobility - b.mobility,
        pawns: w.pawns - b.pawns,
        pawn_structure: w.pawn_structure - b.pawn_structure,
        king_safety: w.king_safety - b.king_safety,
        bishop_pair: w.bishop_pair - b.bishop_pair,
        rook_file: w.rook_file - b.rook_file,
        space: w.space - b.space,
        outpost: w.outpost - b.outpost,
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

    /// Pawn-structure module (ROADMAP_DESIGN §2.1): an isolated passer is
    /// penalised and a free-path passer is rewarded. White e2 with no other
    /// pawns: isolated -12 mg, doubled 0, free-path +8 mg => struct -4. The
    /// pawn sits on rank 2 (r_idx 1), so the classic passed table adds 0.
    #[test]
    fn pawn_structure_isolated_and_free_path() {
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
        let pos = crate::position::Position::from_fen("k7/8/8/P7/8/8/8/K7 w - - 0 1").expect("fen");
        let b = breakdown(&pos);
        assert_eq!(b.pawn_structure, -4);
        // r_idx 4 => PASSED_MG[3] = 38.
        assert_eq!(b.pawns, 38);
    }

    /// Edge case: a pawnless position contributes exactly zero.
    #[test]
    fn pawn_structure_pawnless_is_zero() {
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
}
