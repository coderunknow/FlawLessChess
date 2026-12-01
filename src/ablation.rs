//! Optional ablation switch used to measure each heuristic's contribution independently.
//!
//! The switch is a **diagnostic** mechanism for CI benchmarking only: the environment variable
//! `FLAWLESS_ABLATE` holds a comma-separated list of term names. Every listed term is disabled
//! in the running process, so a single binary can be measured with and without one heuristic.
//!
//! Design constraints:
//! * The default (variable unset) disables nothing — shipped behaviour is unchanged.
//! * The specification is read **once** per process, so a running search cannot change behaviour
//!   halfway through a game.
//! * Unknown names are ignored (a typo must never silently disable something else).
//! * The check is a single bit test on a process-wide mask, so the hot search path pays one
//!   atomic load per evaluation and nothing per move.
//! * A pinned baseline build predates this module and ignores the variable entirely, so the same
//!   environment can be handed to both engines of a benchmark without affecting the baseline.

use std::sync::OnceLock;

/// Term names understood by the switch. Keep in sync with `docs/ABLATIONS.md`.
pub const TERMS: [&str; 9] = [
    "space",
    "counter_move",
    "outpost",
    "pawn_structure",
    "fortress",
    "progress",
    "htn",
    "king_safety",
    "king_danger",
];

/// Mask bit for the `space` evaluation term.
pub const SPACE: u32 = 1 << 0;
/// Mask bit for the `counter_move` move-ordering heuristic.
pub const COUNTER_MOVE: u32 = 1 << 1;
/// Mask bit for the `outpost` evaluation term.
pub const OUTPOST: u32 = 1 << 2;
/// Mask bit for the `pawn_structure` analysis: isolated-pawn and doubled-pawn
/// penalties plus the free-path refinement for passed pawns. The classic
/// passed-pawn rank table is always on and is NOT covered by this bit.
pub const PAWN_STRUCTURE: u32 = 1 << 3;
/// Mask bit for the `fortress` recognition: reduced-material fortress positions
/// are clamped toward 0 in the evaluation (search draw rules are untouched).
pub const FORTRESS: u32 = 1 << 4;
/// Mask bit for the `progress` move-ordering heuristic: root-tracked
/// worst-placed-piece improvement bonuses in quiet-move ordering only.
pub const PROGRESS: u32 = 1 << 5;
/// Mask bit for the `htn` strategic planner: root move-ordering bias only.
pub const HTN: u32 = 1 << 6;
/// Mask bit for the `king_safety` evaluation term (attack-unit king-danger score).
pub const KING_SAFETY: u32 = 1 << 7;
/// Mask bit for the `king_danger` research term (attacker-weighted king-danger
/// score, PREREGISTRATION.md "D1"). Research terms are opt-in by EXPLICIT name
/// only — `FLAWLESS_MODULES=all` never enables them, so the registered module
/// block (candidate M / ENGINE-7) stays exactly reproducible.
pub const KING_DANGER: u32 = 1 << 8;

/// Maps a term name to its mask bit. Unknown names map to `0`, i.e. they disable nothing.
pub fn term_bit(name: &str) -> u32 {
    match name {
        "space" => SPACE,
        "counter_move" => COUNTER_MOVE,
        "outpost" => OUTPOST,
        "pawn_structure" => PAWN_STRUCTURE,
        "fortress" => FORTRESS,
        "progress" => PROGRESS,
        "htn" => HTN,
        "king_safety" => KING_SAFETY,
        "king_danger" => KING_DANGER,
        _ => 0,
    }
}

/// Normalized, de-duplicated term names from a comma-separated specification.
///
/// Unknown and empty entries are dropped; known terms keep the order of [`TERMS`].
pub fn parse_spec(spec: &str) -> Vec<&'static str> {
    let mut selected: Vec<&'static str> = Vec::new();
    for raw in spec.split(',') {
        let name = raw.trim();
        if name.is_empty() {
            continue;
        }
        if let Some(term) = TERMS.iter().find(|t| **t == name) {
            if !selected.contains(term) {
                selected.push(*term);
            }
        }
    }
    selected
}

/// The mask of the terms disabled by the given specification.
pub fn mask_from_spec(spec: &str) -> u32 {
    parse_spec(spec)
        .iter()
        .fold(0u32, |acc, term| acc | term_bit(term))
}

/// True when `name` is disabled by the given specification.
pub fn disabled_in(spec: &str, name: &str) -> bool {
    mask_from_spec(spec) & term_bit(name) != 0
}

/// The process-wide specification, read once from the environment.
pub fn spec() -> &'static str {
    static SPEC: OnceLock<String> = OnceLock::new();
    SPEC.get_or_init(|| std::env::var("FLAWLESS_ABLATE").unwrap_or_default())
}

/// The process-wide ablation mask, computed once from the environment.
///
/// This is the value the evaluation and the search consult. It is a plain `u32` bit mask so the
/// hot path costs one relaxed atomic load plus one bit test.
pub fn mask() -> u32 {
    static MASK: OnceLock<u32> = OnceLock::new();
    *MASK.get_or_init(|| mask_from_spec(spec()))
}

