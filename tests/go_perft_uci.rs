//! UCI `go perft <depth>` protocol tests (feature: bounded divide diagnostic).
//!
//! Contract under test (src/uci.rs `cmd_go_perft`):
//! - valid form: per-move divide lines whose counts sum to `perft(depth)`, one summary line
//!   with `status=complete`, then `bestmove 0000` (a diagnostic has no best move);
//! - the GUI's position is never consumed by the diagnostic (it runs on a clone);
//! - malformed / mixed / out-of-range forms fail closed with `bestmove 0000` and NEVER start
//!   a search (no `info depth` line may appear);
//! - the visit cap marks output `status=visit-limit` with `visited` exactly at the cap.

use std::io::{BufRead, BufReader, Write};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{channel, Receiver};
use std::thread;
use std::time::Duration;

fn start() -> (Child, Receiver<String>) {
    let bin = env!("CARGO_BIN_EXE_flawless");
    let mut child = Command::new(bin)
        .args(["uci"])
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
            match line {
                Ok(l) => {
                    if tx.send(l).is_err() {
                        break;
                    }
                }
                Err(_) => break,
            }
        }
    });
    (child, rx)
}

fn send(child: &mut Child, line: &str) {
    let stdin = child.stdin.as_mut().expect("stdin piped");
    writeln!(stdin, "{line}").expect("write command");
    stdin.flush().expect("flush");
}

fn recv(rx: &Receiver<String>, timeout: Duration) -> String {
    rx.recv_timeout(timeout)
        .expect("engine line within timeout")
}

fn handshake(child: &mut Child, rx: &Receiver<String>) {
    send(child, "uci");
    loop {
        let l = recv(rx, Duration::from_secs(10));
        if l == "uciok" {
            return;
        }
    }
}

/// Read until `bestmove`, returning every line seen (inclusive).
fn until_bestmove(rx: &Receiver<String>, timeout: Duration) -> Vec<String> {
    let mut out = Vec::new();
    loop {
        let l = recv(rx, timeout);
        let done = l.starts_with("bestmove");
        out.push(l);
        if done {
            return out;
        }
    }
}

fn cleanup(mut child: Child) {
    send(&mut child, "quit");
    let _ = child.wait();
}

/// Valid form: divide counts are exact, sum to perft(5), and the position survives.
#[test]
fn go_perft_5_divides_completely_and_preserves_the_position() {
    let (mut child, rx) = start();
    handshake(&mut child, &rx);
    send(&mut child, "position startpos");
    send(&mut child, "go perft 5");
    let lines = until_bestmove(&rx, Duration::from_secs(60));

    let move_lines: Vec<&String> = lines
        .iter()
        .filter(|l| l.starts_with("info string perft "))
        .collect();
    // 20 root moves, each with its own count line (the summary line also starts with
    // "info string perft " but contains " depth ", so filter it out explicitly).
    let per_move: Vec<&&String> = move_lines
        .iter()
        .filter(|l| !l.contains(" status="))
        .collect();
    assert_eq!(per_move.len(), 20, "startpos has 20 root moves: {lines:?}");
    let sum: u64 = per_move
        .iter()
        .map(|l| {
            l.rsplit(": ")
                .next()
                .expect("count after colon")
                .parse::<u64>()
                .expect("numeric count")
        })
        .sum();
    assert_eq!(sum, 4_865_609, "divide counts must sum to perft(5)");
    let summary = lines
        .iter()
        .find(|l| l.contains("status="))
        .expect("summary line");
    assert!(
        summary.contains("nodes 4865609"),
        "summary must carry the total: {summary}"
    );
    assert!(
        summary.contains("status=complete"),
        "perft(5) fits the visit cap: {summary}"
    );
    assert!(
        !lines.iter().any(|l| l.starts_with("info depth")),
        "a diagnostic must not start a search: {lines:?}"
    );
    assert!(
        lines.last().expect("bestmove line") == "bestmove 0000",
        "diagnostics answer 0000: {lines:?}"
    );

    // The GUI's position was not consumed: the same startpos still divides at depth 1.
    send(&mut child, "go perft 1");
    let lines = until_bestmove(&rx, Duration::from_secs(10));
    let summary = lines
        .iter()
        .find(|l| l.contains("status="))
        .expect("summary line");
    assert!(
        summary.contains("nodes 20"),
        "position unchanged after go perft 5: {summary}"
    );
    cleanup(child);
}

/// Malformed, mixed and out-of-range forms fail closed: a syntax notice, `bestmove 0000`,
/// and no search.
#[test]
fn malformed_go_perft_fails_closed_without_searching() {
    let bad_forms: [&[&str]; 6] = [
        &["go", "perft"],
        &["go", "perft", "abc"],
        &["go", "perft", "65"],
        &["go", "perft", "-1"],
        &["go", "perft", "3", "extra"],
        &["go", "depth", "3", "perft", "2"],
    ];
    let (mut child, rx) = start();
    handshake(&mut child, &rx);
    send(&mut child, "position startpos");
    for form in bad_forms {
        send(&mut child, &form.join(" "));
        let lines = until_bestmove(&rx, Duration::from_secs(10));
        assert!(
            lines.iter().any(|l| l.starts_with("info string go perft")),
            "form {form:?} must report the syntax on stdout: {lines:?}"
        );
        assert!(
            !lines.iter().any(|l| l.starts_with("info depth")),
            "form {form:?} must not start a search: {lines:?}"
        );
        assert_eq!(
            lines.last().expect("bestmove"),
            "bestmove 0000",
            "form {form:?} must fail closed: {lines:?}"
        );
    }
    cleanup(child);
}

/// The visit cap engages on an oversized request and is reported honestly.
#[test]
#[cfg_attr(
    any(debug_assertions, feature = "profile-search", feature = "alloc-probe"),
    ignore = "the 64M-visit UCI cap runs in the uninstrumented release gate; debug/instrumented traversal is excessively slow"
)]
fn go_perft_visit_cap_marks_the_result_partial() {
    let (mut child, rx) = start();
    handshake(&mut child, &rx);
    send(&mut child, "position startpos");
    // startpos perft(9) needs far more than the 64 M interior visits of its tree.
    send(&mut child, "go perft 9");
    // Profile-aware bound: the full-cap traversal is ~22 s at release interior rates
    // (2.9 M visits/s measured on the reference box). Keep a bounded wait in the release
    // gate; the unoptimized debug variant is explicitly ignored above.
    let lines = until_bestmove(&rx, Duration::from_secs(120));
    let summary = lines
        .iter()
        .find(|l| l.contains("status="))
        .expect("summary line");
    assert!(
        summary.contains("status=visit-limit"),
        "an oversized divide must be marked partial: {summary}"
    );
    assert!(
        summary.contains("visited 64000000"),
        "the budget is consumed exactly: {summary}"
    );
    assert!(
        summary.contains("visit_limit=64000000"),
        "the summary must state the cap: {summary}"
    );
    assert_eq!(lines.last().expect("bestmove"), "bestmove 0000");
    cleanup(child);
}
