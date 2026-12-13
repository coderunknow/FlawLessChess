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

    /// Load an external book from a UTF-8 text file (`setoption name Book File value <path>`).
    ///
    /// Line format: `<fen> | <best-uci> | [<ponder-uci>]`. `#` starts a comment, blank lines
    /// are skipped, and whitespace around each field is trimmed (so CRLF files load too).
    /// The file is STRICT: the first invalid line — bad FEN, malformed or illegal best move,
    /// malformed or illegal ponder, duplicate position hash — rejects the whole file with an
    /// error naming the line, and the caller keeps the previous book. A file with no entries
    /// is valid (it simply never fires).
    ///
    /// Unlike [`Book::compile`], best-move legality is checked here rather than deferred to
    /// lookup: an external file is loaded once, so an authoring mistake should be reported
    /// exactly once, at load time.
    pub fn from_file(path: &std::path::Path) -> Result<Book, String> {
        let text =
            std::fs::read_to_string(path).map_err(|e| format!("read {}: {e}", path.display()))?;
        let mut entries = Vec::new();
        let mut seen: std::collections::HashSet<u64> = std::collections::HashSet::new();
        for (idx, raw) in text.lines().enumerate() {
            let line_no = idx + 1;
            // Whole-line AND inline comments: everything from the first '#' is comment
            // text. FENs and UCI move notation never contain '#', so an entry like
            // `<fen> | d7d5 # reply` must parse as `d7d5`, not as a bad ponder that
            // rejects the whole file (CodeRabbit review on PR #31).
            let line = raw.split_once('#').map_or(raw, |(before, _)| before).trim();
            if line.is_empty() {
                continue;
            }
            let fields: Vec<&str> = line.split('|').map(str::trim).collect();
            if !(2..=3).contains(&fields.len()) {
                return Err(format!(
                    "line {line_no}: expected `<fen> | <move> [| <ponder>]`, got {} field(s)",
                    fields.len()
                ));
            }
            let mut pos = Position::from_fen(fields[0])
                .map_err(|e| format!("line {line_no}: bad FEN {:?}: {e}", fields[0]))?;
            // The entry key is THIS position (the one the recommendation is played from), so
            // it must be captured before the ponder check advances the position.
            let hash = pos.hash;
            let best = Move::from_uci(fields[1])
                .ok_or_else(|| format!("line {line_no}: bad move {:?}", fields[1]))?;
            let legal = crate::movegen::generate_legal(&mut pos);
            if !legal.iter().any(|&m| m == best) {
                return Err(format!(
                    "line {line_no}: move {} is illegal in {:?}",
                    fields[1], fields[0]
                ));
            }
            let mut ponder = None;
            if fields.len() == 3 {
                let p = Move::from_uci(fields[2])
                    .ok_or_else(|| format!("line {line_no}: bad ponder {:?}", fields[2]))?;
                let _undo = pos.make_move(best);
                let legal_after = crate::movegen::generate_legal(&mut pos);
                if !legal_after.iter().any(|&m| m == p) {
                    return Err(format!(
                        "line {line_no}: ponder {} is illegal after {}",
                        fields[2], fields[1]
                    ));
                }
                ponder = Some(p);
            }
            if !seen.insert(hash) {
                return Err(format!("line {line_no}: duplicate position hash"));
            }
            entries.push(Entry {
                hash,
                mv: best,
                ponder,
            });
        }
        Ok(Book { entries })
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

    // ---- external book files (`setoption name Book File`) ----

    const STARTPOS_FEN: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

    /// Write `content` to a unique temp file and return its path (caller removes it).
    fn write_temp_book(tag: &str, content: &str) -> std::path::PathBuf {
        let path =
            std::env::temp_dir().join(format!("flawless_book_{}_{}.txt", std::process::id(), tag));
        std::fs::write(&path, content).expect("write temp book file");
        path
    }

    #[test]
    fn from_file_loads_and_looks_up_by_position_hash() {
        let path = write_temp_book(
            "load",
            "# comment line\n\
             \n\
             rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 | d2d4 | d7d5\n\
             rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1 | e7e5\n",
        );
        let book = Book::from_file(&path).expect("valid file loads");
        let _ = std::fs::remove_file(&path);
        assert_eq!(book.len(), 2, "comments and blank lines are skipped");
        let startpos = Position::from_fen(STARTPOS_FEN).expect("fen");
        let rec = book.lookup(startpos.hash).expect("startpos entry");
        assert_eq!(rec.mv, Move::from_uci("d2d4").expect("uci"));
        assert_eq!(rec.ponder, Some(Move::from_uci("d7d5").expect("uci")));
        // Second entry: reached by playing 1.e4 (the FEN's ep field is the historical one;
        // the hash is position-based, so replaying the move must find the same entry).
        let mut after_e4 = Position::startpos();
        let _ = after_e4.make_move(Move::from_uci("e2e4").expect("uci"));
        let rec = book.lookup(after_e4.hash).expect("after-1.e4 entry");
        assert_eq!(rec.mv, Move::from_uci("e7e5").expect("uci"));
        assert_eq!(rec.ponder, None, "ponder field is optional");
    }

    #[test]
    fn from_file_rejects_the_first_invalid_line_with_its_number() {
        let cases: [(&str, &str, &str); 5] = [
            (
                "illegal_best",
                "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 | e2e5\n",
                "line 1",
            ),
            ("bad_fen", "not a fen | d2d4\n", "line 1"),
            (
                "bad_move",
                "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 | e2e9\n",
                "line 1",
            ),
            (
                // After 1.d4 it is BLACK to move: e2e4 is a white move, so it is illegal here.
                "illegal_ponder",
                "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 | d2d4 | e2e4\n",
                "line 1",
            ),
            (
                "duplicate",
                "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 | d2d4\n\
                 rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1 | e2e4\n",
                "line 2",
            ),
        ];
        for (tag, content, want_line) in cases {
            let path = write_temp_book(tag, content);
            let err = match Book::from_file(&path) {
                Ok(_) => panic!("{tag}: invalid file must be rejected"),
                Err(e) => e,
            };
            let _ = std::fs::remove_file(&path);
            assert!(
                err.contains(want_line),
                "{tag}: error must name {want_line}: {err}"
            );
        }
    }

    #[test]
    fn from_file_missing_file_is_an_error_and_empty_file_is_valid() {
        let missing = std::env::temp_dir().join("flawless_book_does_not_exist.txt");
        let _ = std::fs::remove_file(&missing);
        assert!(
            Book::from_file(&missing).is_err(),
            "a missing file must not silently produce a book"
        );
        let path = write_temp_book("empty", "# only comments\n\n");
        let book = Book::from_file(&path).expect("comment-only file is a valid empty book");
        let _ = std::fs::remove_file(&path);
        assert!(book.is_empty());
        let startpos = Position::from_fen(STARTPOS_FEN).expect("fen");
        assert!(book.lookup(startpos.hash).is_none());
    }

    /// CodeRabbit review on PR #31: `#` starts a comment ANYWHERE on the line, not just
    /// at its start — `<fen> | d2d4 | d7d5 # reply` must load `d7d5` as the ponder,
    /// not reject the whole file as a bad ponder.
    #[test]
    fn from_file_strips_inline_comments_after_the_fields() {
        let path = write_temp_book(
            "inline",
            &format!("{STARTPOS_FEN} | d2d4 | d7d5 # the French reply\n"),
        );
        let book = Book::from_file(&path).expect("an inline comment must not poison the entry");
        let _ = std::fs::remove_file(&path);
        let startpos = Position::from_fen(STARTPOS_FEN).expect("fen");
        let rec = book.lookup(startpos.hash).expect("entry must be present");
        assert_eq!(rec.mv, Move::from_uci("d2d4").expect("uci"));
        assert_eq!(rec.ponder, Some(Move::from_uci("d7d5").expect("uci")));
    }
}
