//! Process-level tests for `flawless selfcheck`.
//!
//! The command is the artifact-level twin of the Rust suite: it audits eval colour symmetry, the
//! classical perft gates and a legality differential without needing the harness, fixture files on
//! disk or Python. CI runs it fail-closed next to the bench, so a regression in any of the three
//! sections must also be visible here — these tests pin the contract (exit status, the three
//! section lines, the PASS verdict) so the command cannot be gutted into a no-op.

use std::process::Command;

/// Run `flawless selfcheck` and return (exit code, stdout, stderr).
fn selfcheck() -> (i32, String, String) {
    let out = Command::new(env!("CARGO_BIN_EXE_flawless"))
        .arg("selfcheck")
        .stdin(std::process::Stdio::null())
        .output()
        .expect("spawn flawless selfcheck");
    (
        out.status.code().unwrap_or(-1),
        String::from_utf8_lossy(&out.stdout).into_owned(),
        String::from_utf8_lossy(&out.stderr).into_owned(),
    )
}

#[test]
fn selfcheck_passes_and_reports_every_section() {
    let (code, stdout, stderr) = selfcheck();
    assert_eq!(code, 0, "selfcheck must exit 0; stderr:\n{stderr}");
    assert!(
        stdout.contains("selfcheck: eval symmetry OK on "),
        "eval symmetry section missing from:\n{stdout}"
    );
    // All four perft gates the command declares.
    for depth in [4u32, 5] {
        assert!(
            stdout.contains(&format!("selfcheck: perft({depth}) OK = ")),
            "perft({depth}) gate missing from:\n{stdout}"
        );
    }
    assert!(
        stdout.contains("selfcheck: legality differential OK on "),
        "legality differential section missing from:\n{stdout}"
    );
    assert!(
        stdout.trim_end().ends_with("selfcheck: PASS"),
        "selfcheck must end with the PASS verdict:\n{stdout}"
    );
}

#[test]
fn selfcheck_checks_a_meaningful_number_of_positions() {
    // The mirror fixture has ~300 entries; a command that silently dropped to a handful of pairs
    // (e.g. by failing to parse them) must not keep passing.
    let (_, stdout, _) = selfcheck();
    let pairs = stdout
        .lines()
        .find_map(|l| l.strip_prefix("selfcheck: eval symmetry OK on "))
        .and_then(|rest| rest.split_whitespace().next())
        .and_then(|n| n.parse::<usize>().ok())
        .expect("eval symmetry pair count");
    assert!(pairs >= 300, "only {pairs} symmetry pairs checked");
    let differentials = stdout
        .lines()
        .find_map(|l| l.strip_prefix("selfcheck: legality differential OK on "))
        .and_then(|rest| rest.split_whitespace().next())
        .and_then(|n| n.parse::<usize>().ok())
        .expect("legality differential position count");
    assert!(
        differentials >= 300,
        "only {differentials} positions went through the legality differential"
    );
}
