//! Exact King and Pawn versus King (KPK) solver.
//!
//! # What this is
//!
//! A complete retrograde (backward-induction) solver for every legal KPK
//! position: White king, White pawn, Black king, or the same with colours
//! swapped. It answers *"does the pawn side win, or does the defender draw?"*
//! with best play on both sides, plus the exact number of plies to promotion
//! for a win.
//!
//! # Rule set modelled — read this before trusting a value
//!
//! The solver models **checkmate, stalemate, pawn movement and promotion**. A
//! promotion wins for the pawn side **unless every promotion piece is saved by
//! the defender**. The pawn side chooses the piece, and two saves exist:
//!
//! * the defender recaptures the fresh piece at once (the promotion square is
//!   adjacent to the defender king and not defended by the pawn-side king),
//!   leaving K versus K — a draw; or
//! * the position right after the promotion is stalemate. This is rare but
//!   real: e.g. a `b7`-pawn promoting on `b8` with the pawn-side king on `a3`
//!   and the defender king in the `a1`-corner. The pawn side then promotes to a
//!   rook instead — the rook attacks less and usually still wins — so the move
//!   only draws when the queen *and* rook promotions both stalemate (in the
//!   whole legal domain that happens only with a `b`- or `g`-file pawn
//!   promoting against the far corner). A knight or bishop underpromotion is K+N
//!   or K+B versus K, a draw regardless.
//!
//! When no save applies, the promoted position is KQ-versus-K (or KR-versus-K),
//! a universal win (forced mate within ten / sixteen moves), which is also
//! robust against the fifty-move clock after the promotion. A promotion move
//! that does not win is a *draw* continuation, not a loss: the pawn side may
//! still win with another move, for example by bringing its king closer first.
//!
//! It does **not** model:
//!
//! * the **fifty-move rule** (FIDE 9.3). The reported result is the theoretical
//!   result ignoring the clock. Some KPK wins need more than fifty moves without
//!   a capture or pawn move; for those, the theoretical result is `Win` while a
//!   rule-aware verdict at a given halfmove clock would be a draw. The engine
//!   integration therefore combines this result with the position's own halfmove
//!   clock and refuses to override a claimable draw.
//! * **repetition** (threefold/fivefold). Repetition depends on the game
//!   history, which a position-only table cannot see. The integration never uses
//!   this solver to override a repetition draw.
//! * **losses for the pawn side.** In KPK the defender can never win, so the
//!   only outcomes are `Win` (pawn side) and `Draw`. A "loss" is not modelled
//!   because it cannot occur.
//!
//! So `Win` means "the pawn side promotes by force against best defence, ignoring
//! the fifty-move and repetition rules". It never means "the current game is won".
//!
//! # Encoding
//!
//! Squares follow [`crate::types`]: `a1 = 0`, `sq = rank * 8 + file`.
//!
//! The solver carries its **own** geometry and move generation. It does not call
//! into [`crate::attack`] or [`crate::movegen`], so a defect in one cannot
//! silently validate the same defect in the other; the test suite compares them
//! directly on every legal KPK position instead.
//!
//! Two symmetries reduce the table:
//!
//! * **File mirror.** A position whose pawn stands on the `e`-`h` files maps onto
//!   the same position with every square mirrored horizontally, so the table only
//!   stores pawn squares on the `a`-`d` files (`7 - file`).
//! * **Colour flip.** A Black pawn is turned into a White pawn by flipping the
//!   board vertically (`rank -> 7 - rank`). The table therefore always describes a
//!   White pawn marching up the board, and the probe relabels the side.
//!
//! Table size: `64 * 64 * 24 * 2 = 196,608` states (white king, black king,
//! canonical pawn square, side to move). Of these, the legal ones are enumerated
//! exactly during construction.
//!
//! # Algorithm
//!
//! Backward induction over the full state graph with bucketed distances:
//!
//! 1. Enumerate every legal state and its legal successors.
//! 2. Seed the pawn-side wins: checkmate of the defender, and "the pawn can
//!    promote now *and the promotion wins*" (1 ply). Seed the draws: stalemate
//!    of either side, a defender move that captures the pawn (leaving K vs K),
//!    and a promotion that does not win (also a draw). A promotion that does
//!    not win is a draw *move*, not a drawn state — the pawn side may have a
//!    winning alternative.
//! 3. Propagate in increasing ply order. A pawn-to-move state is a win as soon as
//!    one successor is a win (shortest win wins). A defender-to-move state is a
//!    win only once every successor is a win (longest defence wins), and it turns
//!    into a draw the moment any successor is a draw.
//!
//! Everything left unresolved is a draw. The traversal is a pure function of the
//! table, so the result is deterministic and independent of iteration order.

use crate::position::Position;
use crate::types::*;

/// Result of a KPK probe.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum KpkOutcome {
    /// The pawn side promotes by force with best play on both sides.
    Win,
    /// The defender draws with best play.
    Draw,
    /// Not a legal, supported KPK position. The caller must fall back to its own
    /// evaluation.
    Unsupported,
}

/// A probe answer: the outcome plus the distance in plies.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct KpkProbe {
    pub outcome: KpkOutcome,
    /// Plies from the probed position to promotion when `outcome == Win`, counting
    /// the promoting move itself as the last ply. `0` for `Draw` and `Unsupported`
    /// (a draw has no meaningful distance to the terminal: it is "no forced win").
    pub plies: u16,
}

impl KpkProbe {
    /// The answer for a position outside the solver's coverage.
    pub const UNSUPPORTED: KpkProbe = KpkProbe {
        outcome: KpkOutcome::Unsupported,
        plies: 0,
    };
}

// ---------------------------------------------------------------------------
// Canonical coordinates
// ---------------------------------------------------------------------------

/// Canonical pawn squares: files `a`-`d`, ranks 2..7 (`24` squares).
const PAWN_SQUARES: usize = 24;
/// Full table size: white king * black king * canonical pawn * side to move.
const TABLE_STATES: usize = 64 * 64 * PAWN_SQUARES * 2;
/// A state that is not legal or not reachable.
const UNREACHED: u8 = 0xFF;
/// Marks a pawn-side win; the low bits hold the distance in plies.
const WIN_FLAG: u8 = 0x80;
const PLIES_MASK: u8 = 0x3F;

#[inline]
fn state_index(wk: usize, bk: usize, pawn: usize, defender_to_move: bool) -> usize {
    ((wk * 64 + bk) * PAWN_SQUARES + pawn) * 2 + defender_to_move as usize
}

#[inline]
fn pawn_from_slot(slot: usize) -> usize {
    ((slot / 4) + 1) * 8 + (slot % 4)
}

/// Canonical table index for a (pawn-side king, defender king, pawn, side) state.
///
/// The file mirror (`file -> 7 - file`) maps a position with the pawn on the
/// `e`-`h` files onto the equivalent position with the pawn on the `a`-`d` files.
/// It is applied **only** to pawn squares outside `a`-`d`: applying it to a pawn
/// already on `a`-`d` would fold the two halves of the table onto each other and
/// silently merge distinct states.
///
/// The rank is kept as-is: a pawn on rank 2..7 maps to a slot on rank 2..7.
#[inline]
fn canonical_index(wk: usize, bk: usize, pawn: usize, defender_to_move: bool) -> usize {
    let (wk, bk, pawn) = if pawn & 7 >= 4 {
        let mirror = |s: usize| (s & !7) | (7 - (s & 7));
        (mirror(wk), mirror(bk), mirror(pawn))
    } else {
        (wk, bk, pawn)
    };
    // Pawn slots are dense over ranks 2..7 x files a..d (`0..24`).
    let slot = ((pawn >> 3) - 1) * 4 + (pawn & 7);
    state_index(wk, bk, slot, defender_to_move)
}

