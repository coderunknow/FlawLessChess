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
    // Tag-looking lines are boundaries only outside comments and variations. This state spans
    // lines so a header-like line inside a multiline brace comment cannot split a game.
    let mut in_brace_comment = false;
    let mut variation_depth = 0u32;

    let flush = |headers: &mut Vec<(String, String)>,
                 movetext: &mut String,
                 games: &mut Vec<PgnGame>|
     -> Result<(), String> {
        if !headers.is_empty() || !movetext.trim().is_empty() {
            let (moves, result) = tokenize_movetext(movetext)?;
            games.push(PgnGame {
                headers: std::mem::take(headers),
                moves,
                result,
            });
        } else {
            headers.clear();
        }
        movetext.clear();
        Ok(())
    };

    for raw in text.lines() {
        let line = raw.trim();
        if line.is_empty() {
            continue;
        }
        if !in_brace_comment && variation_depth == 0 && line.starts_with('[') {
            if seen_movetext {
                // A top-level header block after movetext begins the next game.
                flush(&mut headers, &mut movetext, &mut games)?;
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
            // Keep line boundaries: `;` comments stop at EOL, while brace comments may span it.
            movetext.push('\n');
        }
        movetext.push_str(line);

        // Track only enough structure to recognize a tag pair at the start of a later line.
        // `tokenize_movetext` remains the authority for reporting unmatched delimiters.
        for c in line.chars() {
            if in_brace_comment {
                if c == '}' {
                    in_brace_comment = false;
                }
                continue;
            }
            match c {
                '{' => in_brace_comment = true,
                ';' => break,
                '(' => {
                    variation_depth = variation_depth
                        .checked_add(1)
                        .ok_or_else(|| "pgn: variation nesting is too deep".to_string())?;
                }
                ')' if variation_depth > 0 => variation_depth -= 1,
                _ => {}
            }
        }
    }
    flush(&mut headers, &mut movetext, &mut games)?;
    if games.is_empty() {
        return Err("pgn: no games found".to_string());
    }
    Ok(games)
}

/// Parse `[Name "Value"]`, accepting only PGN's two defined escapes: `\\` and `\"`.
fn parse_header_line(line: &str) -> Option<(String, String)> {
    let inner = line.strip_prefix('[')?.strip_suffix(']')?;
    let space = inner.find(char::is_whitespace)?;
    let name = inner[..space].trim();
    if name.is_empty() {
        return None;
    }
    let rest = inner[space..].trim_start().strip_prefix('"')?;
    let mut value = String::new();
    let mut chars = rest.char_indices();
    let mut closing_quote = None;
    while let Some((index, c)) = chars.next() {
        match c {
            '\\' => match chars.next() {
                Some((_, '"')) => value.push('"'),
                Some((_, '\\')) => value.push('\\'),
                _ => return None,
            },
            '"' => {
                closing_quote = Some(index);
                break;
            }
            _ => value.push(c),
        }
    }
    let closing_quote = closing_quote?;
    if !rest[closing_quote + 1..].trim().is_empty() {
        return None;
    }
    Some((name.to_string(), value))
}

