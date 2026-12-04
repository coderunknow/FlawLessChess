//! Build script: embed the exact source commit SHA for the benchmark
//! evidence fingerprint (ENGINE identity evidence; PREREGISTRATION.md
//! ENGINE-9 registration). Falls back to `unknown` when git is unavailable
//! (the fingerprint then records the fallback explicitly).

use std::process::Command;

fn main() {
    // Re-run when HEAD or the branch ref it points at moves. `.git/HEAD` is a
    // symbolic ref (`ref: refs/heads/...`), so commits move the *target* file,
    // not HEAD itself — both must be tracked or the embedded SHA goes stale.
    println!("cargo:rerun-if-changed=.git/HEAD");
    if let Ok(head) = std::fs::read_to_string(".git/HEAD") {
        if let Some(target) = head.trim().strip_prefix("ref: ") {
            println!("cargo:rerun-if-changed=.git/{target}");
        }
    }
    // Source edits must refresh the `-dirty` marker even when no watched Git
    // ref moves (explicit rerun inputs disable Cargo's package-wide tracking).
    println!("cargo:rerun-if-changed=src");
    println!("cargo:rerun-if-changed=examples");
    println!("cargo:rerun-if-changed=tests");
    let sha = Command::new("git")
        .args(["rev-parse", "HEAD"])
        .output()
        .ok()
        .filter(|o| o.status.success())
        .map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string())
        .filter(|s| s.len() == 40)
        .unwrap_or_else(|| "unknown".to_string());
    // Mark uncommitted trees so a dev build can never masquerade as the
    // committed identity: `source_sha: <sha>-dirty`.
    let dirty = Command::new("git")
        .args(["status", "--porcelain"])
        .output()
        .ok()
        .filter(|o| o.status.success())
        .map(|o| !o.stdout.is_empty())
        .unwrap_or(false);
    let sha = if dirty { format!("{sha}-dirty") } else { sha };
    println!("cargo:rustc-env=FLAWLESS_GIT_SHA={sha}");
}
