//! UCI integration tests for the embedded opening book (`src/book.rs`).
//!
//! The book is a root-only shortcut for clock searches; these tests pin the contract end to end
//! through the real binary: the standard `OwnBook` option is advertised, its legacy `Book` alias
//! toggles the same state, clock searches honor the selection, fixed-depth searches bypass the
//! book, and malformed option values are reported rather than silently ignored.

use std::io::{BufRead, BufReader, Write};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{channel, Receiver};
use std::thread;
use std::time::{Duration, Instant};

fn start() -> (Child, Receiver<String>) {
    let bin = env!("CARGO_BIN_EXE_flawless");
    let mut child = Command::new(bin)
        .arg("uci")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn flawless");
    let stdout = child.stdout.take().expect("stdout piped");
    let (tx, rx) = channel();
    thread::spawn(move || {
        let reader = BufReader::new(stdout);
        for line in reader.lines() {
            if let Ok(l) = line {
                if tx.send(l).is_err() {
                    break;
                }
            } else {
                break;
            }
        }
    });
    (child, rx)
}

fn wait_for(
    child: &mut Child,
    rx: &Receiver<String>,
    token: &str,
    timeout: Duration,
) -> Vec<String> {
    let start = Instant::now();
    let mut lines = Vec::new();
    loop {
        let remaining = timeout.saturating_sub(start.elapsed());
        if remaining.is_zero() {
            let _ = child.kill();
            let _ = child.wait();
            panic!("timed out waiting for {token}; lines so far: {lines:?}");
        }
        match rx.recv_timeout(remaining) {
            Ok(line) => {
                let line = line.trim_end().to_string();
                if line.starts_with(token) {
                    lines.push(line);
                    return lines;
                }
                lines.push(line);
            }
            Err(_) => {
                let _ = child.kill();
                let _ = child.wait();
                panic!("engine exited early waiting for {token}; lines so far: {lines:?}");
            }
        }
    }
}

fn bestmove(lines: &[String]) -> String {
    for l in lines {
        if let Some(rest) = l.strip_prefix("bestmove ") {
            return rest.trim().to_string();
        }
    }
    panic!("no bestmove in lines: {lines:?}")
}

fn reported_nodes(lines: &[String]) -> u64 {
    lines
        .iter()
        .find_map(|line| line.strip_prefix("info nodes ")?.parse().ok())
        .unwrap_or_else(|| panic!("no final node count in lines: {lines:?}"))
}

#[test]
fn standard_ownbook_option_is_advertised() {
    let (mut child, reader) = start();
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "uci").unwrap();
    writeln!(stdin, "quit").unwrap();
    stdin.flush().unwrap();
    let lines = wait_for(&mut child, &reader, "uciok", Duration::from_secs(10));
    assert!(
        lines
            .iter()
            .any(|l| l == "option name OwnBook type check default true"),
        "standard OwnBook option not advertised: {lines:?}"
    );
}

#[test]
fn ownbook_standard_alias_disables_and_reenables_book_play() {
    let (mut child, reader) = start();
    send_lines(
        &mut child,
        &[
            "uci".into(),
            "isready".into(),
            "setoption name OwnBook value false".into(),
            "position startpos".into(),
            "go wtime 2000 btime 2000".into(),
        ],
    );
    let disabled = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    assert!(
        reported_nodes(&disabled) > 0,
        "OwnBook=false must run a search instead of returning the book shortcut: {disabled:?}"
    );
    assert!(!bestmove(&disabled).starts_with("e2e4 ponder e7e5"));

    send_lines(
        &mut child,
        &[
            "setoption name OwnBook value true".into(),
            "position startpos".into(),
            "go wtime 2000 btime 2000".into(),
        ],
    );
    let enabled = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    assert_eq!(
        bestmove(&enabled),
        "e2e4 ponder e7e5",
        "OwnBook=true must restore the book shortcut: {enabled:?}"
    );
    assert_eq!(
        reported_nodes(&enabled),
        0,
        "the book shortcut should not search nodes: {enabled:?}"
    );
    send_lines(&mut child, &["quit".into()]);
    let _ = child.wait();
}

