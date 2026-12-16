//! Move generation: pseudo-legal generation + legality filtering via make/unmake.
//!
//! Legality rule: after applying a pseudo-legal move, the mover's king must not be attacked.
//! En passant and castling pass through the same filter, which makes their tricky legality
//! cases correct by construction.

use crate::attack;
use crate::position::Position;
use crate::types::*;
use std::sync::LazyLock;

#[inline]
fn push_pawn_moves(moves: &mut MoveList, _us: usize, from: Square, to: Square, promotion: bool) {
    if promotion {
        for promo in [PROMO_KNIGHT, PROMO_BISHOP, PROMO_ROOK, PROMO_QUEEN] {
            moves.push(Move::with_promo(from, to, promo));
        }
    } else {
        moves.push(Move::new(from, to));
    }
}

/// Generate all pseudo-legal moves (may leave the own king in check).
pub fn generate_pseudo_legal(pos: &Position) -> MoveList {
    let mut moves = MoveList::new();
    let us = pos.side;
    let them = 1 - us;
    let own_occ = pos.occ[us];
    let enemy_occ = pos.occ[them];
    let occ = pos.occ_all;

    // ---------- pawns ----------
    let white = us == WHITE;
    let (push, start_rank, promo_rank): (i32, u8, u8) = if white { (8, 1, 7) } else { (-8, 6, 0) };
    let mut pawns = pos.pieces[us * 6 + PAWN];
    while pawns != 0 {
        let from = lsb(pawns);
        pawns &= pawns - 1;
        let to_i = from as i32 + push;
        if (0..64).contains(&to_i) {
            let to = to_i as Square;
            let promo = rank_of(to) == promo_rank;
            // quiet push
            if occ & (1u64 << to) == 0 {
                push_pawn_moves(&mut moves, us, from, to, promo);
                // double push
                if rank_of(from) == start_rank {
                    let to2 = (from as i32 + 2 * push) as Square;
                    if occ & (1u64 << to2) == 0 {
                        moves.push(Move::new(from, to2));
                    }
                }
            }
        }
        // captures
        let targets = attack::pawn_attacks_lookup(us, from)
            & (enemy_occ
                | if pos.ep >= 0 {
                    1u64 << pos.ep as Square
                } else {
                    0
                });
        let mut t = targets;
        while t != 0 {
            let cap_to = lsb(t);
            t &= t - 1;
            let promo_cap = rank_of(cap_to) == promo_rank;
            push_pawn_moves(&mut moves, us, from, cap_to, promo_cap);
        }
    }

    // ---------- knights ----------
    let mut knights = pos.pieces[us * 6 + KNIGHT];
    while knights != 0 {
        let from = lsb(knights);
        knights &= knights - 1;
        let mut att = attack::KNIGHT_ATTACKS[from as usize] & !own_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }

    // ---------- bishops / rooks / queens ----------
    let mut bishops = pos.pieces[us * 6 + BISHOP];
    while bishops != 0 {
        let from = lsb(bishops);
        bishops &= bishops - 1;
        let mut att = attack::bishop_attacks(from, occ) & !own_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }
    let mut rooks = pos.pieces[us * 6 + ROOK];
    while rooks != 0 {
        let from = lsb(rooks);
        rooks &= rooks - 1;
        let mut att = attack::rook_attacks(from, occ) & !own_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }
    let mut queens = pos.pieces[us * 6 + QUEEN];
    while queens != 0 {
        let from = lsb(queens);
        queens &= queens - 1;
        let mut att = attack::queen_attacks(from, occ) & !own_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }

    // ---------- king ----------
    let mut kings = pos.pieces[us * 6 + KING];
    while kings != 0 {
        let from = lsb(kings);
        kings &= kings - 1;
        let mut att = attack::KING_ATTACKS[from as usize] & !own_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }

    // ---------- castling ----------
    if white {
        if pos.castling & CASTLE_WK != 0
            && pos.pieces[us * 6 + KING] & bb(E1) != 0
            && occ & (bb(F1) | bb(G1)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(H1) != 0
            && !pos.is_attacked(E1, them)
            && !pos.is_attacked(F1, them)
            && !pos.is_attacked(G1, them)
        {
            moves.push(Move::new(E1, G1));
        }
        if pos.castling & CASTLE_WQ != 0
            && pos.pieces[us * 6 + KING] & bb(E1) != 0
            && occ & (bb(D1) | bb(C1) | bb(B1)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(A1) != 0
            && !pos.is_attacked(E1, them)
            && !pos.is_attacked(D1, them)
            && !pos.is_attacked(C1, them)
        {
            moves.push(Move::new(E1, C1));
        }
    } else {
        if pos.castling & CASTLE_BK != 0
            && pos.pieces[us * 6 + KING] & bb(E8) != 0
            && occ & (bb(F8) | bb(G8)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(H8) != 0
            && !pos.is_attacked(E8, them)
            && !pos.is_attacked(F8, them)
            && !pos.is_attacked(G8, them)
        {
            moves.push(Move::new(E8, G8));
        }
        if pos.castling & CASTLE_BQ != 0
            && pos.pieces[us * 6 + KING] & bb(E8) != 0
            && occ & (bb(D8) | bb(C8) | bb(B8)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(A8) != 0
            && !pos.is_attacked(E8, them)
            && !pos.is_attacked(D8, them)
            && !pos.is_attacked(C8, them)
        {
            moves.push(Move::new(E8, C8));
        }
    }

    moves
}

const F1: Square = 5;
const G1: Square = 6;
const D1: Square = 3;
const C1: Square = 2;
const B1: Square = 1;
const F8: Square = 61;
const G8: Square = 62;
const D8: Square = 59;
const C8: Square = 58;
const B8: Square = 57;
const E8: Square = 60;

/// Squares strictly between two squares on one rank, file or diagonal (0 when not aligned).
fn between_mask(a: Square, b: Square) -> u64 {
    // Precomputed 64x64 table (32 KiB static): `pinned_pieces` calls this once per
    // generated node for every enemy slider on line with the king, so the scalar
    // walk (up to six iterations with carry flags) was measurable per-node cost.
    // The table is built once, lazily, by the same scalar walk below, so the
    // mapping is byte-identical to the historical function.
    static BETWEEN: LazyLock<Vec<u64>> = LazyLock::new(|| {
        let mut table = vec![0u64; 64 * 64];
        for a in 0..64u16 {
            for b in 0..64u16 {
                table[(a as usize) * 64 + b as usize] =
                    between_mask_scalar(a as Square, b as Square);
            }
        }
        table
    });
    BETWEEN[(a as usize) * 64 + b as usize]
}

/// The scalar between-walk the table is built from (see `between_mask`).
fn between_mask_scalar(a: Square, b: Square) -> u64 {
    let (af, ar) = ((a & 7) as i32, (a >> 3) as i32);
    let (bf, br) = ((b & 7) as i32, (b >> 3) as i32);
    let (df, dr) = ((bf - af).signum(), (br - ar).signum());
    let (ddf, ddr) = ((bf - af).abs(), (br - ar).abs());
    if !(ddf == 0 || ddr == 0 || ddf == ddr) || (df == 0 && dr == 0) {
        return 0;
    }
    let mut mask = 0u64;
    let (mut f, mut r) = (af + df, ar + dr);
    while (f, r) != (bf, br) {
        mask |= 1u64 << (r * 8 + f);
        f += df;
        r += dr;
    }
    mask
}

/// The pieces of `us` that are pinned to its king by an enemy slider: exactly one piece stands
/// between the king and the slider on that line.
pub fn pinned_pieces(pos: &Position, us: usize, ksq: Square) -> u64 {
    let them = 1 - us;
    let occ = pos.occ_all;
    let own = pos.occ[us];
    let rooks_queens = pos.pieces[them * 6 + ROOK] | pos.pieces[them * 6 + QUEEN];
    let bishops_queens = pos.pieces[them * 6 + BISHOP] | pos.pieces[them * 6 + QUEEN];
    // Candidate snipers: enemy sliders on a line with the king on an otherwise empty board.
    let mut snipers = (attack::rook_attacks(ksq, 0) & rooks_queens)
        | (attack::bishop_attacks(ksq, 0) & bishops_queens);
    let mut pinned = 0u64;
    while snipers != 0 {
        let sq = snipers.trailing_zeros() as Square;
        snipers &= snipers - 1;
        let blockers = between_mask(ksq, sq) & occ;
        if blockers != 0 && blockers & (blockers - 1) == 0 && blockers & own != 0 {
            pinned |= blockers;
        }
    }
    pinned
}

/// Generate legal moves (filters pseudo-legal moves by applying them and testing king safety).
///
/// Fast path: when the king is not in check, a move by a non-king piece that is not pinned and is
/// not an en passant capture cannot expose the king, so it is legal without being made. Every
/// other move (king moves, pinned pieces, en passant, and everything while in check) still gets
/// the make/unmake test, so the result is the same set as filtering every pseudo-legal move.
pub fn generate_legal(pos: &mut Position) -> MoveList {
    let us = pos.side;
    let ksq = pos.king_sq(us);
    let facts = king_check_facts(pos, 1 - us, ksq);
    generate_legal_with_facts(pos, facts)
}

/// [`generate_legal`] with a precomputed [`KingCheckFacts`]. `search` computes the facts once
/// (for its `in_chk` test) and shares them here, eliminating the second enemy-attacker scan that
/// `build_legal` would otherwise repeat. The shared facts describe the same position (nothing
/// mutates `pos` between the check test and this call), so the legal list is identical.
pub(crate) fn generate_legal_with_facts(pos: &mut Position, facts: KingCheckFacts) -> MoveList {
    #[cfg(feature = "profile-search")]
    let _mg0 = std::time::Instant::now();
    // One MoveList, not two: the historical version built a pseudo list and pushed the legal
    // survivors into a second fresh list. The stable in-place compaction below keeps the exact
    // generation order (and therefore the exact move-ordering scores), while dropping the
    // second `MoveList::new()` per call.
    #[cfg(feature = "alloc-probe")]
    let _gl0 = crate::ALLOC_COUNT.load(std::sync::atomic::Ordering::Relaxed);
    let (mut legal, ctx) = build_legal_with_facts(pos, facts);
    let mut j = 0;
    for i in 0..legal.len() {
        let m = legal.move_at(i);
        if keeps_legal(pos, m, &ctx) {
            legal.set_move(j, m);
            j += 1;
        }
    }
    legal.truncate(j);
    #[cfg(feature = "alloc-probe")]
    crate::search::alloc_probe::GEN_LEGAL.fetch_add(
        crate::ALLOC_COUNT
            .load(std::sync::atomic::Ordering::Relaxed)
            .saturating_sub(_gl0),
        std::sync::atomic::Ordering::Relaxed,
    );
    #[cfg(feature = "profile-search")]
    {
        crate::prof::timers::MOVEGEN_CALLS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        crate::prof::timers::MOVEGEN_NS.fetch_add(
            _mg0.elapsed().as_nanos() as u64,
            std::sync::atomic::Ordering::Relaxed,
        );
    }
    legal
}

/// Legality context of one side-to-move position: the facts every candidate test needs.
///
/// `pinned` is the set of own pieces that stand on a single-blocker line between their king and
/// an enemy slider — computed in every case, including check: a move by a pinned piece is legal
/// only along its king↔sniper segment (even when the move also answers the check), and a move by
/// any other non-king piece cannot open a slider line onto the king.
struct LegalCtx {
    us: usize,
    them: usize,
    ksq: Square,
    pinned: u64,
    ep: i8,
    /// While in check by exactly one piece: the squares that resolve the check without moving
    /// the king — the checker itself plus the squares between it and the king. Zero otherwise
    /// (no check, or a double check where only king moves can help).
    check_ray: u64,
    /// In check by two or more pieces: only king moves can be legal.
    double_check: bool,
}

/// Everything about the side to move's king safety that the legality filter needs, computed
/// with ONE enemy-attacker scan of the king square.
///
/// The historical code called `is_attacked` (a full pawn/knight/king/slider probe), then
/// `single_check_ray` and `attacker_set`, each of which ran `attackers_to` — three separate
/// geometries of the same question, two of them magic bitboard lookups of the same square with
/// the same occupancy. `attackers_to` returns exactly the attacker SET, so "is the king
/// attacked" is `set != 0` and "how many checkers" is `popcount(set)`: the three scans collapse
/// into one, with no behavioural change (pinned below by the differential tests and the
/// depth-10 bench value identity).
#[derive(Clone, Copy)]
pub struct KingCheckFacts {
    /// The king is attacked (an empty set is exactly "not in check"; for a missing king the
    /// verdict is `true`, which keeps the historical full-test path).
    pub attacked: bool,
    /// One or more enemy pieces attack the king square.
    pub double_check: bool,
    /// Capture-or-block mask for a SINGLE check; `0` when there is no check or it is double.
    pub check_ray: u64,
}

pub(crate) fn king_check_facts(pos: &Position, them: usize, ksq: Square) -> KingCheckFacts {
    if ksq as usize >= 64 {
        // Missing king: historical behaviour is "treat as in check, test every move".
        return KingCheckFacts {
            attacked: true,
            double_check: false,
            check_ray: 0,
        };
    }
    let checkers = pos.attackers_to(ksq, pos.occ_all, them);
    let n = checkers.count_ones();
    KingCheckFacts {
        attacked: n != 0,
        double_check: n > 1,
        check_ray: if n == 1 {
            let checker = checkers.trailing_zeros() as Square;
            between_mask(ksq, checker) | (1u64 << checker)
        } else {
            0
        },
    }
}

/// Generate the pseudo-legal list and the legality context in one pass.
/// Build the pseudo-legal list and legality context, using a precomputed [`KingCheckFacts`].
/// `search` computes the facts once for
/// its own check test and hands them here, so the position pays ONE enemy-attacker scan instead of
/// two (the historical code probed the king square with `is_attacked` and then `build_legal`
/// recomputed the same attacker set via `king_check_facts`). The facts depend only on the
/// current occupancy and side, which are unchanged between the two calls, so the result is
/// identical to the unshared path.
fn build_legal_with_facts(pos: &Position, facts: KingCheckFacts) -> (MoveList, LegalCtx) {
    let legal = generate_pseudo_legal(pos);
    let us = pos.side;
    let them = 1 - us;
    let ksq = pos.king_sq(us);
    // The real sole-blocker mask in every case (the historical sentinel `u64::MAX` while in
    // check forced a make/unmake test on every evasion candidate): `keeps_legal` now resolves
    // pinned and in-check candidates with exact geometry, so it needs the true mask even in
    // check — a piece pinned by a second slider can answer the check and still be illegal.
    let pinned = pinned_pieces(pos, us, ksq);
    (
        legal,
        LegalCtx {
            us,
            them,
            ksq,
            pinned,
            ep: pos.ep,
            check_ray: facts.check_ray,
            double_check: facts.double_check,
        },
    )
}

/// Does pseudo-legal move `m` leave the mover's king safe? The rule `generate_legal` has always
/// used, factored out so the tactical generator can share it.
///
/// Fast path: a move by a non-king piece that is not pinned and is not an en-passant capture,
/// made while the king is not in check, cannot expose the king — removing the mover from `from`
/// can only open a slider line when the piece is pinned, and the destination square stays occupied
/// (an enemy piece replaced by ours). Everything else takes the real test.
#[inline]
fn keeps_legal(pos: &mut Position, m: Move, ctx: &LegalCtx) -> bool {
    // Single-check evasion prefilter. While exactly one enemy piece checks the king, every legal
    // reply is a king move, a capture of the checker, or a block on a square between the checker
    // and the king — those are the only moves that can leave the king safe, because the checker's
    // line is the only attack that the check consists of and any other move leaves it intact.
    // En passant on the ray is included, which is why the ray test only skips the post-move
    // king-attack test below (the move-specific legality of en passant is still exact there).
    //
    // On-ray candidates in this branch still get exact geometry below (the ray test only skips
    // moves that can never help), and a capture of the checker can
    // never open a line onto the king: the capturing piece was not between the checker and the
    // king (it is not the king, and the king was in check, so no own piece stood on the ray), so
    // removing it from its origin reveals nothing, and its destination is the checker's square,
    // which the moving piece now occupies. Any move whose destination is outside the ray
    // therefore leaves the king in check (or exposes an unpinned piece — which the pinned path
    // already covers), so testing it can only ever return false.
    // The en-passant exception is load-bearing: an ep capture removes the pawn on the square
    // *beside* its destination, so the checker (e.g. a pawn that just double-pushed into
    // checking the king) can leave the board even though `m.to` is outside the ray. The
    // post-move test below then decides it exactly. (Caught by the bench value-identity gate:
    // without this clause 27 nodes changed in the depth-10 bench.)
    let ep_capture = ctx.ep >= 0 && m.to as i8 == ctx.ep;
    if ctx.check_ray != 0 && m.from != ctx.ksq && (ctx.check_ray >> m.to) & 1 == 0 && !ep_capture {
        return false;
    }
    // Double check needs no mask: with two independent attackers, a single capture or block
    // answers at most one of them, so only the king can move. This is the same rule stated from
    // the other side, and it also covers the "in check, mask came out empty" case.
    if ctx.double_check && m.from != ctx.ksq {
        return false;
    }
    // En passant removes a second piece, opening lines (rank or diagonal) that describe no
    // other case here: only the exact post-move test decides it.
    if ep_capture {
        let undo = pos.make_move_untracked(m);
        #[cfg(feature = "profile-search")]
        crate::prof::timers::bump(&crate::prof::timers::MAKE_LEGAL);
        let ok = !pos.is_attacked(pos.king_sq(ctx.us), ctx.them);
        pos.unmake_move(m, &undo);
        return ok;
    }
    // King moves: the destination must not be attacked in the occupancy the move LEAVES — the
    // king vacates `from` and the captured piece at `to` (if any) is gone. The custom-occupancy
    // attacker probe answers exactly the question the post-move `is_attacked` answered, without
    // make/unmake bookkeeping (hash, piece lists, undo).
    if m.from == ctx.ksq {
        // Castling (a two-square king move) also relocates the rook, whose new square can
        // block an attack on the king's destination — an occupancy that cannot be modelled
        // by the single-piece rewrite below. Keep the exact make/unmake test there (castling
        // is rare; the bench value-identity gate caught this exact hole when the rook's
        // blocking was dropped). Every other king move rewrites only the king and whatever
        // it captures, which `attackers_to` sees exactly as the post-move `is_attacked`.
        if (m.to as i32 - m.from as i32).abs() == 2 {
            let undo = pos.make_move_untracked(m);
            #[cfg(feature = "profile-search")]
            crate::prof::timers::bump(&crate::prof::timers::MAKE_LEGAL);
            let ok = !pos.is_attacked(pos.king_sq(ctx.us), ctx.them);
            pos.unmake_move(m, &undo);
            return ok;
        }
        let occ = (pos.occ_all ^ (1u64 << m.from)) & !(1u64 << m.to);
        return pos.attackers_to(m.to, occ, ctx.them) == 0;
    }
    // Pinned piece: legal only along its king↔sniper segment — either toward the king (between
    // the king and its old square) or away past its old square (which includes capturing the
    // pinning slider). Any other destination vacates the segment and exposes the king. Two
    // between-mask probes replace the make/unmake test. (A pinned knight can never satisfy
    // either probe — it always leaves the line.)
    if (ctx.pinned >> m.from) & 1 != 0 {
        let toward = (between_mask(ctx.ksq, m.from) >> m.to) & 1;
        let away = (between_mask(ctx.ksq, m.to) >> m.from) & 1;
        return (toward | away) != 0;
    }
    // Non-king, non-pinned, non-ep: vacating `from` can open no slider line (it would be a sole
    // blocker, i.e. pinned), and while in check the ray/double-check prefilters above already
    // forced the move to resolve the check — including the en-passant exception on the ray.
    true
}

/// True if `side` (to move) has at least one legal move.
///
/// Same fast path as `generate_legal`: a pseudo-legal move by a non-king piece that is not
/// pinned and is not an en passant capture, while the king is not in check, is legal without
/// being made — the first such move answers the question immediately. Every other move gets
/// the make/unmake test. The answer is identical to the unfiltered scan; only the work per
/// move changes. `has_legal_move` runs on quiescence's quiet-mate predicate, the
/// repetition-mate check and every boundary-claim scan, so the saved make/unmake work
/// compounds across the leaf search.
pub fn has_legal_move(pos: &mut Position) -> bool {
    #[cfg(feature = "profile-search")]
    {
        crate::prof::timers::bump(&crate::prof::timers::HLM_CALLS);
        crate::prof::timers::time(&crate::prof::timers::HLM_NS, || has_legal_move_inner(pos))
    }
    #[cfg(not(feature = "profile-search"))]
    {
        has_legal_move_inner(pos)
    }
}

/// [`has_legal_move`] with a precomputed [`KingCheckFacts`]. Quiescence's fast leaf already
/// computes the facts for its `in_chk` test; sharing them here removes the redundant attacker
/// scan that `has_legal_move_inner` would otherwise repeat for the stalemate check. The facts
/// describe the same position (nothing mutates `pos` between the check test and this call), so
/// the existence answer is identical.
pub(crate) fn has_legal_move_with_facts(pos: &mut Position, facts: KingCheckFacts) -> bool {
    #[cfg(feature = "profile-search")]
    {
        crate::prof::timers::bump(&crate::prof::timers::HLM_CALLS);
        crate::prof::timers::time(&crate::prof::timers::HLM_NS, || {
            has_legal_move_inner_with_facts(pos, facts)
        })
    }
    #[cfg(not(feature = "profile-search"))]
    {
        has_legal_move_inner_with_facts(pos, facts)
    }
}

/// One candidate move of [`has_legal_move`], tested with the exact `generate_legal` rule:
/// moves that cannot expose the king are legal without being made, everything else gets the
/// make/unmake king-attack test. The existence answer does not depend on the enumeration
/// order, so the candidates are probed lazily and the probe stops at the first legal move.
#[inline]
fn probe_legal_candidate(pos: &mut Position, m: Move, ctx: &LegalCtx) -> bool {
    keeps_legal(pos, m, ctx)
}

fn has_legal_move_inner(pos: &mut Position) -> bool {
    let us = pos.side;
    let ksq = pos.king_sq(us);
    let facts = king_check_facts(pos, 1 - us, ksq);
    has_legal_move_inner_with_facts(pos, facts)
}

fn has_legal_move_inner_with_facts(pos: &mut Position, facts: KingCheckFacts) -> bool {
    let us = pos.side;
    let them = 1 - us;
    let ksq = pos.king_sq(us);
    let pinned = pinned_pieces(pos, us, ksq);
    let ctx = LegalCtx {
        us,
        them,
        ksq,
        pinned,
        ep: pos.ep,
        check_ray: facts.check_ray,
        double_check: facts.double_check,
    };
    let occ = pos.occ_all;
    let own_occ = pos.occ[us];
    let enemy_occ = pos.occ[them];
    let white = us == WHITE;
    let (push, start_rank, promo_rank): (i32, u8, u8) = if white { (8, 1, 7) } else { (-8, 6, 0) };

    // ---------- pawns (pushes, then captures) ----------
    let mut pawns = pos.pieces[us * 6 + PAWN];
    while pawns != 0 {
        let from = lsb(pawns);
        pawns &= pawns - 1;
        let to_i = from as i32 + push;
        if (0..64).contains(&to_i) {
            let to = to_i as Square;
            if occ & (1u64 << to) == 0 {
                // One promotion representative suffices for the EXISTENCE question: all four
                // promotion variants have identical occupancy before and after the move, so
                // the fast-path predicate and the make/unmake king-attack test return the
                // same verdict for every variant (pinned in `m.from`, tested exhaustively
                // against the full generator by the differential tests below).
                let to2 = if rank_of(from) == start_rank {
                    let t2 = (from as i32 + 2 * push) as Square;
                    if occ & (1u64 << t2) == 0 {
                        Some(t2)
                    } else {
                        None
                    }
                } else {
                    None
                };
                let promo = rank_of(to) == promo_rank;
                let m = if promo {
                    Move::with_promo(from, to, PROMO_QUEEN)
                } else {
                    Move::new(from, to)
                };
                if probe_legal_candidate(pos, m, &ctx) {
                    return true;
                }
                if let Some(to2) = to2 {
                    if probe_legal_candidate(pos, Move::new(from, to2), &ctx) {
                        return true;
                    }
                }
            }
        }
        let targets = attack::pawn_attacks_lookup(us, from)
            & (enemy_occ
                | if pos.ep >= 0 {
                    1u64 << pos.ep as Square
                } else {
                    0
                });
        let mut t = targets;
        while t != 0 {
            let cap_to = lsb(t);
            t &= t - 1;
            let m = if rank_of(cap_to) == promo_rank {
                Move::with_promo(from, cap_to, PROMO_QUEEN)
            } else {
                Move::new(from, cap_to)
            };
            if probe_legal_candidate(pos, m, &ctx) {
                return true;
            }
        }
    }

    // ---------- knights ----------
    let mut knights = pos.pieces[us * 6 + KNIGHT];
    while knights != 0 {
        let from = lsb(knights);
        knights &= knights - 1;
        let mut att = attack::KNIGHT_ATTACKS[from as usize] & !own_occ;
        while att != 0 {
            let m = Move::new(from, lsb(att));
            att &= att - 1;
            if probe_legal_candidate(pos, m, &ctx) {
                return true;
            }
        }
    }

    // ---------- bishops / rooks / queens ----------
    let mut sliders = pos.pieces[us * 6 + BISHOP];
    while sliders != 0 {
        let from = lsb(sliders);
        sliders &= sliders - 1;
        let mut att = attack::bishop_attacks(from, occ) & !own_occ;
        while att != 0 {
            let m = Move::new(from, lsb(att));
            att &= att - 1;
            if probe_legal_candidate(pos, m, &ctx) {
                return true;
            }
        }
    }
    let mut sliders = pos.pieces[us * 6 + ROOK];
    while sliders != 0 {
        let from = lsb(sliders);
        sliders &= sliders - 1;
        let mut att = attack::rook_attacks(from, occ) & !own_occ;
        while att != 0 {
            let m = Move::new(from, lsb(att));
            att &= att - 1;
            if probe_legal_candidate(pos, m, &ctx) {
                return true;
            }
        }
    }
    let mut sliders = pos.pieces[us * 6 + QUEEN];
    while sliders != 0 {
        let from = lsb(sliders);
        sliders &= sliders - 1;
        let mut att = attack::queen_attacks(from, occ) & !own_occ;
        while att != 0 {
            let m = Move::new(from, lsb(att));
            att &= att - 1;
            if probe_legal_candidate(pos, m, &ctx) {
                return true;
            }
        }
    }

    // ---------- king (non-castling) ----------
    let mut kings = pos.pieces[us * 6 + KING];
    while kings != 0 {
        let from = lsb(kings);
        kings &= kings - 1;
        let mut att = attack::KING_ATTACKS[from as usize] & !own_occ;
        while att != 0 {
            let m = Move::new(from, lsb(att));
            att &= att - 1;
            if probe_legal_candidate(pos, m, &ctx) {
                return true;
            }
        }
    }

    // ---------- castling (same preconditions as `generate_pseudo_legal`) ----------
    // The precondition block must precede the probe: `probe_legal_candidate` makes the move
    // (king moves are always in the test group), so it must only run for candidates the
    // full generator would actually have produced.
    if white {
        if pos.castling & CASTLE_WK != 0
            && pos.pieces[us * 6 + KING] & bb(E1) != 0
            && occ & (bb(F1) | bb(G1)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(H1) != 0
            && !pos.is_attacked(E1, them)
            && !pos.is_attacked(F1, them)
            && !pos.is_attacked(G1, them)
            && probe_legal_candidate(pos, Move::new(E1, G1), &ctx)
        {
            return true;
        }
        if pos.castling & CASTLE_WQ != 0
            && pos.pieces[us * 6 + KING] & bb(E1) != 0
            && occ & (bb(D1) | bb(C1) | bb(B1)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(A1) != 0
            && !pos.is_attacked(E1, them)
            && !pos.is_attacked(D1, them)
            && !pos.is_attacked(C1, them)
            && probe_legal_candidate(pos, Move::new(E1, C1), &ctx)
        {
            return true;
        }
    } else {
        if pos.castling & CASTLE_BK != 0
            && pos.pieces[us * 6 + KING] & bb(E8) != 0
            && occ & (bb(F8) | bb(G8)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(H8) != 0
            && !pos.is_attacked(E8, them)
            && !pos.is_attacked(F8, them)
            && !pos.is_attacked(G8, them)
            && probe_legal_candidate(pos, Move::new(E8, G8), &ctx)
        {
            return true;
        }
        if pos.castling & CASTLE_BQ != 0
            && pos.pieces[us * 6 + KING] & bb(E8) != 0
            && occ & (bb(D8) | bb(C8) | bb(B8)) == 0
            && pos.pieces[us * 6 + ROOK] & bb(A8) != 0
            && !pos.is_attacked(E8, them)
            && !pos.is_attacked(D8, them)
            && !pos.is_attacked(C8, them)
            && probe_legal_candidate(pos, Move::new(E8, C8), &ctx)
        {
            return true;
        }
    }
    false
}

/// Perft: count leaf nodes of the legal move tree at `depth`.
///
/// The legality fast path (see `generate_legal`) skips the post-move king-attack test for
/// moves that cannot expose the king; the move itself is still made, because the recursion
/// needs the child position. `perft` is the project's exactness oracle, and these gates are
/// the proof that the fast-path rule reproduces the make/unmake-filtered counts.
pub fn perft(pos: &mut Position, depth: u32) -> u64 {
    if depth == 0 {
        return 1;
    }
    if depth == 1 {
        return generate_legal(pos).len() as u64;
    }
    let pseudo = generate_pseudo_legal(pos);
    let us = pos.side;
    let them = 1 - us;
    let ksq = pos.king_sq(us);
    let check_all = ksq as usize >= 64 || pos.is_attacked(ksq, them);
    let pinned = pinned_pieces(pos, us, ksq);
    let mut nodes = 0u64;
    for &m in pseudo.iter() {
        let needs_test = check_all
            || m.from == ksq
            || (pinned >> m.from) & 1 != 0
            || (pos.ep >= 0 && m.to as i8 == pos.ep);
        let undo = pos.make_move_untracked(m);
        if needs_test {
            if !pos.is_attacked(pos.king_sq(us), them) {
                nodes += perft(pos, depth - 1);
            }
        } else {
            nodes += perft(pos, depth - 1);
        }
        pos.unmake_move(m, &undo);
    }
    nodes
}

/// Divide: perft counts per root move (for debugging).
pub fn perft_divide(pos: &mut Position, depth: u32) -> Vec<(Move, u64)> {
    perft_divide_limited(pos, depth, u64::MAX).divide
}

/// Outcome of a visit-bounded divide (UCI `go perft`).
///
/// When `complete` is true the counts are exact and `nodes == perft(depth)`. When the visit
/// budget ran out, `complete` is false, `visited <= visit_limit`, and every count is a lower
/// bound for the positions actually explored (the in-flight branch returns 0 once the budget
/// is exhausted, and the shortfall is not back-filled).
#[derive(Debug)]
pub struct PerftDivideResult {
    pub divide: Vec<(Move, u64)>,
    pub nodes: u64,
    pub visited: u64,
    pub complete: bool,
}

/// Visit-bounded divide: identical values to [`perft_divide`] whenever the budget is not
/// reached (the budget only adds a counter check per visited node), but it can stop early so
/// an interactive caller can bound pathological positions. `visited` counts the root plus
/// every node the recursion enters; it never exceeds `visit_limit`.
pub fn perft_divide_limited(pos: &mut Position, depth: u32, visit_limit: u64) -> PerftDivideResult {
    let mut state = PerftBudget {
        visited: 0,
        limit: visit_limit,
        complete: true,
    };
    if visit_limit == 0 {
        // No visit is allowed: nothing can be explored (visited stays 0, never above the limit).
        return PerftDivideResult {
            divide: Vec::new(),
            nodes: 0,
            visited: 0,
            complete: false,
        };
    }
    if depth == 0 {
        // `perft 0` is 1 by definition; there are no root moves to divide.
        state.visited = 1;
        return PerftDivideResult {
            divide: Vec::new(),
            nodes: 1,
            visited: state.visited,
            complete: true,
        };
    }
    state.visited = 1; // the root position
    let pseudo = generate_pseudo_legal(pos);
    let us = pos.side;
    let them = 1 - us;
    let ksq = pos.king_sq(us);
    let check_all = ksq as usize >= 64 || pos.is_attacked(ksq, them);
    let pinned = pinned_pieces(pos, us, ksq);
    let mut divide = Vec::with_capacity(pseudo.len());
    let mut nodes = 0u64;
    for &m in pseudo.iter() {
        if !state.complete {
            break;
        }
        let needs_test = check_all
            || m.from == ksq
            || (pinned >> m.from) & 1 != 0
            || (pos.ep >= 0 && m.to as i8 == pos.ep);
        let undo = pos.make_move_untracked(m);
        let legal = if needs_test {
            !pos.is_attacked(pos.king_sq(us), them)
        } else {
            true
        };
        if legal {
            let n = perft_budgeted(pos, depth.saturating_sub(1), &mut state);
            nodes = nodes.saturating_add(n);
            divide.push((m, n));
        }
        pos.unmake_move(m, &undo);
    }
    divide.sort_by_key(|e| e.0);
    PerftDivideResult {
        divide,
        nodes,
        visited: state.visited,
        complete: state.complete,
    }
}

/// Shared budget state for [`perft_budgeted`].
struct PerftBudget {
    visited: u64,
    limit: u64,
    complete: bool,
}

/// [`perft`] with a visit budget: the recursion mirrors `perft` node for node (same fast
/// paths, same legality rule), plus one budget check per entered node. With a budget at
/// least as large as the tree the counts are identical to `perft`.
fn perft_budgeted(pos: &mut Position, depth: u32, state: &mut PerftBudget) -> u64 {
    if state.visited >= state.limit {
        state.complete = false;
        return 0;
    }
    state.visited = state.visited.saturating_add(1);
    if depth == 0 {
        return 1;
    }
    if depth == 1 {
        return generate_legal(pos).len() as u64;
    }
    let pseudo = generate_pseudo_legal(pos);
    let us = pos.side;
    let them = 1 - us;
    let ksq = pos.king_sq(us);
    let check_all = ksq as usize >= 64 || pos.is_attacked(ksq, them);
    let pinned = pinned_pieces(pos, us, ksq);
    let mut nodes = 0u64;
    for &m in pseudo.iter() {
        if !state.complete {
            break;
        }
        let needs_test = check_all
            || m.from == ksq
            || (pinned >> m.from) & 1 != 0
            || (pos.ep >= 0 && m.to as i8 == pos.ep);
        let undo = pos.make_move_untracked(m);
        if needs_test {
            if !pos.is_attacked(pos.king_sq(us), them) {
                nodes = nodes.saturating_add(perft_budgeted(pos, depth - 1, state));
            }
        } else {
            nodes = nodes.saturating_add(perft_budgeted(pos, depth - 1, state));
        }
        pos.unmake_move(m, &undo);
    }
    nodes
}

/// In check?
pub fn in_check(pos: &Position) -> bool {
    let us = pos.side;
    pos.is_attacked(pos.king_sq(us), 1 - us)
}

/// Generate pseudo-legal TACTICAL moves: captures (incl. en passant) and non-capture
/// promotions only. Quiescence needs only these; it never searches quiet pushes or
/// piece development. Order matches `generate_pseudo_legal` (pawns, knights, bishops,
/// rooks, queens, king) so the legality-filtered set is identical to filtering the full
/// pseudo-legal list by `is_capture || promo != NONE`.
pub fn generate_pseudo_tactical(pos: &Position) -> MoveList {
    let mut moves = MoveList::new();
    let us = pos.side;
    let them = 1 - us;
    let _own_occ = pos.occ[us];
    let enemy_occ = pos.occ[them];
    let occ = pos.occ_all;

    // ---------- pawns: captures (incl. ep) + non-capture promotions ----------
    let white = us == WHITE;
    let (push, _start_rank, promo_rank): (i32, u8, u8) = if white { (8, 1, 7) } else { (-8, 6, 0) };
    let mut pawns = pos.pieces[us * 6 + PAWN];
    while pawns != 0 {
        let from = lsb(pawns);
        pawns &= pawns - 1;
        // non-capture promotion (push to promo rank with empty target)
        let to_i = from as i32 + push;
        if (0..64).contains(&to_i) {
            let to = to_i as Square;
            if rank_of(to) == promo_rank && (occ & (1u64 << to)) == 0 {
                for promo in [PROMO_KNIGHT, PROMO_BISHOP, PROMO_ROOK, PROMO_QUEEN] {
                    moves.push(Move::with_promo(from, to, promo));
                }
            }
        }
        // captures (incl. en passant)
        let targets = attack::pawn_attacks_lookup(us, from)
            & (enemy_occ
                | if pos.ep >= 0 {
                    1u64 << pos.ep as Square
                } else {
                    0
                });
        let mut t = targets;
        while t != 0 {
            let cap_to = lsb(t);
            t &= t - 1;
            let promo_cap = rank_of(cap_to) == promo_rank;
            if promo_cap {
                for promo in [PROMO_KNIGHT, PROMO_BISHOP, PROMO_ROOK, PROMO_QUEEN] {
                    moves.push(Move::with_promo(from, cap_to, promo));
                }
            } else {
                moves.push(Move::new(from, cap_to));
            }
        }
    }

    // ---------- knights: captures only ----------
    let mut knights = pos.pieces[us * 6 + KNIGHT];
    while knights != 0 {
        let from = lsb(knights);
        knights &= knights - 1;
        let mut att = attack::KNIGHT_ATTACKS[from as usize] & enemy_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }

    // ---------- bishops / rooks / queens: captures only ----------
    let mut bishops = pos.pieces[us * 6 + BISHOP];
    while bishops != 0 {
        let from = lsb(bishops);
        bishops &= bishops - 1;
        let mut att = attack::bishop_attacks(from, occ) & enemy_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }
    let mut rooks = pos.pieces[us * 6 + ROOK];
    while rooks != 0 {
        let from = lsb(rooks);
        rooks &= rooks - 1;
        let mut att = attack::rook_attacks(from, occ) & enemy_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }
    let mut queens = pos.pieces[us * 6 + QUEEN];
    while queens != 0 {
        let from = lsb(queens);
        queens &= queens - 1;
        let mut att = attack::queen_attacks(from, occ) & enemy_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }

    // ---------- king: captures only ----------
    let mut kings = pos.pieces[us * 6 + KING];
    while kings != 0 {
        let from = lsb(kings);
        kings &= kings - 1;
        let mut att = attack::KING_ATTACKS[from as usize] & enemy_occ;
        while att != 0 {
            moves.push(Move::new(from, lsb(att)));
            att &= att - 1;
        }
    }

    moves
}

/// Generate legal TACTICAL moves: pseudo-legal captures/promotions filtered by king safety.
///
/// Fast path (the same rule `generate_legal` uses, which perft and the differential suite
/// pin): when the king is not in check, a tactical move by a non-king piece that is not
/// pinned and is not an en passant capture cannot expose the king. Removing the mover from
/// `from` can only open a slider line when the piece is pinned, and the destination square
/// stays occupied (enemy piece replaced by ours), so no new line opens there. Every other
/// move (king captures, pinned pieces, en passant, everything while in check) still gets the
/// make/unmake test, so the result is the same set as filtering every pseudo-tactical move.
/// This is quiescence's dominant generator, so the fast path removes most make/unmake work
/// of the leaf search without changing the generated set.
pub fn generate_legal_tactical(pos: &mut Position) -> MoveList {
    let us = pos.side;
    let ksq = pos.king_sq(us);
    let facts = king_check_facts(pos, 1 - us, ksq);
    generate_legal_tactical_with_facts(pos, facts)
}

/// [`generate_legal_tactical`] with a precomputed [`KingCheckFacts`]. Quiescence computes the
/// facts once (for its `in_chk` test) and shares them here, eliminating the second enemy-attacker
/// scan that `build_legal_tactical` would otherwise repeat on the hottest path in the engine.
pub(crate) fn generate_legal_tactical_with_facts(
    pos: &mut Position,
    facts: KingCheckFacts,
) -> MoveList {
    // One MoveList, not two (same stable in-place compaction as `generate_legal`;
    // the historical two-list version is the reference the fast-path tests pin against).
    #[cfg(feature = "alloc-probe")]
    let _gt0 = crate::ALLOC_COUNT.load(std::sync::atomic::Ordering::Relaxed);
    let (mut legal, ctx) = build_legal_tactical_with_facts(pos, facts);
    let mut j = 0;
    for i in 0..legal.len() {
        let m = legal.move_at(i);
        if keeps_legal(pos, m, &ctx) {
            legal.set_move(j, m);
            j += 1;
        }
    }
    legal.truncate(j);
    #[cfg(feature = "alloc-probe")]
    crate::search::alloc_probe::GEN_TACT.fetch_add(
        crate::ALLOC_COUNT
            .load(std::sync::atomic::Ordering::Relaxed)
            .saturating_sub(_gt0),
        std::sync::atomic::Ordering::Relaxed,
    );
    legal
}

/// Build the pseudo-tactical list and legality context, using a precomputed [`KingCheckFacts`]
/// (tactical twin of [`build_legal_with_facts`]).
fn build_legal_tactical_with_facts(pos: &Position, facts: KingCheckFacts) -> (MoveList, LegalCtx) {
    let legal = generate_pseudo_tactical(pos);
    let us = pos.side;
    let them = 1 - us;
    let ksq = pos.king_sq(us);
    let pinned = pinned_pieces(pos, us, ksq);
    (
        legal,
        LegalCtx {
            us,
            them,
            ksq,
            pinned,
            ep: pos.ep,
            check_ray: facts.check_ray,
            double_check: facts.double_check,
        },
    )
}

#[cfg(test)]
mod perft_divide_limited_tests {
    use super::*;

    const KIWIPETE: &str = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1";

    /// An unlimited budget must reproduce `perft` and `perft_divide` exactly — the budget is
    /// an added counter check, never a value change.
    #[test]
    fn unlimited_budget_matches_perft_and_divide() {
        let mut a = Position::from_fen(KIWIPETE).expect("fen");
        let mut b = Position::from_fen(KIWIPETE).expect("fen");
        let mut c = Position::from_fen(KIWIPETE).expect("fen");
        let want_nodes = perft(&mut a, 3);
        let want_divide = perft_divide(&mut b, 3);
        let got = perft_divide_limited(&mut c, 3, u64::MAX);
        assert!(got.complete, "an unlimited budget must not report partial");
        assert_eq!(got.nodes, want_nodes, "unlimited nodes must equal perft(3)");
        assert_eq!(
            got.divide, want_divide,
            "unlimited divide must be identical"
        );
        assert_eq!(
            got.divide.iter().map(|(_, n)| n).sum::<u64>(),
            got.nodes,
            "divide counts must sum to the total"
        );
    }

    /// A budget smaller than the tree stops exactly at the limit and reports partial; the
    /// partial total can never exceed the exact one.
    #[test]
    fn small_budget_stops_at_the_limit_and_stays_below_the_exact_total() {
        let mut exact = Position::from_fen(KIWIPETE).expect("fen");
        let want_nodes = perft(&mut exact, 3);
        let mut pos = Position::from_fen(KIWIPETE).expect("fen");
        let got = perft_divide_limited(&mut pos, 3, 64);
        assert!(!got.complete, "budget 64 cannot cover perft(3)");
        assert_eq!(
            got.visited, 64,
            "the budget is consumed exactly, never exceeded"
        );
        assert!(
            got.nodes < want_nodes,
            "a partial total must be below the exact total ({} vs {want_nodes})",
            got.nodes
        );
        assert!(
            got.divide.iter().map(|(_, n)| n).sum::<u64>() == got.nodes,
            "partial divide counts must still sum to the partial total"
        );
    }

    /// `perft 0` is 1 by definition and has no root moves to divide.
    #[test]
    fn depth_zero_is_one_with_an_empty_divide() {
        let mut pos = Position::startpos();
        let got = perft_divide_limited(&mut pos, 0, u64::MAX);
        assert!(got.complete);
        assert_eq!(got.nodes, 1);
        assert_eq!(got.visited, 1);
        assert!(got.divide.is_empty());
    }

    /// A zero budget explores nothing and never reports `visited` above the limit.
    #[test]
    fn zero_budget_explores_nothing() {
        let mut pos = Position::startpos();
        let got = perft_divide_limited(&mut pos, 5, 0);
        assert!(!got.complete);
        assert_eq!(got.visited, 0);
        assert_eq!(got.nodes, 0);
        assert!(got.divide.is_empty());
    }
}

#[cfg(test)]
mod legal_fast_path_tests {
    use super::*;

    /// Reference legal set: every pseudo-legal move, filtered by make/unmake. This is the rule the
    /// fast path in `generate_legal` must reproduce exactly.
    fn reference_legal(pos: &mut Position) -> Vec<Move> {
        let us = pos.side;
        let mut out = Vec::new();
        for &m in generate_pseudo_legal(pos).iter() {
            let undo = pos.make_move(m);
            if !pos.is_attacked(pos.king_sq(us), 1 - us) {
                out.push(m);
            }
            pos.unmake_move(m, &undo);
        }
        out
    }

    fn assert_fast_equals_reference(fen: &str) {
        let mut pos = Position::from_fen(fen).expect("valid fen");
        let mut want = reference_legal(&mut pos);
        let mut got: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
        want.sort();
        got.sort();
        assert_eq!(
            got, want,
            "fast legal set differs from make/unmake reference for {fen}"
        );
        // The position itself must be left exactly as it was.
        assert_eq!(pos.to_fen(), Position::from_fen(fen).unwrap().to_fen());
    }

    /// The shared-facts path (`generate_legal_with_facts`) must produce the exact same legal
    /// list as the standalone `generate_legal`, because `search` computes the king-check facts
    /// once and hands them to the generator. The facts are position-only (occupancy + side), so
    /// sharing them cannot change which moves are legal. Pinned across tricky positions.
    #[test]
    fn shared_facts_legal_equals_standalone_legal() {
        let fens = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "4r1k1/8/8/8/4N3/8/8/4K2R w - - 0 1",
            "7k/8/8/b7/1B6/2K5/8/8 w - - 0 1",
            "4k3/8/8/3q4/8/8/3B4/4K3 w - - 0 1",
            "8/8/8/KpP4r/8/8/8/7k w - b6 0 1",
            "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
            "3r3k/8/8/8/8/8/3P4/3K4 w - - 0 1",
            "1r4k1/P7/8/8/8/8/8/K6r w - - 0 1",
            "4k3/8/8/8/1b6/8/3R4/4K3 w - - 0 1",
            "4k3/8/8/8/8/5n2/8/4K2r w - - 0 1",
            "r3k2r/8/8/8/8/5q2/8/R3K2R w KQkq - 0 1",
            "k3r3/8/8/2b5/8/8/3N4/K2R3r w - - 0 1",
        ];
        for fen in fens {
            let mut standalone = Position::from_fen(fen).expect("valid fen");
            let mut shared = Position::from_fen(fen).expect("valid fen");

            // Standalone path: computes its own facts internally.
            let want: Vec<Move> = generate_legal(&mut standalone).iter().copied().collect();
            // Shared-facts path: precompute facts, then generate with them.
            let facts = king_check_facts(&shared, 1 - shared.side, shared.king_sq(shared.side));
            let got: Vec<Move> = generate_legal_with_facts(&mut shared, facts)
                .iter()
                .copied()
                .collect();

            assert_eq!(got, want, "shared-facts legal list differs for {fen}");
            assert_eq!(
                standalone.to_fen(),
                shared.to_fen(),
                "position mutated for {fen}"
            );

            // Same value-identity guarantee for the tactical generator (the quiescence hot path).
            let mut standalone = Position::from_fen(fen).expect("valid fen");
            let mut shared = Position::from_fen(fen).expect("valid fen");
            let want_tac: Vec<Move> = generate_legal_tactical(&mut standalone)
                .iter()
                .copied()
                .collect();
            let facts_tac = king_check_facts(&shared, 1 - shared.side, shared.king_sq(shared.side));
            let got_tac: Vec<Move> = generate_legal_tactical_with_facts(&mut shared, facts_tac)
                .iter()
                .copied()
                .collect();
            assert_eq!(
                got_tac, want_tac,
                "shared-facts tactical list differs for {fen}"
            );
            assert_eq!(
                standalone.to_fen(),
                shared.to_fen(),
                "position mutated (tactical) for {fen}"
            );
        }
    }

    /// Tricky positions: pins along files, ranks and diagonals, pins whose pinned piece may slide
    /// along the pin line, en passant with a horizontal discovered check, double check, promotions
    /// under a pin, and castling through attacks.
    #[test]
    fn fast_legal_set_matches_make_unmake_reference() {
        let fens = [
            // Startpos and Kiwipete (movegen gate positions).
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            // Knight pinned on the e-file by Re8: a pinned knight has no legal move.
            "4r1k1/8/8/8/4N3/8/8/4K2R w - - 0 1",
            // Bishop pin on the a5-c3 diagonal: the pinned bishop b4 may capture the pinner a5.
            "7k/8/8/b7/1B6/2K5/8/8 w - - 0 1",
            "4k3/8/8/3q4/8/8/3B4/4K3 w - - 0 1",
            // Horizontal en passant that would expose the king along the rank (illegal).
            "8/8/8/KpP4r/8/8/8/7k w - b6 0 1",
            // En passant that is legal (no discovered check).
            "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
            // Pawn pinned on the d-file: pushes along the pin are legal, captures off it are not.
            "3r3k/8/8/8/8/8/3P4/3K4 w - - 0 1",
            // Promotions and captures with a pinned pawn.
            "1r4k1/P7/8/8/8/8/8/K6r w - - 0 1",
            // In check: only evasions survive; a pinned-looking piece cannot block illegally.
            "4k3/8/8/8/1b6/8/3R4/4K3 w - - 0 1",
            // Double check: only king moves.
            "4k3/8/8/8/8/5n2/8/4K2r w - - 0 1",
            // Castling through an attacked square and out of check.
            "r3k2r/8/8/8/8/5q2/8/R3K2R w KQkq - 0 1",
            // Two sliders, one pinned piece between them on different lines.
            "k3r3/8/8/2b5/8/8/3N4/K2R3r w - - 0 1",
        ];
        for fen in fens {
            assert_fast_equals_reference(fen);
        }
    }

    /// The pinned-piece mask names exactly the piece pinned on the e-file.
    #[test]
    fn pinned_mask_marks_only_the_pinned_piece() {
        let pos = Position::from_fen("4r1k1/8/8/8/4N3/8/8/4K2R w - - 0 1").expect("fen");
        let ksq = pos.king_sq(WHITE);
        let knight = 1u64 << 28; // e4
        assert_eq!(pinned_pieces(&pos, WHITE, ksq), knight);
    }

    /// Squares strictly between aligned squares, and nothing for unaligned pairs.
    #[test]
    fn between_mask_is_strict_and_aligned_only() {
        assert_eq!(between_mask(0, 7), 0b0111_1110); // a1..h1 interior
        assert_eq!(between_mask(0, 56), 0x0001_0101_0101_0100); // a1..a8 interior
        assert_eq!(between_mask(0, 9), 0); // a1 b2 adjacent diagonal: nothing between
        assert_eq!(between_mask(0, 10), 0); // a1 to c2 is not a line
    }

    /// The precomputed table must equal the scalar walk for every ordered pair of
    /// squares — exhaustive over 64x64, so the fast lookup cannot drift from the
    /// historical function it replaced.
    #[test]
    fn between_table_matches_scalar_exhaustively() {
        for a in 0..64u16 {
            for b in 0..64u16 {
                assert_eq!(
                    between_mask(a as Square, b as Square),
                    between_mask_scalar(a as Square, b as Square),
                    "table mismatch at ({a},{b})"
                );
            }
        }
    }

    /// Single-check evasions, verified against python-chess (`chess==1.11.2`) before being
    /// pinned here. The list is the ground truth in the assertion messages.
    ///
    /// The first entry is the regression for the evasion prefilter in `keeps_legal`: the en
    /// passant capture `f5g6` is legal although g6 is **not** on the checker's ray, because the ep
    /// capture removes the checking pawn on g5. Without the `ep_capture` exception the prefilter
    /// drops it (and the depth-10 bench node count changes).
    #[test]
    fn single_check_evasions_match_python_chess() {
        let cases: [(&str, &[&str]); 6] = [
            // f5g6 resolves the check because the checking pawn on g5 leaves the board, although
            // the destination g6 is not on the checker's ray (the checker itself is). The king
            // must not be able to take g5 directly (f4 attacks g5), so g4 takes it first.
            (
                "4k3/8/8/5Pp1/5K2/8/8/8 w - g6 0 1",
                &[
                    "f4e3", "f4e4", "f4e5", "f4f3", "f4g3", "f4g4", "f4g5", "f5g6",
                ],
            ),
            // A pawn check from d4: some ep target is set, but the only ep capture (e4xd3) takes
            // the wrong pawn, so it does not resolve the check and only king moves are legal.
            (
                "4k3/8/8/8/3pP3/4K3/8/8 w - d3 0 1",
                &["e3d2", "e3d3", "e3d4", "e3e2", "e3f2", "e3f3", "e3f4"],
            ),
            // Bishop check on e1's diagonal: block on f2 (the only square between) or move.
            (
                "4k3/8/8/8/8/b7/8/4K3 w - - 0 1",
                &["e1d1", "e1d2", "e1e2", "e1f1", "e1f2"],
            ),
            // Knight check: no block, no capture, so every reply is a king move.
            ("8/8/8/1b6/8/8/2k5/4K3 w - - 0 1", &["e1f2"]),
            // Rook check from e5: block on e2 (the only square between) or move the king.
            (
                "4k3/8/8/4r3/8/8/3R4/4K3 w - - 0 1",
                &["d2e2", "e1d1", "e1f1", "e1f2"],
            ),
            // Double check (knight on d3 and rook on a1, both hitting e1's area): only king moves
            // survive -- the classic "double check, the king must move".
            ("4k3/8/8/8/8/3n4/8/r3K3 w - - 0 1", &["e1d2", "e1e2"]),
        ];
        for (fen, want) in cases {
            // `4k3/8/8/8/3pP3/4K3/8/8 w - d3 0 1` carries ep metadata the FEN parser rejects (the
            // d3 ep square does not belong to a legal double push in this position), so that one
            // case is built from a legal base position and then given the ep square.
            let mut pos = if fen.contains("w - d3 0 1") {
                let mut p =
                    Position::from_fen("4k3/8/8/8/3pP3/4K3/8/8 w - - 0 1").expect("base fen");
                p.ep = make_square(3, 2) as i8;
                p
            } else {
                Position::from_fen(fen).expect("valid fen")
            };
            let mut got: Vec<String> = generate_legal(&mut pos)
                .iter()
                .map(|m| m.to_uci())
                .collect();
            got.sort();
            let mut want: Vec<String> = want.iter().map(|s| s.to_string()).collect();
            want.sort();
            assert_eq!(got, want, "legal set mismatch for {fen}");
            // The prefilter must agree with the make/unmake reference for the same position too.
            let mut reference_pos = pos.clone();
            let mut want_ref = reference_legal(&mut reference_pos);
            let mut got_ref: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
            want_ref.sort();
            got_ref.sort();
            assert_eq!(got_ref, want_ref, "reference mismatch for {fen}");
        }
    }

    /// The evasion prefilter is a *prefilter*, so it must never change the generated set: compare
    /// `generate_legal` against the make/unmake reference over seeded random walks that pass
    /// through many checks, including en passant available while in check.
    #[test]
    fn evasion_prefilter_matches_reference_on_random_walks() {
        let mut seed: u64 = 0x0DEADBEEFCAFEF00;
        let mut rng = || {
            seed = seed
                .wrapping_mul(6364136223846793005)
                .wrapping_add(1442695040888963407);
            (seed >> 33) as u32
        };
        let bases = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
        ];
        for fen in bases {
            for _ in 0..40 {
                let mut pos = Position::from_fen(fen).expect("fen");
                for _ in 0..(rng() % 40) {
                    let legal = generate_legal(&mut pos);
                    if legal.is_empty() {
                        break;
                    }
                    let m = legal.move_at(rng() as usize % legal.len());
                    pos.make_move(m);
                }
                assert_fast_equals_reference(&pos.to_fen());
            }
        }
    }

    /// Reference tactical set: every pseudo-tactical move, filtered by make/unmake. This is the
    /// rule the fast path in `generate_legal_tactical` must reproduce exactly.
    fn reference_legal_tactical(pos: &mut Position) -> Vec<Move> {
        let us = pos.side;
        let mut out = Vec::new();
        for &m in generate_pseudo_tactical(pos).iter() {
            let undo = pos.make_move(m);
            if !pos.is_attacked(pos.king_sq(us), 1 - us) {
                out.push(m);
            }
            pos.unmake_move(m, &undo);
        }
        out
    }

    /// Reference has-legal-move: the make/unmake scan over every pseudo-legal move.
    fn reference_has_legal_move(pos: &mut Position) -> bool {
        let us = pos.side;
        for &m in generate_pseudo_legal(pos).iter() {
            let undo = pos.make_move(m);
            let ok = !pos.is_attacked(pos.king_sq(us), 1 - us);
            pos.unmake_move(m, &undo);
            if ok {
                return true;
            }
        }
        false
    }

    fn assert_tactical_fast_equals_reference(fen: &str) {
        let mut pos = Position::from_fen(fen).expect("valid fen");
        let mut want = reference_legal_tactical(&mut pos);
        let mut got: Vec<Move> = generate_legal_tactical(&mut pos).iter().copied().collect();
        want.sort();
        got.sort();
        assert_eq!(
            got, want,
            "fast tactical set differs from make/unmake reference for {fen}"
        );
        // The position itself must be left exactly as it was.
        assert_eq!(pos.to_fen(), Position::from_fen(fen).unwrap().to_fen());
    }

    /// The tactical fast path must reproduce the make/unmake-filtered capture/promotion set on
    /// the same tricky family as `fast_legal_set_matches_make_unmake_reference`: pins that
    /// make captures illegal, en passant with a discovered check, king captures under check,
    /// and positions where a capture destination hosts a piece that shields the king (the
    /// destination stays occupied, so the capture is legal — this is what the fast path must
    /// not get wrong).
    #[test]
    fn fast_tactical_set_matches_make_unmake_reference() {
        let fens = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            // Knight pinned on the e-file by Re8: capturing the queen on d6 is pseudo-legal
            // but the pin makes it illegal — only the tested branch sees the move.
            "4r1k1/8/3q4/8/4N3/8/8/4K2R w - - 0 1",
            // Bishop pinned on the a5-c3 diagonal: capturing the pinner (Bxa5) is legal.
            "q6k/8/8/b7/1B6/2K5/8/8 w - - 0 1",
            // Horizontal en passant that would expose the king along the rank (illegal).
            "8/8/8/KpP4r/8/8/8/7k w - b6 0 1",
            // En passant that is legal.
            "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
            // Pawn pinned on the d-file: both diagonal captures exist and both are illegal.
            "3r3k/8/8/8/8/2p1p3/3P4/3K4 w - - 0 1",
            // Promotions and captures with a pinned pawn: the a8 push promotion is legal (it
            // moves along the pin line), the axb8 capture promotion is not.
            "1r4k1/P7/8/8/8/8/8/K6r w - - 0 1",
            // In check: the knight capture on d5 is pseudo-legal but does not resolve the
            // e-file check, so it must be filtered out.
            "4q2k/8/8/3p4/8/2N5/8/4K3 w - - 0 1",
            // King captures: Kxc2 is pseudo-legal but the bishop defends c2, so the king-capture
            // branch (always tested) must reject it; the tactical set is empty.
            "8/8/8/8/k7/1b6/2r5/4K3 w - - 0 1",
            // A capture whose destination square shields the king: the black rook on b1 stands
            // between the black queen on a1 and the white king, and after Rxb1 the square stays
            // occupied, so the capture is legal — and the fast path takes it without a test.
            "7k/8/8/8/8/8/8/qr2K3 w - - 0 1",
        ];
        for fen in fens {
            assert_tactical_fast_equals_reference(fen);
        }
    }

    /// Deterministic random-walk differential: from many randomized games, at every position
    /// compare the fast generators and `has_legal_move` against their make/unmake references.
    /// This walks the fast path over pins, checks, en passant and promotions far beyond what a
    /// hand-picked FEN list can reach, deterministically (fixed LCG seed, no external crates).
    #[test]
    fn random_walk_fast_paths_match_make_unmake_references() {
        let mut state: u64 = 0x0B0B_C0DE_1234_5678;
        let mut next = move || {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            state
        };
        for game in 0..24u32 {
            let mut pos = Position::startpos();
            for step in 0..120u32 {
                // Differential assertions at every node of every game.
                {
                    let mut want = reference_legal_tactical(&mut pos);
                    let mut got: Vec<Move> =
                        generate_legal_tactical(&mut pos).iter().copied().collect();
                    want.sort();
                    got.sort();
                    assert_eq!(
                        got,
                        want,
                        "game {game} step {step} fen {}: tactical set mismatch",
                        pos.to_fen()
                    );
                    let has = has_legal_move(&mut pos);
                    let want_has = reference_has_legal_move(&mut pos);
                    assert_eq!(
                        has,
                        want_has,
                        "game {game} step {step} fen {}: has_legal_move mismatch",
                        pos.to_fen()
                    );
                }
                let mut legal: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
                legal.sort();
                if legal.is_empty() || pos.halfmove >= 100 || pos.is_fifty_move() {
                    break;
                }
                let m = legal[(next() as usize) % legal.len()];
                let undo = pos.make_move(m);
                let _ = undo;
            }
        }
    }

    /// Targeted `has_legal_move` polarity: a stalemate answers false, a mate answers false, a
    /// free quiet move answers true via the fast path (no make/unmake needed), and a position
    /// whose only legal reply needs the tested path answers true.
    #[test]
    fn has_legal_move_fast_path_polarity() {
        let mut pos = Position::from_fen("7k/5Q2/8/8/8/8/8/K7 b - - 0 1").expect("fen"); // stalemate
        assert!(!has_legal_move(&mut pos));
        assert!(!reference_has_legal_move(&mut pos));
        let mut pos = Position::from_fen("6k1/6Q1/6K1/8/8/8/8/8 b - - 0 1").expect("fen"); // mate
        assert!(!has_legal_move(&mut pos));
        assert!(!reference_has_legal_move(&mut pos));
        let mut pos = Position::from_fen("4k3/8/8/8/8/8/8/4K2R w - - 0 1").expect("fen");
        assert!(has_legal_move(&mut pos)); // Rh1 move: legal without make/unmake
        let mut pos = Position::from_fen("7k/8/8/8/8/8/1q6/K7 w - - 0 1").expect("fen");
        // In check; the only legal reply is Kxc2 — a king capture, which always takes the
        // tested path — and it exists.
        assert!(has_legal_move(&mut pos));
        assert!(reference_has_legal_move(&mut pos));
    }

    /// Lazy-path polarity: a position whose ONLY legal move is a promotion (so the lazy
    /// probe must accept the single promotion representative; the white king is boxed by
    /// the defended rook and the bishop, and the pawn's a8 push is the a7 pawn's push).
    #[test]
    fn has_legal_move_promotion_only_and_castling_only() {
        // White Ka1, Pa7; black Rb2 (covers a2, b1; defended by Bc1), Bc1 (defends b2).
        // King a1: a2 attacked, b2 occupied+defended, b1 attacked. Pawn a7: a8=Q/N/B/R all
        // legal. The legal set is exactly the four promotion variants.
        let mut pos = Position::from_fen("7k/P7/8/8/8/8/1r6/K1b5 w - - 0 1").expect("fen");
        assert!(reference_has_legal_move(&mut pos));
        assert!(has_legal_move(&mut pos));
        // The reference set must be exactly the promotion (existence equivalence for the
        // representative): every legal move is a pawn promotion.
        let legal: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
        assert!(
            legal
                .iter()
                .all(|m| m.from == 48 && m.to == A8 && m.promo != PROMO_NONE),
            "expected promotion-only legal set, got {legal:?}"
        );
        assert!(!legal.is_empty());
        // A castling position: the lazy probe must reach the castling preconditions and the
        // make/unmake probe must agree with the reference that a legal move exists.
        let mut pos = Position::from_fen("7k/8/8/3b4/8/8/5PPP/4K2R w K - 0 1").expect("fen");
        let legal: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
        assert!(
            legal.iter().any(|m| m.from == E1 && m.to == 6),
            "castling must be legal here: {legal:?}"
        );
        assert!(has_legal_move(&mut pos));
        assert!(reference_has_legal_move(&mut pos));
    }

    /// The lazy probe must reach the CAPTURE-promotion branch: the only legal moves here
    /// are the four b7xa8 promotion captures (the king is checked along the a-file by the
    /// rook on a8; the push b7-b8 does not parry the check and every king move is covered),
    /// so a probe that stops at the first push-promotion or king move would wrongly... here
    /// it would find no move at all and report checkmate. Fixture and finding: CodeRabbit
    /// review of this PR (the earlier fixture `1n4k1/.../K6R` also allowed the quiet push
    /// a7-a8, so the probe accepted before ever testing a capture promotion).
    #[test]
    fn has_legal_move_capture_promotion_only() {
        // White Ka1, Pb7; black Ra8 (checking along the a-file), Rb2, Bc1, Kh8.
        // The legal set is exactly bxa8=Q/R/B/N (verified against python-chess 1.11.2).
        let mut pos = Position::from_fen("r6k/1P6/8/8/8/8/1r6/K1b5 w - - 0 1").expect("fen");
        let legal: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
        assert!(
            !legal.is_empty()
                && legal
                    .iter()
                    .all(|m| m.from == 49 && m.to == A8 && m.promo != PROMO_NONE),
            "capture promotion must be the only escape here: {legal:?}"
        );
        assert!(has_legal_move(&mut pos));
        assert!(reference_has_legal_move(&mut pos));
    }

    /// The evasion prefilter inside `keeps_legal` is shared by `generate_legal`,
    /// `generate_legal_tactical` and `has_legal_move`. These two positions are the reason its
    /// en-passant exception is load-bearing for the *existence* question too: the ep capture is
    /// the ONLY legal move, and its destination is off the check ray, so a prefilter without the
    /// exception makes `has_legal_move` answer false in a position where the engine must move
    /// (it would read as mate/stalemate to the search).
    ///
    /// Legal sets verified with python-chess 1.11.2 before being pinned.
    #[test]
    fn has_legal_move_sees_the_only_evasion_is_en_passant() {
        for fen in [
            "7k/8/8/3q1Pp1/5K2/8/8/6q1 w - g6 0 1",
            "7k/8/4q3/5Pp1/5K2/8/b5q1/8 w - g6 0 1",
        ] {
            let mut pos = Position::from_fen(fen).expect("fen");
            let legal: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
            let f5 = make_square(5, 4);
            let g6 = make_square(6, 5);
            assert_eq!(legal, vec![Move::new(f5, g6)], "{fen}: expected f5g6 only");
            assert!(
                has_legal_move(&mut pos),
                "{fen}: has_legal_move must see f5g6"
            );
            assert!(
                reference_has_legal_move(&mut pos),
                "{fen}: reference disagrees"
            );
            // The tactical generator holds the same filter, and an ep capture is a capture, so
            // it must survive that filter as well.
            let tactical: Vec<Move> = generate_legal_tactical(&mut pos).iter().copied().collect();
            assert_eq!(tactical, vec![Move::new(f5, g6)], "{fen}: tactical set");
        }
    }

    /// Double check: two independent attackers, so nothing but the king can move. The prefilter
    /// rejects every non-king candidate on that fact alone.
    ///
    /// Legal sets verified with python-chess 1.11.2.
    #[test]
    fn double_check_prefilter_matches_reference() {
        let e1 = make_square(4, 0);
        let d2 = make_square(3, 1);
        let e2 = make_square(4, 1);
        let cases: [(&str, &[(Square, Square)]); 2] = [
            // Knight on d3 and rook on a1 both hit the e1 area.
            ("4k3/8/8/8/8/3n4/8/r3K3 w - - 0 1", &[(e1, d2), (e1, e2)]),
            // Queen on f2 and rook on h1: check from f2 turns the king's own d1/f1 escape into
            // a capture of a defended queen, so f1 falls to the queen's attack on f2-f1.
            (
                "4k3/8/8/8/8/8/5q2/4K2r w - - 0 1",
                &[(e1, make_square(5, 1))],
            ),
        ];
        for (fen, want) in cases {
            let mut pos = Position::from_fen(fen).expect("fen");
            let mut got: Vec<(Square, Square)> = generate_legal(&mut pos)
                .iter()
                .map(|m| (m.from, m.to))
                .collect();
            got.sort();
            let mut want: Vec<(Square, Square)> = want.to_vec();
            want.sort();
            assert_eq!(got, want, "{fen}: legal set");
            assert_eq!(want.iter().map(|(f, _)| *f).min(), Some(e1));
            assert!(
                got.iter().all(|(from, _)| *from == e1),
                "{fen}: a non-king move survived a double check"
            );
            let mut tactical: Vec<(Square, Square)> = generate_legal_tactical(&mut pos)
                .iter()
                .map(|m| (m.from, m.to))
                .collect();
            tactical.sort();
            // The tactical generator emits captures and queen promotions only, so a quiet king
            // flight legitimately does not appear; what matters is that it can never emit a
            // non-king move here.
            assert!(
                tactical.iter().all(|(from, _)| *from == e1),
                "{fen}: tactical generator emitted a non-king move in double check: {tactical:?}"
            );
            assert!(has_legal_move(&mut pos), "{fen}: has_legal_move");
            assert!(reference_has_legal_move(&mut pos), "{fen}: reference");
        }
    }
}

#[cfg(test)]
mod divergence_repro_tests {
    use super::*;

    fn reference_legal(pos: &mut Position) -> Vec<Move> {
        let us = pos.side;
        let mut out = Vec::new();
        for &m in generate_pseudo_legal(pos).iter() {
            let undo = pos.make_move(m);
            if !pos.is_attacked(pos.king_sq(us), 1 - us) {
                out.push(m);
            }
            pos.unmake_move(m, &undo);
        }
        out
    }

    fn reference_tactical(pos: &mut Position) -> Vec<Move> {
        let us = pos.side;
        let mut out = Vec::new();
        for &m in generate_pseudo_tactical(pos).iter() {
            let undo = pos.make_move(m);
            if !pos.is_attacked(pos.king_sq(us), 1 - us) {
                out.push(m);
            }
            pos.unmake_move(m, &undo);
        }
        out
    }

    #[test]
    fn leaf_fens_match_make_unmake_reference_exactly() {
        let fens = [
            "rnb1kb1r/pppp1ppp/6qn/4N3/3P4/8/PPP1PPPP/RN1QKB1R w KQkq - 0 5",
            "rnb1kbnr/pppp1p1p/6qp/4N3/3P4/8/PPP1PPPP/RN1QKB1R w KQkq - 0 5",
            "rnb1kbnr/pppp1ppp/7B/4N3/3P2q1/8/PPP1PPPP/RN1QKB1R w KQkq - 1 5",
        ];
        for fen in fens {
            let mut pos = Position::from_fen(fen).expect("fen");
            let want = reference_legal(&mut pos);
            let got: Vec<Move> = generate_legal(&mut pos).iter().copied().collect();
            let want_s: Vec<u16> = {
                let mut v = want.iter().map(|m| m.to_u16()).collect::<Vec<_>>();
                v.sort();
                v
            };
            let got_s: Vec<u16> = {
                let mut v = got.iter().map(|m| m.to_u16()).collect::<Vec<_>>();
                v.sort();
                v
            };
            assert_eq!(want_s, got_s, "full legal mismatch at {fen}");
            assert_eq!(want, got, "full legal ORDER mismatch at {fen}");

            let want_t = reference_tactical(&mut pos);
            let got_t: Vec<Move> = generate_legal_tactical(&mut pos).iter().copied().collect();
            assert_eq!(want_t, got_t, "tactical set/order mismatch at {fen}");

            let empty_ref = want.is_empty();
            let hlm = has_legal_move(&mut pos);
            assert_eq!(!empty_ref, hlm, "has_legal_move mismatch at {fen}");
        }
    }
}

#[cfg(test)]
mod in_check_hlm_fuzz_tests {
    use super::*;

    /// Ground truth: does the make/unmake reference find any legal move?
    fn reference_has(pos: &mut Position) -> bool {
        let us = pos.side;
        for &m in generate_pseudo_legal(pos).iter() {
            let undo = pos.make_move(m);
            let ok = !pos.is_attacked(pos.king_sq(us), 1 - us);
            pos.unmake_move(m, &undo);
            if ok {
                return true;
            }
        }
        false
    }

    // Tiny deterministic RNG (SplitMix64) — no external crates.
    fn splitmix(state: &mut u64) -> u64 {
        *state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = *state;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    #[test]
    fn has_legal_move_matches_reference_on_random_check_positions() {
        for seed in [
            0x1234_5678_9ABC_DEF0_u64,
            0x0F1E_2D3C_4B5A_6978_u64,
            0xA5A5_5A5A_C3C3_3C3C_u64,
        ] {
            check_positions_seed(seed);
        }
    }

    fn check_positions_seed(seed: u64) {
        let mut state = seed;
        let mut checked = 0u64;
        let mut in_check = 0u64;
        let mut mates = 0u64;
        for _ in 0..600 {
            let mut pos = Position::startpos();
            // Random playouts; TEST AT EVERY PLY so check positions are sampled densely.
            let plies = 20 + (splitmix(&mut state) % 61) as usize;
            for _ in 0..plies {
                checked += 1;
                let us = pos.side;
                if pos.is_attacked(pos.king_sq(us), 1 - us) {
                    in_check += 1;
                }
                let want = reference_has(&mut pos);
                let got = has_legal_move(&mut pos);
                if !want {
                    mates += 1;
                }
                assert_eq!(want, got, "has_legal_move mismatch at {}", pos.to_fen());
                let legal = generate_legal(&mut pos);
                if legal.is_empty() {
                    break;
                }
                let idx = (splitmix(&mut state) as usize) % legal.len();
                let m = legal.move_at(idx);
                let _ = pos.make_move(m);
            }
        }
        assert!(
            checked > 25000,
            "fuzz must sample thousands of positions, got {checked}"
        );
        assert!(
            in_check > 400,
            "fuzz must sample check positions densely, got {in_check}"
        );
        eprintln!("in-check fuzz: {checked} positions incl. {mates} mates");
    }
}

#[cfg(test)]
mod king_branch_fuzz_tests {
    use super::*;

    fn splitmix(state: &mut u64) -> u64 {
        *state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = *state;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    #[test]
    fn king_move_geometry_matches_make_unmake() {
        for seed in [0xDEAD_BEEF_1234_5678_u64, 0x1357_9BDF_2468_ACE0_u64] {
            king_geometry_seed(seed);
        }
    }

    fn king_geometry_seed(seed: u64) {
        let mut state = seed;
        let mut tested = 0u64;
        for _ in 0..120 {
            let mut pos = Position::startpos();
            let plies = 20 + (splitmix(&mut state) % 61) as usize;
            for _ in 0..plies {
                // Test every pseudo-legal KING move at every ply.
                let us = pos.side;
                let ksq = pos.king_sq(us);
                for &m in generate_pseudo_legal(&pos).iter() {
                    if m.from != ksq {
                        continue;
                    }
                    tested += 1;
                    let occ = (pos.occ_all ^ (1u64 << m.from)) & !(1u64 << m.to);
                    let geom = pos.attackers_to(m.to, occ, 1 - us) == 0;
                    let undo = pos.make_move(m);
                    let exact = !pos.is_attacked(pos.king_sq(us), 1 - us);
                    pos.unmake_move(m, &undo);
                    assert_eq!(
                        geom,
                        exact,
                        "king move {} at {} differs: geom={geom} exact={exact}",
                        m.to_uci(),
                        pos.to_fen()
                    );
                }
                let legal = generate_legal(&mut pos);
                if legal.is_empty() {
                    break;
                }
                let idx = (splitmix(&mut state) as usize) % legal.len();
                let m = legal.move_at(idx);
                let _ = pos.make_move(m);
            }
        }
        assert!(
            tested > 2000,
            "fuzz must test many king moves, got {tested}"
        );
    }
}

#[cfg(test)]
mod castle_verdict_fuzz_tests {
    use super::*;

    fn splitmix(state: &mut u64) -> u64 {
        *state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = *state;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    #[test]
    fn king_geometry_matches_make_unmake_on_forced_castling_positions() {
        for seed in [0x0B00_B135_1234_5678_u64, 0x55AA_55AA_0FF1_0FF1_u64] {
            forced_castling_seed(seed);
        }
    }

    fn forced_castling_seed(seed: u64) {
        let mut state = seed;
        let mut tested = 0u64;
        let mut castles = 0u64;
        // Random quiet-ish middlegames: play 8..24 random moves from startpos, then REBUILD the
        // same game but stop whenever the side to move has a castling candidate. Test every king
        // candidate at that point.
        for _ in 0..4000 {
            let mut pos = Position::startpos();
            let plies = 8 + (splitmix(&mut state) % 17) as usize;
            let mut ok_game = true;
            for _ in 0..plies {
                let legal = generate_legal(&mut pos);
                if legal.is_empty() {
                    ok_game = false;
                    break;
                }
                let idx = (splitmix(&mut state) as usize) % legal.len();
                let m = legal.move_at(idx);
                let _ = pos.make_move(m);
            }
            if !ok_game {
                continue;
            }
            // Require a castling candidate to be present to make the sample count meaningful.
            let us = pos.side;
            let ksq = pos.king_sq(us);
            let mut saw_castle = false;
            for &m in generate_pseudo_legal(&pos).iter() {
                if m.from == ksq && (m.to as i32 - m.from as i32).abs() == 2 {
                    saw_castle = true;
                }
            }
            if !saw_castle {
                continue;
            }
            castles += 1;
            for &m in generate_pseudo_legal(&pos).iter() {
                if m.from != ksq {
                    continue;
                }
                tested += 1;
                let occ = (pos.occ_all ^ (1u64 << m.from)) & !(1u64 << m.to);
                let geom = pos.attackers_to(m.to, occ, 1 - us) == 0;
                let undo = pos.make_move(m);
                let exact = !pos.is_attacked(pos.king_sq(us), 1 - us);
                pos.unmake_move(m, &undo);
                assert_eq!(
                    geom,
                    exact,
                    "king {} at {} differs: geom={geom} exact={exact}",
                    m.to_uci(),
                    pos.to_fen()
                );
            }
        }
        eprintln!("forced-castle fuzz: {castles} castle positions, {tested} king candidates");
        assert!(castles > 50, "must sample castle positions, got {castles}");
    }
}