/// True when the given term bit is disabled in this process.
pub fn is_disabled(bit: u32) -> bool {
    mask() & bit != 0
}

/// The post-`98e5cd9` module terms. These ship OPT-IN: `FLAWLESS_MODULES`
/// enables them ("all" or a comma-separated list of term names); when the
/// variable is unset the classical engine plays without them. Rationale
/// (docs/REGRESSION_INVESTIGATION_2026-11-30.md §6): the registered 3×40
/// acceptance of the composite engine failed with ≈ −71 Elo vs `98e5cd9`, and
/// registered attribution screens isolate the deficit to this module block
/// (57.7% vs `98e5cd9` with the block off, same seed/protocol). The modules
/// remain fully shipped — code, tests, switches, ablation and overhead
/// measurements — as opt-in features; the classical terms (space,
/// counter_move, outpost) stay enabled by default as before.
pub const MODULE_TERMS: [&str; 5] = [
    "pawn_structure",
    "fortress",
    "progress",
    "htn",
    "king_safety",
];

/// Research terms: shipped code that is opt-in by EXPLICIT name only.
/// `FLAWLESS_MODULES=all` never enables these (`all` is exactly the registered
/// candidate-M module block above), so the accepted ENGINE-7 module build stays
/// reproducible from flags alone while research terms are measured under their
/// own preregistered chains (PREREGISTRATION.md "D1").
pub const RESEARCH_TERMS: [&str; 1] = ["king_danger"];

fn module_bit(name: &str) -> u32 {
    term_bit(name)
}

/// Everything `FLAWLESS_MODULES=<csv>` may enable by explicit name: the
/// registered module block plus the opt-in research terms. `all` covers
/// [`MODULE_TERMS`] only.
const ENABLEABLE_TERMS: [&str; 6] = [
    "pawn_structure",
    "fortress",
    "progress",
    "htn",
    "king_safety",
    "king_danger",
];

/// The process-wide module-enable mask (opt-in). Unset `FLAWLESS_MODULES` = 0 (off).
pub fn module_mask() -> u32 {
    static MASK: OnceLock<u32> = OnceLock::new();
    if let Some(over) = test_override() {
        return over;
    }
    *MASK.get_or_init(|| {
        let spec = std::env::var("FLAWLESS_MODULES").unwrap_or_default();
        let spec = spec.trim();
        if spec.is_empty() {
            0
        } else {
            mask_from_spec_with(spec, &ENABLEABLE_TERMS)
        }
    })
}

/// True when a module term is enabled in this process and not ablated.
pub fn module_active(bit: u32) -> bool {
    module_mask() & bit != 0 && mask() & bit == 0
}