#[test]
fn clock_search_on_startpos_returns_book_move() {
    let (mut child, reader) = start();
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "uci").unwrap();
    writeln!(stdin, "isready").unwrap();
    writeln!(stdin, "position startpos").unwrap();
    writeln!(stdin, "go wtime 2000 btime 2000").unwrap();
    writeln!(stdin, "quit").unwrap();
    stdin.flush().unwrap();
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    assert_eq!(
        bestmove(&lines),
        "e2e4 ponder e7e5",
        "clock search on startpos must use the book: {lines:?}"
    );
}

#[test]
fn book_disabled_by_option_forces_a_search() {
    let (mut child, reader) = start();
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "uci").unwrap();
    writeln!(stdin, "isready").unwrap();
    writeln!(stdin, "setoption name Book value false").unwrap();
    writeln!(stdin, "position startpos").unwrap();
    writeln!(stdin, "go wtime 2000 btime 2000").unwrap();
    writeln!(stdin, "quit").unwrap();
    stdin.flush().unwrap();
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    let bm = bestmove(&lines);
    // With the book off the engine searches; the result must not be the book's ponder line.
    assert!(
        !bm.starts_with("e2e4 ponder e7e5"),
        "Book=false must not return the book move: {lines:?}"
    );
}

#[test]
fn fixed_depth_search_bypasses_the_book() {
    let (mut child, reader) = start();
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "uci").unwrap();
    writeln!(stdin, "isready").unwrap();
    writeln!(stdin, "position startpos").unwrap();
    writeln!(stdin, "go depth 3").unwrap();
    writeln!(stdin, "quit").unwrap();
    stdin.flush().unwrap();
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    let bm = bestmove(&lines);
    // A fixed-depth search is an explicit search request: it must not take the book shortcut. The
    // book returns the stored move with a ponder and zero nodes; a real search returns a move
    // without the book ponder and reports a positive node count.
    assert!(
        !bm.starts_with("e2e4 ponder e7e5"),
        "go depth must not use the book: {lines:?}"
    );
    let nodes: u64 = lines
        .iter()
        .find_map(|l| {
            l.strip_prefix("info nodes ")
                .and_then(|v| v.trim().parse().ok())
        })
        .unwrap_or(0);
    assert!(
        nodes > 0,
        "go depth must actually search (nodes>0): {lines:?}"
    );
}

#[test]
fn deeper_book_line_returns_stored_move() {
    let (mut child, reader) = start();
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "uci").unwrap();
    writeln!(stdin, "isready").unwrap();
    writeln!(stdin, "position startpos moves e2e4 e7e5 g1f3").unwrap();
    writeln!(stdin, "go wtime 2000 btime 2000").unwrap();
    writeln!(stdin, "quit").unwrap();
    stdin.flush().unwrap();
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    assert_eq!(
        bestmove(&lines),
        "b8c6 ponder f1b5",
        "1.e4 e5 2.Nf3 must use the book (Nc6, ponder Bb5): {lines:?}"
    );
}

#[test]
fn malformed_book_option_value_is_reported() {
    let (mut child, reader) = start();
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "uci").unwrap();
    writeln!(stdin, "setoption name Book value maybe").unwrap();
    writeln!(stdin, "isready").unwrap();
    writeln!(stdin, "quit").unwrap();
    stdin.flush().unwrap();
    let lines = wait_for(&mut child, &reader, "readyok", Duration::from_secs(10));
    assert!(
        lines
            .iter()
            .any(|l| l.contains("option Book expects true/false")),
        "malformed Book value must be reported: {lines:?}"
    );
}

// ---- external book files (`setoption name Book File`) ----

const STARTPOS_FEN: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

/// Write `content` to a unique temp file and return its path (caller removes it).
fn write_temp_book(tag: &str, content: &str) -> std::path::PathBuf {
    let path = std::env::temp_dir().join(format!(
        "flawless_book_uci_{}_{}.txt",
        std::process::id(),
        tag
    ));
    std::fs::write(&path, content).expect("write temp book file");
    path
}

fn send_lines(child: &mut Child, lines: &[String]) {
    let stdin = child.stdin.as_mut().unwrap();
    for l in lines {
        writeln!(stdin, "{l}").unwrap();
    }
    stdin.flush().unwrap();
}

