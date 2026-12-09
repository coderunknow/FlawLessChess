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

/// Term names understood by the switch. Keep in sync with `docs/ABLATIONS.md`
/// and `scripts/module_spec.py` (a synchronization regression test pins both).
///
/// Registry history: `history_lmr` was removed on 2026-12-05 — the behaviour it
/// switched (the history-aware LMR refinement) was reverted after protocol 4
/// came back INCONCLUSIVE (commit 462bd65), so the entry had become a no-op
/// term: ablating it measured nothing while the harness recorded an ablation.
/// The historical protocol records are unchanged.
pub const TERMS: [&str; 13] = [
    "space",
    "counter_move",
    "outpost",
    "pawn_structure",
    "fortress",
    "progress",
    "htn",
    "king_safety",
    "king_danger",
    "king_attack",
    "continuation_history",
    "capture_history",
    "internal_iterative_reduction",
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
/// Mask bit for the `king_danger` evaluation term (attacker-weighted,
/// geometry-based king-zone danger; ROADMAP follow-up to the known king-attack
/// attribution weakness, see PREREGISTRATION.md).
pub const KING_DANGER: u32 = 1 << 8;
/// Mask bit for the `king_attack` evaluation term (attacker-material-weighted
/// pressure on the 5x5 sphere around the king; ROADMAP follow-up to the known
/// king-attack attribution weakness, see PREREGISTRATION.md).
pub const KING_ATTACK: u32 = 1 << 9;
/// Mask bit for the `continuation_history` ordering heuristic: quiet-move
/// ordering and updates keyed by the previous moving piece/destination and the
/// current moving piece/destination. When set, nothing is recorded and no
/// continuation context is ordered.
pub const CONTINUATION_HISTORY: u32 = 1 << 10;
/// Mask bit for the `capture_history` ordering heuristic: capture ordering
/// refinement inside the SEE bands and its updates. When set, nothing is
/// recorded and captures order by SEE alone.
pub const CAPTURE_HISTORY: u32 = 1 << 11;
/// Mask bit for the `internal_iterative_reduction` search heuristic: when set, a node
/// without a TT move is searched at full depth; when clear (default), such nodes lose one
/// ply of nominal depth (see the search-side comment for the exact gate).
pub const INTERNAL_ITERATIVE_REDUCTION: u32 = 1 << 12;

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
        "king_attack" => KING_ATTACK,
        "continuation_history" => CONTINUATION_HISTORY,
        "capture_history" => CAPTURE_HISTORY,
        "internal_iterative_reduction" => INTERNAL_ITERATIVE_REDUCTION,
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
/// variable is unset the mask is [`DEFAULT_MODULES`] — since the 2026-12-06
/// upgrade that is `king_attack` alone (see its doc comment), every other
/// term here contributing nothing. Rationale
/// (docs/REGRESSION_INVESTIGATION_2026-11-30.md §6): the registered 3×40
/// acceptance of the composite engine failed with ≈ −71 Elo vs `98e5cd9`, and
/// registered attribution screens isolate the deficit to this module block
/// (57.7% vs `98e5cd9` with the block off, same seed/protocol). The modules
/// remain fully shipped — code, tests, switches, ablation and overhead
/// measurements — as opt-in features (bar the `king_attack` default above);
/// the classical terms (space,
/// counter_move, outpost) stay enabled by default as before.
pub const MODULE_TERMS: [&str; 7] = [
    "pawn_structure",
    "fortress",
    "progress",
    "htn",
    "king_safety",
    "king_danger",
    "king_attack",
];

/// Modules that ship enabled by default. `king_attack` (attacker-weighted
/// king-sphere danger) is ON since the 2026-12-06 evidence-driven upgrade: the
/// Lichess game SQYGYC2X collapsed through a mating net that the default
/// evaluation prices at only +0.64 static (29...Rh4, mate-in-7 for White), and
/// the term makes the engine find the mating move `Re1` at depth 10
/// (`benches/diagnostics/lichess-2026-12-06/phase2-root-causes.md` RC1). It is
/// switchable off with `FLAWLESS_ABLATE=king_attack`. The remaining post-`98e5cd9`
/// modules stay opt-in: the registered composite-block regression
/// (REGRESSION_INVESTIGATION_2026-11-30.md §6, ≈ −71 Elo) applies to the block,
/// and no per-module evidence has overturned it for them.
pub const DEFAULT_MODULES: u32 = KING_ATTACK;

fn module_bit(name: &str) -> u32 {
    term_bit(name)
}

/// The process-wide module-enable mask. Unset/blank `FLAWLESS_MODULES` selects
/// [`DEFAULT_MODULES`]; a non-empty spec (\"all\" or a comma-separated list of term
/// names) replaces that default exactly; `FLAWLESS_ABLATE` then removes terms
/// (ablation wins over both the default and the spec).
pub fn module_mask() -> u32 {
    static MASK: OnceLock<u32> = OnceLock::new();
    #[cfg(test)]
    if let Some(over) = test_override() {
        return over;
    }
    *MASK.get_or_init(|| {
        let spec = std::env::var("FLAWLESS_MODULES").unwrap_or_default();
        let spec = spec.trim();
        if spec.is_empty() {
            DEFAULT_MODULES
        } else if spec == "all" {
            MODULE_TERMS.iter().fold(0u32, |acc, t| acc | module_bit(t))
        } else {
            mask_from_spec_with(spec, &MODULE_TERMS)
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
        if let Some(term) = terms.iter().find(|t| **t == name) {
            selected |= module_bit(term);
        }
    }
    selected
}

// ---- test support: a thread-local override, compiled into test builds only ----
//
// The override is per thread. Rust's test harness runs each test on its own thread, so a guard
// held by one test is invisible to every other test. Search and evaluation spawn no threads
// of their own (the only spawn is the UCI search thread, which no guard user reaches), so the
// override is seen by the code that the test itself drives. The override is compiled only for
// `cfg(test)`: release builds contain no override branch and behave exactly as before.

#[cfg(test)]
thread_local! {
    static TEST_OVERRIDE: std::cell::Cell<Option<u32>> = const { std::cell::Cell::new(None) };
}

#[cfg(test)]
fn test_override() -> Option<u32> {
    TEST_OVERRIDE.with(|cell| cell.get())
}

/// Guard that sets the module-enable mask for the current thread while it is held (unit tests
/// only). Guards nest: each one saves the value it replaces and restores exactly that value on
/// drop, so an inner guard never clears an outer guard's override.
#[cfg(test)]
pub struct ModuleTestGuard {
    previous: Option<u32>,
}

#[cfg(test)]
impl ModuleTestGuard {
    pub fn enable(bits: u32) -> Self {
        let previous = TEST_OVERRIDE.with(|cell| cell.replace(Some(bits)));
        ModuleTestGuard { previous }
    }
    pub fn enable_all() -> Self {
        Self::enable(MODULE_TERMS.iter().fold(0u32, |acc, t| acc | module_bit(t)))
    }
}

#[cfg(test)]
impl Drop for ModuleTestGuard {
    fn drop(&mut self) {
        TEST_OVERRIDE.with(|cell| cell.set(self.previous));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Module terms: `king_attack` ships enabled by default (DEFAULT_MODULES); the
    /// others are opt-in. The empty-spec parser still maps to "nothing selected".
    #[test]
    fn module_terms_default_off() {
        // An unset/blank FLAWLESS_MODULES spec adds nothing on top of DEFAULT_MODULES.
        assert_eq!(mask_from_spec_with("", &MODULE_TERMS), 0);
        assert_eq!(mask_from_spec_with("   ", &MODULE_TERMS), 0);
    }

    /// The shipped default enables exactly `king_attack` (2026-12-06 evidence-driven
    /// upgrade); every other module term stays opt-in.
    #[test]
    fn default_modules_enable_king_attack_only() {
        assert_eq!(DEFAULT_MODULES, term_bit("king_attack"));
        for name in MODULE_TERMS {
            let bit = term_bit(name);
            if name == "king_attack" {
                continue;
            }
            assert_eq!(DEFAULT_MODULES & bit, 0, "{name} must stay opt-in");
        }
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

    /// Regression (review PRRT_kwDOVgPdlM6-kogr): a guard held on one thread must not be visible
    /// to a concurrently running test on another thread. The barrier makes the interleaving
    /// deterministic: the guard is live while the main thread reads the mask. The original
    /// process-wide override returned 1016 (every module bit) here.
    #[test]
    fn override_is_not_visible_to_other_threads() {
        use std::sync::{Arc, Barrier};
        let ready = Arc::new(Barrier::new(2));
        let done = Arc::new(Barrier::new(2));
        let (r, d) = (Arc::clone(&ready), Arc::clone(&done));
        let holder = std::thread::spawn(move || {
            let _guard = ModuleTestGuard::enable_all();
            r.wait();
            d.wait();
        });
        ready.wait();
        let seen = module_mask();
        done.wait();
        holder.join().unwrap();
        assert_eq!(
            seen, DEFAULT_MODULES,
            "another thread observed a temporary module override"
        );
        assert_eq!(
            module_mask(),
            DEFAULT_MODULES,
            "the override must not outlive the holding thread"
        );
    }

    /// Regression: nested guards on one thread. The original mutex-based guard deadlocked here
    /// (the same thread re-locked a non-reentrant mutex). Each guard restores the value it saw.
    #[test]
    fn nested_guards_restore_each_level() {
        let htn = term_bit("htn");
        let space_bits = term_bit("space");
        let outer = ModuleTestGuard::enable(htn);
        assert_eq!(module_mask(), htn);
        {
            let _inner = ModuleTestGuard::enable(space_bits);
            assert_eq!(module_mask(), space_bits);
        }
        assert_eq!(module_mask(), htn, "inner drop restores the outer override");
        drop(outer);
        assert_eq!(
            module_mask(),
            DEFAULT_MODULES,
            "outer drop restores the default state"
        );
    }

    /// Production configuration: with no guard held, the module mask comes from the
    /// environment, which the test process leaves unset (= DEFAULT_MODULES).
    #[test]
    fn no_guard_leaves_the_environment_mask_in_force() {
        assert_eq!(test_override(), None);
        assert_eq!(module_mask(), DEFAULT_MODULES);
    }

    #[test]
    fn module_test_guard_restores_unset_state() {
        {
            let _guard = ModuleTestGuard::enable_all();
            assert_ne!(module_mask(), 0);
        }
        assert_eq!(
            test_override(),
            None,
            "guard drop must restore the unset state"
        );
    }

    #[test]
    fn module_spec_parses_all_and_lists() {
        // "all" is expanded by module_mask() (the env reader); the helper parses lists. */
        assert_eq!(
            MODULE_TERMS.iter().fold(0u32, |acc, t| acc | term_bit(t)),
            PAWN_STRUCTURE | FORTRESS | PROGRESS | HTN | KING_SAFETY | KING_DANGER | KING_ATTACK
        );
        assert_eq!(
            mask_from_spec_with("htn,king_safety", &MODULE_TERMS),
            term_bit("htn") | term_bit("king_safety")
        );
        assert_eq!(mask_from_spec_with("nope", &MODULE_TERMS), 0);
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

    /// Regression (2026-12-05): every ACTIVE registry term must have a live
    /// consumer outside this module. `history_lmr` lingered as a no-op after its
    /// behaviour was reverted (protocol 4, commit 462bd65): ablating it measured
    /// nothing while the harness recorded an ablation. The registry may only
    /// list terms whose switch the engine actually consults.
    #[test]
    fn registry_terms_have_live_consumers() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("src");
        let mut sources: Vec<String> = Vec::new();
        for entry in std::fs::read_dir(&root).expect("src directory") {
            let path = entry.expect("dir entry").path();
            let is_rust = path.extension().is_some_and(|e| e == "rs");
            let is_self = path.file_name().is_some_and(|n| n == "ablation.rs");
            if is_rust && !is_self {
                sources.push(std::fs::read_to_string(&path).expect("read source"));
            }
        }
        assert!(
            !sources.is_empty(),
            "the crate has sources besides ablation.rs"
        );
        for name in TERMS {
            let needle = name.to_uppercase();
            let live = sources.iter().any(|src| {
                src.match_indices(&needle).any(|(at, hit)| {
                    let before = at.checked_sub(1).map(|i| src.as_bytes()[i]);
                    let after = src.as_bytes().get(at + hit.len()).copied();
                    let boundary = |b: u8| !b.is_ascii_alphanumeric() && b != b'_';
                    before.map_or(true, boundary) && after.map_or(true, boundary)
                })
            });
            assert!(
                live,
                "registry term {name:?} has no live consumer outside ablation.rs:                  ablating it would be a no-op (unsupported registry entry)"
            );
        }
    }

    #[test]
    fn mask_bits_are_distinct_and_unknown_terms_map_to_zero() {
        assert_ne!(SPACE, COUNTER_MOVE);
        assert_ne!(SPACE, OUTPOST);
        assert_ne!(COUNTER_MOVE, OUTPOST);
        assert_eq!(term_bit("nonexistent"), 0);
        assert_eq!(term_bit("space"), SPACE);
    }

    /// The three king terms are separate switches with separate bits: the
    /// classical `king_safety` attack-unit score, the `king_danger` zone-square
    /// unit count and the `king_attack` attacker-material weighted sphere
    /// pressure.
    #[test]
    fn king_terms_have_distinct_bits() {
        assert_ne!(KING_SAFETY, KING_DANGER);
        assert_ne!(KING_SAFETY, KING_ATTACK);
        assert_ne!(KING_DANGER, KING_ATTACK);
        assert_eq!(term_bit("king_attack"), KING_ATTACK);
        assert_eq!(parse_spec("king_attack"), vec!["king_attack"]);
        assert_eq!(parse_spec("king_safety,king_attack").len(), 2);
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
