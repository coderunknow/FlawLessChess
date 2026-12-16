//! Position state: bitboards, Zobrist hashing, make/unmake, FEN, draws.
//!
//! Invariants:
//! - `pieces[c*6+p]` are disjoint bitboards; `occ[c]` == OR of that color's piece bitboards;
//!   `occ_all == occ[0] | occ[1]`. Tests verify these via `debug_check_invariants`.
//! - `hash` is incremental and must always equal `zobrist_full()` (tested exhaustively via random games).
//! - `history` holds hashes of every position along the current path (seed hash + one push per make,
//!   popped on unmake). Used for repetition detection.

use crate::attack;
use crate::types::*;
use std::sync::LazyLock;

/// Necessary condition for a side's material to occur in a real game: at most 16 pieces including
/// the king, at most 8 pawns, and every piece beyond the starting set (queens above one, rooks,
/// bishops and knights above two) must come from a promoted pawn, so the total excess is at most the
/// number of missing pawns.
/// True when squares `a` and `b` lie on one rank, file or diagonal and `k` lies strictly on the
/// segment between them. Coordinates are (file, rank) with a1 = 0.
fn king_between_aligned(a: Square, b: Square, k: Square) -> bool {
    let (fa, ra) = (file_of(a) as i32, rank_of(a) as i32);
    let (fb, rb) = (file_of(b) as i32, rank_of(b) as i32);
    let (fk, rk) = (file_of(k) as i32, rank_of(k) as i32);
    let (df, dr) = (fb - fa, rb - ra);
    let aligned = df == 0 || dr == 0 || df.abs() == dr.abs();
    if !aligned {
        return false;
    }
    let collinear = (rk - ra) * df == (fk - fa) * dr;
    let within = fk >= fa.min(fb) && fk <= fa.max(fb) && rk >= ra.min(rb) && rk <= ra.max(rb);
    collinear && within && (fk, rk) != (fa, ra) && (fk, rk) != (fb, rb)
}

fn material_is_reachable(pos: &Position, color: usize) -> bool {
    let count = |piece: usize| popcount(pos.pieces[color * 6 + piece]) as i32;
    let pawns = count(PAWN);
    let total: i32 = (0..6).map(count).sum();
    let excess = (count(QUEEN) - 1).max(0)
        + (count(ROOK) - 2).max(0)
        + (count(BISHOP) - 2).max(0)
        + (count(KNIGHT) - 2).max(0);
    total <= 16 && pawns <= 8 && excess <= 8 - pawns
}

// ---------------- Zobrist ----------------

pub struct Zobrist {
    pub pieces: [[u64; 64]; 12],
    pub castling: [u64; 16],
    pub ep_file: [u64; 8],
    pub side: u64,
}

impl Zobrist {
    fn build() -> Self {
        let mut state: u64 = 0x9E37_79B9_7F4A_7C15 ^ 0xA076_1D64_78BD_642F;
        let mut next = move || {
            state = state.wrapping_add(0x9E37_79B9_7F4A_7C15);
            let mut z = state;
            z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
            z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
            z ^ (z >> 31)
        };
        let mut pieces = [[0u64; 64]; 12];
        for row in pieces.iter_mut() {
            for v in row.iter_mut() {
                *v = next();
            }
        }
        let mut castling = [0u64; 16];
        for v in castling.iter_mut() {
            *v = next();
        }
        let mut ep_file = [0u64; 8];
        for v in ep_file.iter_mut() {
            *v = next();
        }
        Zobrist {
            pieces,
            castling,
            ep_file,
            side: next(),
        }
    }
}

pub static ZOBRIST: LazyLock<Zobrist> = LazyLock::new(Zobrist::build);

#[inline]
fn zob_piece(pidx: usize, sq: Square) -> u64 {
    ZOBRIST.pieces[pidx][sq as usize]
}
#[inline]
fn zob_castling(c: u8) -> u64 {
    ZOBRIST.castling[c as usize]
}
#[inline]
fn zob_ep(file: u8) -> u64 {
    ZOBRIST.ep_file[file as usize]
}
#[inline]
fn zob_side() -> u64 {
    ZOBRIST.side
}

// ---------------- Undo ----------------

#[derive(Clone, Copy)]
pub struct Undo {
    pub captured: i8,      // -1 none, else PAWN..KING
    pub ep_captured: bool, // true if the capture was en passant
    pub castling: u8,
    pub ep: i8,
    pub halfmove: u16,
    pub fullmove: u32,
    pub hash: u64,
    pub ep_included: bool,
    pub(crate) history_pushed: bool,
}

// ---------------- Position ----------------

#[derive(Clone)]
pub struct Position {
    pub pieces: [u64; 12],
    pub occ: [u64; 2],
    pub occ_all: u64,
    pub side: usize,
    pub castling: u8,
    pub ep: i8, // -1 = none, else square index
    pub halfmove: u16,
    pub fullmove: u32,
    pub hash: u64,
    pub history: Vec<u64>,
    /// Cached FIDE "same position" ep-hash decision for the current position.
    /// Kept in sync with `hash` incrementally; `zobrist_full` recomputes it.
    pub ep_included: bool,
    /// Mailbox mirror of the bitboards: `board[sq]` is the piece index (color*6 + piece,
    /// 0..=11) of the piece standing on `sq`, or [`NO_PIECE`] when the square is empty.
    /// Maintained exclusively by [`add_piece`] / [`remove_piece`], so every mutation path
    /// (FEN setup, make/unmake, castling) keeps it in sync; `debug_check_invariants`
    /// verifies the mirror against the bitboards.
    pub board: [u8; 64],
}

/// `board[sq]` value for an empty square (never a valid piece index 0..=11).
pub const NO_PIECE: u8 = 255;

impl Position {
    pub fn startpos() -> Position {
        Self::from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
            .expect("startpos FEN must parse")
    }

    pub fn empty() -> Position {
        Position {
            pieces: [0; 12],
            occ: [0; 2],
            occ_all: 0,
            side: WHITE,
            castling: 0,
            ep: -1,
            halfmove: 0,
            fullmove: 1,
            hash: 0,
            history: Vec::new(),
            ep_included: false,
            board: [NO_PIECE; 64],
        }
    }

    #[inline]
    pub fn piece_on(&self, sq: Square) -> Option<(usize, usize)> {
        let pidx = self.board[sq as usize];
        if pidx == NO_PIECE {
            debug_assert!(self.occ_all & (1u64 << sq) == 0, "mailbox/bitboard desync");
            return None;
        }
        debug_assert!(
            self.occ_all & (1u64 << sq) != 0 && self.pieces[pidx as usize] & (1u64 << sq) != 0,
            "mailbox/bitboard desync"
        );
        Some(((pidx / 6) as usize, (pidx % 6) as usize))
    }

    // `color` and `piece` are passed separately instead of a packed `pidx = color*6 + piece`:
    // the occupancy colour is `pidx / 6`, and an integer division by 6 ran on every make/unmake
    // call (211M+ per bench run, the hottest mutation path). The caller always knows the colour,
    // so indexing `occ[color]` directly is value-identical and removes the division.
    #[inline]
    fn add_piece(&mut self, color: usize, piece: usize, sq: Square) {
        let b = 1u64 << sq;
        self.pieces[color * 6 + piece] |= b;
        self.occ[color] |= b;
        self.occ_all |= b;
        self.board[sq as usize] = (color * 6 + piece) as u8;
    }