// ---------------------------------------------------------------------------
// Independent geometry
// ---------------------------------------------------------------------------

#[inline]
fn file(sq: usize) -> i32 {
    (sq & 7) as i32
}

#[inline]
fn rank(sq: usize) -> i32 {
    (sq >> 3) as i32
}

#[inline]
fn on_board(f: i32, r: i32) -> bool {
    (0..8).contains(&f) && (0..8).contains(&r)
}

#[inline]
fn sq(f: i32, r: i32) -> usize {
    (r as usize) * 8 + f as usize
}

/// Kings are adjacent (diagonals included) and therefore may not coexist.
#[inline]
fn adjacent(a: usize, b: usize) -> bool {
    (file(a) - file(b)).abs() <= 1 && (rank(a) - rank(b)).abs() <= 1 && a != b
}

/// Destination squares of a king on `from`, ignoring occupancy. Allocation-free
/// by contract: the build path must stay abort-free under memory pressure, so the
/// targets go in a fixed buffer and `(targets, len)` is returned.
fn king_targets(from: usize) -> ([usize; 8], usize) {
    let (f, r) = (file(from), rank(from));
    let mut out = [0usize; 8];
    let mut n = 0usize;
    for dr in -1..=1i32 {
        for df in -1..=1i32 {
            if df == 0 && dr == 0 {
                continue;
            }
            if on_board(f + df, r + dr) {
                out[n] = sq(f + df, r + dr);
                n += 1;
            }
        }
    }
    (out, n)
}

/// Does a White pawn on `pawn` attack `target`?
#[inline]
fn white_pawn_attacks(pawn: usize, target: usize) -> bool {
    rank(target) == rank(pawn) + 1 && (file(target) - file(pawn)).abs() == 1
}

/// Is the defender in check from the (White) pawn?
#[inline]
fn defender_in_check(bk: usize, pawn: usize) -> bool {
    white_pawn_attacks(pawn, bk)
}

/// Can the pawn promote with a push on this move?
///
/// KPK has no pawn captures: the only other piece is the enemy king and a pawn
/// may never capture a king, so the push is the only promotion move. It needs
/// the square ahead empty — only the two kings can stand in the way.
fn promotion_available(pawn: usize, wk: usize, bk: usize) -> bool {
    rank(pawn) == 6 && pawn + 8 != bk && pawn + 8 != wk
}

/// Would the defender capture a piece that just promoted on `promo` at once?
///
/// The fresh queen (or rook) stands on `promo`. The defender king recaptures it
/// exactly when it is adjacent to `promo` and `promo` is not defended by the
/// pawn-side king — capturing a defended piece would move the king into check.
/// After the recapture the position is K versus K, a draw.
#[inline]
fn promotion_recapturable(wk: usize, bk: usize, promo: usize) -> bool {
    adjacent(bk, promo) && !adjacent(wk, promo)
}

/// Does a queen on `from` attack `target`? The pawn has just left `from` for
/// the promotion; the pawn-side king `blocker` is the only other piece and can
/// get in the way of a line.
fn queen_attacks(from: usize, target: usize, blocker: usize) -> bool {
    let (ff, fr) = (file(from), rank(from));
    let df = file(target) - ff;
    let dr = rank(target) - fr;
    if df == 0 && dr == 0 {
        return false;
    }
    if df != 0 && dr != 0 && df.abs() != dr.abs() {
        return false;
    }
    let steps = df.abs().max(dr.abs());
    let (sf, sr) = (df.signum(), dr.signum());
    for s in 1..steps {
        if sq(ff + sf * s, fr + sr * s) == blocker {
            return false;
        }
    }
    true
}

/// The rook's part of [`queen_attacks`] (rank and file only).
fn rook_attacks(from: usize, target: usize, blocker: usize) -> bool {
    if file(target) != file(from) && rank(target) != rank(from) {
        return false;
    }
    queen_attacks(from, target, blocker)
}

/// After a promotion on `promo`, is the defender stalemated — not in check and
/// without a legal move? Precondition: the defender cannot capture the fresh
/// piece ([`promotion_recapturable`] is false), so its only moves are king
/// moves. `queen` selects the queen's reach, otherwise the rook's.
fn promotion_stalemates(wk: usize, bk: usize, promo: usize, queen: bool) -> bool {
    let attacks = |target: usize| {
        if queen {
            queen_attacks(promo, target, wk)
        } else {
            rook_attacks(promo, target, wk)
        }
    };
    if attacks(bk) {
        return false; // in check: checkmate or an evasion, never stalemate
    }
    let (bk_targets, bk_len) = king_targets(bk);
    for &to in &bk_targets[..bk_len] {
        if to == wk || to == promo {
            continue;
        }
        if adjacent(to, wk) {
            continue;
        }
        if attacks(to) {
            continue;
        }
        return false;
    }
    true
}

/// Does at least one promotion piece win at once on `promo`?
///
/// KQ and KR versus K are universal wins for the promoting side, so the
/// promotion wins unless the defender saves the game. Two saves exist:
/// recapturing the fresh piece (K versus K), or a stalemate right after the
/// promotion. The pawn side chooses the promotion piece, so it wins if the
/// queen *or* the rook promotion avoids both — when the queen would stalemate
/// the defender, the rook underpromotion attacks less and usually still wins.
/// Only when the queen and rook promotions both stalemate does the whole
/// promotion draw; the knight and bishop underpromotions are then insufficient
/// material as well. (The exhaustive reference comparison in
/// `docs/Search_Correctness_2026-12-03.md` confirms no knight or bishop
/// promotion wins where queen and rook both stalemate.)
fn promotion_wins(wk: usize, bk: usize, promo: usize) -> bool {
    if promotion_recapturable(wk, bk, promo) {
        return false;
    }
    !(promotion_stalemates(wk, bk, promo, true) && promotion_stalemates(wk, bk, promo, false))
}

/// True when the state `(wk, bk, pawn, side)` is legal.
fn legal(wk: usize, bk: usize, pawn: usize, defender_to_move: bool) -> bool {
    if wk == bk || pawn == wk || pawn == bk {
        return false;
    }
    if adjacent(wk, bk) {
        return false;
    }
    if !(1..=6).contains(&rank(pawn)) {
        return false;
    }
    // The side NOT to move may not be in check. In KPK only the pawn gives check,
    // and only the defender can be checked, so a pawn-side-to-move state with the
    // defender in check is illegal (the defender just moved into it).
    if defender_to_move {
        // Defender to move: it may legitimately be in check.
        true
    } else {
        // Pawn side to move: the defender must not be in check.
        // (a pawn on b2 attacks a3 and c3, and kings cannot be adjacent there, so
        // this is implied by the adjacency test above; kept explicit.)
        !defender_in_check(bk, pawn)
    }
}

/// Legal successors of a state, as canonical table indices.
///
/// `None` marks a move that leaves the table and forces a draw: the defender
/// capturing the pawn (K versus K), or a promotion that does not win (the
/// defender recaptures the fresh piece into K versus K, or the promotion
/// stalemates under every piece choice). It is never a state in the table.
///
/// A promotion that wins is an immediate terminal win for the pawn side; it is
/// **not** emitted here — `build_table` seeds the state as won at 1 ply.
///
/// The state passed in must already be in canonical (unmirrored-pawn) form, which
/// is how `build_table` enumerates it. Successors are canonicalised through
/// [`canonical_index`], so a mirrored successor is stored at its mirror's index.
/// Test-facing wrapper over [`successors_into`] (the table build uses the
/// fallible kernel with a reused scratch buffer directly).
#[cfg(test)]
fn successors(wk: usize, bk: usize, pawn: usize, defender_to_move: bool) -> Vec<Option<usize>> {
    let mut out = Vec::new();
    let _ = successors_into(&mut out, wk, bk, pawn, defender_to_move);
    out
}

