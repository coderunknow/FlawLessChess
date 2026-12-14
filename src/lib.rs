//! Flawless — an independent chess engine.
//!
//! Library root: exposes modules for the binary and for integration tests.
//! Zero external dependencies.

/// `println!` for protocol and CLI output. A closed stdout (the GUI or the pipe reader has gone)
/// ends the process with status 0 instead of panicking with exit status 101, as `println!` does
/// on `Broken pipe` (found by audit, see FAILURE_LEDGER F-10).
///
/// Every line written through this macro is also mirrored to the `Debug Log File`
/// sink (UCI option), which is inert unless a log file is open. The line is formatted
/// once and written to both sinks so the log records exactly the bytes sent.
#[macro_export]
macro_rules! out_line {
    () => {{
        use std::io::Write as _;
        let mut handle = std::io::stdout().lock();
        if writeln!(handle).is_err() {
            std::process::exit(0);
        }
        $crate::uci::debug_log_sent("");
    }};
    ($($arg:tt)*) => {{
        use std::io::Write as _;
        let line = format!($($arg)*);
        let mut handle = std::io::stdout().lock();
        if writeln!(handle, "{}", line).is_err() {
            std::process::exit(0);
        }
        $crate::uci::debug_log_sent(&line);
    }};
}

/// `eprintln!` for diagnostics. A closed or broken stderr must not end the process, so write
/// errors are ignored (audit finding F-13: `eprintln!` panics on a broken pipe, which ended the
/// session with exit status 101 after an oversized input line).
#[macro_export]
macro_rules! err_line {
    ($($arg:tt)*) => {{
        use std::io::Write as _;
        let _ = writeln!(std::io::stderr().lock(), $($arg)*);
    }};
}

/// Shared heap-allocation counter for the allocation audit (tests/alloc_count.rs).
/// The test binary installs a counting global allocator that increments this on every
/// allocation, so engine code can read the cumulative count at probe points to localise
/// where heap traffic originates. Production builds never touch it (zero cost: no global
/// allocator is installed by the shipped binary).
pub static ALLOC_COUNT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);

pub mod ablation;
pub mod attack;
pub mod book;
pub mod endgame;
pub mod eval;
pub mod history;
pub mod htn;
pub mod king_attack;
pub mod kpk;
pub mod movegen;
pub mod pgn;
pub mod position;
#[cfg(feature = "profile-search")]
pub mod prof;
pub mod search;
pub mod sha256;
pub mod tt;
pub mod types;
pub mod uci;
pub mod wdl;