    #[inline]
    fn remove_piece(&mut self, color: usize, piece: usize, sq: Square) {
        let b = !(1u64 << sq);
        self.pieces[color * 6 + piece] &= b;
        self.occ[color] &= b;
        self.occ_all &= b;
        self.board[sq as usize] = NO_PIECE;
    }

    /// Full Zobrist recomputation from scratch (used by tests to verify incremental hash).
    pub fn zobrist_full(&self) -> u64 {
        let mut h = 0u64;
        for color in 0..2 {
            for piece in 0..6 {
                let mut bits = self.pieces[color * 6 + piece];
                while bits != 0 {
                    let sq = bits.trailing_zeros() as Square;
                    h ^= zob_piece(color * 6 + piece, sq);
                    bits &= bits - 1;
                }
            }
        }
        h ^= zob_castling(self.castling);
        if let Some(f) = self.hash_ep() {
            h ^= zob_ep(f);
        }
        if self.side == BLACK {
            h ^= zob_side();
        }
        h
    }

    // ---------------- FEN ----------------

    pub fn from_fen(fen: &str) -> Result<Position, String> {
        let fields: Vec<&str> = fen.split_whitespace().collect();
        if fields.len() < 4 {
            return Err(format!(
                "fen: expected at least 4 fields, got {}",
                fields.len()
            ));
        }
        // A FEN has at most six fields (F-25): a seventh is garbage, not a silent extra.
        if fields.len() > 6 {
            return Err(format!(
                "fen: expected at most 6 fields, got {}",
                fields.len()
            ));
        }
        let mut pos = Position::empty();
        // piece placement
        let ranks: Vec<&str> = fields[0].split('/').collect();
        if ranks.len() != 8 {
            return Err("fen: placement must have 8 ranks".to_string());
        }
        for (ri, rank_str) in ranks.iter().enumerate() {
            // FEN ranks run from 8 to 1
            let rank = 7 - ri as i32;
            let mut file: i32 = 0;
            for ch in rank_str.chars() {
                if let Some(skip) = ch.to_digit(10) {
                    if skip == 0 {
                        return Err("fen: '0' is not a valid empty-run".to_string());
                    }
                    file += skip as i32;
                    if file > 8 {
                        return Err("fen: rank too wide".to_string());
                    }
                    continue;
                }
                let piece = PIECE_CHARS
                    .iter()
                    .position(|&p| p == ch.to_ascii_lowercase());
                let piece = match piece {
                    Some(p) => p,
                    None => return Err(format!("fen: invalid piece char {ch:?}")),
                };
                if file >= 8 {
                    return Err("fen: rank too wide".to_string());
                }
                let color = if ch.is_ascii_uppercase() {
                    WHITE
                } else {
                    BLACK
                };
                let sq = make_square(file as u8, rank as u8);
                pos.add_piece(color, piece, sq);
                file += 1;
            }
            if file != 8 {
                return Err(format!(
                    "fen: rank {} has width {}, expected 8",
                    8 - ri,
                    file
                ));
            }
        }
        // side to move
        pos.side = match fields[1] {
            "w" => WHITE,
            "b" => BLACK,
            _ => return Err("fen: side must be 'w' or 'b'".to_string()),
        };
        // castling
        pos.castling = 0;
        if fields[2] != "-" {
            for ch in fields[2].chars() {
                let bit = match ch {
                    'K' => CASTLE_WK,
                    'Q' => CASTLE_WQ,
                    'k' => CASTLE_BK,
                    'q' => CASTLE_BQ,
                    _ => return Err(format!("fen: invalid castling char {ch:?}")),
                };
                if pos.castling & bit != 0 {
                    return Err(format!("fen: duplicate castling letter {ch:?}"));
                }
                pos.castling |= bit;
            }
        }
        // en passant
        pos.ep = -1;
        if fields[3] != "-" {
            let b = fields[3].as_bytes();
            if b.len() != 2 {
                return Err("fen: en passant square must be two chars".to_string());
            }
            let file = b[0].wrapping_sub(b'a');
            let rank = b[1].wrapping_sub(b'1');
            if file > 7 || rank > 7 {
                return Err("fen: en passant square out of range".to_string());
            }
            let sq = make_square(file, rank);
            // The ep target rank/emptiness/backer must be consistent with a double pawn push:
            // White to move => ep on rank 6 with a BLACK pawn on rank 5 behind it; the reverse
            // for Black to move. The square itself must be empty and the backing pawn must be
            // the opponent's pawn. (An ep target with no legal capturer is legal, so we do NOT
            // require an adjacent friendly pawn.)
            let valid = match pos.side {
                WHITE => {
                    // ep on rank 6 (index 5); the black pawn that just double-pushed sits on rank 5
                    rank_of(sq) == 5
                        && pos.occ_all & (1u64 << sq) == 0
                        && pos.pieces[BLACK * 6 + PAWN] & (1u64 << (sq - 8)) != 0
                        // The double push came from the pawn's home square (rank 7), which must be
                        // empty now (F-52: `f6` with a bishop on `f7` was accepted).
                        && pos.occ_all & (1u64 << (sq + 8)) == 0
                }
                _ => {
                    // ep on rank 3 (index 2); the white pawn that just double-pushed sits on rank 4
                    rank_of(sq) == 2
                        && pos.occ_all & (1u64 << sq) == 0
                        && pos.pieces[WHITE * 6 + PAWN] & (1u64 << (sq + 8)) != 0
                        // The white double push came from rank 2, which must be empty now (F-52).
                        && pos.occ_all & (1u64 << (sq - 8)) == 0
                }
            };
            if !valid {
                return Err(
                    "fen: en passant square inconsistent with a legal double pawn push".to_string(),
                );
            }
            pos.ep = sq as i8;
        }
        // halfmove clock
        if fields.len() >= 5 {
            pos.halfmove = fields[4]
                .parse::<u16>()
                .map_err(|_| "fen: bad halfmove clock".to_string())?;
        }
        // An en-passant target exists only right after a double pawn push, and a pawn move resets
        // the halfmove clock, so the clock must be 0 (F-52: `... f6 100 1` was accepted).
        if pos.ep >= 0 && pos.halfmove != 0 {
            return Err(
                "fen: en passant square requires halfmove clock 0 (a double pawn push resets it)"
                    .to_string(),
            );
        }
        // The fullmove counter is one-based in FEN and increments after Black's move.
        if fields.len() >= 6 {
            pos.fullmove = fields[5]
                .parse::<u32>()
                .map_err(|_| "fen: bad fullmove number".to_string())?;
            if pos.fullmove == 0 {
                return Err("fen: fullmove number must be at least 1".to_string());
            }
        }
        // legality: exactly one king per side, kings not adjacent, side not in check w/o it being their turn to move... (basic)
        let pawns_home = (pos.pieces[WHITE * 6 + PAWN] & (RANK_1 | RANK_8))
            | (pos.pieces[BLACK * 6 + PAWN] & (RANK_1 | RANK_8));
        if pawns_home != 0 {
            return Err("fen: pawns cannot be on back ranks".to_string());
        }
        let wk = pos.pieces[WHITE * 6 + KING].count_ones();
        let bk = pos.pieces[BLACK * 6 + KING].count_ones();
        if wk != 1 || bk != 1 {
            return Err("fen: exactly one king per side required".to_string());
        }
        if attack::king_attacks(lsb(pos.pieces[WHITE * 6 + KING])) & pos.pieces[BLACK * 6 + KING]
            != 0
        {
            return Err("fen: kings adjacent".to_string());
        }
        // Material must be reachable in a real game. Move generation and the fixed-size move list
        // rely on these limits (see `types::MOVE_LIST_CAPACITY`); arbitrary piece counts are rejected.
        for color in [WHITE, BLACK] {
            if !material_is_reachable(&pos, color) {
                return Err(format!(
                    "fen: impossible material for {} (at most 16 pieces, 8 pawns, and no more promoted pieces than missing pawns)",
                    if color == WHITE { "white" } else { "black" }
                ));
            }
        }
        // Illegal position: the side to move may never be giving check to the opponent's king
        // (that would mean the opponent failed to respond to check). Reject — move generation
        // assumes the opponent's king is never en prise (it may emit moves capturing it).
        let opp_king_sq = lsb(pos.pieces[(1 - pos.side) * 6 + KING]);
        if pos.is_attacked(opp_king_sq, pos.side) {
            return Err("fen: side to move is attacking the opponent's king".to_string());
        }
        // Checks against the side to move: a legal position has at most two checkers, and two
        // checkers may not lie on one line with the king between them (that would need a piece
        // to move from one side of the king to the other). Found by differential testing against
        // python-chess (`chess.STATUS_IMPOSSIBLE_CHECK`).
        let our_king_sq = lsb(pos.pieces[pos.side * 6 + KING]);
        let checkers = pos.attackers_to(our_king_sq, pos.occ_all, 1 - pos.side);
        if popcount(checkers) > 2 {
            return Err("fen: impossible check (more than two checkers)".to_string());
        }
        if popcount(checkers) == 2 {
            let (a, b) = (lsb(checkers), (63 - checkers.leading_zeros()) as Square);
            if king_between_aligned(a, b, our_king_sq) {
                return Err(
                    "fen: impossible check (two checkers on one line through the king)".to_string(),
                );
            }
        }
        pos.ep_included = pos.ep >= 0 && pos.hash_ep().is_some();
        pos.hash = pos.zobrist_full();
        pos.history = vec![pos.hash];
        Ok(pos)
    }

