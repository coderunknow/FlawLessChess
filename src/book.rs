//! Embedded opening book.
//!
//! A small, curated opening book keyed by the Zobrist hash of the position. Entries are authored
//! as move *paths* from the standard start position together with a recommended move (and an
//! expected reply for the ponder line); the engine plays each path with its own `make_move` to
//! derive the position hash, so the book never depends on hand-written FENs and carries no
//! transcription risk.
//!
//! # Correctness contract
//! - A book recommendation is only ever returned for a position whose hash matches an entry. The
//!   stored move is then **re-verified for legality** by the caller against the live legal-move
//!   list, so a Zobrist collision, a stale entry, or an authoring error degrades to an ordinary
//!   search instead of an illegal move.
//! - The book is applied only at the root (`search_root`), only for a single-PV search, and only
//!   when no `searchmoves` restriction is in effect. It never touches the search tree, perft, or
//!   any evaluation, so it is orthogonal to engine correctness.
//! - Compiling the book asserts every path move is legal in the position it is played from; a
//!   malformed entry fails at build/test time rather than producing a wrong hash.

use crate::position::Position;
use crate::types::Move;

/// One book recommendation: the move to play and, optionally, the reply we expect to face.
#[derive(Clone, Copy, Debug)]
pub struct BookMove {
    pub mv: Move,
    pub ponder: Option<Move>,
}

/// A compiled book entry: the position hash and the stored recommendation.
#[derive(Clone)]
struct Entry {
    hash: u64,
    mv: Move,
    ponder: Option<Move>,
}

/// A compiled opening book.
#[derive(Clone)]
pub struct Book {
    entries: Vec<Entry>,
}

/// Authored book data: `(path_moves, best_move, ponder_reply)`, all in UCI notation. `path_moves`
/// is the sequence of moves already played from the start position (empty for the initial
/// position). The recommendation is the move to play next; `ponder_reply` is the reply we expect
/// the opponent to give (used only for the UCI ponder line).
type RawEntry = (&'static [&'static str], &'static str, Option<&'static str>);

/// The curated opening book. Each entry is a distinct position (a unique move path from the
/// start position) with a single recommended move, so no two entries share a hash (enforced at
/// compile time). The ponder line is the most common reply so the engine's `ponder` output stays
/// useful in the opening.
///
/// Note: a position is defined by the *full* path, so "black's reply to 1.e4" is a single entry
/// (path `[e2e4]`, recommending `e7e5`); the other replies are moves *from* that same position and
/// are not separate entries.
static RAW_BOOK: &[RawEntry] = &[
    // ---- initial position ----
    (&[], "e2e4", Some("e7e5")),
    // ---- 1.e4 and the main black replies ----
    (&["e2e4"], "e7e5", Some("g1f3")),
    (&["e2e4", "e7e5"], "g1f3", Some("b8c6")),
    (&["e2e4", "e7e5", "g1f3"], "b8c6", Some("f1b5")),
    (&["e2e4", "e7e5", "g1f3", "b8c6"], "f1b5", Some("g8f6")),
    (&["e2e4", "e7e5", "f1c4"], "b8c6", Some("g1f3")),
    (&["e2e4", "c7c5"], "g1f3", Some("d7d6")),
    (&["e2e4", "c7c5", "g1f3"], "d7d6", Some("b1c3")),
    (&["e2e4", "c7c5", "g1f3", "d7d6"], "b1c3", Some("g8f6")),
    (&["e2e4", "e7e6"], "g1f3", Some("d7d5")),
    (&["e2e4", "d7d5"], "g1f3", Some("d5e4")),
    // ---- 1.d4 and the main black replies ----
    (&["d2d4"], "d7d5", Some("c2c4")),
    (&["d2d4", "d7d5"], "c2c4", Some("d5c4")),
    (&["d2d4", "d7d5", "c2c4"], "d5c4", Some("b1c3")),
    (&["d2d4", "g8f6"], "c2c4", Some("e7e6")),
    (&["d2d4", "g8f6", "c2c4"], "e7e6", Some("g1f3")),
    (&["d2d4", "c7c5"], "g1f3", Some("c5d4")),
    // ---- 1.c4 and the main black replies ----
    (&["c2c4"], "e7e6", Some("g1f3")),
    (&["c2c4", "e7e6"], "g1f3", Some("g8f6")),
    (&["c2c4", "g8f6"], "g1f3", Some("e7e6")),
    (&["c2c4", "c7c5"], "g1f3", Some("e7e6")),
];