#[test]
fn book_file_option_is_advertised() {
    let (mut child, reader) = start();
    send_lines(&mut child, &["uci".into(), "quit".into()]);
    let lines = wait_for(&mut child, &reader, "uciok", Duration::from_secs(10));
    assert!(
        lines
            .iter()
            .any(|l| l == "option name Book File type string"),
        "Book File option not advertised: {lines:?}"
    );
}

/// The full lifecycle: load an external file (its move replaces the embedded recommendation),
/// then clear it with an empty value and the embedded book comes back.
#[test]
fn external_book_file_replaces_and_restores_the_embedded_book() {
    let path = write_temp_book("lifecycle", &format!("{STARTPOS_FEN} | d2d4 | d7d5\n"));
    let (mut child, reader) = start();
    send_lines(
        &mut child,
        &[
            "uci".into(),
            "isready".into(),
            format!("setoption name Book File value {}", path.display()),
            "position startpos".into(),
            "go wtime 2000 btime 2000".into(),
        ],
    );
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    assert!(
        lines
            .iter()
            .any(|l| l.contains("Book File loaded 1 entries")),
        "load must be reported: {lines:?}"
    );
    assert_eq!(
        bestmove(&lines),
        "d2d4 ponder d7d5",
        "clock search must use the external book: {lines:?}"
    );

    // Empty value restores the embedded book (startpos recommendation e2e4/e7e5).
    send_lines(
        &mut child,
        &[
            "setoption name Book File value".into(),
            "position startpos".into(),
            "go wtime 2000 btime 2000".into(),
            "quit".into(),
        ],
    );
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    assert_eq!(
        bestmove(&lines),
        "e2e4 ponder e7e5",
        "clearing Book File must restore the embedded book: {lines:?}"
    );
    let _ = std::fs::remove_file(&path);
}

/// A rejected file (missing path or invalid content) keeps the previously active book.
#[test]
fn rejected_book_file_keeps_the_previous_book() {
    let good = write_temp_book("keep", &format!("{STARTPOS_FEN} | d2d4 | d7d5\n"));
    let bad = write_temp_book("bad", "not a book line\n");
    let (mut child, reader) = start();
    send_lines(
        &mut child,
        &[
            "uci".into(),
            "isready".into(),
            format!("setoption name Book File value {}", good.display()),
            // Missing file: must be reported and must not clobber the loaded book.
            "setoption name Book File value /nonexistent/flawless_book.txt".into(),
            // Invalid content: same contract.
            format!("setoption name Book File value {}", bad.display()),
            "position startpos".into(),
            "go wtime 2000 btime 2000".into(),
            "quit".into(),
        ],
    );
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    let rejects: Vec<&String> = lines
        .iter()
        .filter(|l| l.contains("book file rejected"))
        .collect();
    assert_eq!(
        rejects.len(),
        2,
        "both bad files must be reported: {lines:?}"
    );
    assert_eq!(
        bestmove(&lines),
        "d2d4 ponder d7d5",
        "a rejected file must keep the previously loaded book: {lines:?}"
    );
    let _ = std::fs::remove_file(&good);
}

/// CodeRabbit review on PR #31: a path whose text contains repeated spaces must reach
/// `Book::from_file` unchanged — tokenizing and rejoining the `setoption` line used to
/// collapse `/tmp/x  book.txt` into `/tmp/x book.txt` (wrong or missing file).
#[test]
fn book_file_path_with_repeated_spaces_is_preserved() {
    let mut path = std::env::temp_dir();
    path.push("flawless  double space book.txt");
    std::fs::write(&path, format!("{STARTPOS_FEN} | d2d4 | d7d5\n")).expect("temp book");
    let (mut child, reader) = start();
    send_lines(
        &mut child,
        &[
            "uci".into(),
            "isready".into(),
            format!("setoption name Book File value {}", path.display()),
            "position startpos".into(),
            "go wtime 2000 btime 2000".into(),
            "quit".into(),
        ],
    );
    let lines = wait_for(&mut child, &reader, "bestmove", Duration::from_secs(10));
    assert!(
        lines
            .iter()
            .any(|l| l.contains("Book File loaded 1 entries")),
        "the double-space path must load: {lines:?}"
    );
    assert_eq!(
        bestmove(&lines),
        "d2d4 ponder d7d5",
        "clock search must use the externally loaded book: {lines:?}"
    );
    let _ = std::fs::remove_file(&path);
}