    pub fn to_fen(&self) -> String {
        let mut s = String::with_capacity(90);
        for ri in 0..8 {
            let rank = 7 - ri;
            let mut empty = 0;
            for file in 0..8 {
                let sq = make_square(file, rank);
                match self.piece_on(sq) {
                    None => empty += 1,
                    Some((color, piece)) => {
                        if empty > 0 {
                            s.push(char::from_digit(empty, 10).unwrap());
                            empty = 0;
                        }
                        let ch = PIECE_CHARS[piece];
                        s.push(if color == WHITE {
                            ch.to_ascii_uppercase()
                        } else {
                            ch
                        });
                    }
                }
            }
            if empty > 0 {
                s.push(char::from_digit(empty, 10).unwrap());
            }
            if ri != 7 {
                s.push('/');
            }
        }
        s.push(' ');
        s.push(if self.side == WHITE { 'w' } else { 'b' });
        s.push(' ');
        if self.castling == 0 {
            s.push('-');
        } else {
            if self.castling & CASTLE_WK != 0 {
                s.push('K')
            }
            if self.castling & CASTLE_WQ != 0 {
                s.push('Q')
            }
            if self.castling & CASTLE_BK != 0 {
                s.push('k')
            }
            if self.castling & CASTLE_BQ != 0 {
                s.push('q')
            }
        }
        s.push(' ');
        // FEN en-passant field follows the same FIDE "same position" rule as the hash: the target
        // square is written only when a legal en-passant capture actually exists (`ep_included`),
        // not merely because a double pawn push just happened. Writing it unconditionally (the old
        // behaviour) advertised a capture the position does not have, so the engine's own FEN
        // disagreed with python-chess and with the engine's hash/repetition semantics.
        if self.ep < 0 || !self.ep_included {
            s.push('-');
        } else {
            let ep = self.ep as Square;
            s.push((b'a' + file_of(ep)) as char);
            s.push((b'1' + rank_of(ep)) as char);
        }
        s.push(' ');
        s.push_str(&self.halfmove.to_string());
        s.push(' ');
        s.push_str(&self.fullmove.to_string());
        s
    }

    // ---------------- attacked? ----------------

    /// True if square `sq` is attacked by any piece of `by_side`.
    pub fn is_attacked(&self, sq: Square, by_side: usize) -> bool {
        let occ = self.occ_all;
        let base = by_side * 6;
        let pawns = self.pieces[base + PAWN];
        let knights = self.pieces[base + KNIGHT];
        let bishops = self.pieces[base + BISHOP];
        let rooks = self.pieces[base + ROOK];
        let queens = self.pieces[base + QUEEN];
        let kings = self.pieces[base + KING];
        // pawns that attack `sq` are on the squares from which that side's pawn attacks `sq`
        let pawn_attackers = if by_side == WHITE {
            attack::PAWN_ATTACKS_BLACK[sq as usize] // white pawns attack diagonally up; a white pawn attacks `sq` if it stands where a black pawn would attack... see note
        } else {
            attack::PAWN_ATTACKS_WHITE[sq as usize]
        };
        if pawn_attackers & pawns != 0 {
            return true;
        }
        if attack::KNIGHT_ATTACKS[sq as usize] & knights != 0 {
            return true;
        }
        if attack::KING_ATTACKS[sq as usize] & kings != 0 {
            return true;
        }
        // Sliders: what squares could attack `sq` along the lines. The magic lookup is skipped
        // when the side has no piece that moves along that geometry at all (an AND with an empty
        // set is zero): endgames without bishops/queens on one side are common enough to matter,
        // and this is value-identical because the skipped result could only ever be 0.
        let diag_sliders = bishops | queens;
        if diag_sliders != 0 && attack::bishop_attacks(sq, occ) & diag_sliders != 0 {
            return true;
        }
        let orth_sliders = rooks | queens;
        if orth_sliders == 0 {
            return false;
        }
        attack::rook_attacks(sq, occ) & orth_sliders != 0
    }

    // ---------------- make / unmake ----------------

    /// Apply a legal move, returning the undo record. The move MUST be legal (pseudo-legal or castle);
    /// legality is verified by callers via make + own-king check.
    pub fn make_move(&mut self, m: Move) -> Undo {
        self.make_move_with_history(m, true)
    }

    /// Apply a temporary move for legality probes or perft, whose callers never consult repetition
    /// history. The undo record keeps the real game/search history untouched on both make and unmake.
    #[inline]
    pub(crate) fn make_move_untracked(&mut self, m: Move) -> Undo {
        self.make_move_with_history(m, false)
    }

