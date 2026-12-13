//! PGN import: parse headers + movetext and replay the moves onto a [`Position`].
//!
//! The engine has always been able to *export* PGN from the match tooling, but it had no reader:
//! a game could not be loaded back for analysis. This module closes that gap with a small,
//! self-contained parser (no external dependencies, like the rest of the crate).
//!
//! # Scope and contract
//! - Headers are read as raw `(name, value)` pairs; the `FEN` header (a setup position) is the
//!   only one the replayer interprets, which is exactly what a PGN needs to reconstruct a game.
//! - Movetext comments (`{...}` and `;` to end of line), variations `(...)`, move numbers
//!   (`12.`, `12...`), numeric annotation glyphs (`$1`) and result tokens are stripped.
//!   Variations are skipped, not replayed: the main line is the game.
//! - Every SAN move is matched against the position's **legal** move list by regenerating each
//!   legal move's SAN and comparing. A token that matches no legal move is an error naming the
//!   token and the position FEN, never a silent skip. This makes the reader a legality check: a
//!   corrupted or engine-incompatible game fails loudly.
//! - SAN check/mate suffixes (`+`, `#`) and annotation marks (`!`, `?`) are ignored for matching;
//!   the move itself is what matters. Castling may be written `O-O`/`O-O-O` or `0-0`/`0-0-0`.

use crate::position::Position;
use crate::types::{file_of, rank_of, Move, MoveList, KING, PAWN, PROMO_NONE};

/// One parsed PGN game: headers in file order, the main-line SAN tokens, and the result token.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PgnGame {
    pub headers: Vec<(String, String)>,
    /// Main-line SAN tokens in order (move numbers, comments, variations and results removed).
    pub moves: Vec<String>,
    /// The result token (`1-0`, `0-1`, `1/2-1/2`, `*`), if present.
    pub result: Option<String>,
}

impl PgnGame {
    /// The value of a header, if present.
    pub fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .iter()
            .find(|(n, _)| n.eq_ignore_ascii_case(name))
            .map(|(_, v)| v.as_str())
    }
}

/// Parse every game in `text`. A game is a run of header lines followed by its movetext; a new
/// header block after movetext starts a new game. A leading movetext-only block is also a game
/// (headerless PGN is legal-ish and common in tests).
pub fn parse_games(text: &str) -> Result<Vec<PgnGame>, String> {
    let mut games: Vec<PgnGame> = Vec::new();
    let mut headers: Vec<(String, String)> = Vec::new();
    let mut movetext = String::new();
    let mut seen_movetext = false;

    let flush =
        |headers: &mut Vec<(String, String)>, movetext: &mut String, games: &mut Vec<PgnGame>| {
            if !headers.is_empty() || !movetext.trim().is_empty() {
                let (moves, result) = tokenize_movetext(movetext);
                games.push(PgnGame {
                    headers: std::mem::take(headers),
                    moves,
                    result,
                });
            } else {
                headers.clear();
            }
            movetext.clear();
        };

    for raw in text.lines() {
        let line = raw.trim();
        if line.is_empty() {
            continue;
        }
        if line.starts_with('[') {
            if seen_movetext {
                // A header block after movetext begins the next game.
                flush(&mut headers, &mut movetext, &mut games);
                seen_movetext = false;
            }
            if line.ends_with(']') {
                if let Some((name, value)) = parse_header_line(line) {
                    headers.push((name, value));
                    continue;
                }
                // A malformed header line is an error, not a silent skip.
                return Err(format!("pgn: malformed header line {line:?}"));
            }
            return Err(format!("pgn: unterminated header line {line:?}"));
        }
        seen_movetext = true;
        if !movetext.is_empty() {
            // Keep the line break: a `;` comment runs to the end of its line, so the tokenizer
            // needs the line boundaries to know where the comment stops.
            movetext.push('\n');
        }
        movetext.push_str(line);
    }
    flush(&mut headers, &mut movetext, &mut games);
    if games.is_empty() {
        return Err("pgn: no games found".to_string());
    }
    Ok(games)
}

/// Parse `[Name "Value"]`, honouring backslash-escaped quotes inside the value.
fn parse_header_line(line: &str) -> Option<(String, String)> {
    let inner = line.strip_prefix('[')?.strip_suffix(']')?;
    let space = inner.find(char::is_whitespace)?;
    let name = inner[..space].trim().to_string();
    let rest = inner[space..].trim();
    let value = rest.strip_prefix('"')?.strip_suffix('"')?;
    // PGN escapes a literal quote as `\"`; unescape it for the stored value.
    let value = value.replace("\\\"", "\"").replace("\\\\", "\\");
    if name.is_empty() {
        return None;
    }
    Some((name, value))
}

