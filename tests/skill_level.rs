//! UCI integration tests for handicapped play (`Skill Level`, `UCI_LimitStrength`/`UCI_Elo`)
//! and the `UCI_ShowWDL` / `Debug Log File` options.
//!
//! The contract pinned here:
//!   * full strength (the default) is unchanged — the same bestmove as with no skill option;
//!   * a weakened pick is deterministic (same position + level → same move) and always legal;
//!   * a forced mate is taken at every level (the softmax collapses onto mate scores);
//!   * the depth cap `6 + skill` bounds the reported `info depth`;
//!   * `UCI_LimitStrength` + `UCI_Elo` is an alternative knob with the same semantics
//!     (elo → skill via the documented linear map);
//!   * `UCI_ShowWDL` appends a `wdl W D L` triple (summing to 1000) to every scored info
//!     line, and nothing at all when off;
//!   * `Debug Log File` mirrors both directions of the conversation and survives a
//!     rejected re-path.

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{channel, Receiver, RecvTimeoutError};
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

fn send(child: &mut Child, cmd: &str) {
    let stdin = child.stdin.as_mut().unwrap();
    writeln!(stdin, "{cmd}").unwrap();
    stdin.flush().unwrap();
}

fn bestmove(lines: &[String]) -> String {
    for l in lines {
        if let Some(rest) = l.strip_prefix("bestmove ") {
            return rest.trim().to_string();
        }
    }
    panic!("no bestmove in lines: {lines:?}")
}

fn info_depths(lines: &[String]) -> Vec<i32> {
    lines
        .iter()
        .filter_map(|l| {
            if !l.starts_with("info depth ") {
                return None;
            }
            l.split_whitespace().nth(2)?.parse::<i32>().ok()
        })
        .collect()
}

/// One complete search session: handshake, `setup` commands, then `go`, collecting until
/// `bestmove` (quit is sent only AFTER the answer, so the search is never aborted).
fn search_session(setup: &[String], go: &str, timeout: Duration) -> Vec<String> {
    let (mut child, rx) = start();
    send(&mut child, "uci");
    wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    for c in setup {
        send(&mut child, c);
    }
    send(&mut child, "isready");
    wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));
    send(&mut child, go);
    let lines = wait_for(&mut child, &rx, "bestmove", timeout);
    send(&mut child, "quit");
    let _ = child.wait();
    lines
}

fn setup(skill: Option<u32>, position: &str) -> Vec<String> {
    let mut cmds = Vec::new();
    if let Some(s) = skill {
        cmds.push(format!("setoption name Skill Level value {s}"));
    }
    cmds.push(position.to_string());
    cmds
}

const MATE_FEN: &str = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1";

#[test]
fn new_options_are_advertised() {
    let (mut child, rx) = start();
    send(&mut child, "uci");
    let lines = wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    for expected in [
        "option name Skill Level type spin default 20 min 0 max 20",
        "option name UCI_LimitStrength type check default false",
        "option name UCI_Elo type spin default 1500 min 1320 max 2850",
        "option name UCI_ShowWDL type check default false",
        "option name Debug Log File type string",
    ] {
        assert!(
            lines.iter().any(|l| l == expected),
            "missing option line {expected:?} in {lines:?}"
        );
    }
    send(&mut child, "quit");
    let _ = child.wait();
}

#[test]
fn full_strength_is_the_default_and_ignores_the_skill_option() {
    let plain = search_session(
        &setup(None, "position startpos"),
        "go depth 6",
        Duration::from_secs(30),
    );
    let explicit = search_session(
        &setup(Some(20), "position startpos"),
        "go depth 6",
        Duration::from_secs(30),
    );
    assert_eq!(
        bestmove(&plain),
        bestmove(&explicit),
        "skill 20 must be identical to no skill option: {plain:?} vs {explicit:?}"
    );
}