/// Fallible kernel of [`successors`], writing into a caller-owned scratch
/// buffer (cleared at entry) so the table build never allocates per state.
/// KPK states have at most a dozen successors, so one reserved buffer is
/// reused for the whole build.
fn successors_into(
    out: &mut Vec<Option<usize>>,
    wk: usize,
    bk: usize,
    pawn: usize,
    defender_to_move: bool,
) -> Option<()> {
    out.clear();
    if out.capacity() < 12 {
        out.try_reserve_exact(12).ok()?;
    }
    let push = |out: &mut Vec<Option<usize>>, w: usize, b: usize, p: usize, dtm: bool| {
        try_push(out, Some(canonical_index(w, b, p, dtm)))
    };
    if !defender_to_move {
        // ---- Pawn side to move ----
        let (wk_targets, wk_len) = king_targets(wk);
        for &to in &wk_targets[..wk_len] {
            if to == bk || to == pawn || adjacent(to, bk) {
                continue;
            }
            push(out, to, bk, pawn, true)?;
        }
        // Pawn moves. A push from the seventh rank promotes; promotion is never a
        // state in the table, so it is a leaf edge: a win when the fresh queen
        // survives the defender's reply (KQ versus K is a universal win), and a
        // draw (`None`) when the defender recaptures it at once into K versus K.
        // The pawn has no captures in KPK — the only other piece is the enemy
        // king, and a pawn may never capture a king.
        let ahead = pawn + 8;
        if rank(pawn) == 6 {
            if ahead != bk && ahead != wk && !promotion_wins(wk, bk, ahead) {
                // Every promotion draws (the defender recaptures the fresh
                // piece, or the promotion stalemates under every piece
                // choice): a draw leaf. The pawn side may still win with a
                // king move. A *winning* promotion is an immediate terminal
                // win at 1 ply, seeded by `build_table`; it is not a state
                // successor.
                try_push(out, None)?;
            }
        } else {
            // Single push.
            if ahead != bk && ahead != wk {
                push(out, wk, bk, ahead, true)?;
            }
            // Double push from the second rank.
            if rank(pawn) == 1 {
                let two = pawn + 16;
                let mid = pawn + 8;
                if mid != bk && mid != wk && two != bk && two != wk {
                    push(out, wk, bk, two, true)?;
                }
            }
        }
    } else {
        // ---- Defender to move ----
        let (bk_targets, bk_len) = king_targets(bk);
        for &to in &bk_targets[..bk_len] {
            if to == wk || to == pawn || adjacent(to, wk) {
                continue;
            }
            if defender_in_check(to, pawn) {
                continue;
            }
            push(out, wk, to, pawn, false)?;
        }
        // Capturing the pawn leaves K versus K: a draw leaf. The capture is only
        // legal when the pawn is undefended -- if the pawn-side king is adjacent
        // to the pawn, the defender king would move next to it, which is illegal.
        // (Marking such a state as a draw is the classic KPK tablebase bug: it
        // makes every escorted pawn look drawn.)
        if adjacent(bk, pawn) && !adjacent(wk, pawn) {
            try_push(out, None)?;
        }
    }
    Some(())
}

// ---------------------------------------------------------------------------
// Table construction
// ---------------------------------------------------------------------------

/// Resolution state used while building.
const RES_UNKNOWN: u8 = 0;
const RES_WIN: u8 = 1;
const RES_DRAW: u8 = 2;

/// Build the exact KPK table, or `None` when any allocation is refused.
///
/// Every allocation here is fallible ([`try_vec`]/[`try_push`]); a refusal
/// unwinds cleanly to `None` and the caller disables the overlay. Successive
/// passes share one successor scratch buffer, so the build allocates
/// per-state storage only for the predecessor lists.
fn build_table() -> Option<Vec<u8>> {
    let mut resolved = try_vec(TABLE_STATES, RES_UNKNOWN)?;
    let mut dist = try_vec::<u16>(TABLE_STATES, 0)?;
    let mut legal_mask = try_vec(TABLE_STATES, false)?;

    // ---- Enumerate legal states ----
    for slot in 0..PAWN_SQUARES {
        let pawn = pawn_from_slot(slot);
        for wk in 0..64 {
            for bk in 0..64 {
                for defender_to_move in [false, true] {
                    if legal(wk, bk, pawn, defender_to_move) {
                        legal_mask[state_index(wk, bk, slot, defender_to_move)] = true;
                    }
                }
            }
        }
    }

    // ---- Successor counts and predecessor lists ----
    // Successors are produced into one reused scratch buffer and kept only as a
    // count (`succ_len`); the predecessor lists are the one per-state structure
    // the propagation actually needs.
    let mut scratch: Vec<Option<usize>> = Vec::new();
    let mut succ_len = try_vec::<u16>(TABLE_STATES, 0)?;
    let mut preds: Vec<Vec<usize>> = Vec::new();
    preds.try_reserve_exact(TABLE_STATES).ok()?;
    preds.resize_with(TABLE_STATES, Vec::new);
    let mut remaining: Vec<u16> = try_vec(TABLE_STATES, 0u16)?;

    for slot in 0..PAWN_SQUARES {
        let pawn = pawn_from_slot(slot);
        for wk in 0..64 {
            for bk in 0..64 {
                for defender_to_move in [false, true] {
                    let idx = state_index(wk, bk, slot, defender_to_move);
                    if !legal_mask[idx] {
                        continue;
                    }
                    successors_into(&mut scratch, wk, bk, pawn, defender_to_move)?;
                    let s = &scratch;
                    // A `None` edge leaves the table with a forced draw. For the
                    // defender ("KxP") one drawing continuation is enough to draw
                    // the state outright. For the pawn side a `None` edge is a
                    // recapturable promotion: a draw *move*, not a drawn state —
                    // the pawn side may still have a winning alternative.
                    let draw_leaf = s.iter().any(|x| x.is_none());
                    if draw_leaf && defender_to_move {
                        resolved[idx] = RES_DRAW;
                    } else if defender_to_move {
                        remaining[idx] = s.len() as u16;
                    }
                    for &t in s {
                        if let Some(t) = t {
                            // Every successor flips the side to move, so its index
                            // differs from `idx` (the side is the low bit). The
                            // guard keeps the invariant explicit: a state that
                            // were its own predecessor would decrement the
                            // defender's move counter twice.
                            if t != idx {
                                try_push(&mut preds[t], idx)?;
                            }
                        }
                    }
                    succ_len[idx] = s.len() as u16;
                }
            }
        }
    }

    // ---- Seed terminals and immediate wins ----
    // Distances are bucketed so that wins are discovered in increasing ply order;
    // that makes the first discovery the shortest win for the pawn side and the
    // last one the longest defence for the defender.
    let max_dist = MAX_TABLE_PLIES as usize;
    let mut buckets: Vec<Vec<usize>> = Vec::new();
    buckets.try_reserve_exact(max_dist + 2).ok()?;
    buckets.resize_with(max_dist + 2, Vec::new);

    for slot in 0..PAWN_SQUARES {
        let pawn = pawn_from_slot(slot);
        for wk in 0..64 {
            for bk in 0..64 {
                for defender_to_move in [false, true] {
                    let idx = state_index(wk, bk, slot, defender_to_move);
                    if !legal_mask[idx] {
                        continue;
                    }
                    if resolved[idx] == RES_DRAW {
                        try_push(&mut buckets[0], idx)?;
                        continue;
                    }
                    let plies = succ_len[idx] as usize;
                    if defender_to_move {
                        if plies == 0 {
                            // No legal move for the defender: mate if it is in
                            // check, stalemate otherwise.
                            if defender_in_check(bk, pawn) {
                                resolved[idx] = RES_WIN;
                                dist[idx] = 1;
                                try_push(&mut buckets[1], idx)?;
                            } else {
                                resolved[idx] = RES_DRAW;
                                try_push(&mut buckets[0], idx)?;
                            }
                            continue;
                        }
                        // Defender states wait for the backward induction.
                        continue;
                    }
                    // Pawn side to move.
                    //
                    // A winning promotion is an immediate terminal win at 1 ply:
                    // the fresh queen (or rook) survives the defender's reply
                    // and KQ / KR versus K are universal wins. Check it before
                    // the no-move test — the winning promotion is not a state
                    // successor, so a state whose only move is a winning
                    // promotion would otherwise look like a stalemate. A
                    // promotion that does *not* win is a draw leaf in `succ`
                    // and must not decide the state here.
                    if promotion_available(pawn, wk, bk) && promotion_wins(wk, bk, pawn + 8) {
                        resolved[idx] = RES_WIN;
                        dist[idx] = 1;
                        try_push(&mut buckets[1], idx)?;
                        continue;
                    }
                    if plies == 0 {
                        // No legal move at all: the pawn side is stalemated. (It
                        // can never be mated in KPK.) A promotion, if available,
                        // was handled above or is a draw leaf in `succ`, so `plies`
                        // counts it: this branch is reached only with no moves.
                        resolved[idx] = RES_DRAW;
                        try_push(&mut buckets[0], idx)?;
                        continue;
                    }
                    // Otherwise the state resolves through backward induction; if
                    // every continuation draws it materialises as a draw.
                }
            }
        }
    }

    // ---- Propagate ----
    for d in 0..=max_dist {
        let mut i = 0;
        while i < buckets[d].len() {
            let v = buckets[d][i];
            i += 1;
            let v_is_win = resolved[v] == RES_WIN;
            for &p in &preds[v] {
                if resolved[p] != RES_UNKNOWN {
                    continue;
                }
                let p_defender_to_move = p & 1 == 1;
                if v_is_win {
                    if p_defender_to_move {
                        // The defender's successor is a win for the pawn side; the
                        // defender is lost only when every successor loses.
                        remaining[p] -= 1;
                        if remaining[p] == 0 {
                            resolved[p] = RES_WIN;
                            dist[p] = dist[v] + 1;
                            try_push(&mut buckets[(dist[p] as usize).min(max_dist)], p)?;
                        }
                    } else {
                        // The pawn side needs one winning move: the first found in
                        // increasing distance order is the shortest.
                        resolved[p] = RES_WIN;
                        dist[p] = dist[v] + 1;
                        try_push(&mut buckets[(dist[p] as usize).min(max_dist)], p)?;
                    }
                } else if p_defender_to_move {
                    // One drawing continuation is enough for the defender.
                    resolved[p] = RES_DRAW;
                    try_push(&mut buckets[d], p)?;
                }
            }
        }
    }

    // ---- Materialise ----
    let mut table = try_vec(TABLE_STATES, UNREACHED)?;
    for idx in 0..TABLE_STATES {
        if !legal_mask[idx] {
            continue;
        }
        if resolved[idx] == RES_WIN {
            // The distance is validated BEFORE packing: the clamp below must
            // never fire silently and change an exact result.
            assert!(
                dist[idx] <= MAX_TABLE_PLIES,
                "win distance {} exceeds the packed field at state {idx}",
                dist[idx]
            );
            let p = dist[idx] as u8;
            table[idx] = WIN_FLAG | p;
        } else {
            table[idx] = 0;
        }
    }
    Some(table)
}

