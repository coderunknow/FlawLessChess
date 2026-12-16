//! End-to-end regressions for standard UCI option compatibility and move-clock reserves.

use flawless::movegen::generate_legal;
use flawless::position::Position;
use flawless::types::Move;
use std::io::{BufRead, BufReader, Write};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{channel, Receiver};
use std::thread;
use std::time::{Duration, Instant};

fn start() -> (Child, Receiver<String>) {
    let mut child = Command::new(env!("CARGO_BIN_EXE_flawless"))
        .arg("uci")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn flawless");
    let stdout = child.stdout.take().expect("stdout piped");
    let (tx, rx) = channel();
    thread::spawn(move || {
        for line in BufReader::new(stdout).lines() {
            match line {
                Ok(line) => {
                    if tx.send(line).is_err() {
                        break;
                    }
                }
                Err(_) => break,
            }
        }
    });
    (child, rx)
}

fn send(child: &mut Child, commands: &[&str]) {
    let stdin = child.stdin.as_mut().expect("stdin piped");
    for command in commands {
        writeln!(stdin, "{command}").expect("write UCI command");
    }
    stdin.flush().expect("flush UCI commands");
}

fn wait_for(child: &mut Child, rx: &Receiver<String>, target: &str) -> Vec<String> {
    let deadline = Instant::now() + Duration::from_secs(10);
    let mut lines = Vec::new();
    loop {
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero() {
            let _ = child.kill();
            let _ = child.wait();
            panic!("timed out waiting for {target}; output: {lines:?}");
        }
        match rx.recv_timeout(remaining) {
            Ok(line) => {
                let done = line.starts_with(target);
                lines.push(line);
                if done {
                    return lines;
                }
            }
            Err(error) => {
                let _ = child.kill();
                let _ = child.wait();
                panic!("engine ended waiting for {target}: {error}; output: {lines:?}");
            }
        }
    }
}

fn wait_exit(child: &mut Child) {
    let deadline = Instant::now() + Duration::from_secs(5);
    loop {
        match child.try_wait().expect("wait for engine") {
            Some(status) => {
                assert!(status.success(), "engine exited with {status:?}");
                return;
            }
            None if Instant::now() < deadline => thread::sleep(Duration::from_millis(5)),
            None => {
                let _ = child.kill();
                let _ = child.wait();
                panic!("engine did not exit after quit");
            }
        }
    }
}

#[test]
fn uci_advertises_move_overhead_with_a_zero_behavior_change_default() {
    let (mut child, rx) = start();
    send(&mut child, &["uci", "isready", "quit"]);
    let lines = wait_for(&mut child, &rx, "readyok");
    assert!(
        lines
            .iter()
            .any(|line| { line == "option name Move Overhead type spin default 0 min 0 max 5000" }),
        "Move Overhead must be advertised with a backward-compatible default: {lines:?}"
    );
    wait_exit(&mut child);
}

#[test]
fn move_overhead_rejects_out_of_range_and_malformed_values_without_clobbering_valid_value() {
    let (mut child, rx) = start();
    send(
        &mut child,
        &[
            "uci",
            "setoption name Move Overhead value   25",
            "setoption name Move Overhead value 5001",
            "setoption name Move Overhead value -1",
            "setoption name Move Overhead value not-a-number",
            "setoption name Move Overhead value 18446744073709551616",
            "isready",
            "quit",
        ],
    );
    let lines = wait_for(&mut child, &rx, "readyok");
    assert!(
        lines
            .iter()
            .any(|line| line == "info string Move Overhead set to 25 ms"),
        "valid setting was not applied: {lines:?}"
    );
    let rejected: Vec<_> = lines
        .iter()
        .filter(|line| {
            line.contains("option Move Overhead expects 0..=5000 ms")
                && line.contains("keeping 25 ms")
        })
        .collect();
    assert_eq!(
        rejected.len(),
        4,
        "invalid settings must be rejected: {lines:?}"
    );
    wait_exit(&mut child);
}

#[test]
fn uci_advertises_threads_option_with_default_and_bounded_maximum() {
    let (mut child, rx) = start();
    send(&mut child, &["uci", "isready", "quit"]);
    let lines = wait_for(&mut child, &rx, "readyok");
    assert!(
        lines
            .iter()
            .any(|line| line == "option name Threads type spin default 1 min 1 max 64"),
        "Threads must be a documented UCI option with a safe default/bound: {lines:?}"
    );
    wait_exit(&mut child);
}