#[test]
fn weakened_pick_is_deterministic() {
    // Fixed depth: the completed root sweep (and therefore the pick) is exactly
    // reproducible. Clock searches can complete different depths per run, which legitimately
    // changes the pick.
    let pos = "position fen r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4";
    let a = search_session(&setup(Some(4), pos), "go depth 5", Duration::from_secs(30));
    let b = search_session(&setup(Some(4), pos), "go depth 5", Duration::from_secs(30));
    assert_eq!(
        bestmove(&a),
        bestmove(&b),
        "same position + level + depth must pick the same move: {a:?} vs {b:?}"
    );
}

/// Codex review (PR #32): when the weakened pick declines the honest best move, the last
/// `info ... pv` line must describe the move that actually comes back as `bestmove` — the
/// GUI renders the final info line, not the bestmove token.
#[test]
fn weakened_info_pv_matches_the_bestmove() {
    let pos = "position fen r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4";
    for level in [0u32, 6, 13] {
        let lines = search_session(
            &setup(Some(level), pos),
            "go depth 5",
            Duration::from_secs(30),
        );
        let bm = bestmove(&lines);
        let bm = bm.split_whitespace().next().unwrap().to_string();
        let last_info = lines
            .iter()
            .rev()
            .find(|l| l.starts_with("info ") && l.contains(" pv "))
            .expect("a completed search emits at least one info pv line");
        let last_pv = last_info
            .split(" pv ")
            .nth(1)
            .and_then(|pv| pv.split_whitespace().next())
            .expect("info pv line has a pv");
        assert_eq!(
            last_pv, bm,
            "skill {level}: final info pv must lead with the played move ({bm}): {lines:?}"
        );
    }
}

#[test]
fn every_level_takes_a_forced_mate() {
    for level in [0u32, 5, 12, 19] {
        let lines = search_session(
            &setup(Some(level), &format!("position fen {MATE_FEN}")),
            "go depth 6",
            Duration::from_secs(30),
        );
        assert_eq!(
            bestmove(&lines),
            "a1a8",
            "skill {level} must take the mate in one: {lines:?}"
        );
    }
}

#[test]
fn skill_depth_cap_bounds_reported_depth() {
    // Level 2 caps the search at 8 plies; without the cap a 2 s startpos search
    // reaches far deeper.
    let lines = search_session(
        &setup(Some(2), "position startpos"),
        "go movetime 1500",
        Duration::from_secs(30),
    );
    let depths = info_depths(&lines);
    assert!(!depths.is_empty(), "no info lines: {lines:?}");
    let max = depths.iter().max().unwrap();
    assert!(
        *max <= 8,
        "skill 2 must cap at 8 plies, reached {max}: {lines:?}"
    );
}

#[test]
fn skill_depth_cap_keeps_updating_under_go_infinite() {
    // Codex review, PR #32: `go infinite` must keep producing analysis until `stop` even
    // when the skill depth cap bounds the iterations — the engine keeps re-searching AT the
    // cap instead of falling silent while holding bestmove. Level 0 caps at 6 plies.
    let (mut child, rx) = start();
    send(&mut child, "uci");
    wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    for c in setup(Some(0), "position startpos") {
        send(&mut child, &c);
    }
    send(&mut child, "isready");
    wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));
    send(&mut child, "go infinite");
    // Wait for the cap to be reached (depth 6), then keep watching: further depth-6
    // updates must keep arriving (the re-search at the cap) before any stop.
    wait_for(&mut child, &rx, "info depth 6 ", Duration::from_secs(30));
    // Bounded observation window — the stream continues until stop by design. A quiet
    // gap must not end the window early (CodeRabbit, PR #32): updates arrive after
    // completed iterations, not at a fixed cadence. Only a disconnect may break early.
    let deadline = Instant::now() + Duration::from_millis(1500);
    let mut at_cap = 0usize;
    loop {
        let remaining = deadline.saturating_duration_since(Instant::now());
        if remaining.is_zero() {
            break;
        }
        match rx.recv_timeout(remaining.min(Duration::from_millis(300))) {
            Ok(l) if l.starts_with("info depth 6 ") => at_cap += 1,
            Ok(_) => {}
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => break,
        }
    }
    assert!(
        at_cap >= 1,
        "go infinite must keep emitting updates at the skill cap; got {at_cap} further \
         cap-depth lines in 1.5s"
    );
    send(&mut child, "stop");
    wait_for(&mut child, &rx, "bestmove", Duration::from_secs(5));
    send(&mut child, "quit");
    let _ = child.wait();
}

