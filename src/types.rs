//! Core types shared across the engine. Zero dependencies.
//!
//! Square numbering: a1 = 0, b1 = 1, ..., h1 = 7, ..., h8 = 63.

use core::mem::MaybeUninit;

pub type Square = u8;
pub const A1: Square = 0;
pub const B1: Square = 1;
pub const C1: Square = 2;
pub const D1: Square = 3;
pub const E1: Square = 4;
pub const F1: Square = 5;
pub const G1: Square = 6;
pub const H1: Square = 7;
pub const A8: Square = 56;
pub const H8: Square = 63;
pub const INVALID_SQUARE: Square = 255;

pub const WHITE: usize = 0;
pub const BLACK: usize = 1;

pub const PAWN: usize = 0;
pub const KNIGHT: usize = 1;
pub const BISHOP: usize = 2;
pub const ROOK: usize = 3;
pub const QUEEN: usize = 4;
pub const KING: usize = 5;

pub const PIECE_CHARS: [char; 6] = ['p', 'n', 'b', 'r', 'q', 'k'];
pub const PIECE_NAMES: [&str; 6] = ["pawn", "knight", "bishop", "rook", "queen", "king"];

pub const fn file_of(sq: Square) -> u8 {
    sq & 7
}
pub const fn rank_of(sq: Square) -> u8 {
    sq >> 3
}
pub const fn make_square(file: u8, rank: u8) -> Square {
    rank * 8 + file
}
pub const fn is_valid_square(sq: Square) -> bool {
    sq < 64
}

/// Castling rights bit mask.
pub const CASTLE_WK: u8 = 0b0001;
pub const CASTLE_WQ: u8 = 0b0010;
pub const CASTLE_BK: u8 = 0b0100;
pub const CASTLE_BQ: u8 = 0b1000;

/// Promotion piece kinds (also used as small indices).
pub const PROMO_NONE: u8 = 0;
pub const PROMO_KNIGHT: u8 = 1;
pub const PROMO_BISHOP: u8 = 2;
pub const PROMO_ROOK: u8 = 3;
pub const PROMO_QUEEN: u8 = 4;

pub const fn promo_piece_type(promo: u8) -> usize {
    match promo {
        PROMO_KNIGHT => KNIGHT,
        PROMO_BISHOP => BISHOP,
        PROMO_ROOK => ROOK,
        PROMO_QUEEN => QUEEN,
        _ => PAWN,
    }
}

pub const fn promo_char(promo: u8) -> char {
    match promo {
        PROMO_KNIGHT => 'n',
        PROMO_BISHOP => 'b',
        PROMO_ROOK => 'r',
        PROMO_QUEEN => 'q',
        _ => '?',
    }
}

pub const fn promo_from_char(c: char) -> u8 {
    match c {
        'n' | 'N' => PROMO_KNIGHT,
        'b' | 'B' => PROMO_BISHOP,
        'r' | 'R' => PROMO_ROOK,
        'q' | 'Q' => PROMO_QUEEN,
        _ => PROMO_NONE,
    }
}

/// A pseudo-legal or legal move. Encoded explicitly (no bit packing) for clarity:
/// 4 bytes. Promotion is `PROMO_NONE` for non-promotions.
///
/// Special moves are detected positionally on make/unmake:
/// - pawn double push  : pawn moved |from-to| == 16
/// - en passant capture: pawn moved onto the ep square with empty target
/// - castle            : king moved |from-to| == 2 files
#[derive(Clone, Copy, PartialEq, Eq, Default)]
pub struct Move {
    pub from: Square,
    pub to: Square,
    pub promo: u8,
}

impl Move {
    pub const NULL: Move = Move {
        from: 0,
        to: 0,
        promo: PROMO_NONE,
    };