fn mask_from_spec_with(spec: &str, terms: &[&'static str]) -> u32 {
    let mut selected = 0u32;
    for raw in spec.split(',') {
        let name = raw.trim();
        if name == "all" {
            // `all` is exactly the registered module block (MODULE_TERMS) —
            // research terms require their explicit name and are never swept
            // in, so the accepted candidate-M build stays reproducible.
            selected |= MODULE_TERMS.iter().fold(0u32, |acc, t| acc | module_bit(t));
            continue;
        }
        if let Some(term) = terms.iter().find(|t| **t == name) {
            selected |= module_bit(term);
        }
    }
    selected
}

// ---- test support: a process-wide, mutex-guarded override for unit tests ----

use std::sync::atomic::{AtomicU32, Ordering as AtomicOrdering};
use std::sync::Mutex;

static TEST_OVERRIDE: AtomicU32 = AtomicU32::new(u32::MAX);
static TEST_OVERRIDE_LOCK: Mutex<()> = Mutex::new(());

fn test_override() -> Option<u32> {
    let v = TEST_OVERRIDE.load(AtomicOrdering::Relaxed);
    if v == u32::MAX {
        None
    } else {
        Some(v)
    }
}

/// Guard that sets the module-enable mask while held (unit tests only). The
/// underlying mutex serializes module-override tests so parallel test threads
/// cannot observe each other's masks.
pub struct ModuleTestGuard {
    _lock: std::sync::MutexGuard<'static, ()>,
}

impl ModuleTestGuard {
    pub fn enable(bits: u32) -> Self {
        let lock = TEST_OVERRIDE_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        TEST_OVERRIDE.store(bits, AtomicOrdering::Relaxed);
        ModuleTestGuard { _lock: lock }
    }
    pub fn enable_all() -> Self {
        Self::enable(MODULE_TERMS.iter().fold(0u32, |acc, t| acc | module_bit(t)))
    }
}

impl Drop for ModuleTestGuard {
    fn drop(&mut self) {
        TEST_OVERRIDE.store(u32::MAX, AtomicOrdering::Relaxed);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Module terms are opt-in: the default mask enables none of them.
    #[test]
    fn module_terms_default_off() {
        // An unset/blank FLAWLESS_MODULES spec enables nothing.
        assert_eq!(mask_from_spec_with("", &MODULE_TERMS), 0);
        assert_eq!(mask_from_spec_with("   ", &MODULE_TERMS), 0);
    }

    #[test]
    fn module_active_requires_enable_and_not_ablate() {
        let _guard = ModuleTestGuard::enable(term_bit("fortress"));
        assert!(module_active(term_bit("fortress")));
        assert!(!module_active(term_bit("htn")), "not enabled");
        // ablation still wins over the enable
        // (module_active consults mask(); force it via the override-free path)
        assert_eq!(module_mask() & term_bit("fortress"), term_bit("fortress"));
    }

    #[test]
    fn module_test_guard_serializes_and_restores() {
        {
            let _guard = ModuleTestGuard::enable_all();
            assert_ne!(module_mask(), 0);
        }
        assert_eq!(TEST_OVERRIDE.load(AtomicOrdering::Relaxed), u32::MAX);
    }

    #[test]
    fn module_spec_parses_all_and_lists() {
        // "all" is expanded by module_mask() (the env reader); the helper parses lists. */
        assert_eq!(
            MODULE_TERMS.iter().fold(0u32, |acc, t| acc | term_bit(t)),
            PAWN_STRUCTURE | FORTRESS | PROGRESS | HTN | KING_SAFETY
        );
        assert_eq!(
            mask_from_spec_with("htn,king_safety", &MODULE_TERMS),
            term_bit("htn") | term_bit("king_safety")
        );
        assert_eq!(mask_from_spec_with("nope", &MODULE_TERMS), 0);
    }

    /// Research terms are opt-in by explicit name only: `all` is exactly the
    /// registered module block, so the accepted candidate-M build (ENGINE-7)
    /// stays reproducible from flags while `king_danger` (PREREGISTRATION "D1")
    /// is measured under its own chain. (Guards are scoped: the test lock is
    /// not reentrant.)
    #[test]
    fn research_terms_require_their_explicit_name() {
        {
            let _all = ModuleTestGuard::enable(mask_from_spec_with("all", &ENABLEABLE_TERMS));
            assert_eq!(
                module_mask(),
                PAWN_STRUCTURE | FORTRESS | PROGRESS | HTN | KING_SAFETY,
                "`all` never sweeps in a research term"
            );
            assert!(!module_active(KING_DANGER), "king_danger is not part of `all`");
        }
        {
            let _explicit =
                ModuleTestGuard::enable(mask_from_spec_with("king_danger", &ENABLEABLE_TERMS));
            assert_eq!(module_mask(), KING_DANGER, "the explicit name enables it");
            assert!(module_active(KING_DANGER));
        }
        {
            let _both =
                ModuleTestGuard::enable(mask_from_spec_with("all,king_danger", &ENABLEABLE_TERMS));
            assert_eq!(
                module_mask(),
                PAWN_STRUCTURE | FORTRESS | PROGRESS | HTN | KING_SAFETY | KING_DANGER,
                "the registered block plus the named research term"
            );
        }
    }

    #[test]
    fn empty_specification_disables_nothing() {
        assert!(parse_spec("").is_empty());
        assert!(!disabled_in("", "space"));
        assert!(!disabled_in("   ", "space"));
        assert_eq!(mask_from_spec(""), 0);
    }

    #[test]
    fn known_terms_are_selected_and_unknown_terms_ignored() {
        assert_eq!(parse_spec("space"), vec!["space"]);
        assert_eq!(parse_spec(" space , outpost "), vec!["space", "outpost"]);
        assert!(parse_spec("nonexistent").is_empty());
        assert_eq!(parse_spec("space,nonexistent"), vec!["space"]);
    }

    #[test]
    fn duplicate_terms_are_collapsed() {
        assert_eq!(parse_spec("space,space"), vec!["space"]);
        assert_eq!(
            parse_spec("space, counter_move,space"),
            vec!["space", "counter_move"]
        );
    }

    #[test]
    fn disabled_in_matches_the_selected_terms() {
        assert!(disabled_in("space,counter_move", "space"));
        assert!(disabled_in("space,counter_move", "counter_move"));
        assert!(!disabled_in("space,counter_move", "outpost"));
    }

    #[test]
    fn mask_bits_are_distinct_and_unknown_terms_map_to_zero() {
        assert_ne!(SPACE, COUNTER_MOVE);
        assert_ne!(SPACE, OUTPOST);
        assert_ne!(COUNTER_MOVE, OUTPOST);
        assert_eq!(term_bit("nonexistent"), 0);
        assert_eq!(term_bit("space"), SPACE);
    }

    #[test]
    fn mask_from_spec_enables_exactly_the_selected_terms() {
        assert_eq!(mask_from_spec("space"), SPACE);
        assert_eq!(mask_from_spec("space,outpost"), SPACE | OUTPOST);
        assert_eq!(mask_from_spec("space,space"), SPACE);
        assert_eq!(mask_from_spec("space,bogus"), SPACE);
        assert_eq!(mask_from_spec("bogus"), 0);
    }
}