    #[inline]
    fn make_move_with_history(&mut self, m: Move, record_history: bool) -> Undo {
        #[cfg(feature = "profile-search")]
        {
            crate::prof::timers::bump(&crate::prof::timers::MAKE_CALLS);
            crate::prof::timers::time(&crate::prof::timers::MAKE_NS, || {
                self.make_move_inner(m, record_history)
            })
        }
        #[cfg(not(feature = "profile-search"))]
        {
            self.make_move_inner(m, record_history)
        }
    }

    fn make_move_inner(&mut self, m: Move, record_history: bool) -> Undo {
        let mut undo = Undo {
            captured: -1,
            ep_captured: false,
            castling: self.castling,
            ep: self.ep,
            halfmove: self.halfmove,
            fullmove: self.fullmove,
            hash: self.hash,
            ep_included: self.ep_included,
            history_pushed: record_history,
        };
        let us = self.side;
        let them = 1 - us;
        let from_b = bb(m.from);
        let to_b = bb(m.to);

        // Identify the moving piece (mailbox: O(1); debug builds re-check against bitboards).
        // `board` holds the full piece index (color*6 + piece), so no color offset is added.
        let pidx = self.board[m.from as usize] as usize;
        debug_assert!(
            pidx != NO_PIECE as usize && pidx / 6 == us && self.pieces[pidx] & from_b != 0,
            "make_move: no piece on from-square"
        );
        let moved = pidx % 6;

        // En passant capture?
        let is_ep = moved == PAWN
            && self.ep >= 0
            && m.to as i8 == self.ep
            && file_of(m.from) != file_of(m.to)
            && self.occ_all & to_b == 0;
        let cap_sq = if is_ep { m.to ^ 8 } else { m.to };
        let cap_b = 1u64 << cap_sq;

        // Capture (normal or ep)?
        undo.ep_captured = is_ep;
        if is_ep || self.occ_all & to_b != 0 {
            // `board` holds the full piece index; the captured piece must belong to `them`.
            let cap = self.board[cap_sq as usize] as usize;
            debug_assert!(
                cap != NO_PIECE as usize && cap / 6 == them && self.pieces[cap] & cap_b != 0,
                "make_move: no piece on capture square"
            );
            self.remove_piece(them, cap - 6 * them, cap_sq);
            self.hash ^= zob_piece(cap, cap_sq);
            undo.captured = (cap % 6) as i8;
        }

        // Remove the moving piece from `from`.
        self.remove_piece(us, moved, m.from);
        self.hash ^= zob_piece(pidx, m.from);

        // Place on `to` (promotion-aware).
        if m.promo != PROMO_NONE {
            let placed = promo_piece_type(m.promo);
            self.add_piece(us, placed, m.to);
            self.hash ^= zob_piece(us * 6 + placed, m.to);
        } else {
            self.add_piece(us, moved, m.to);
            self.hash ^= zob_piece(pidx, m.to);
        }

        // Castling: move the rook too.
        if moved == KING && file_of(m.from).abs_diff(file_of(m.to)) == 2 {
            let (rook_from, rook_to) = if file_of(m.to) == 6 {
                (m.to + 1, m.to - 1) // kingside: h-file rook to f-file
            } else {
                (m.to - 2, m.to + 1) // queenside: a-file rook to d-file (to = c-file)
            };
            let ridx = us * 6 + ROOK;
            self.remove_piece(us, ROOK, rook_from);
            self.add_piece(us, ROOK, rook_to);
            self.hash ^= zob_piece(ridx, rook_from) ^ zob_piece(ridx, rook_to);
        }

        // Update castling rights.
        let mut new_castling = self.castling;
        if moved == KING {
            new_castling &= if us == WHITE {
                !(CASTLE_WK | CASTLE_WQ)
            } else {
                !(CASTLE_BK | CASTLE_BQ)
            };
        }
        // Rook moved away from, or captured on, its original square.
        let rook_homes = [
            (A1, CASTLE_WQ),
            (H1, CASTLE_WK),
            (A8, CASTLE_BQ),
            (H8, CASTLE_BK),
        ];
        for (sq_h, right) in rook_homes {
            if m.from == sq_h || cap_sq == sq_h {
                new_castling &= !right;
            }
        }
        if new_castling != self.castling {
            self.hash ^= zob_castling(self.castling) ^ zob_castling(new_castling);
            self.castling = new_castling;
        }

        // En passant square. The hash side of ep is handled AFTER the side flip below,
        // because whether the ep file belongs in the hash depends on the side to move.
        let old_ep = self.ep;
        let old_ep_included = self.ep_included;
        self.ep = -1;
        if moved == PAWN && m.from.abs_diff(m.to) == 16 {
            self.ep = ((m.from + m.to) / 2) as i8;
        }
        // Clocks.
        if moved == PAWN || undo.captured >= 0 {
            self.halfmove = 0;
        } else {
            self.halfmove = self.halfmove.saturating_add(1);
        }
        if us == BLACK {
            // Saturating (F-29): a FEN may give any u32; a debug build panicked here at u32::MAX.
            self.fullmove = self.fullmove.saturating_add(1);
        }

        // Side to move.
        self.hash ^= zob_side();
        self.side = them;

        // Ep hash (FIDE "same position" semantics): remove the old inclusion, then add
        // the new one (computable only after the side flip).
        if old_ep >= 0 && old_ep_included {
            self.hash ^= zob_ep(file_of(old_ep as Square));
        }
        let new_ep_included = if self.ep >= 0 {
            self.hash_ep().is_some()
        } else {
            false
        };
        if self.ep >= 0 && new_ep_included {
            self.hash ^= zob_ep(file_of(self.ep as Square));
        }
        self.ep_included = new_ep_included;

        #[cfg(feature = "alloc-probe")]
        let _mkp = crate::ALLOC_COUNT.load(std::sync::atomic::Ordering::Relaxed);
        if record_history {
            self.history.push(self.hash);
        }
        #[cfg(feature = "alloc-probe")]
        crate::search::alloc_probe::MAKE_ALL.fetch_add(
            crate::ALLOC_COUNT
                .load(std::sync::atomic::Ordering::Relaxed)
                .saturating_sub(_mkp),
            std::sync::atomic::Ordering::Relaxed,
        );
        undo
    }

    /// Undo a move applied by [`Position::make_move`] or [`Position::make_move_untracked`].
    pub fn unmake_move(&mut self, m: Move, undo: &Undo) {
        #[cfg(feature = "profile-search")]
        crate::prof::timers::time(&crate::prof::timers::UNMAKE_NS, || {
            self.unmake_move_inner(m, undo)
        });
        #[cfg(not(feature = "profile-search"))]
        self.unmake_move_inner(m, undo);
    }

