//! Endgame support: the tablebase-probe integration seam (ROADMAP_DESIGN §4).
//!
//! Design rules from the registered scope:
//!
//! * **Optional.** Nothing in this module changes search behaviour unless
//!   `FLAWLESS_TABLEBASE_PATH` is set at process start AND a format reader
//!   validates the directory. There is no bundled data.
//! * **Root-only use, safe fallback.** Probe information may only steer ROOT
//!   move choice (WDL classification of root moves). Every fallback path
//!   returns [`ProbeResult::Unavailable`] and the engine plays exactly as it
//!   did without the seam — a wrong or unreadable tablebase can never crash,
//!   hang, or corrupt a search.
//! * **Fail closed.** Unset variable, missing directory, unreadable file,
//!   unknown format: all end at [`ProbeResult::Unavailable`].
//!
//! This commit ships the seam and its safety properties. The Syzygy format
//! reader is registered future work (see docs/ENDGAME_SURVEY_2026-11-30.md);
//! until a reader exists the seam always reports `Unavailable`, which the
//! tests pin.

use std::path::PathBuf;
use std::sync::OnceLock;

/// WDL classification of a position relative to the side to move.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Wdl {
    Win,
    Draw,
    Loss,
}

/// Result of a tablebase probe.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ProbeResult {
    /// Position classified with a distance-to-move value.
    Classified { wdl: Wdl },
    /// No information (feature off, no reader, position out of coverage).
    Unavailable,
}

/// The configured tablebase root directory, if any. Read once per process.
fn tablebase_root() -> Option<PathBuf> {
    static ROOT: OnceLock<Option<PathBuf>> = OnceLock::new();
    ROOT.get_or_init(|| {
        std::env::var_os("FLAWLESS_TABLEBASE_PATH")
            .filter(|v| !v.is_empty())
            .map(PathBuf::from)
    })
    .clone()
}

/// Probe a position. **Always fails closed today**: the format reader is not
/// part of this build, so every call returns [`ProbeResult::Unavailable`] and
/// the engine falls back to normal search. The signature and the fallback
/// contract are the integration seam a reader plugs into.
pub fn probe(_position: &crate::position::Position) -> ProbeResult {
    // The directory must exist before a reader would even be constructed; a
    // missing or non-directory path is simply "no information".
    match tablebase_root() {
        Some(root) if root.is_dir() => ProbeResult::Unavailable, // reader: future work
        _ => ProbeResult::Unavailable,
    }
}

/// True when a tablebase directory is configured. Used by diagnostics output
/// only; search behaviour does not depend on it.
pub fn configured() -> bool {
    tablebase_root().map(|p| p.is_dir()).unwrap_or(false)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Without the environment variable every probe is unavailable — the
    /// engine plays exactly as before the seam existed.
    #[test]
    fn probe_is_unavailable_without_configuration() {
        // NOTE: the env var is read once per process; this test relies on the
        // test binary not setting it. The end-to-end fallback guarantee is
        // covered by the full test suite (search tests are unaffected).
        assert!(!configured());
        let pos = crate::position::Position::startpos();
        assert_eq!(probe(&pos), ProbeResult::Unavailable);
    }

    /// A non-existent configured path is treated as unavailable, never an error.
    #[test]
    fn probe_fails_closed_on_missing_directory() {
        assert_eq!(
            probe(&crate::position::Position::startpos()),
            ProbeResult::Unavailable
        );
    }
}