#[test]
fn weakened_final_update_reports_the_completed_depth() {
    // CodeRabbit, PR #32: the post-pick progress update must report the COMPLETED depth
    // (best.depth), not the loop variable past the cap — skill 0 + `go depth 1` used to
    // display `info depth 2` for depth-1 scores.
    let lines = search_session(
        &setup(Some(0), "position startpos"),
        "go depth 1",
        Duration::from_secs(30),
    );
    let depths = info_depths(&lines);
    assert_eq!(
        depths.last().copied(),
        Some(1),
        "final update must report the completed depth 1: {lines:?}"
    );
}

#[test]
fn setoption_strength_during_search_stops_the_running_search() {
    // Codex review, PR #32: strength knobs stop the active search before applying
    // (the `hash`/`clear hash` precedent) — `cmd_go` snapshots the strength at spawn,
    // so a running search would otherwise finish under the old setting.
    let (mut child, rx) = start();
    send(&mut child, "uci");
    wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    for c in setup(None, "position startpos") {
        send(&mut child, &c);
    }
    send(&mut child, "isready");
    wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));
    send(&mut child, "go movetime 10000");
    thread::sleep(Duration::from_millis(150));
    send(&mut child, "setoption name Skill Level value 0");
    // The superseded search must answer promptly.
    wait_for(&mut child, &rx, "bestmove", Duration::from_secs(2));
    // The next search runs at the new strength: skill 0 caps the depth at 6.
    send(&mut child, "position startpos");
    send(&mut child, "go movetime 400");
    let lines = wait_for(&mut child, &rx, "bestmove", Duration::from_secs(30));
    let depths = info_depths(&lines);
    let max = depths.iter().max().copied().unwrap_or(0);
    assert!(
        max <= 6,
        "skill 0 set during search must apply to the next one (depth cap 6, got {max}): {lines:?}"
    );
    send(&mut child, "quit");
    let _ = child.wait();
}

