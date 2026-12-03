//! Build script: embed the exact source commit SHA for the benchmark
//! evidence fingerprint (ENGINE identity evidence; PREREGISTRATION.md
//! ENGINE-9 registration). Falls back to `unknown` when git is unavailable
//! (the fingerprint then records the fallback explicitly).

use std::process::Command;

fn main() {
    // Only re-run when HEAD moves (tracked via .git/HEAD and packed-refs is
    // enough for this purpose; best-effort).
    println!("cargo:rerun-if-changed=.git/HEAD");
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
