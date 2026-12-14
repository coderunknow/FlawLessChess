//! End-to-end regressions for standard UCI option compatibility and move-clock reserves.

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
            Some(status) => assert!(status.success(), "engine exited with {status:?}"),
            None if Instant::now() < deadline => thread::sleep(Duration::from_millis(5)),
            None => {
                let _ = child.kill();
                let _ = child.wait();
                panic!("engine did not exit after quit");
            }
        }
        if child.try_wait().expect("recheck engine exit").is_some() {
            return;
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