#[test]
fn weakened_moves_are_always_legal() {
    // A spread of quiet, tactical, and endgame positions; the picked move must be legal
    // in every one (checked against the engine's own legal generator).
    let fens = [
        "position startpos",
        "position fen r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
        "position fen 6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1",
        "position fen 8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
        "position fen r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    ];
    for fen in fens {
        for level in [0u32, 7, 15] {
            let lines = search_session(
                &setup(Some(level), fen),
                "go movetime 150",
                Duration::from_secs(20),
            );
            let bm = bestmove(&lines);
            let mv = bm.split_whitespace().next().unwrap();
            assert_ne!(
                mv, "0000",
                "skill {level} at {fen} produced no move: {lines:?}"
            );
            // The engine's own legal generator is the reference for the pick's legality.
            let mut pos = if fen == "position startpos" {
                flawless::position::Position::startpos()
            } else {
                let f = fen.strip_prefix("position fen ").unwrap();
                flawless::position::Position::from_fen(f).expect("legal fixture FEN")
            };
            let m = flawless::types::Move::from_uci(mv).expect("well-formed move");
            let legal = flawless::movegen::generate_legal(&mut pos);
            assert!(
                legal.iter().any(|&x| x == m),
                "skill {level} picked illegal {mv} at {fen}: {lines:?}"
            );
        }
    }
}

#[test]
fn uci_elo_is_an_alternative_strength_knob() {
    // 1320 maps to skill 0; the pick must equal the direct skill-0 pick (fixed depth so
    // both sessions complete identical iterations).
    let fen = "position fen 8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1";
    let direct = setup(Some(0), fen);
    let a = search_session(&direct, "go depth 5", Duration::from_secs(30));

    let via_elo = vec![
        "setoption name UCI_LimitStrength value true".to_string(),
        "setoption name UCI_Elo value 1320".to_string(),
        fen.to_string(),
    ];
    let b = search_session(&via_elo, "go depth 5", Duration::from_secs(30));
    assert_eq!(
        bestmove(&a),
        bestmove(&b),
        "UCI_Elo 1320 must behave like Skill Level 0: {a:?} vs {b:?}"
    );
}

#[test]
fn skill_level_out_of_range_is_reported() {
    let (mut child, rx) = start();
    send(&mut child, "uci");
    wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    send(&mut child, "setoption name Skill Level value banana");
    let lines = wait_for(
        &mut child,
        &rx,
        "info string option Skill Level expects",
        Duration::from_secs(10),
    );
    assert!(lines
        .iter()
        .any(|l| l.contains("info string option Skill Level expects")));
    send(&mut child, "quit");
    let _ = child.wait();
}

#[test]
fn show_wdl_is_off_by_default() {
    let lines = search_session(
        &setup(None, "position startpos"),
        "go depth 3",
        Duration::from_secs(20),
    );
    let infos: Vec<&String> = lines
        .iter()
        .filter(|l| l.starts_with("info depth "))
        .collect();
    assert!(!infos.is_empty(), "no info lines: {lines:?}");
    assert!(
        infos.iter().all(|l| !l.contains(" wdl ")),
        "wdl must be absent by default: {lines:?}"
    );
}

#[test]
fn changing_show_wdl_joins_the_old_search_before_applying_the_option() {
    let (mut child, rx) = start();
    send(&mut child, "uci");
    wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    send(&mut child, "position startpos");
    send(&mut child, "isready");
    wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));

    // Start an unbounded search so the option necessarily arrives during active work. The first
    // scored info confirms the worker captured the default `show_wdl = false` snapshot.
    send(&mut child, "go infinite");
    let first_info = wait_for(&mut child, &rx, "info depth ", Duration::from_secs(15));
    send(&mut child, "setoption name UCI_ShowWDL value true");
    let stopped = wait_for(&mut child, &rx, "bestmove ", Duration::from_secs(15));
    send(&mut child, "go depth 3");
    let enabled = wait_for(&mut child, &rx, "bestmove ", Duration::from_secs(20));
    send(&mut child, "quit");
    let _ = child.wait();

    let old_info: Vec<&String> = first_info
        .iter()
        .chain(stopped.iter())
        .filter(|line| line.starts_with("info depth "))
        .collect();
    assert!(
        !old_info.is_empty() && old_info.iter().all(|line| !line.contains(" wdl ")),
        "the prior worker must finish with its original option snapshot: {old_info:?}"
    );
    let new_info: Vec<&String> = enabled
        .iter()
        .filter(|line| line.starts_with("info depth "))
        .collect();
    assert!(
        !new_info.is_empty(),
        "second search needs scored info: {enabled:?}"
    );
    for line in new_info {
        assert!(
            line.contains(" wdl "),
            "new search must include WDL: {line}"
        );
    }
}

#[test]
fn show_wdl_appends_a_per_mille_triple() {
    let mut cmds = vec!["setoption name UCI_ShowWDL value true".to_string()];
    cmds.extend(setup(None, "position startpos"));
    let lines = search_session(&cmds, "go depth 3", Duration::from_secs(20));
    let infos: Vec<&String> = lines
        .iter()
        .filter(|l| l.starts_with("info depth "))
        .collect();
    assert!(!infos.is_empty(), "no info lines: {lines:?}");
    for l in &infos {
        let idx = l
            .find(" wdl ")
            .unwrap_or_else(|| panic!("no wdl field in {l}"));
        let rest = &l[idx + 5..];
        let nums: Vec<u32> = rest
            .split_whitespace()
            .take(3)
            .map(|n| n.parse().expect("wdl numbers"))
            .collect();
        assert_eq!(nums.len(), 3, "wdl triple malformed in {l}");
        assert_eq!(
            nums[0] + nums[1] + nums[2],
            1000,
            "wdl must sum to 1000: {l}"
        );
    }
}

fn temp_log(name: &str) -> PathBuf {
    std::env::temp_dir().join(format!("flawless_{name}_{}.log", std::process::id()))
}