    fn unmake_move_inner(&mut self, m: Move, undo: &Undo) {
        if undo.history_pushed {
            let popped = self.history.pop();
            debug_assert_eq!(popped, Some(self.hash));
        }
        let them = self.side;
        let us = 1 - them; // the mover

        // Restore scalar state from the undo record first.
        self.side = us;
        self.castling = undo.castling;
        self.ep = undo.ep;
        self.halfmove = undo.halfmove;
        self.fullmove = undo.fullmove;
        self.ep_included = undo.ep_included;

        // What is standing on m.to now?
        let on_to = self.piece_on(m.to);
        let (placed_color, placed_piece) = on_to.expect("unmake: nothing on destination");
        debug_assert_eq!(placed_color, us);

        if m.promo != PROMO_NONE {
            // remove promoted piece, restore pawn on `from`
            self.remove_piece(us, placed_piece, m.to);
            self.add_piece(us, PAWN, m.from);
        } else {
            self.remove_piece(us, placed_piece, m.to);
            self.add_piece(us, placed_piece, m.from);
        }

        // Restore castle rook.
        if placed_piece == KING
            && m.promo == PROMO_NONE
            && file_of(m.from).abs_diff(file_of(m.to)) == 2
        {
            let (rook_from, rook_to) = if file_of(m.to) == 6 {
                (m.to + 1, m.to - 1)
            } else {
                (m.to - 2, m.to + 1)
            };
            self.remove_piece(us, ROOK, rook_to);
            self.add_piece(us, ROOK, rook_from);
        }

        // Restore the captured piece.
        if undo.captured >= 0 {
            let cap = undo.captured as usize;
            let cap_sq = if undo.ep_captured { m.to ^ 8 } else { m.to };
            self.add_piece(them, cap, cap_sq);
        }

        // Restore hash from the undo record (unconditionally correct).
        self.hash = undo.hash;
    }

    fn debug_assert_restored_hash(&self) {
        debug_assert_eq!(self.hash, self.zobrist_full());
    }

    /// Debug invariant check (used in tests).
    pub fn debug_check_invariants(&self) {
        let mut occ = [0u64; 2];
        for (color, o) in occ.iter_mut().enumerate() {
            for piece in 0..6 {
                *o |= self.pieces[color * 6 + piece];
            }
        }
        assert_eq!(occ[0], self.occ[0], "white occupancy mismatch");
        assert_eq!(occ[1], self.occ[1], "black occupancy mismatch");
        assert_eq!(occ[0] | occ[1], self.occ_all, "total occupancy mismatch");
        // no square may hold two pieces of same color group... (pieces are disjoint by construction)
        for i in 0..12 {
            for j in (i + 1)..12 {
                assert_eq!(
                    self.pieces[i] & self.pieces[j],
                    0,
                    "overlapping piece bitboards {i} {j}"
                );
            }
        }
        // The mailbox must mirror the bitboards exactly.
        for (sq, entry) in self.board.iter().enumerate() {
            let b = 1u64 << sq;
            let expect = if self.occ_all & b == 0 {
                NO_PIECE
            } else {
                let found = self
                    .pieces
                    .iter()
                    .position(|&bb| bb & b != 0)
                    .map(|p| p as u8);
                debug_assert!(found.is_some(), "occupied square with no piece");
                found.unwrap_or(NO_PIECE)
            };
            assert_eq!(entry, &expect, "mailbox mismatch on square {sq}");
        }
        assert_eq!(self.hash, self.zobrist_full(), "hash mismatch");
    }

    // ---------------- repetition / draws ----------------

    /// True when the en passant target square can actually be captured in this position
    /// (a side-to-move pawn on an adjacent file, and the capture passes legality — e.g. not
    /// pseudo-legal only because of a rank pin). FIDE "same position" excludes ep targets that
    /// cannot be captured to, so the hash mirrors that rule.
    fn ep_capture_available(&self) -> bool {
        if self.ep < 0 {
            return false;
        }
        let ep = self.ep as Square;
        let ep_file = file_of(ep) as i32;
        let us = self.side;
        let them = 1 - us;
        // white to move captures onto rank 6 from rank 5; black to move onto rank 3 from rank 4
        let pawn_rank = if us == WHITE { 4 } else { 3 };
        let our_pawns = self.pieces[us * 6 + PAWN];
        let king = self.pieces[us * 6 + KING];
        if king == 0 {
            return false;
        }
        let ksq = king.trailing_zeros() as Square;
        for d in [-1i32, 1] {
            let f = ep_file + d;
            if !(0..=7).contains(&f) {
                continue;
            }
            let from = make_square(f as u8, pawn_rank);
            if our_pawns & (1u64 << from) == 0 {
                continue;
            }
            // Exact legality of this one capture (FIDE "same position" rule): after the pawn
            // moves from `from` to `ep` and the en-passant victim leaves `cap`, our king must
            // not be attacked. Equivalent to the full legal-move probe, without cloning the
            // position or its history (R-03).
            let cap = make_square(ep_file as u8, pawn_rank);
            let occ = (self.occ_all & !(1u64 << from) & !(1u64 << cap)) | (1u64 << ep);
            let enemy = |t: usize| self.pieces[them * 6 + t] & !(1u64 << cap);
            let attacked = (if them == BLACK {
                attack::PAWN_ATTACKS_WHITE[ksq as usize]
            } else {
                attack::PAWN_ATTACKS_BLACK[ksq as usize]
            } & enemy(PAWN)
                != 0)
                || (attack::KNIGHT_ATTACKS[ksq as usize] & enemy(KNIGHT) != 0)
                || (attack::KING_ATTACKS[ksq as usize] & enemy(KING) != 0)
                || (attack::bishop_attacks(ksq, occ) & (enemy(BISHOP) | enemy(QUEEN)) != 0)
                || (attack::rook_attacks(ksq, occ) & (enemy(ROOK) | enemy(QUEEN)) != 0);
            if !attacked {
                return true;
            }
        }
        false
    }

    /// Ep file to include in the hash, if any (FIDE "same position" semantics).
    fn hash_ep(&self) -> Option<u8> {
        if self.ep < 0 || !self.ep_capture_available() {
            return None;
        }
        Some(file_of(self.ep as Square))
    }

    /// Count how many times the current hash appears in the reversible portion of `history`
    /// (excluding the current position). A pawn move or capture resets `halfmove`, and a position
    /// before that irreversible move cannot have the same hash, so older entries are irrelevant.
    pub fn repetition_count(&self) -> usize {
        let cur = self.hash;
        self.history
            .iter()
            .rev()
            .take((self.halfmove as usize).saturating_add(1))
            .filter(|&&h| h == cur)
            .count()
            .saturating_sub(1)
    }