/// Split movetext into SAN tokens and the result. Comments (`{...}` and `;` line comments),
/// variations and NAGs are removed, move numbers stripped.
fn tokenize_movetext(text: &str) -> (Vec<String>, Option<String>) {
    // First pass: drop comments, variations (nested) and NAGs, collecting raw tokens.
    let mut raw: Vec<String> = Vec::new();
    let mut cur = String::new();
    let mut chars = text.chars().peekable();
    let mut paren_depth: u32 = 0;
    while let Some(c) = chars.next() {
        match c {
            '{' => {
                // Comment runs to the next '}' (PGN comments do not nest, but they may span
                // lines, so the newline is consumed with the comment).
                for n in chars.by_ref() {
                    if n == '}' {
                        break;
                    }
                }
                if !cur.is_empty() {
                    raw.push(std::mem::take(&mut cur));
                }
            }
            ';' => {
                // Line comment: everything up to the next newline is not movetext. The newline
                // itself is left for the whitespace arm, so the following move stays a new token.
                for n in chars.by_ref() {
                    if n == '\n' {
                        break;
                    }
                }
                if !cur.is_empty() {
                    raw.push(std::mem::take(&mut cur));
                }
            }
            '(' => {
                paren_depth += 1;
                if !cur.is_empty() {
                    raw.push(std::mem::take(&mut cur));
                }
            }
            ')' => {
                paren_depth = paren_depth.saturating_sub(1);
            }
            '$' => {
                // Numeric annotation glyph: `$` followed by digits.
                while chars.peek().is_some_and(|n| n.is_ascii_digit()) {
                    chars.next();
                }
            }
            c if c.is_whitespace() => {
                if !cur.is_empty() {
                    raw.push(std::mem::take(&mut cur));
                }
            }
            c if paren_depth == 0 => cur.push(c),
            _ => {}
        }
    }
    if !cur.is_empty() {
        raw.push(cur);
    }

    // Second pass: strip move numbers, classify result tokens.
    let mut moves = Vec::new();
    let mut result = None;
    for token in raw {
        if let Some(res) = result_token(&token) {
            result = Some(res.to_string());
            continue;
        }
        if let Some(san) = strip_move_number(&token) {
            if !san.is_empty() {
                moves.push(san);
            }
        }
    }
    (moves, result)
}

/// Result tokens, normalized to their canonical spelling.
fn result_token(token: &str) -> Option<&'static str> {
    match token {
        "1-0" => Some("1-0"),
        "0-1" => Some("0-1"),
        "1/2-1/2" => Some("1/2-1/2"),
        "*" => Some("*"),
        _ => None,
    }
}

/// Strip a leading move number (`12.`, `12...`, `12.e4` → `e4`). Returns `None` for a token that is
/// only a move number.
fn strip_move_number(token: &str) -> Option<String> {
    let b = token.as_bytes();
    let mut i = 0;
    while i < b.len() && b[i].is_ascii_digit() {
        i += 1;
    }
    if i > 0 && i < b.len() && b[i] == b'.' {
        while i < b.len() && b[i] == b'.' {
            i += 1;
        }
        return Some(token[i..].to_string());
    }
    if i == b.len() && i > 0 {
        // Pure move number.
        return None;
    }
    Some(token.to_string())
}

/// Normalize a SAN token for matching: strip check/mate/annotation suffixes and accept the
/// zero-form of castling.
fn normalize_san(token: &str) -> String {
    let mut s = token.trim().to_string();
    while matches!(
        s.chars().last(),
        Some('+') | Some('#') | Some('!') | Some('?')
    ) {
        s.pop();
    }
    match s.as_str() {
        "0-0" => "O-O".to_string(),
        "0-0-0" => "O-O-O".to_string(),
        _ => s,
    }
}

fn square_name(sq: crate::types::Square) -> String {
    let mut s = String::with_capacity(2);
    s.push((b'a' + file_of(sq)) as char);
    s.push((b'1' + rank_of(sq)) as char);
    s
}