#[test]
fn debug_log_file_mirrors_both_directions() {
    let path = temp_log("debuglog");
    let _ = std::fs::remove_file(&path);
    let mut cmds = vec![format!(
        "setoption name Debug Log File value {}",
        path.display()
    )];
    cmds.extend(setup(None, "position startpos"));
    let lines = search_session(&cmds, "go depth 2", Duration::from_secs(20));
    assert!(!bestmove(&lines).is_empty());
    let log = std::fs::read_to_string(&path).expect("debug log written");
    assert!(
        log.contains(">> position startpos"),
        "input not logged: {log}"
    );
    assert!(log.contains(">> go depth 2"), "go not logged: {log}");
    assert!(log.contains("<< readyok"), "output not logged: {log}");
    assert!(
        log.lines().any(|l| l.starts_with("<< bestmove ")),
        "bestmove not logged: {log}"
    );
    let _ = std::fs::remove_file(&path);
}

#[test]
fn debug_log_empty_value_closes_the_log() {
    let path = temp_log("debuglog_close");
    let _ = std::fs::remove_file(&path);
    let (mut child, rx) = start();
    send(&mut child, "uci");
    wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    send(
        &mut child,
        &format!("setoption name Debug Log File value {}", path.display()),
    );
    send(&mut child, "isready");
    wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));
    send(&mut child, "setoption name Debug Log File value ");
    send(&mut child, "isready");
    wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));
    send(&mut child, "quit");
    let _ = child.wait();
    let log = std::fs::read_to_string(&path).expect("debug log written before close");
    assert!(log.contains(">> isready"), "open window not logged: {log}");
    // The close command itself is logged (it arrives before the close runs); the second
    // `isready` — sent after the close — must NOT appear.
    let second = log.matches(">> isready").count();
    assert_eq!(second, 1, "log kept recording after close: {log}");
    let _ = std::fs::remove_file(&path);
}

#[test]
fn debug_log_bad_path_keeps_the_previous_log() {
    let path = temp_log("debuglog_keep");
    let _ = std::fs::remove_file(&path);
    let (mut child, rx) = start();
    send(&mut child, "uci");
    wait_for(&mut child, &rx, "uciok", Duration::from_secs(10));
    send(
        &mut child,
        &format!("setoption name Debug Log File value {}", path.display()),
    );
    send(
        &mut child,
        "setoption name Debug Log File value /nonexistent-dir-flawless/x.log",
    );
    // The ack for the rejected path arrives before `readyok`; collect through it.
    send(&mut child, "isready");
    let lines = wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));
    assert!(
        lines.iter().any(|l| l.contains("previous log state kept")),
        "bad path must be reported and keep the old log: {lines:?}"
    );
    send(&mut child, "isready");
    wait_for(&mut child, &rx, "readyok", Duration::from_secs(10));
    send(&mut child, "quit");
    let _ = child.wait();
    let log = std::fs::read_to_string(&path).expect("previous log still active");
    assert!(
        log.contains(">> isready"),
        "old log abandoned after bad path: {log}"
    );
    let _ = std::fs::remove_file(&path);
}

/// CodeRabbit, PR #32: the fifty-move claim floors the root value at zero; the weakened
/// pick must report the floored score in the final info line (the raw per-move score is
/// negative here — White is lost to the promoting a2 pawn).
#[test]
fn weakened_score_reports_the_root_draw_claim() {
    let pos = "position fen 7k/8/8/8/8/8/p7/7K w - - 100 1";
    let lines = search_session(
        &setup(Some(0), pos),
        "go depth 3 searchmoves h1g1",
        Duration::from_secs(30),
    );
    assert_eq!(
        bestmove(&lines).split_whitespace().next().unwrap(),
        "h1g1",
        "{lines:?}"
    );
    let last_info = lines
        .iter()
        .rev()
        .find(|l| l.starts_with("info ") && l.contains("score"))
        .expect("info line");
    assert!(
        last_info.contains("score cp 0"),
        "draw claim floor must survive the weakened pick: {last_info}"
    );
}