    /// A position is a draw by repetition for search purposes if a repetition has occurred
    /// along the game/search path (2-fold). (Search treats any prior occurrence as a draw;
    /// stricter 3-fold/5-fold adjudication happens in the match runner.)
    ///
    /// Early-exits at the second matching hash: `repetition_count() >= 1` is exactly
    /// `count >= 2` (the count includes the current position and subtracts it), and the
    /// scan never needs to know about a third or later occurrence.
    pub fn is_repetition(&self) -> bool {
        #[cfg(feature = "profile-search")]
        let _t0 = std::time::Instant::now();
        #[cfg(feature = "profile-search")]
        {
            crate::prof::timers::REP_CALLS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
        let cur = self.hash;
        // Scan the last `halfmove + 1` history entries, newest first, with direct indexing.
        // Value-identical to the iterator form (`.iter().rev().take(n)`): the same entries in the
        // same order, the same early exit at the second match. Direct indexing drops the
        // iterator-adapter chain (`rev` + `take`) from this per-node scan, which the profile shows
        // is on the hot path (a 12-position depth-10 bench makes ~22M calls). `n` is clamped to the
        // actual history length so the loop never underflows `i` when the clock exceeds the history.
        let hist = &self.history;
        let len = hist.len();
        // Scan the newest `halfmove + 1` entries, i.e. distances 0 ..= halfmove back from the
        // newest entry. `hist[len - 1]` IS the current position, so every match is a prior
        // occurrence and the first one already answers the question (the historical loop counted
        // matches and subtracted the current entry; that arithmetic is equivalent).
        //
        // Distances are NOT limited to even values: a search null move flips the side to move
        // without pushing a history entry, so the entries around it are not strictly alternating
        // and a repeat at an odd distance is reachable (pinned by
        // `null_move_search_does_not_claim_game_history_repetition`).
        let max_d = (self.halfmove as usize).min(len.saturating_sub(1));
        let mut d = 1usize;
        while d <= max_d {
            if hist[len - 1 - d] == cur {
                #[cfg(feature = "profile-search")]
                crate::prof::timers::REP_NS.fetch_add(
                    _t0.elapsed().as_nanos() as u64,
                    std::sync::atomic::Ordering::Relaxed,
                );
                return true;
            }
            d += 1;
        }
        #[cfg(feature = "profile-search")]
        crate::prof::timers::REP_NS.fetch_add(
            _t0.elapsed().as_nanos() as u64,
            std::sync::atomic::Ordering::Relaxed,
        );
        false
    }

    /// Fifty-move rule: 100 halfmoves without pawn move or capture.
    pub fn is_fifty_move(&self) -> bool {
        self.halfmove >= 100
    }

    pub fn insufficient_material(&self) -> bool {
        #[cfg(feature = "profile-search")]
        let _t0 = std::time::Instant::now();
        #[cfg(feature = "profile-search")]
        {
            crate::prof::timers::IM_CALLS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        }
        let occ_all = self.occ_all;
        let base_pawns = self.pieces[PAWN] | self.pieces[6 + PAWN];
        let rooks = self.pieces[ROOK] | self.pieces[6 + ROOK];
        let queens = self.pieces[QUEEN] | self.pieces[6 + QUEEN];
        if (base_pawns | rooks | queens) != 0 {
            #[cfg(feature = "profile-search")]
            crate::prof::timers::IM_NS.fetch_add(
                _t0.elapsed().as_nanos() as u64,
                std::sync::atomic::Ordering::Relaxed,
            );
            return false;
        }
        let wn = popcount(self.pieces[WHITE * 6 + KNIGHT]);
        let bn = popcount(self.pieces[BLACK * 6 + KNIGHT]);
        let wb = popcount(self.pieces[WHITE * 6 + BISHOP]);
        let bb_ = popcount(self.pieces[BLACK * 6 + BISHOP]);
        let minors = wn + bn + wb + bb_;
        // Exactly one minor piece on the board: K+minor v K can never mate (FIDE dead position).
        if minors == 1 {
            #[cfg(feature = "profile-search")]
            crate::prof::timers::IM_NS.fetch_add(
                _t0.elapsed().as_nanos() as u64,
                std::sync::atomic::Ordering::Relaxed,
            );
            return true;
        }
        // Only bishops (no knights) and every bishop on the same square color: dead.
        if wn == 0 && bn == 0 {
            let mut bishops = self.pieces[WHITE * 6 + BISHOP] | self.pieces[BLACK * 6 + BISHOP];
            if bishops == 0 {
                #[cfg(feature = "profile-search")]
                crate::prof::timers::IM_NS.fetch_add(
                    _t0.elapsed().as_nanos() as u64,
                    std::sync::atomic::Ordering::Relaxed,
                );
                return true; // bare kings
            }
            let mut parity: u8 = 0;
            while bishops != 0 {
                let sq = lsb(bishops);
                parity |= 1u8 << (((sq & 7) + (sq >> 3)) & 1);
                bishops &= bishops - 1;
            }
            if parity.count_ones() == 1 {
                #[cfg(feature = "profile-search")]
                crate::prof::timers::IM_NS.fetch_add(
                    _t0.elapsed().as_nanos() as u64,
                    std::sync::atomic::Ordering::Relaxed,
                );
                return true;
            }
        }
        let _ = occ_all;
        #[cfg(feature = "profile-search")]
        crate::prof::timers::IM_NS.fetch_add(
            _t0.elapsed().as_nanos() as u64,
            std::sync::atomic::Ordering::Relaxed,
        );
        false
    }

    pub fn legal_hash_recompute_matches(&self) -> bool {
        self.hash == self.zobrist_full()
    }

    pub fn debug_hash_check(&self) {
        self.debug_assert_restored_hash();
    }

    /// Apply a null move (side to move passes). MUST be undone with `unmake_null_move`.
    /// Not recorded in `history` (repetition detection across null moves is not meaningful here).
    pub fn make_null_move(&mut self) {
        // The ep file lives in the hash only when it was actually included
        // (FIDE same-position semantics); remove it only then.
        if self.ep >= 0 && self.ep_included {
            self.hash ^= zob_ep(file_of(self.ep as Square));
        }
        self.ep = -1;
        self.ep_included = false;
        self.hash ^= zob_side();
        self.side = 1 - self.side;
    }

    /// Undo a null move. `prev_ep` and `prev_ep_included` are the ep state saved
    /// before `make_null_move` (the caller keeps both).
    pub fn unmake_null_move(&mut self, prev_ep: i8, prev_ep_included: bool) {
        self.side = 1 - self.side;
        self.ep = prev_ep;
        self.ep_included = prev_ep_included;
        self.hash ^= zob_side();
        if prev_ep >= 0 && prev_ep_included {
            self.hash ^= zob_ep(file_of(prev_ep as Square));
        }
    }

    /// True if `color` has non-pawn material (used to guard null-move pruning).
    pub fn has_non_pawn_material(&self, color: usize) -> bool {
        let b = color * 6;
        let occ = self.pieces[b + KNIGHT]
            | self.pieces[b + BISHOP]
            | self.pieces[b + ROOK]
            | self.pieces[b + QUEEN];
        occ != 0
    }

    /// King square of a color.
    pub fn king_sq(&self, color: usize) -> Square {
        lsb(self.pieces[color * 6 + KING])
    }

    /// All pieces attacking `sq` for `by_side` (as a bitboard).
    pub fn attackers_to(&self, sq: Square, occ: u64, by_side: usize) -> u64 {
        let base = by_side * 6;
        let mut att = 0u64;
        att |= if by_side == WHITE {
            attack::PAWN_ATTACKS_BLACK[sq as usize]
        } else {
            attack::PAWN_ATTACKS_WHITE[sq as usize]
        } & self.pieces[base + PAWN];
        att |= attack::KNIGHT_ATTACKS[sq as usize] & self.pieces[base + KNIGHT];
        att |= attack::KING_ATTACKS[sq as usize] & self.pieces[base + KING];
        // The magic lookups are the expensive part of this scan, and a side with no bishop and no
        // queen (or no rook and no queen) has an empty diagonal (orthogonal) attack set by
        // definition. Skipping the lookup when the side owns no piece on that geometry is
        // value-identical — the masked result could only ever be 0 — and saves a table probe in
        // the many endgames where one geometry is empty. Runs once per node from
        // `king_check_facts`, so it is on the hot path.
        let diag_sliders = self.pieces[base + BISHOP] | self.pieces[base + QUEEN];
        if diag_sliders != 0 {
            att |= diag_sliders & attack::bishop_attacks(sq, occ);
        }
        let orth_sliders = self.pieces[base + ROOK] | self.pieces[base + QUEEN];
        if orth_sliders != 0 {
            att |= orth_sliders & attack::rook_attacks(sq, occ);
        }
        att
    }
}

#[cfg(test)]
mod ep_legality_tests {
    use super::*;