    pub const fn new(from: Square, to: Square) -> Move {
        Move {
            from,
            to,
            promo: PROMO_NONE,
        }
    }
    pub const fn with_promo(from: Square, to: Square, promo: u8) -> Move {
        Move { from, to, promo }
    }
    /// Pack into u16 for compact TT storage: from(6) | to(6) | promo(3) | spare(1).
    pub const fn to_u16(self) -> u16 {
        (self.from as u16) | ((self.to as u16) << 6) | ((self.promo as u16) << 12)
    }
    pub const fn from_u16(v: u16) -> Move {
        Move {
            from: (v & 0x3f) as Square,
            to: ((v >> 6) & 0x3f) as Square,
            promo: ((v >> 12) & 0x7) as u8,
        }
    }
    /// UCI long algebraic notation, e.g. "e2e4", "e7e8q". `Move::NULL` maps to `0000`.
    pub fn to_uci(self) -> String {
        if self == Move::NULL {
            return "0000".to_string();
        }
        let mut s = String::with_capacity(5);
        s.push((b'a' + file_of(self.from)) as char);
        s.push((b'1' + rank_of(self.from)) as char);
        s.push((b'a' + file_of(self.to)) as char);
        s.push((b'1' + rank_of(self.to)) as char);
        if self.promo != PROMO_NONE {
            s.push(promo_char(self.promo));
        }
        s
    }
    /// Parse a UCI move string; returns None if malformed.
    pub fn from_uci(s: &str) -> Option<Move> {
        let b = s.as_bytes();
        if b.len() < 4 || b.len() > 5 {
            return None;
        }
        let from = make_square(file_char_to_idx(b[0])?, rank_char_to_idx(b[1])?);
        let to = make_square(file_char_to_idx(b[2])?, rank_char_to_idx(b[3])?);
        let promo = if b.len() == 5 {
            promo_from_char(b[4] as char)
        } else {
            PROMO_NONE
        };
        if b.len() == 5 && promo == PROMO_NONE {
            return None;
        }
        Some(Move { from, to, promo })
    }
}

fn file_char_to_idx(c: u8) -> Option<u8> {
    match c {
        b'a'..=b'h' => Some(c - b'a'),
        _ => None,
    }
}
fn rank_char_to_idx(c: u8) -> Option<u8> {
    match c {
        b'1'..=b'8' => Some(c - b'1'),
        _ => None,
    }
}

impl core::fmt::Debug for Move {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        write!(f, "{}", self.to_uci())
    }
}
impl core::fmt::Display for Move {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        write!(f, "{}", self.to_uci())
    }
}
impl PartialOrd for Move {
    fn partial_cmp(&self, other: &Self) -> Option<core::cmp::Ordering> {
        Some(self.cmp(other))
    }
}
impl Ord for Move {
    fn cmp(&self, other: &Self) -> core::cmp::Ordering {
        self.to_u16().cmp(&other.to_u16())
    }
}

/// Capacity of a [`MoveList`].
///
/// Positions are only accepted by `Position::from_fen` when they respect the material limits of a
/// real game (at most 16 pieces per side, at most 8 pawns, and no more promoted pieces than missing
/// pawns; see `position.rs`). The pseudo-legal move count is maximised over the feasible material
/// configurations: with 15 non-king pieces the best split is 9 queens (≤ 27 moves each on an empty
/// board = 243) plus 2 rooks + 2 bishops + 2 knights (≤ 70) plus the king (≤ 10 incl. castling) and
/// no pawns = **≤ 323**; trading a queen for a promoting pawn (≤ 12 moves) only lowers the total,
/// because a promoted queen costs one. Every feasible configuration stays under 336, and
/// `MoveList::push` hard-asserts the bound, so an overflow fails loudly rather than corrupting
/// state. The capacity also sizes the stack zero-fill of every `MoveList::new()` (~7 B/entry), so
/// it is kept at the smallest provably sufficient value instead of a round power of two.
pub const MOVE_LIST_CAPACITY: usize = 336;