/// Upper bound on the ply distance stored in the table. The measured maximum for
/// KPK is far below this (see `max_win_plies` in the tests).
const MAX_TABLE_PLIES: u16 = PLIES_MASK as u16;

/// The process-wide table state, fixed at first initialization:
///
/// * `get() == None` — not yet initialized (cold process; nothing has asked
///   for the build),
/// * `Some(&None)` — initialization was attempted and **failed** (memory
///   refused); the KPK overlay is disabled for this process,
/// * `Some(&Some(t))` — ready.
static TABLE: std::sync::OnceLock<Option<Box<[u8]>>> = std::sync::OnceLock::new();

/// The table if it is ready. **Never builds**: probing or evaluating with an
/// uninitialized or disabled table answers the empty/unsupported result
/// instead, so a search node can never trigger the expensive build (or an
/// allocation failure) mid-search.
fn table() -> Option<&'static [u8]> {
    TABLE.get().and_then(|o| o.as_deref())
}

/// Initialization state, for diagnostics and tests.
pub fn init_state() -> &'static str {
    match TABLE.get() {
        None => "not-initialized",
        Some(None) => "disabled",
        Some(Some(_)) => "ready",
    }
}

/// True when the table is built and the KPK overlay is active.
pub fn is_ready() -> bool {
    table().is_some()
}

/// Fallible fixed-size vector: `None` instead of aborting when the allocator
/// refuses. Every build allocation goes through this or [`try_push`], so a
/// constrained-memory process degrades to "overlay disabled" instead of dying.
fn try_vec<T: Clone>(len: usize, init: T) -> Option<Vec<T>> {
    let mut v = Vec::new();
    v.try_reserve_exact(len).ok()?;
    v.resize(len, init);
    Some(v)
}

/// Fallible `push`: grows through `try_reserve`, so it cannot abort.
fn try_push<T>(v: &mut Vec<T>, x: T) -> Option<()> {
    if v.len() == v.capacity() {
        v.try_reserve(1).ok()?;
    }
    v.push(x);
    Some(())
}

/// Build the KPK table now instead of at the first supported evaluation.
///
/// The table build is a one-time cost of a few hundred milliseconds and a few
/// tens of megabytes; left lazy, the first search in a process would pay it
/// inside one evaluation, where the clock cannot be checked, and overrun a
/// short time budget. The UCI layer calls this on `isready`, i.e. strictly
/// before any search deadline starts.
///
/// **Fallible and process-final.** The build allocates only through
/// [`try_vec`]/[`try_push`]; when the allocator refuses at any point the build
/// gives up cleanly and the KPK overlay is *disabled for this process* —
/// probes answer `Unsupported`, `search_score` answers `None`, and the engine
/// falls back to ordinary evaluation. There is no later retry and no deferred
/// build: the decision made here is final, so a search node can never trigger
/// construction. A warm-up must never abort the engine.
pub fn warm_up() {
    // `get_or_init` serialises concurrent warm-ups: exactly one build runs even
    // when several callers arrive together, and a failed build is memoised as the
    // final `disabled` state instead of being rebuilt or retried.
    let _ = TABLE.get_or_init(|| build_table().map(|v| v.into_boxed_slice()));
}

// ---------------------------------------------------------------------------
// Probing
// ---------------------------------------------------------------------------

/// Total table states (diagnostics and tests).
pub fn table_states() -> usize {
    TABLE_STATES
}

/// Number of legal states the build enumerated (diagnostics and tests).
pub fn legal_states() -> usize {
    table()
        .map(|t| t.iter().filter(|&&v| v != UNREACHED).count())
        .unwrap_or(0)
}

/// Longest win distance in plies (diagnostics and tests).
pub fn max_win_plies() -> u16 {
    table()
        .map(|t| {
            t.iter()
                .filter(|&&v| v != UNREACHED && v & WIN_FLAG != 0)
                .map(|&v| (v & PLIES_MASK) as u16)
                .max()
                .unwrap_or(0)
        })
        .unwrap_or(0)
}