impl Book {
    /// Compile the book from the authored [`RAW_BOOK`] data.
    ///
    /// Each path is replayed from the start position with `make_move`; every path move is
    /// asserted to be legal in the position it is played from so an authoring error fails loudly
    /// here instead of silently producing a wrong hash. The recommendation itself is *not*
    /// played (it is the move to play next), but its legality is checked by the caller at lookup
    /// time against the live position.
    pub fn compile() -> Book {
        let mut entries = Vec::with_capacity(RAW_BOOK.len());
        for raw in RAW_BOOK {
            // `*raw` copies the tuple out (all fields are `Copy`), so `path` is `&[&str]`
            // rather than a double reference and iterates cleanly.
            let (path, best_uci, ponder_uci) = *raw;
            let mut pos = Position::startpos();
            // Verify + replay the path so the recorded hash corresponds to exactly this position.
            for &mv in path {
                let m = Move::from_uci(mv)
                    .unwrap_or_else(|| panic!("book: path move {mv:?} is not a valid UCI move"));
                let legal = crate::movegen::generate_legal(&mut pos);
                if !legal.iter().any(|&x| x == m) {
                    panic!("book: path move {mv:?} is illegal in the position it is played from");
                }
                let _undo = pos.make_move(m);
                // keep applied
            }
            let best = Move::from_uci(best_uci)
                .unwrap_or_else(|| panic!("book: best move {best_uci:?} is not a valid UCI move"));
            let ponder = ponder_uci.and_then(Move::from_uci);
            entries.push(Entry {
                hash: pos.hash,
                mv: best,
                ponder,
            });
        }
        // Two entries must not share a position hash: a duplicate would make `lookup` return an
        // arbitrary one of them and silently shadow the other. Fail loudly on authoring errors.
        for i in 0..entries.len() {
            for j in (i + 1)..entries.len() {
                if entries[i].hash == entries[j].hash {
                    panic!("book: duplicate position hash for entries {i} and {j}");
                }
            }
        }
        Book { entries }
    }

    /// Number of compiled entries (for diagnostics/tests).
    pub fn len(&self) -> usize {
        self.entries.len()
    }

    /// Whether the book holds no entries.
    pub fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    /// Look up a recommendation by position hash. Returns `None` when there is no matching entry.
    ///
    /// The caller must re-verify the returned move is legal in the live position; this method only
    /// matches the hash (a hash collision is possible in principle, so legality is not assumed).
    pub fn lookup(&self, hash: u64) -> Option<BookMove> {
        self.entries
            .iter()
            .find(|e| e.hash == hash)
            .map(|e| BookMove {
                mv: e.mv,
                ponder: e.ponder,
            })
    }
}

impl Default for Book {
    fn default() -> Self {
        Book::compile()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn pos_after(path: &[&str]) -> Position {
        let mut pos = Position::startpos();
        for &mv in path {
            let m = Move::from_uci(mv).expect("valid uci");
            let _undo = pos.make_move(m);
        }
        pos
    }

    #[test]
    fn book_compiles_with_expected_size() {
        let book = Book::compile();
        assert!(!book.is_empty());
        assert_eq!(book.len(), RAW_BOOK.len());
    }

    #[test]
    fn startpos_book_move_is_legal() {
        let book = Book::compile();
        let pos = Position::startpos();
        let rec = book.lookup(pos.hash).expect("startpos has a book entry");
        let legal = crate::movegen::generate_legal(&mut { pos });
        assert!(
            legal.iter().any(|&m| m == rec.mv),
            "book move must be legal in the start position"
        );
    }

    #[test]
    fn every_book_entry_best_and_ponder_are_legal() {
        // For each authored entry, the recommendation must be legal in the post-path position, and
        // the ponder reply must be legal after the recommendation is played.
        let book = Book::compile();
        for raw in RAW_BOOK {
            let (path, best_uci, ponder_uci) = *raw;
            let mut pos = pos_after(path);
            let best = Move::from_uci(best_uci).expect("valid best");
            let legal = crate::movegen::generate_legal(&mut pos);
            assert!(
                legal.iter().any(|&m| m == best),
                "entry {path:?} -> {best_uci}: best move not legal"
            );
            if let Some(p) = ponder_uci {
                let undo = pos.make_move(best);
                let reply = Move::from_uci(p).expect("valid ponder");
                let legal2 = crate::movegen::generate_legal(&mut pos);
                assert!(
                    legal2.iter().any(|&m| m == reply),
                    "entry {path:?} -> {best_uci} ponder {p}: ponder move not legal"
                );
                pos.unmake_move(best, &undo);
            }
            // The compiled hash for this entry must match the replayed position's hash.
            let rec = book
                .lookup(pos.hash)
                .expect("entry must be findable by its hash");
            assert_eq!(rec.mv, best);
        }
    }

    #[test]
    fn lookup_misses_return_none() {
        // A non-book position (a random mid-game-ish FEN) must not match.
        let book = Book::compile();
        let pos =
            Position::from_fen("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")
                .expect("fen");
        // This position IS reached by the book (1.e4 e5 2.Bc4 Nc6), so craft a clearly foreign one.
        let foreign = Position::from_fen("8/8/8/8/8/8/8/K6k w - - 0 1").expect("fen");
        assert!(book.lookup(foreign.hash).is_none());
        let _ = pos;
    }
}