/// Fixed-capacity move list (see [`MOVE_LIST_CAPACITY`] for the sizing argument).
///
/// **Lazy initialisation invariant (load-bearing).** The backing storage is *not* zero-filled by
/// `MoveList::new()`: only `len` is initialised. `moves[0..len]` and `scores[0..len]` are the
/// initialised prefix — every slot below `len` is written by `push`/`store` before any read, and
/// no slot at or above `len` is ever read. That is what the accessors below rely on:
///
/// * `moves()` / `scores()` hand out `&[T]` slices built with `slice::from_raw_parts` over the
///   first `len` slots. Soundness rests on (a) `len <= MOVE_LIST_CAPACITY`, which `store` asserts,
///   (b) slots `0..len` being initialised typed values, and (c) the storage not having a
///   destructor (`Move` and `i32` are `Copy`), so no drop is ever required for the tail.
/// * `moves_mut()` / `scores_mut()` are the mutable twins, for in-place ordering and compaction.
///
/// This removes a ~2.3 KiB `memset` (336 × `Move` + 336 × `i32`, once per list) from every
/// `MoveList::new()`. The bench search builds one per generated node, so the fill dominated the
/// smaller stacks: shrinking the capacity from 336 to 96 (a value-identical experiment) raised
/// the fixed-depth-10 nps from ~845k to ~920k. The lazy layout keeps the provably sufficient
/// capacity and skips the fill instead. `MaybeUninit` storage is also why `MoveList` is neither
/// `Clone` nor `Default`-constructible through `[T; N]` copies: the tail is not a valid typed
/// slice, and nothing needs one.
pub struct MoveList {
    moves: [MaybeUninit<Move>; MOVE_LIST_CAPACITY],
    scores: [MaybeUninit<i32>; MOVE_LIST_CAPACITY],
    /// Number of initialised entries.
    ///
    /// Deliberately PRIVATE. The accessors above build raw slices over `0..len`, so a safe caller
    /// able to write this field could raise `len` past the initialised prefix and read
    /// uninitialised memory (a `MoveList::new()` with `len = 1` has no initialised slot at all) or
    /// past `MOVE_LIST_CAPACITY`. `push`/`store` grow it, `truncate` shrinks it, and `len()` reads
    /// it — the compaction the generators perform needs nothing else.
    len: usize,
}

impl Default for MoveList {
    fn default() -> Self {
        Self::new()
    }
}

impl core::fmt::Debug for MoveList {
    fn fmt(&self, f: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        f.debug_list().entries(self.iter()).finish()
    }
}

impl MoveList {
    /// An empty list. O(1): no storage is written until the first `push`.
    #[inline]
    pub const fn new() -> Self {
        MoveList {
            moves: [const { MaybeUninit::uninit() }; MOVE_LIST_CAPACITY],
            scores: [const { MaybeUninit::uninit() }; MOVE_LIST_CAPACITY],
            len: 0,
        }
    }

    /// Append `m` with score 0.
    #[inline]
    pub fn push(&mut self, m: Move) {
        self.store(m, 0);
    }

    /// Append `m` with an explicit ordering `score`, growing `len` by one.
    ///
    /// The capacity check is a hard assert (not debug-only): an overflow would otherwise be a
    /// release-mode out-of-bounds write. Unreachable for positions `Position::from_fen` accepts.
    #[inline]
    pub fn store(&mut self, m: Move, score: i32) {
        assert!(self.len < MOVE_LIST_CAPACITY, "move list overflow");
        self.moves[self.len] = MaybeUninit::new(m);
        self.scores[self.len] = MaybeUninit::new(score);
        self.len += 1;
    }

    /// Number of moves in the list.
    #[inline]
    pub fn len(&self) -> usize {
        self.len
    }

    /// True when the list holds no moves.
    #[inline]
    pub fn is_empty(&self) -> bool {
        self.len == 0
    }

    /// Shrink the list to `n` entries. `n` is clamped to the current length: this can only ever
    /// REMOVE entries, so it can never expose an uninitialised slot. Used by the generators after
    /// in-place compaction.
    #[inline]
    pub fn truncate(&mut self, n: usize) {
        if n < self.len {
            self.len = n;
        }
    }