/// Does the position have exactly the KPK material, whichever colour owns the pawn?
fn material_is_kpk(pos: &Position) -> bool {
    if pos.occ_all.count_ones() != 3 {
        return false;
    }
    // One king each: the combined count alone would accept two kings of one
    // colour, and `king_sq` of the absent colour would be out of range.
    if pos.pieces[KING].count_ones() != 1 || pos.pieces[6 + KING].count_ones() != 1 {
        return false;
    }
    let pawns = pos.pieces[PAWN] | pos.pieces[6 + PAWN];
    if pawns.count_ones() != 1 {
        return false;
    }
    // No other piece types at all.
    let others: u64 = (KNIGHT..=QUEEN)
        .map(|t| pos.pieces[t] | pos.pieces[6 + t])
        .fold(0, |a, b| a | b);
    others == 0
}

/// Convert to canonical solver coordinates, or `None` when unsupported.
fn coordinates(pos: &Position) -> Option<(usize, usize, usize, bool, usize)> {
    if !material_is_kpk(pos) {
        return None;
    }
    let wk = pos.king_sq(WHITE) as usize;
    let bk = pos.king_sq(BLACK) as usize;
    let white_pawn = pos.pieces[WHITE * 6 + PAWN] != 0;
    let pawn_raw = if white_pawn {
        pos.pieces[WHITE * 6 + PAWN].trailing_zeros() as usize
    } else {
        pos.pieces[BLACK * 6 + PAWN].trailing_zeros() as usize
    };
    let pawn_color = if white_pawn { WHITE } else { BLACK };
    // Vertical flip (rank -> 7 - rank). Applied to a BLACK pawn this turns it into
    // a White pawn marching up the board; the kings are roles, not colours: the
    // pawn side's king and the defender's king keep their roles across the flip,
    // so the table's first king is always the pawn side's and its second always the
    // defender's.
    let flip = |s: usize| -> usize { (7 - (s >> 3)) * 8 + (s & 7) };
    let pawn_side_king = if white_pawn { wk } else { bk };
    let defender_king = if white_pawn { bk } else { wk };
    let (wk, bk, pawn) = if white_pawn {
        (wk, bk, pawn_raw)
    } else {
        (flip(pawn_side_king), flip(defender_king), flip(pawn_raw))
    };
    // The side to move is a colour decision, unaffected by the flip.
    let defender_to_move = pos.side != pawn_color;
    if !legal(wk, bk, pawn, defender_to_move) {
        return None;
    }
    Some((wk, bk, pawn, defender_to_move, pawn_color))
}

/// Diagnostics: the canonical solver coordinates for a position (tests and probes).
pub fn debug_coordinates(pos: &Position) -> Option<(usize, usize, usize, bool)> {
    coordinates(pos).map(|(wk, bk, pawn, dtm, _)| (wk, bk, pawn, dtm))
}

/// Probe a position. Anything that is not a legal KPK position answers
/// [`KpkOutcome::Unsupported`]; callers must then fall back to their own
/// evaluation.
pub fn probe(pos: &Position) -> KpkProbe {
    // The table is never built here: an uninitialized or disabled process
    // answers `Unsupported` and the caller falls back to its own evaluation.
    // Construction happens exactly once, in `warm_up`, before any search
    // deadline starts.
    let Some(tab) = table() else {
        return KpkProbe::UNSUPPORTED;
    };
    let Some((wk, bk, pawn, defender_to_move, _pawn_color)) = coordinates(pos) else {
        return KpkProbe::UNSUPPORTED;
    };
    let idx = canonical_index(wk, bk, pawn, defender_to_move);
    let v = tab[idx];
    if v == UNREACHED {
        return KpkProbe::UNSUPPORTED;
    }
    KpkProbe {
        outcome: if v & WIN_FLAG != 0 {
            KpkOutcome::Win
        } else {
            KpkOutcome::Draw
        },
        plies: if v & WIN_FLAG != 0 {
            (v & PLIES_MASK) as u16
        } else {
            0
        },
    }
}

/// The outcome only.
pub fn outcome(pos: &Position) -> KpkOutcome {
    probe(pos).outcome
}

/// True when the position is a legal KPK state covered by the solver.
pub fn is_supported(pos: &Position) -> bool {
    coordinates(pos).is_some()
}

// ---------------------------------------------------------------------------
// Search integration
// ---------------------------------------------------------------------------

/// Game-theoretic evaluation overlay for search, or `None` when the solver has
/// nothing safe to say. The score is relative to the side to move.
///
/// Safety contract (why this may be used inside `evaluate`):
///
/// * **Invalid positions** answer [`KpkOutcome::Unsupported`] and produce
///   `None`; the caller falls back to its own evaluation.
/// * **Rule-based draws never lose to this overlay.** The search applies the
///   fifty-move, repetition and insufficient-material rules *before* calling
///   the evaluator, so a claimable or forced draw is scored as a draw without
///   ever reaching this function. On top of that, the fifty-move clock is
///   enforced here on the way to promotion: a theoretical win is only reported
///   when the forced promotion arrives before the clock can reach 100
///   (`halfmove + plies <= 99`; a promotion due on the very next move is
///   exempt — it resets the clock before any claim can arise). Beyond that the
///   theoretical win is ignored and the ordinary evaluation decides — it can
///   never turn a claimable draw into a win for the pawn side.
/// * **Draw verdicts are exact at any clock**: best defence holds the draw
///   whether or not the fifty-move rule applies, so they are always reported.
/// * **No move legality is affected**: the overlay is a leaf score; the legal
///   move set keeps coming from the engine's move generator.
///
/// The win overlay score at one ply to promotion (see `search_score`).
///
/// A KPK win is scored `WIN_OVERLAY_BASE - (plies - 1)`: a constant floor with
/// a one-centipawn-per-ply gradient. The floor is strictly below the realized
/// value of **every** winning promotion in the domain (verified over all of
/// them by `win_overlay_never_outranks_its_own_promotion`), so the promoting
/// move always scores strictly higher than any king shuffle that stays in the
/// KPK basin — the overlay can never make the search delay its own winning
/// promotion (CodeRabbit Major, 2026-12-03). The gradient orders winning lines
/// toward faster promotion.
pub(crate) const WIN_OVERLAY_BASE: i32 = 500;