/// The SAN (without check/mate suffix) of `m` in `pos`, using `legal` for disambiguation.
fn san_base(pos: &Position, legal: &MoveList, m: Move) -> String {
    let Some((_color, pt)) = pos.piece_on(m.from) else {
        return String::new();
    };
    // Castling: a king moving two files.
    if pt == KING && (file_of(m.to) as i32 - file_of(m.from) as i32).abs() == 2 {
        return if file_of(m.to) > file_of(m.from) {
            "O-O".to_string()
        } else {
            "O-O-O".to_string()
        };
    }
    // A capture is an enemy piece on the target, or an en-passant landing on the ep square.
    let capture =
        pos.piece_on(m.to).is_some() || (pt == PAWN && pos.ep_included && pos.ep == m.to as i8);
    let mut s = String::with_capacity(8);
    if pt == PAWN {
        if capture {
            s.push((b'a' + file_of(m.from)) as char);
            s.push('x');
        }
        s.push_str(&square_name(m.to));
        if m.promo != PROMO_NONE {
            s.push('=');
            s.push(crate::types::promo_char(m.promo).to_ascii_uppercase());
        }
    } else {
        s.push(crate::types::PIECE_CHARS[pt].to_ascii_uppercase());
        // Disambiguation: another legal move of the same piece type to the same square.
        let ambiguous = legal
            .iter()
            .any(|&o| o != m && o.to == m.to && pos.piece_on(o.from).map(|(_c, p)| p) == Some(pt));
        if ambiguous {
            let same_file = legal
                .iter()
                .filter(|&&o| {
                    o != m && o.to == m.to && pos.piece_on(o.from).map(|(_c, p)| p) == Some(pt)
                })
                .all(|&o| file_of(o.from) == file_of(m.from));
            if same_file {
                s.push((b'1' + rank_of(m.from)) as char);
            } else {
                s.push((b'a' + file_of(m.from)) as char);
            }
        }
        if capture {
            s.push('x');
        }
        s.push_str(&square_name(m.to));
    }
    s
}