    /// Reference implementation: full legal-move probe on a clone (the pre-R-03 code).
    fn reference(pos: &Position) -> bool {
        if pos.ep < 0 {
            return false;
        }
        let ep = pos.ep as Square;
        let ep_file = file_of(ep) as i32;
        let us = pos.side;
        let pawn_rank = if us == WHITE { 4 } else { 3 };
        let our_pawns = pos.pieces[us * 6 + PAWN];
        for d in [-1i32, 1] {
            let f = ep_file + d;
            if !(0..=7).contains(&f) {
                continue;
            }
            let from = make_square(f as u8, pawn_rank);
            if our_pawns & (1u64 << from) == 0 {
                continue;
            }
            let mut probe = pos.clone();
            let legal = crate::movegen::generate_legal(&mut probe);
            if legal
                .iter()
                .any(|m| m.from == from as Square && m.to == ep && m.promo == PROMO_NONE)
            {
                return true;
            }
        }
        false
    }

    fn walk(pos: &mut Position, depth: u32, checked: &mut u64) {
        if pos.ep >= 0 {
            assert_eq!(
                pos.ep_capture_available(),
                reference(pos),
                "ep legality mismatch at {}",
                pos.to_fen()
            );
            *checked += 1;
        }
        if depth == 0 {
            return;
        }
        let moves: Vec<Move> = crate::movegen::generate_legal(pos)
            .iter()
            .copied()
            .collect();
        for m in moves {
            let undo = pos.make_move(m);
            walk(pos, depth - 1, checked);
            pos.unmake_move(m, &undo);
        }
    }

    /// R-03: the fast ep legality probe must agree with the full legal-move probe.
    #[test]
    fn fast_ep_probe_matches_full_legality() {
        let fens = [
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
            "8/8/8/8/k2Pp2Q/8/8/3K4 b - d3 0 1",
            "8/8/8/KPpr4/8/8/8/k7 w - c6 0 1",
            "rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 3",
        ];
        let mut checked = 0u64;
        for fen in fens {
            let mut pos = Position::from_fen(fen).expect("fen");
            walk(&mut pos, 3, &mut checked);
        }
        assert!(checked > 1000, "too few ep positions exercised: {checked}");
    }

    #[test]
    fn castling_letters_are_checked_for_form() {
        // Valid rights (incl. the classic all-rights start) are accepted.
        for fen in [
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "4k3/8/8/8/8/8/8/R3K3 w Q - 0 1",
            "4k3/8/8/8/8/8/8/4K3 w - - 0 1",
        ] {
            assert!(
                Position::from_fen(fen).is_ok(),
                "rejected valid rights: {fen}"
            );
        }
        // A duplicated letter is malformed (F-25). Stale rights (no rook, king off its square) are
        // NOT refused: tests/correctness.rs pins that they never produce a castling move (AUDIT-FEN-02).
        assert!(Position::from_fen("4k3/8/8/8/8/8/8/4K3 w KK - 0 1").is_err());
    }

    #[test]
    fn fen_with_extra_trailing_field_is_refused() {
        assert!(Position::from_fen("4k3/8/8/8/8/8/8/4K3 w - - 0 1").is_ok());
        assert!(Position::from_fen("4k3/8/8/8/8/8/8/4K3 w - - 0 1 extra").is_err());
    }

    #[test]
    fn fen_rejects_a_zero_fullmove_number() {
        let err = match Position::from_fen("8/8/8/8/8/8/8/K6k w - - 0 0") {
            Err(err) => err,
            Ok(_) => panic!("FEN fullmove numbering starts at one"),
        };
        assert!(err.contains("fullmove number must be at least 1"), "{err}");
        assert!(Position::from_fen("8/8/8/8/8/8/8/K6k w - - 0 1").is_ok());
    }

    #[test]
    fn insufficient_material_matches_the_fide_dead_positions() {
        // FIDE dead positions: no pawns, rooks or queens, and either one minor piece at most, or
        // only bishops that all stand on one colour. Square colour = (file + rank) % 2 with a1 = 0:
        // c1 = 0, d1 = 1, b8 = 0, c8 = 1, e3 = 0.
        let dead = [
            "4k3/8/8/8/8/8/8/4K3 w - - 0 1",     // K v K
            "4k3/8/8/8/8/8/8/3NK3 w - - 0 1",    // K+N v K
            "4k3/8/8/8/8/8/8/3BK3 w - - 0 1",    // K+B v K
            "4kb2/8/8/8/8/8/8/4K3 w - - 0 1",    // K v K+B
            "1b2k3/8/8/8/8/8/8/2B1K3 w - - 0 1", // K+B v K+B, both bishops on colour 0
            "4k3/8/8/8/8/4B3/8/2B1K3 w - - 0 1", // K+2B v K, both bishops on colour 0
        ];
        let live = [
            "2b1k3/8/8/8/8/8/8/2B1K3 w - - 0 1", // K+B v K+B, opposite colours (c1 = 0, c8 = 1)
            "4k3/8/8/8/8/8/8/2BBK3 w - - 0 1",   // K+2B v K, opposite colours (c1 = 0, d1 = 1)
            "1n2k3/8/8/8/8/8/8/3NK3 w - - 0 1",  // K+N v K+N
            "4k3/8/8/8/8/8/8/2NBK3 w - - 0 1",   // K+N+B v K
            "4k3/8/8/8/8/8/8/3QK3 w - - 0 1",    // K+Q v K
            "4k3/8/8/8/8/8/P7/4K3 w - - 0 1",    // K+P v K
            "4k3/8/8/8/8/8/8/R3K3 w - - 0 1",    // K+R v K
        ];
        for fen in dead {
            let p = Position::from_fen(fen).expect("fen");
            assert!(p.insufficient_material(), "should be dead: {fen}");
        }
        for fen in live {
            let p = Position::from_fen(fen).expect("fen");
            assert!(!p.insufficient_material(), "should not be dead: {fen}");
        }
    }

    #[test]
    fn fullmove_counter_saturates_instead_of_overflowing() {
        // F-29: `fullmove += 1` panicked in a debug build when a FEN had the largest u32 and a
        // black move followed. The counter now saturates, as the halfmove clock does.
        let mut p = Position::from_fen("8/8/8/8/8/8/7k/K7 b - - 0 4294967295").expect("fen");
        let legal = crate::movegen::generate_legal(&mut p);
        let m = legal.iter().copied().next().expect("a legal black move");
        let undo = p.make_move(m);
        assert_eq!(p.fullmove, u32::MAX);
        p.unmake_move(m, &undo);
        assert_eq!(p.fullmove, u32::MAX);
    }
}

#[cfg(test)]
mod repetition_window_tests {
    use super::*;
    use crate::movegen::generate_legal;