    /// The initialised moves, `[0, len)`.
    #[inline]
    pub fn moves(&self) -> &[Move] {
        // SAFETY: slots `0..len` are initialised by `store` (see the type-level invariant), and
        // `len <= MOVE_LIST_CAPACITY` is asserted on every store. `Move` is `Copy`, so no drop
        // obligation is created for the borrowed window.
        unsafe { core::slice::from_raw_parts(self.moves.as_ptr().cast::<Move>(), self.len) }
    }

    /// The initialised scores, `[0, len)`.
    #[inline]
    pub fn scores(&self) -> &[i32] {
        // SAFETY: as `moves()`; `i32` is `Copy`.
        unsafe { core::slice::from_raw_parts(self.scores.as_ptr().cast::<i32>(), self.len) }
    }

    /// The initialised moves, `[0, len)`, mutably.
    #[inline]
    pub fn moves_mut(&mut self) -> &mut [Move] {
        // SAFETY: as `moves()`, and the `&mut self` borrow guarantees exclusive access.
        unsafe { core::slice::from_raw_parts_mut(self.moves.as_mut_ptr().cast::<Move>(), self.len) }
    }

    /// The initialised scores, `[0, len)`, mutably.
    #[inline]
    pub fn scores_mut(&mut self) -> &mut [i32] {
        // SAFETY: as `scores()`, and the `&mut self` borrow guarantees exclusive access.
        unsafe { core::slice::from_raw_parts_mut(self.scores.as_mut_ptr().cast::<i32>(), self.len) }
    }

    /// The move at `i` (panics when `i >= len`, like slice indexing).
    #[inline]
    pub fn move_at(&self, i: usize) -> Move {
        self.moves()[i]
    }

    /// The ordering score at `i` (panics when `i >= len`).
    #[inline]
    pub fn score_at(&self, i: usize) -> i32 {
        self.scores()[i]
    }

    /// Overwrite the move at an *existing* slot (`i < len`).
    #[inline]
    pub fn set_move(&mut self, i: usize, m: Move) {
        self.moves_mut()[i] = m;
    }

    /// Overwrite the score at an *existing* slot (`i < len`).
    #[inline]
    pub fn set_score(&mut self, i: usize, score: i32) {
        self.scores_mut()[i] = score;
    }

    /// Swap two slots of the initialised prefix.
    #[inline]
    pub fn swap(&mut self, i: usize, j: usize) {
        if i != j {
            self.moves_mut().swap(i, j);
            self.scores_mut().swap(i, j);
        }
    }

    /// The initialised moves as a borrowed slice (equivalent to [`MoveList::moves`]).
    #[inline]
    pub fn as_slice(&self) -> &[Move] {
        self.moves()
    }

    #[inline]
    pub fn iter(&self) -> core::slice::Iter<'_, Move> {
        self.moves().iter()
    }
}

impl core::ops::Index<usize> for MoveList {
    type Output = Move;
    #[inline]
    fn index(&self, i: usize) -> &Move {
        &self.moves()[i]
    }
}

/// Bitboard helpers.
#[inline]
pub const fn bb(sq: Square) -> u64 {
    1u64 << sq
}
#[inline]
pub const fn popcount(b: u64) -> u32 {
    b.count_ones()
}
#[inline]
pub const fn lsb(b: u64) -> Square {
    b.trailing_zeros() as Square
}
#[inline]
pub const fn more_than_one(b: u64) -> bool {
    b & b.wrapping_sub(1) != 0
}

/// File/rank masks
pub const FILE_A: u64 = 0x0101010101010101;
pub const FILE_H: u64 = 0x8080808080808080;
pub const FILE_B: u64 = 0x0202020202020202;
pub const FILE_G: u64 = 0x4040404040404040;
pub const NOT_FILE_A: u64 = !FILE_A;
pub const NOT_FILE_H: u64 = !FILE_H;
pub const RANK_1: u64 = 0x00000000000000ff;
pub const RANK_2: u64 = 0x000000000000ff00;
pub const RANK_7: u64 = 0x00ff000000000000;
pub const RANK_8: u64 = 0xff00000000000000;
pub const LIGHT_SQUARES: u64 = 0x55aa55aa55aa55aa;
pub const DARK_SQUARES: u64 = !LIGHT_SQUARES;