#[test]
fn lazy_smp_option_runs_a_search_with_one_global_node_cap() {
    let (mut child, rx) = start();
    send(&mut child, &["uci", "isready"]);
    let hello = wait_for(&mut child, &rx, "readyok");
    assert!(hello
        .iter()
        .any(|line| { line == "option name Threads type spin default 1 min 1 max 64" }));

    send(
        &mut child,
        &[
            "setoption name Threads value 0",
            "setoption name Threads value 65",
            "setoption name Threads value not-a-number",
            "setoption name Threads value   2",
            "position startpos",
            "go nodes 1024",
        ],
    );
    let lines = wait_for(&mut child, &rx, "bestmove ");
    assert!(
        lines
            .iter()
            .any(|line| line.contains("option Threads expects 1..=64")),
        "invalid Threads values must be rejected: {lines:?}"
    );
    assert!(
        lines
            .iter()
            .any(|line| line == "info string Threads set to 2"),
        "the valid Threads value was not applied: {lines:?}"
    );
    assert!(
        lines.iter().any(|line| line == "info nodes 1024"),
        "the multi-worker search must enforce the node cap globally: {lines:?}"
    );
    let bestmove = lines
        .iter()
        .find(|line| line.starts_with("bestmove "))
        .expect("UCI bestmove");
    let mv = Move::from_uci(bestmove.split_whitespace().nth(1).unwrap_or(""))
        .expect("start-position SMP search returns a coordinate move");
    let mut start = Position::startpos();
    assert!(
        generate_legal(&mut start).iter().any(|&legal| legal == mv),
        "start-position SMP search returned an illegal move: {bestmove}"
    );
    send(
        &mut child,
        &["position startpos", "go depth 2 searchmoves d2d4"],
    );
    let restricted = wait_for(&mut child, &rx, "bestmove ");
    assert!(
        restricted
            .iter()
            .any(|line| line.starts_with("bestmove d2d4")),
        "Lazy SMP must preserve strict searchmoves restrictions: {restricted:?}"
    );
    send(&mut child, &["quit"]);
    wait_exit(&mut child);
}

#[test]
fn maximum_thread_setting_is_accepted_with_one_global_node_cap() {
    let (mut child, rx) = start();
    send(&mut child, &["uci", "isready"]);
    wait_for(&mut child, &rx, "readyok");
    send(
        &mut child,
        &[
            "setoption name Threads value 64",
            "position startpos",
            "go nodes 256",
        ],
    );
    let lines = wait_for(&mut child, &rx, "bestmove ");
    assert!(
        lines
            .iter()
            .any(|line| line == "info string Threads set to 64"),
        "the advertised upper bound must be accepted: {lines:?}"
    );
    assert!(
        lines.iter().any(|line| line == "info nodes 256"),
        "the maximum worker count must share one exact node cap: {lines:?}"
    );
    let bestmove = lines
        .iter()
        .find(|line| line.starts_with("bestmove "))
        .expect("UCI bestmove");
    let mv = Move::from_uci(bestmove.split_whitespace().nth(1).unwrap_or(""))
        .expect("maximum-thread search returns a coordinate move");
    let mut start = Position::startpos();
    assert!(
        generate_legal(&mut start).iter().any(|&legal| legal == mv),
        "maximum-thread search returned an illegal move: {bestmove}"
    );
    send(&mut child, &["quit"]);
    wait_exit(&mut child);
}

#[test]
fn lazy_smp_ponderhit_rebases_the_shared_node_budget() {
    let (mut child, rx) = start();
    send(&mut child, &["uci", "isready"]);
    wait_for(&mut child, &rx, "readyok");
    send(
        &mut child,
        &[
            "setoption name Threads value 2",
            "position startpos",
            "go ponder nodes 512",
        ],
    );
    let pondering = wait_for(&mut child, &rx, "info depth ");
    assert!(
        !pondering.iter().any(|line| line.starts_with("bestmove ")),
        "pondering must hold bestmove until ponderhit: {pondering:?}"
    );

    send(&mut child, &["ponderhit"]);
    let finished = wait_for(&mut child, &rx, "bestmove ");
    let nodes = finished
        .iter()
        .find_map(|line| line.strip_prefix("info nodes "))
        .and_then(|value| value.parse::<u64>().ok())
        .expect("aggregate node count after ponderhit");
    assert!(
        nodes >= 512,
        "the shared node budget should include the full post-hit allowance: {finished:?}"
    );
    let bestmove = finished
        .iter()
        .find(|line| line.starts_with("bestmove "))
        .expect("UCI bestmove");
    let mv = Move::from_uci(bestmove.split_whitespace().nth(1).unwrap_or(""))
        .expect("ponder search returns a coordinate move");
    let mut start = Position::startpos();
    assert!(
        generate_legal(&mut start).iter().any(|&legal| legal == mv),
        "ponder search returned an illegal move: {bestmove}"
    );
    send(&mut child, &["quit"]);
    wait_exit(&mut child);
}