/// Replay a game's main line. Starts from the `FEN` header when present, else the standard start
/// position. Returns the final position. An illegal or unmatched SAN token is an error.
pub fn replay(game: &PgnGame) -> Result<Position, String> {
    let mut pos = match game.header("FEN") {
        Some(fen) => Position::from_fen(fen).map_err(|e| {
            format!(
                "pgn: bad FEN header for game {:?}: {e}",
                game.header("Event")
            )
        })?,
        None => Position::startpos(),
    };
    for (i, token) in game.moves.iter().enumerate() {
        let want = normalize_san(token);
        let legal = crate::movegen::generate_legal(&mut pos);
        let mut found = None;
        for &m in legal.iter() {
            if san_base(&pos, &legal, m) == want {
                found = Some(m);
                break;
            }
        }
        let Some(m) = found else {
            return Err(format!(
                "pgn: move {} ({token:?}) is not a legal SAN move in {}",
                i + 1,
                pos.to_fen()
            ));
        };
        let _undo = pos.make_move(m);
    }
    Ok(pos)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A short game with headers, comments, a variation, NAGs and a result.
    const SAMPLE: &str = r#"[Event "Test"]
[Site "Somewhere"]
[Result "1-0"]

1. e4 {king pawn} e5 (1... c5 2. Nf3) 2. Nf3 Nc6 3. Bb5 a6 $1 4. Ba4 Nf6 5. O-O Be7 6. Re1 b5
7. Bb3 d6 8. c3 O-O 9. h3 Nb8 10. d4 Nbd7 1-0"#;

    #[test]
    fn parses_headers_moves_and_result() {
        let games = parse_games(SAMPLE).expect("parse");
        assert_eq!(games.len(), 1);
        let g = &games[0];
        assert_eq!(g.header("Event"), Some("Test"));
        assert_eq!(g.header("result"), Some("1-0"));
        assert_eq!(g.result.as_deref(), Some("1-0"));
        // The variation `1... c5 2. Nf3` and the comment/NAG are gone.
        assert_eq!(
            g.moves,
            vec![
                "e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O", "Be7", "Re1", "b5",
                "Bb3", "d6", "c3", "O-O", "h3", "Nb8", "d4", "Nbd7"
            ]
        );
    }

    #[test]
    fn replays_a_game_to_its_final_position() {
        let games = parse_games(SAMPLE).expect("parse");
        let pos = replay(&games[0]).expect("replay");
        // Final position after 10...Nbd7 in the Breyer-ish line above.
        assert_eq!(
            pos.to_fen(),
            "r1bq1rk1/2pnbppp/p2p1n2/1p2p3/3PP3/1BP2N1P/PP3PP1/RNBQR1K1 w - - 1 11"
        );
    }

    #[test]
    fn san_disambiguation_and_captures() {
        // Two knights that can both reach d4: Nc3 and Nf3 (via ... no); use a known position.
        // White: Nb1, Nf3, black pawn e5. `Nbd2` vs `Nfd2` disambiguation.
        let mut pos =
            Position::from_fen("rnbqkbnr/pppp1ppp/8/4p3/8/5N2/PPP1PPPP/RNBQKB1R w KQkq - 0 2")
                .expect("fen");
        let legal = crate::movegen::generate_legal(&mut pos);
        let mut saw_nfd2 = false;
        for &m in legal.iter() {
            let san = san_base(&pos, &legal, m);
            if san == "Nfd2" {
                saw_nfd2 = true;
            }
            assert!(!san.is_empty());
        }
        assert!(saw_nfd2, "expected the disambiguated knight move Nfd2");
    }

    #[test]
    fn illegal_san_is_an_error_not_a_skip() {
        let mut g = parse_games(SAMPLE).expect("parse").remove(0);
        g.moves.truncate(4);
        g.moves.push("Ke3".into()); // illegal: a king cannot move two squares
        let err = replay(&g).err().expect("must reject");
        assert!(err.contains("Ke3"), "error names the token: {err}");
        assert!(err.contains("pgn:"), "error is prefixed: {err}");
    }

    #[test]
    fn headerless_movetext_is_one_game() {
        let games = parse_games("1. e4 e5 2. Nf3 1-0").expect("parse");
        assert_eq!(games.len(), 1);
        assert_eq!(games[0].moves, vec!["e4", "e5", "Nf3"]);
        assert_eq!(games[0].result.as_deref(), Some("1-0"));
    }

    #[test]
    fn fen_header_sets_the_start_position() {
        let text = "[FEN \"8/8/8/8/8/8/8/K6k w - - 0 1\"]\n\n1. Kb1 0-1";
        let games = parse_games(text).expect("parse");
        let pos = replay(&games[0]).expect("replay");
        assert_eq!(pos.to_fen(), "8/8/8/8/8/8/8/1K5k b - - 1 1");
    }

    #[test]
    fn multiple_games_are_split_on_a_new_header_block() {
        let text = "[Event \"A\"]\n\n1. e4 e5 1-0\n[Event \"B\"]\n\n1. d4 d5 0-1";
        let games = parse_games(text).expect("parse");
        assert_eq!(games.len(), 2);
        assert_eq!(games[0].header("Event"), Some("A"));
        assert_eq!(games[1].header("Event"), Some("B"));
        assert_eq!(games[1].result.as_deref(), Some("0-1"));
    }

    #[test]
    fn escaped_quotes_in_header_values() {
        let games = parse_games("[Event \"a \\\"quoted\\\" word\"]\n\n1. e4 1-0").expect("parse");
        assert_eq!(games[0].header("Event"), Some("a \"quoted\" word"));
    }

    #[test]
    fn zero_form_castling_matches() {
        let text = "[FEN \"r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1\"]\n\n1. 0-0 0-0-0";
        let games = parse_games(text).expect("parse");
        assert_eq!(games[0].moves, vec!["0-0", "0-0-0"]);
        let pos = replay(&games[0]).expect("replay");
        assert_eq!(pos.to_fen(), "2kr3r/8/8/8/8/8/8/R4RK1 w - - 2 2");
    }

    #[test]
    fn semicolon_line_comments_are_stripped() {
        // `;` starts a comment that runs to the end of the line, whether it follows a move or
        // stands alone. The moves on the next line must still be read.
        let text = "1. e4 e5 ; a line comment\n; a whole-line comment\n2. Nf3 Nc6 1-0";
        let games = parse_games(text).expect("parse");
        assert_eq!(games[0].moves, vec!["e4", "e5", "Nf3", "Nc6"]);
        assert_eq!(games[0].result.as_deref(), Some("1-0"));
        let pos = replay(&games[0]).expect("replay");
        assert_eq!(
            pos.to_fen(),
            "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
        );
    }

    #[test]
    fn semicolon_inside_a_brace_comment_does_not_truncate() {
        // A `;` inside `{...}` is comment text, not a line-comment start.
        let text = "1. e4 { a ; b } e5 2. Nf3 1-0";
        let games = parse_games(text).expect("parse");
        assert_eq!(games[0].moves, vec!["e4", "e5", "Nf3"]);
    }
}