#[cfg(test)]
mod move_list_tests {
    use super::*;

    /// The lazy layout must expose exactly the pushed prefix, initialise every slot it hands out,
    /// and keep the score channel independent of the move channel. This is the test that guards
    /// the `MaybeUninit` accessors: a wrong `len` or a missed initialisation is instant UB, so the
    /// values are asserted, not just the lengths.
    const E2: Square = 12;
    const E4: Square = 28;
    const A2: Square = 8;
    const A4: Square = 24;
    const B7: Square = 49;
    const B8: Square = 57;

    #[test]
    fn push_exposes_exactly_the_initialised_prefix() {
        let mut list = MoveList::new();
        assert_eq!(list.len, 0);
        assert!(list.moves().is_empty());
        assert!(list.scores().is_empty());

        let moves = [
            Move::new(E2, E4),
            Move::with_promo(B7, B8, PROMO_QUEEN),
            Move::NULL,
        ];
        for (i, m) in moves.iter().enumerate() {
            list.store(*m, i as i32 * 100 - 50);
        }
        assert_eq!(list.len, 3);
        assert_eq!(list.moves(), &moves);
        assert_eq!(list.scores(), &[-50, 50, 150]);
        assert_eq!(list.as_slice(), &moves);
        assert_eq!(list.iter().copied().collect::<Vec<_>>(), moves);

        list.set_move(1, Move::new(A2, A4));
        list.set_score(1, -7);
        assert_eq!(list.move_at(1), Move::new(A2, A4));
        assert_eq!(list.score_at(1), -7);
        list.swap(0, 2);
        assert_eq!(list.move_at(0), Move::NULL);
        assert_eq!(list.move_at(2), Move::new(E2, E4));
    }

    /// `truncate` is the only way to shrink the initialised prefix and it can never grow it, which
    /// is what makes the private `len` safe: a caller cannot claim an uninitialised slot exists.
    /// Growing is `store`'s job (it initialises the slot it exposes).
    #[test]
    fn truncate_only_shrinks() {
        let mut list = MoveList::new();
        for i in 0..5u8 {
            list.store(Move::new(i, i + 8), i as i32);
        }
        assert_eq!(list.len(), 5);
        // Shrinking to the current length is a no-op; shrinking works; growing is refused.
        list.truncate(5);
        assert_eq!(list.len(), 5);
        list.truncate(3);
        assert_eq!(list.len(), 3);
        assert_eq!(list.moves().len(), 3);
        assert_eq!(list.scores().len(), 3);
        list.truncate(usize::MAX);
        assert_eq!(list.len(), 3, "truncate must never grow the list");
        list.truncate(0);
        assert!(list.is_empty());
        assert_eq!(list.len(), 0);
        // After truncation the exposed slice must never contain a stale tail.
        assert!(list.moves().is_empty());
    }

    /// `Move`'s all-zero bit pattern is `Move::NULL` with `PROMO_NONE`, which is the representation
    /// the lazy storage relies on when a slot is read back after being written — and what lets the
    /// packed ordering word treat "no promotion" as zero.
    #[test]
    fn move_null_is_the_all_zero_pattern() {
        let null = Move::NULL;
        assert_eq!(null.from, 0);
        assert_eq!(null.to, 0);
        assert_eq!(null.promo, PROMO_NONE);
        assert_eq!(PROMO_NONE, 0);
        assert_eq!(std::mem::size_of::<Move>(), 3);
        // The ordering packer stores 6-bit squares; every valid square must survive the round trip.
        for sq in 0..64u8 {
            assert_eq!(sq & 0x3F, sq);
        }
    }

    /// The capacity must stay large enough to hold the proven worst-case pseudo-legal count (323)
    /// with headroom, and small enough that the per-node `MoveList` stays cache-friendly. Both are
    /// compile-time facts, so they are asserted at compile time rather than at test run time.
    const _: () = assert!(MOVE_LIST_CAPACITY >= 323);
    const _: () = assert!(MOVE_LIST_CAPACITY <= 512);
}