/// Split movetext into SAN tokens and the result. Comments (`{...}` and `;` line comments),
/// variations and NAGs are removed, move numbers stripped.
fn tokenize_movetext(text: &str) -> Result<(Vec<String>, Option<String>), String> {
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
                let mut closed = false;
                for n in chars.by_ref() {
                    if n == '}' {
                        closed = true;
                        break;
                    }
                }
                if !closed {
                    return Err("pgn: unterminated brace comment".to_string());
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
                paren_depth = paren_depth
                    .checked_add(1)
                    .ok_or_else(|| "pgn: variation nesting is too deep".to_string())?;
                if !cur.is_empty() {
                    raw.push(std::mem::take(&mut cur));
                }
            }
            ')' => {
                if paren_depth == 0 {
                    return Err("pgn: unmatched closing variation parenthesis".to_string());
                }
                paren_depth -= 1;
            }
            '$' => {
                // PGN NAGs are decimal values in 0..=255. Keep a marker in the main line so a
                // NAG after a game-result token cannot be silently accepted as trailing text.
                let mut nag = String::from("$");
                let mut value = 0u16;
                let mut digits = 0usize;
                while chars.peek().is_some_and(|n| n.is_ascii_digit()) {
                    let digit = chars.next().expect("peeked digit") as u8 - b'0';
                    value = value.saturating_mul(10).saturating_add(digit as u16);
                    nag.push((b'0' + digit) as char);
                    digits += 1;
                }
                if digits == 0 || value > 255 {
                    return Err("pgn: numeric annotation glyph must be $0..$255".to_string());
                }
                if paren_depth == 0 {
                    if !cur.is_empty() {
                        raw.push(std::mem::take(&mut cur));
                    }
                    raw.push(nag);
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
    if paren_depth != 0 {
        return Err("pgn: unterminated variation".to_string());
    }
    if !cur.is_empty() {
        raw.push(cur);
    }

    // Second pass: strip move numbers, classify result tokens.
    let mut moves = Vec::new();
    let mut result = None;
    for token in raw {
        if result.is_some() {
            return Err("pgn: movetext continues after the game-result token".to_string());
        }
        if token.starts_with('$') {
            continue;
        }
        if let Some(res) = result_token(&token) {
            result = Some(res.to_string());
            continue;
        }
        if let Some(san) = strip_move_number(&token)? {
            moves.push(san);
        }
    }
    Ok((moves, result))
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

/// Strip a leading move number (`12.`, `12...`, `12.e4` → `e4`). A move number has exactly one
/// or three periods; malformed numeric tokens fail rather than disappearing from the main line.
fn strip_move_number(token: &str) -> Result<Option<String>, String> {
    let bytes = token.as_bytes();
    let mut i = 0;
    while i < bytes.len() && bytes[i].is_ascii_digit() {
        i += 1;
    }
    if i == 0 {
        return Ok(Some(token.to_string()));
    }
    if i == bytes.len() {
        return Err("pgn: move number must end in `.` or `...`".to_string());
    }
    if bytes[i] != b'.' {
        return Ok(Some(token.to_string()));
    }
    let dots_start = i;
    while i < bytes.len() && bytes[i] == b'.' {
        i += 1;
    }
    if !matches!(i - dots_start, 1 | 3) {
        return Err("pgn: move number must have one or three periods".to_string());
    }
    if i == bytes.len() {
        Ok(None)
    } else {
        Ok(Some(token[i..].to_string()))
    }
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
        // SAN disambiguation follows the alternatives relative to this move: use the file when
        // no other legal source shares it, the rank when the file is shared, and both when an
        // alternative shares the file and another shares the rank.
        let mut ambiguous = false;
        let mut same_file = false;
        let mut same_rank = false;
        for &other in legal.iter() {
            if other != m
                && other.to == m.to
                && pos.piece_on(other.from).map(|(_c, piece)| piece) == Some(pt)
            {
                ambiguous = true;
                same_file |= file_of(other.from) == file_of(m.from);
                same_rank |= rank_of(other.from) == rank_of(m.from);
            }
        }
        if ambiguous {
            if same_file && same_rank {
                s.push((b'a' + file_of(m.from)) as char);
                s.push((b'1' + rank_of(m.from)) as char);
            } else if same_file {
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

/// Starting position for a game. Uses its `FEN` header when present, otherwise the standard start.
pub fn start_position(game: &PgnGame) -> Result<Position, String> {
    match game.header("FEN") {
        Some(fen) => Position::from_fen(fen).map_err(|e| {
            format!(
                "pgn: bad FEN header for game {:?}: {e}",
                game.header("Event")
            )
        }),
        None => Ok(Position::startpos()),
    }
}

/// Replay a game's main line. Starts from the `FEN` header when present, else the standard start
/// position. Returns the final position. An illegal or unmatched SAN token is an error.
pub fn replay(game: &PgnGame) -> Result<Position, String> {
    replay_main_line(game, |_| {})
}

/// Replay a game's main line and return each accepted SAN move's canonical UCI spelling too.
pub fn replay_with_uci(game: &PgnGame) -> Result<(Position, Vec<String>), String> {
    let mut uci_moves = Vec::with_capacity(game.moves.len());
    let pos = replay_main_line(game, |m| uci_moves.push(m.to_uci()))?;
    Ok((pos, uci_moves))
}

fn replay_main_line(game: &PgnGame, mut on_move: impl FnMut(Move)) -> Result<Position, String> {
    let mut pos = start_position(game)?;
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
        on_move(m);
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
        // White's b1 and f3 knights can both reach d2; the main line is disambiguated by file.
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
    fn start_position_preserves_fen_side_and_fullmove() {
        let text = r#"[FEN "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 42"]

42... O-O *"#;
        let games = parse_games(text).expect("parse");
        let start = start_position(&games[0]).expect("FEN start");
        assert_eq!(start.side, crate::types::BLACK);
        assert_eq!(start.fullmove, 42);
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
        let (pos, uci) = replay_with_uci(&games[0]).expect("replay");
        assert_eq!(uci, vec!["e1g1", "e8c8"]);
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

    #[test]
    fn header_looking_lines_inside_multiline_comments_do_not_split_games() {
        let text = "[Event \"outer\"]\n\n1. e4 {comment starts\n[Event \"inside comment\"]\n[Result \"0-1\"]\n\nstill comment} e5 1-0";
        let games = parse_games(text).expect("valid comment spans lines");
        assert_eq!(games.len(), 1);
        assert_eq!(games[0].header("Event"), Some("outer"));
        assert_eq!(games[0].header("Result"), None);
        assert_eq!(games[0].moves, vec!["e4", "e5"]);
        assert_eq!(games[0].result.as_deref(), Some("1-0"));
        assert_eq!(
            replay(&games[0]).expect("replay").to_fen(),
            "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2"
        );
    }

    #[test]
    fn san_disambiguation_uses_file_rank_or_both_for_three_knights() {
        let fen = "7k/8/2N5/8/8/1N6/2N5/K7 w - - 0 1";
        let mut pos = Position::from_fen(fen).expect("fen");
        let legal = crate::movegen::generate_legal(&mut pos);
        for (uci, expected_san) in [("c2d4", "N2d4"), ("c6d4", "N6d4"), ("b3d4", "Nbd4")] {
            let mv = legal
                .iter()
                .find(|&&m| m.to_uci() == uci)
                .copied()
                .expect("legal knight move");
            assert_eq!(san_base(&pos, &legal, mv), expected_san);
        }

        let valid = PgnGame {
            headers: vec![("FEN".into(), fen.into())],
            moves: vec!["N2d4".into()],
            result: None,
        };
        let (_, uci) = replay_with_uci(&valid).expect("canonical rank disambiguation");
        assert_eq!(uci, vec!["c2d4"]);
        let invalid = PgnGame {
            moves: vec!["Ncd4".into()],
            ..valid
        };
        assert!(replay(&invalid).is_err(), "file-only SAN remains ambiguous");
    }

    #[test]
    fn san_disambiguation_uses_both_file_and_rank_when_both_are_needed() {
        let fen = "7k/8/2N5/8/8/8/2N1N3/K7 w - - 0 1";
        let mut pos = Position::from_fen(fen).expect("fen");
        let legal = crate::movegen::generate_legal(&mut pos);
        let move_from_c2 = legal
            .iter()
            .find(|&&m| m.to_uci() == "c2d4")
            .copied()
            .expect("c2d4 is legal");
        assert_eq!(san_base(&pos, &legal, move_from_c2), "Nc2d4");

        let game = PgnGame {
            headers: vec![("FEN".into(), fen.into())],
            moves: vec!["Nc2d4".into()],
            result: None,
        };
        let (_, uci) = replay_with_uci(&game).expect("both-coordinate SAN replays");
        assert_eq!(uci, vec!["c2d4"]);
    }

    #[test]
    fn game_result_terminates_the_main_line() {
        for text in ["1. e4 1-0 e5", "1. e4 1-0 0-1", "1. e4 1-0 $1"] {
            let err = parse_games(text).expect_err("trailing movetext after result is invalid");
            assert!(err.contains("after the game-result"), "got {err:?}");
        }
    }

    #[test]
    fn malformed_headers_nags_and_move_numbers_fail_closed() {
        for header in [
            r#"[Event "bad"quote"]"#,
            r#"[Event "bad\q"]"#,
            r#"[Event "value"junk]"#,
        ] {
            let text = format!("{header}\n\n1. e4 1-0");
            assert!(
                parse_games(&text).is_err(),
                "malformed header must fail: {header:?}"
            );
        }
        for (text, expected) in [
            ("1. e4 $ 1-0", "numeric annotation glyph"),
            ("1. e4 $256 1-0", "numeric annotation glyph"),
            ("1.. e4 1-0", "one or three periods"),
            ("12 e4 1-0", "move number must end"),
        ] {
            let err = parse_games(text).expect_err("malformed token must fail");
            assert!(err.contains(expected), "expected {expected:?}, got {err:?}");
        }
    }

    #[test]
    fn unterminated_comments_and_unbalanced_variations_are_errors() {
        for (text, expected) in [
            ("1. e4 {unfinished", "unterminated brace comment"),
            ("1. e4 (1... c5 2. Nf3", "unterminated variation"),
            ("1. e4 ) e5", "unmatched closing variation"),
        ] {
            let err = parse_games(text).expect_err("malformed movetext must fail closed");
            assert!(err.contains(expected), "expected {expected:?}, got {err:?}");
        }
    }
}