    fn play(pos: &mut Position, uci: &str) {
        let legal = generate_legal(pos);
        let mv = legal
            .iter()
            .copied()
            .find(|m| m.to_string() == uci)
            .unwrap_or_else(|| panic!("expected legal move {uci}"));
        pos.make_move(mv);
    }

    fn assert_matches_full_history(pos: &Position) {
        let reference = pos
            .history
            .iter()
            .filter(|&&hash| hash == pos.hash)
            .count()
            .saturating_sub(1);
        assert_eq!(pos.repetition_count(), reference, "{}", pos.to_fen());
        // The early-exit `is_repetition` must agree with `repetition_count() >= 1` at every
        // step (both encode "at least one prior occurrence of the current hash").
        assert_eq!(
            pos.is_repetition(),
            pos.repetition_count() >= 1,
            "is_repetition disagrees with repetition_count at {}",
            pos.to_fen()
        );
    }

    /// The window bound is the part of `is_repetition` that is easiest to get wrong: the scan must
    /// cover distances `1 ..= min(halfmove, len - 1)` back from the newest entry, because the newest
    /// entry IS the current position. This compares the shipped scan against a literal transcription
    /// of the historical `rev().take(halfmove + 1).filter(..).count() >= 2` loop over randomized
    /// histories, for every halfmove clock from 0 past the history length.
    ///
    /// The histories are synthesized directly (no legal game can produce arbitrary hash
    /// sequences), which is the point: the bound arithmetic has to hold for any window the clock
    /// can select, not just the windows reachable in a real game.
    #[test]
    fn repetition_scan_matches_the_historical_window_for_random_histories() {
        // Deterministic xorshift so the case set is reproducible.
        let mut state = 0x2545_F491_4F6C_DD1Du64;
        let mut next = move || {
            state ^= state << 13;
            state ^= state >> 7;
            state ^= state << 17;
            state
        };
        for _ in 0..20_000 {
            let len = 1 + (next() % 14) as usize;
            let mut pos = Position::startpos();
            pos.history = (0..len).map(|_| next() % 4).collect();
            let cur = pos.history[len - 1]; // invariant: the newest entry is the current hash
            pos.hash = cur;
            for halfmove in 0..20u16 {
                pos.halfmove = halfmove;
                // Historical form: take(halfmove + 1) newest entries, need TWO matches.
                let n = ((halfmove as usize) + 1).min(pos.history.len());
                let matches = pos
                    .history
                    .iter()
                    .rev()
                    .take(n)
                    .filter(|&&h| h == cur)
                    .count();
                let expected = matches >= 2;
                assert_eq!(
                    pos.is_repetition(),
                    expected,
                    "len={len} halfmove={halfmove} history={:?}",
                    pos.history
                );
            }
        }
    }

    /// The early-exit repetition scan must report exactly "at least one prior occurrence" at
    /// the 0 → 1 → 2 match boundaries.
    #[test]
    fn is_repetition_matches_count_boundaries() {
        let mut pos = Position::startpos();
        // No prior occurrence: neither true.
        assert!(!pos.is_repetition());
        assert_eq!(pos.repetition_count(), 0);
        // One full cycle back to startpos: the hash now appears twice in the window.
        for mv in ["g1f3", "g8f6", "f3g1", "f6g8"] {
            play(&mut pos, mv);
        }
        assert_eq!(pos.repetition_count(), 1);
        assert!(pos.is_repetition());
        // A second cycle: count 2, still true (the early exit fires at the second match).
        for mv in ["g1f3", "g8f6", "f3g1", "f6g8"] {
            play(&mut pos, mv);
        }
        assert_eq!(pos.repetition_count(), 2);
        assert!(pos.is_repetition());
    }

    /// The reversible window must retain actual repetitions while excluding positions before a
    /// pawn move. This also tests a long history with a short current halfmove clock—the case the
    /// bounded scan is intended to accelerate.
    #[test]
    fn bounded_repetition_scan_matches_full_history_across_irreversible_moves() {
        let mut pos = Position::startpos();
        for _ in 0..12 {
            for mv in ["g1f3", "g8f6", "f3g1", "f6g8"] {
                play(&mut pos, mv);
                assert_matches_full_history(&pos);
            }
        }
        assert_eq!(pos.repetition_count(), 12);

        play(&mut pos, "e2e4");
        assert_eq!(pos.halfmove, 0);
        assert_matches_full_history(&pos);
        assert_eq!(pos.repetition_count(), 0);

        for _ in 0..20 {
            for mv in ["g8f6", "g1f3", "f6g8", "f3g1"] {
                play(&mut pos, mv);
                assert_matches_full_history(&pos);
            }
        }
        assert_eq!(pos.history.len(), 130);
        assert_eq!(pos.halfmove, 80);
        assert_eq!(pos.repetition_count(), 20);

        play(&mut pos, "d7d5");
        assert_eq!(pos.halfmove, 0);
        play(&mut pos, "e4d5");
        assert_eq!(pos.halfmove, 0);
        assert_matches_full_history(&pos);
        assert_eq!(pos.repetition_count(), 0);
    }
}

#[cfg(test)]
mod untracked_move_tests {
    use super::*;

    #[test]
    fn untracked_make_and_unmake_preserve_nested_game_history() {
        let mut pos = Position::startpos();
        let original_history = pos.history.clone();
        let original_fen = pos.to_fen();
        let e4 = Move::from_uci("e2e4").expect("parse e4");
        let e5 = Move::from_uci("e7e5").expect("parse e5");

        // An untracked child must not pop the tracked parent's history entry.
        let undo_e4 = pos.make_move(e4);
        let tracked_history = pos.history.clone();
        let undo_e5 = pos.make_move_untracked(e5);
        assert_eq!(pos.history, tracked_history);
        pos.unmake_move(e5, &undo_e5);
        assert_eq!(pos.history, tracked_history);
        pos.unmake_move(e4, &undo_e4);
        assert_eq!(pos.history, original_history);
        assert_eq!(pos.to_fen(), original_fen);

        // Conversely, a tracked child in a temporary branch must pop only its own entry; the
        // untracked parent must not pop the root game history when it is undone.
        let undo_e4 = pos.make_move_untracked(e4);
        let undo_e5 = pos.make_move(e5);
        assert_eq!(pos.history.len(), original_history.len() + 1);
        pos.unmake_move(e5, &undo_e5);
        assert_eq!(pos.history, original_history);
        pos.unmake_move(e4, &undo_e4);
        assert_eq!(pos.history, original_history);
        assert_eq!(pos.to_fen(), original_fen);

        // Ordinary game/search moves still push exactly one repetition-history entry.
        let undo = pos.make_move(e4);
        assert_eq!(pos.history.len(), original_history.len() + 1);
        pos.unmake_move(e4, &undo);
        assert_eq!(pos.history, original_history);
    }
}