/// Overlays the exact KPK verdict on an evaluation leaf. See the module docs
/// for the full safety contract.
pub fn search_score(pos: &Position) -> Option<i32> {
    let r = probe(pos);
    match r.outcome {
        KpkOutcome::Unsupported => None,
        KpkOutcome::Draw => Some(crate::eval::DRAW_SCORE),
        KpkOutcome::Win => {
            // The fifty-move rule can be claimed only if the halfmove clock
            // reaches 100 BEFORE the forced promotion resets it. The promoting
            // move is a pawn move and resets the clock, so its ply must not
            // count toward the quiet run (review 2026-12-04: in
            // `8/4P3/8/7k/8/8/8/K7 b - - 98 40` Black's waiting move reaches 99
            // and White's promotion resets the clock before any claim can
            // arise — the win stands). The `plies == 1` case is subsumed: the
            // promoting move is next and resets at any counter.
            if r.plies > 1 && pos.halfmove as i32 + r.plies as i32 - 1 > 99 {
                return None;
            }
            let white_pawn = pos.pieces[WHITE * 6 + PAWN] != 0;
            let pawn_side_to_move = (pos.side == WHITE) == white_pawn;
            let score = WIN_OVERLAY_BASE - (r.plies as i32 - 1);
            Some(if pawn_side_to_move { score } else { -score })
        }
    }
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;
    use crate::movegen::generate_legal;
    use crate::position::Position;

    /// Board FEN for three squares, as in `examples/kpk_dump.rs`.
    fn fen_of(wk: usize, bk: usize, pawn: usize, stm_black: bool, pawn_black: bool) -> String {
        let mut board = ['.'; 64];
        board[wk] = 'K';
        board[bk] = 'k';
        board[pawn] = if pawn_black { 'p' } else { 'P' };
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
        out.push(if stm_black { 'b' } else { 'w' });
        out.push_str(" - - 0 1");
        out
    }

    fn probe_fen(fen: &str) -> KpkProbe {
        warm_up();
        let pos = Position::from_fen(fen).expect("test FEN parses");
        probe(&pos)
    }

    fn assert_probe(fen: &str, outcome: KpkOutcome, plies: u16) {
        let r = probe_fen(fen);
        assert_eq!(
            (r.outcome, r.plies),
            (outcome, plies),
            "probe({fen}) = {r:?}, expected {outcome:?} in {plies}"
        );
    }

    // ---- Table shape -------------------------------------------------------

    #[test]
    fn table_shape() {
        warm_up();
        assert_eq!(PAWN_SQUARES, 24);
        assert_eq!(table_states(), 196_608);
        assert_eq!(legal_states(), 165_676);
        // The win distance must fit the 6-bit plies field with room to spare.
        assert!(max_win_plies() <= PLIES_MASK as u16, "{}", max_win_plies());
    }

    /// Initialization is genuinely fallible: an allocator refusal surfaces as
    /// `None` instead of aborting the process. The end-to-end constrained-memory
    /// behaviour (overlay disabled, engine keeps working) is exercised by the
    /// `kpk-init-status` tests in `tests/protocol_regressions.rs`.
    #[test]
    fn initialization_is_fallible() {
        // An absurd request is refused, not aborted.
        assert!(try_vec::<u8>(usize::MAX, 0).is_none());
        // The ordinary path initialized this process exactly once.
        warm_up();
        assert_eq!(init_state(), "ready");
        assert!(is_ready());
        // warm_up is idempotent: a second call changes nothing.
        warm_up();
        assert_eq!(init_state(), "ready");
    }

    /// Repeated probes agree exactly and never change the initialization state.
    #[test]
    fn repeated_probes_are_consistent() {
        warm_up();
        let fen = "8/4P3/8/8/7k/8/8/K7 w - - 0 1";
        for _ in 0..3 {
            let a = probe_fen(fen);
            assert_eq!(a.outcome, KpkOutcome::Win);
            assert_eq!(a.plies, 1);
        }
        assert_eq!(init_state(), "ready");
    }

    // ---- Promotion semantics -----------------------------------------------

    /// A promotion the defender recaptures at once (e8=Q+ Kxe8 -> K vs K) is a
    /// draw move, not a win: the classic "promotion is always a win" bug.
    #[test]
    fn poisoned_promotion_is_a_draw() {
        // Pawn e7, defender king f7 (adjacent to e8), pawn-side king a1.
        assert_probe("8/4Pk2/8/8/8/8/8/K7 w - - 0 1", KpkOutcome::Draw, 0);
        // File mirror of the above.
        assert_probe("8/2kP4/8/8/8/8/8/7K w - - 0 1", KpkOutcome::Draw, 0);
        // Colour flip: Black pawn e2, Black king a8 (pawn side), White king f2.
        assert_probe("k7/8/8/8/8/8/4pK2/8 b - - 0 1", KpkOutcome::Draw, 0);
    }

    /// A promotion whose fresh queen survives is a win at 1 ply.
    #[test]
    fn safe_promotion_wins_at_one_ply() {
        // Pawn e7, defender king g7: not adjacent to e8.
        assert_probe("8/4P1k1/8/8/8/8/8/K7 w - - 0 1", KpkOutcome::Win, 1);
    }

    /// The side to move decides: the same position is a draw with the defender
    /// to move, who plays Kf7! — attacking the pawn and recapturing on e8.
    #[test]
    fn defender_steps_into_the_recapture() {
        assert_probe("8/4P1k1/8/8/8/8/8/K7 b - - 0 1", KpkOutcome::Draw, 0);
        // Too far away to reach f7 in time: the pawn side wins in 2 plies.
        assert_probe("8/4P3/8/7k/8/8/8/K7 b - - 0 1", KpkOutcome::Win, 2);
    }

    /// The pawn-side king defends the promotion square: the recapture is
    /// illegal, so the promotion is a win.
    #[test]
    fn promotion_defended_by_the_king_wins_at_one_ply() {
        // Pawn d7, pawn-side king c7 (defends d8), defender king e7.
        assert_probe("8/2KPk3/8/8/8/8/8/8 w - - 0 1", KpkOutcome::Win, 1);
    }

    /// A poisoned promotion is only a draw *move*: the pawn side can still win
    /// by bringing the king to defend the promotion square first.
    #[test]
    fn poisoned_promotion_but_king_help_wins() {
        // Pawn e7, defender king f7, pawn-side king d6: Kd7 then e8=Q.
        assert_probe("8/4Pk2/3K4/8/8/8/8/8 w - - 0 1", KpkOutcome::Win, 3);
    }

    /// The promotion square where every promotion piece draws: b8=Q stalemates
    /// the a1-corner king and the rook underpromotion stalemates too. The win
    /// needs the king first.
    #[test]
    fn double_stalemate_promotion_square_needs_the_king() {
        // Pawn b7, pawn-side king a3, defender king a1.
        assert_probe("8/1P6/8/8/8/K7/8/k7 w - - 0 1", KpkOutcome::Win, 3);
    }

    /// A promotion can deliver checkmate.
    #[test]
    fn promotion_can_mate() {
        // Pawn c7, pawn-side king b6, defender king a8: c8=Q#.
        assert_probe("k7/2P5/1K6/8/8/8/8/8 w - - 0 1", KpkOutcome::Win, 1);
    }

    // ---- Draw leaves and historical regressions ----------------------------

    #[test]
    fn classic_blockade_draw() {
        assert_probe("8/8/8/8/8/4k3/4P3/4K3 w - - 0 1", KpkOutcome::Draw, 0);
    }

    /// The defender captures an undefended pawn into K versus K.
    #[test]
    fn undefended_pawn_is_captured_to_a_draw() {
        assert_probe("8/8/8/8/8/4k3/4P3/K7 b - - 0 1", KpkOutcome::Draw, 0);
    }

    /// Regression: the defender's capture-the-pawn draw leaf was emitted even
    /// when the pawn was *defended* by the pawn-side king (the capture would be
    /// illegal). These three positions must be pawn-side wins.
    #[test]
    fn defended_pawn_cannot_be_captured() {
        assert_probe("8/8/8/8/1p6/8/8/K2k4 b - - 0 1", KpkOutcome::Win, 7);
        assert_probe("8/8/8/8/2p5/8/8/K2k4 w - - 0 1", KpkOutcome::Win, 8);
        assert_probe("8/8/8/8/3p4/8/8/K2k4 w - - 0 1", KpkOutcome::Win, 8);
    }

    #[test]
    fn classic_kpk_win() {
        assert_probe("8/8/8/8/8/8/4P3/4K2k w - - 0 1", KpkOutcome::Win, 9);
    }

    // ---- Coverage and legality ---------------------------------------------

    #[test]
    fn wrong_material_is_unsupported() {
        warm_up();
        let pos = Position::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
            .expect("fen");
        assert_eq!(probe(&pos).outcome, KpkOutcome::Unsupported);
        // Two pawns.
        let pos = Position::from_fen("8/8/8/8/8/8/2P4P/K1k5 w - - 0 1").expect("fen");
        assert_eq!(probe(&pos).outcome, KpkOutcome::Unsupported);
        // No White king (parse fails outright; only the probe contract matters).
        assert!(Position::from_fen("8/8/8/8/8/8/P7/k7 w - - 0 1").is_err());
    }

    #[test]
    fn legality_rules() {
        // b2-pawn attacks a3: with the pawn side to move the defender may not
        // be in check (opposite check).
        assert!(!legal(0, 16, 9, false)); // wk a1, bk a3, pawn b2
        assert!(legal(0, 16, 9, true)); // defender to move may be in check
                                        // Kings may not be adjacent.
        assert!(!legal(0, 1, 52, false)); // a1, b1, e7
                                          // The pawn must stand on ranks 2..7.
        assert!(!legal(0, 16, 1, false)); // pawn b1
        assert!(!legal(0, 16, 56, false)); // pawn a8 (would be promoted)
                                           // No two pieces may share a square.
        assert!(!legal(0, 9, 9, true));
    }

    #[test]
    fn promotion_geometry() {
        // Recapture: defender adjacent to the promotion square, square undefended.
        assert!(promotion_recapturable(0, 53, 60)); // wk a1, bk f7, promo e8
        assert!(!promotion_wins(0, 53, 60));
        // Defender too far away.
        assert!(!promotion_recapturable(0, 55, 60)); // bk g7
        assert!(promotion_wins(0, 55, 60));
        // Defender adjacent but the square is defended by the pawn-side king.
        assert!(!promotion_recapturable(50, 52, 59)); // wk c7, bk e7, promo d8
        assert!(promotion_wins(50, 52, 59));
        // Double stalemate: wk a3, bk a1, promo b8.
        assert!(promotion_stalemates(16, 0, 57, true));
        assert!(promotion_stalemates(16, 0, 57, false));
        assert!(!promotion_wins(16, 0, 57));
    }

    // ---- Symmetries --------------------------------------------------------

    /// The probe is invariant under the file mirror and the colour flip
    /// (vertical flip with the colours swapped, keeping the pawn side to move).
    #[test]
    fn probe_is_symmetric() {
        warm_up();
        let flip = |s: usize| (7 - (s >> 3)) * 8 + (s & 7);
        let mut checked = 0u32;
        for wk in (0..64usize).step_by(7) {
            for bk in (0..64usize).step_by(11) {
                for pawn in (8..56usize).step_by(5) {
                    for pawn_black in [false, true] {
                        for stm_black in [false, true] {
                            let fen = fen_of(wk, bk, pawn, stm_black, pawn_black);
                            let Ok(pos) = Position::from_fen(&fen) else {
                                continue;
                            };
                            if !is_supported(&pos) {
                                continue;
                            }
                            let r = probe(&pos);
                            // File mirror.
                            let mirror = fen_of(
                                7 - (wk & 7) + (wk & !7),
                                7 - (bk & 7) + (bk & !7),
                                7 - (pawn & 7) + (pawn & !7),
                                stm_black,
                                pawn_black,
                            );
                            assert_eq!(probe_fen(&mirror), r, "file mirror of {fen}");
                            // Colour flip (vertical flip + colour swap): the
                            // pawn side and the defender keep their roles, the
                            // colours swap.
                            let role_stm = stm_black == pawn_black; // pawn side to move?
                            let (ps_k, d_k) = if pawn_black { (bk, wk) } else { (wk, bk) };
                            let (nps_k, nd_k) = (flip(ps_k), flip(d_k));
                            let (nwk, nbk) = if pawn_black {
                                (nps_k, nd_k) // the flipped pawn is White
                            } else {
                                (nd_k, nps_k) // the flipped pawn is Black
                            };
                            let nstm_black = if role_stm { !pawn_black } else { pawn_black };
                            let flipped = fen_of(nwk, nbk, flip(pawn), nstm_black, !pawn_black);
                            assert_eq!(probe_fen(&flipped), r, "colour flip of {fen}");
                            checked += 1;
                        }
                    }
                }
            }
        }
        assert!(checked > 100, "only {checked} positions checked");
    }

    // ---- Search overlay ----------------------------------------------------

    #[test]
    fn search_score_overlay() {
        warm_up();
        use crate::eval::DRAW_SCORE;
        // A won KPK scores the overlay floor at one ply to promotion, graded
        // by distance: safe promotion is 1 ply away.
        let pos = Position::from_fen("8/4P1k1/8/8/8/8/8/K7 w - - 0 1").expect("fen");
        assert_eq!(search_score(&pos), Some(WIN_OVERLAY_BASE));
        // The defender to move sees the same win with the opposite sign when
        // the defence cannot reach the recapture square in time.
        let pos = Position::from_fen("8/4P3/8/7k/8/8/8/K7 b - - 0 1").expect("fen");
        assert_eq!(search_score(&pos), Some(-(WIN_OVERLAY_BASE - 1)));
        // ...but with the defender king close enough to play Kf7!, attacking
        // the pawn and recapturing on e8, the position is a draw whatever the
        // clock says.
        let pos = Position::from_fen("8/4P1k1/8/8/8/8/8/K7 b - - 0 1").expect("fen");
        assert_eq!(search_score(&pos), Some(DRAW_SCORE));
        // A theoretical draw scores exactly DRAW_SCORE, whatever the clock.
        let pos = Position::from_fen("8/4Pk2/8/8/8/8/8/K7 w - - 0 1").expect("fen");
        assert_eq!(search_score(&pos), Some(DRAW_SCORE));
        let pos = Position::from_fen("8/4Pk2/8/8/8/8/8/K7 w - - 99 40").expect("fen");
        assert_eq!(search_score(&pos), Some(DRAW_SCORE));
        // A theoretical win is only used while the forced promotion arrives
        // before the fifty-move clock can reach 100 — except when the
        // promoting move is next (plies == 1): it resets the clock, so the win
        // is rule-safe at any clock.
        let pos = Position::from_fen("8/4P1k1/8/8/8/8/8/K7 w - - 98 40").expect("fen");
        assert_eq!(search_score(&pos), Some(WIN_OVERLAY_BASE));
        let pos = Position::from_fen("8/4P1k1/8/8/8/8/8/K7 w - - 99 40").expect("fen");
        assert_eq!(search_score(&pos), Some(WIN_OVERLAY_BASE));
        let pos = Position::from_fen("8/4P1k1/8/8/8/8/8/K7 w - - 100 40").expect("fen");
        assert_eq!(search_score(&pos), Some(WIN_OVERLAY_BASE));
        // The promotion ply resets the halfmove clock and must not count toward
        // the quiet run (review 2026-12-04). At 98 Black's waiting move reaches
        // only 99 and White's promotion resets the clock before any claim can
        // arise: the win stands. At 99 the waiting move reaches 100 and Black
        // claims the draw first: the overlay stays silent (conservative: it
        // never turns a claimable draw into a win).
        let pos = Position::from_fen("8/4P3/8/7k/8/8/8/K7 b - - 98 40").expect("fen");
        assert_eq!(search_score(&pos), Some(-(WIN_OVERLAY_BASE - 1)));
        let pos = Position::from_fen("8/4P3/8/7k/8/8/8/K7 b - - 99 40").expect("fen");
        assert_eq!(search_score(&pos), None);
        // Non-KPK material: no overlay, the ordinary evaluation decides.
        let pos = Position::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
            .expect("fen");
        assert_eq!(search_score(&pos), None);
    }

    /// The evaluator consults the overlay; the tuner's `breakdown` stays pure HCE.
    #[test]
    fn evaluator_uses_the_overlay_and_breakdown_stays_pure() {
        warm_up();
        use crate::eval::Evaluator;
        let mut ev = crate::eval::ClassicalEvaluator::frozen();
        let pos = Position::from_fen("8/4P1k1/8/8/8/8/8/K7 w - - 0 1").expect("fen");
        assert_eq!(ev.evaluate(&pos), WIN_OVERLAY_BASE);
        let pure = crate::eval::breakdown(&pos).total;
        assert!(pure.abs() < WIN_OVERLAY_BASE, "breakdown is HCE: {pure}");
        // A non-KPK position evaluates normally through both views.
        let pos = Position::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
            .expect("fen");
        assert_eq!(ev.evaluate(&pos), crate::eval::breakdown(&pos).total);
    }

    /// The realized value of one promotion move, scored the way the search
    /// scores it: terminal children (mate, stalemate, insufficient material)
    /// are draw/mate values, everything else negates the child evaluation.
    fn promotion_move_value(pos: &mut Position, m: crate::types::Move) -> i32 {
        let undo = pos.make_move(m);
        let value = {
            let legal = generate_legal(pos);
            if legal.is_empty() {
                if crate::movegen::in_check(pos) {
                    crate::eval::MATE_SCORE
                } else {
                    crate::eval::DRAW_SCORE // stalemate after the promotion
                }
            } else if pos.insufficient_material() {
                crate::eval::DRAW_SCORE // K+N/B versus K after an underpromotion
            } else {
                let mut ev = crate::eval::ClassicalEvaluator::frozen();
                use crate::eval::Evaluator;
                -ev.evaluate(pos)
            }
        };
        pos.unmake_move(m, &undo);
        value
    }

    /// The overlay floor must never reach the realized value of the winning
    /// promotion it stands for, or the search would prefer to shuffle the king
    /// instead of promoting (CodeRabbit Major, 2026-12-03). Checked over every
    /// legal state whose win is one ply from promotion.
    #[test]
    fn win_overlay_never_outranks_its_own_promotion() {
        warm_up();
        use crate::types::{PROMO_BISHOP, PROMO_KNIGHT, PROMO_QUEEN, PROMO_ROOK};
        let mut worst = i32::MAX;
        let mut worst_fen = String::new();
        for wk in 0..64usize {
            for bk in 0..64usize {
                for pawn in 8..56usize {
                    for &pawn_black in &[false, true] {
                        let fen = fen_of(wk, bk, pawn, pawn_black, pawn_black);
                        let Ok(mut pos) = Position::from_fen(&fen) else {
                            continue;
                        };
                        let r = probe(&pos);
                        if r.outcome != KpkOutcome::Win || r.plies != 1 {
                            continue;
                        }
                        let mut realized = i32::MIN;
                        for m in generate_legal(&mut pos).as_slice() {
                            if matches!(
                                m.promo,
                                PROMO_QUEEN | PROMO_ROOK | PROMO_KNIGHT | PROMO_BISHOP
                            ) {
                                realized = realized.max(promotion_move_value(&mut pos, *m));
                            }
                        }
                        assert!(
                            realized > i32::MIN,
                            "{fen}: a 1-ply win must have a promotion move"
                        );
                        if realized < worst {
                            worst = realized;
                            worst_fen = fen;
                        }
                    }
                }
            }
        }
        assert!(
            WIN_OVERLAY_BASE < worst,
            "WIN_OVERLAY_BASE = {WIN_OVERLAY_BASE} must be strictly below the weakest \
             winning promotion ({worst} at {worst_fen}), or the search delays its own \
             promotion"
        );
    }

    /// CodeRabbit Major regression (2026-12-03): at one ply to a winning
    /// promotion the search must promote, not shuffle the king. Before the
    /// promotion-consistent overlay this exact position played `a1b1`.
    #[test]
    fn search_promotes_instead_of_shuffling_the_king() {
        warm_up();
        use crate::search::{SearchLimits, Searcher};
        use crate::tt::TranspositionTable;
        use std::sync::atomic::AtomicBool;
        use std::sync::{Arc, Mutex};
        crate::attack::init_attacks();
        let mut pos = Position::from_fen("8/4P3/8/8/7k/8/8/K7 w - - 0 1").expect("fen");
        let stop = Arc::new(AtomicBool::new(false));
        let limits = Arc::new(Mutex::new(SearchLimits {
            max_depth: 1,
            max_nodes: u64::MAX,
            soft_ms: u64::MAX,
            hard_ms: u64::MAX,
            bank_ms: 0,
            infinite: false,
            ponder: false,
            endless: false,
            fixed_time: false,
            clock_origin: None,
            rebase_nodes_on_hit: false,
            mate_in: None,
            skill_level: crate::uci::SKILL_FULL_LEVEL,
        }));
        let mut tt = TranspositionTable::new(16);
        let result = Searcher::new(
            &mut tt,
            &stop,
            limits,
            &mut crate::history::Histories::new(),
        )
        .search_root(&mut pos, None, 1, &mut |_| {});
        assert_eq!(
            result.best_move.to_uci(),
            "e7e8q",
            "the winning promotion must be chosen over any king move"
        );
    }

    // ---- Exhaustive cross-check against the engine's move generator --------

    /// For every legal KPK position the solver's successor list must agree
    /// move-for-move with `crate::movegen` — a separate implementation of the
    /// rules. Promotion moves collapse into one leaf (win when
    /// [`promotion_wins`], otherwise a draw leaf); a capture of the pawn is the
    /// draw leaf `None`.
    #[test]
    fn successors_match_engine_movegen_on_every_legal_state() {
        warm_up();
        let mut states = 0u64;
        for wk in 0..64usize {
            for bk in 0..64usize {
                for pawn in 8..56usize {
                    for pawn_black in [false, true] {
                        for stm_black in [false, true] {
                            let fen = fen_of(wk, bk, pawn, stm_black, pawn_black);
                            let Ok(mut pos) = Position::from_fen(&fen) else {
                                continue;
                            };
                            let Some((cwk, cbk, cpawn, dtm, _)) = coordinates(&pos) else {
                                continue;
                            };
                            states += 1;
                            let succ = successors(cwk, cbk, cpawn, dtm);
                            let mut edges: Vec<Option<usize>> = Vec::new();
                            let mut promotions = 0u32;
                            for m in generate_legal(&mut pos).as_slice() {
                                let m = *m;
                                let undo = pos.make_move(m);
                                if m.promo != 0 {
                                    promotions += 1;
                                } else if let Some((w2, b2, p2, dtm2, _)) = coordinates(&pos) {
                                    edges.push(Some(canonical_index(w2, b2, p2, dtm2)));
                                } else {
                                    edges.push(None); // KxP into K versus K
                                }
                                pos.unmake_move(m, &undo);
                            }
                            if promotions != 0 {
                                assert_eq!(promotions, 4, "4 promotion moves expected: {fen}");
                                if promotion_wins(cwk, cbk, cpawn + 8) {
                                    // The winning promotion is the seeded 1-ply win leaf.
                                    let r = probe(&pos);
                                    assert_eq!(r.outcome, KpkOutcome::Win, "{fen}");
                                    assert_eq!(r.plies, 1, "{fen}");
                                } else {
                                    edges.push(None); // every promotion draws
                                }
                            }
                            let mut s = succ;
                            s.sort();
                            edges.sort();
                            assert_eq!(s, edges, "successor mismatch: {fen}");
                        }
                    }
                }
            }
        }
        // The enumeration itself must cover every legal KPK state.
        assert_eq!(states, 662_704);
    }
}
