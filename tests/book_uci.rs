//! UCI integration tests for the embedded opening book (`src/book.rs`).
//!
//! The book is a root-only shortcut for clock searches; these tests pin the contract end to end
//! through the real binary: the `Book` option is advertised, a clock search on a book position
//! returns the stored move with its ponder, the option toggles it off, fixed-depth searches bypass
//! it, and a malformed option value is reported rather than silently ignored.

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

#[test]
fn book_option_is_advertised() {
    let (mut child, reader) = start();
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "uci").unwrap();
    writeln!(stdin, "quit").unwrap();
    stdin.flush().unwrap();
    let lines = wait_for(&mut child, &reader, "uciok", Duration::from_secs(10));
    assert!(
        lines
            .iter()
            .any(|l| l == "option name Book type check default true"),
        "Book option not advertised: {lines:?}"
    );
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
