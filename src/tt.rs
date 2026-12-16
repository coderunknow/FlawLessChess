//! Transposition table.
//!
//! - Zobrist-keyed, depth-preferred replacement with generation aging.
//! - 8-byte entries; power-of-two entry count; aligned u64 access.
//! - Mate scores are stored ply-relative (added on store, subtracted on load).
//! - The halfmove clock AND the remaining input to the check-extension budget are mixed into the
//!   TT key. A bound is therefore reused only for the exact clock *and* extension context in
//!   which it was searched; the position's repetition/Zobrist hash stays clock-independent.
//!
//!   Why the extension budget is part of the key (2026-12-03): a stored bound describes the
//!   value of the subtree *under the search policy that searched it*, and that policy is "this
//!   node may spend up to EXT_BUDGET - ext_used further check extensions". The `ext_used` count
//!   reaching a node is NOT a function of the position (it depends on how many checked nodes the
//!   line passed through), so the same position at the same nominal `depth` can be reached with
//!   a different remaining budget. Measured on five check-heavy positions: at depth 5 the value
//!   of the subtree differs with budget exhausted vs fresh (670 vs 677, -54 vs -52), and depth-6
//!   searches on a 120-position corpus contain thousands of such nodes. Reusing a stored bound
//!   across those contexts returns a value from a different search policy, which is a correctness
//!   defect, not merely a search-order effect. Because the search remains deterministic, the
//!   defect is *silent*: it cannot be reproduced as a TT-vs-no-TT score difference (both produce
//!   a deterministic value), it shows up as a value that is inconsistent with the policy.
//!
//!   Cost measured before adopting it (`cargo bench`-equivalent: the fixed-depth-10 bench and the
//!   120-position depth-6 corpus): node counts and the bench signature are unchanged by
//!   construction where no ambiguous context exists, and the measured node delta over the corpus
//!   is recorded in docs/Search_Correctness_2026-12-03.md.

use crate::eval::MATE_BOUND;
use crate::types::Move;
use std::sync::atomic::{AtomicU64, AtomicU8, Ordering};

pub const BOUND_NONE: u8 = 0;
pub const BOUND_EXACT: u8 = 1;
pub const BOUND_LOWER: u8 = 2; // fail-high: true score >= stored score
pub const BOUND_UPPER: u8 = 3; // fail-low:  true score <= stored score

#[derive(Clone, Copy, Default)]
struct Entry {
    key16: u16,
    move16: u16,
    score: i16,
    /// Search depth 0..=127.
    depth: i8,
    bound_gen: u8, // bound(2 bits) | gen(6 bits)
}

const DEPTH_VALUE_MASK: u8 = 0x7F;

impl Entry {
    fn bound(&self) -> u8 {
        self.bound_gen & 0b11
    }
    fn generation(&self) -> u8 {
        self.bound_gen >> 2
    }
    fn depth_val(&self) -> i32 {
        (self.depth as u8 & DEPTH_VALUE_MASK) as i32
    }
}

/// Parameters for one TT store, bundled to keep the API under clippy's argument budget.
#[derive(Clone, Copy)]
pub struct StoreRequest {
    pub key: u64,
    pub best_move: Option<Move>,
    pub score: i32,
    pub depth: i32,
    pub bound: u8,
    pub ply: i32,
    /// Halfmove clock at store time; included in the TT key context.
    pub halfmove: u16,
    /// Remaining check-extension budget at store time (`EXT_BUDGET - ext_used`), included in the
    /// TT key context: a bound is only valid under the search policy that produced it.
    pub ext_remaining: u8,
}

#[derive(Clone, Copy)]
pub struct ProbeResult {
    pub best_move: Option<Move>,
    pub score: Option<i32>,
    pub depth: i32,
    pub bound: u8,
}

pub struct TranspositionTable {
    // Keep large Hash tables lazily committed while storing each packed entry in its atomic type.
    // A single AtomicU64 gives each entry a coherent publication unit for all SMP workers.
    entries: Box<[AtomicU64]>,
    len_mask: usize,
    generation: AtomicU8,
    // These counters are test-only: keeping them out of production avoids one contended atomic
    // increment on every TT probe/store when multiple search workers share the table.
    #[cfg(test)]
    pub stores: AtomicU64,
    #[cfg(test)]
    pub probes: AtomicU64,
    #[cfg(test)]
    pub hits: AtomicU64,
}

/// The allocator refused a transposition table of `bytes` bytes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct TableAllocError {
    pub bytes: usize,
}

impl std::fmt::Display for TableAllocError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(f, "could not reserve {} bytes", self.bytes)
    }
}

/// Largest power of two that is at most `n` (`n` must be at least 1).
fn prev_power_of_two(n: usize) -> usize {
    1usize << (usize::BITS - 1 - n.leading_zeros())
}

/// Entry count for a requested size in MiB. The count is a power of two (the index is masked),
/// rounded DOWN so the table never holds more than the request (F-40: rounding up made `Hash 65`
/// allocate 128 MiB and `Hash 513` allocate 1 GiB), and clamped to 2^27 entries (1 GiB).
fn table_entries(size_mb: usize) -> usize {
    // Clamp the MiB count BEFORE multiplying: 1 MiB is 2^17 eight-byte entries, and the 1 GiB cap is
    // 2^27 entries = 1024 MiB. On a 32-bit `usize`, `size_mb * 1024 * 1024` overflowed for requests of
    // 4096 MiB and above; the clamped product (at most 2^27) always fits. Requests of 0 MiB count as 1.
    const MAX_MIB: usize = 1024;
    let mib = size_mb.clamp(1, MAX_MIB);
    prev_power_of_two(mib << 17)
}

/// The table size, in MiB, that a requested `Hash` value really allocates. `Hash 100` allocates
/// 64 MiB (F-45): the engine reports this on stdout, so the GUI user sees what was allocated.
pub fn effective_table_mib(size_mb: usize) -> usize {
    table_entries(size_mb) * 8 / (1024 * 1024)
}

/// Allocates `n` zeroed table entries, or reports a refused allocation.
///
/// This function contains the raw-allocation unsafe block in `src/tt.rs`; `src/types.rs` and
/// `src/search.rs` also have separately documented unsafe slice construction over initialized
/// `MaybeUninit` prefixes. Here, `std::alloc::alloc_zeroed` returns null on refusal instead of
/// aborting, and returns zeroed pages that the OS commits lazily.
///
/// Invariants:
///
/// - `layout` is `Layout::array::<AtomicU64>(n)`, so it is valid for `n` entries; `n == 0` never
///   reaches the allocator.
/// - A non-null result points to `layout.size()` bytes, aligned for `AtomicU64`, allocated by the
///   global allocator and zeroed. Zero is a valid `AtomicU64` value, so all `n` entries are
///   initialized before they are exposed.
/// - `Box<[AtomicU64]>` frees its memory with `Layout::array::<AtomicU64>(len)` for the same `len`,
///   which is the layout used here, so the allocation is released with the matching layout.
/// - A null result is checked before the pointer is used. The error path allocates nothing.
///
/// Fallback: on `Err` the caller keeps its current table (see `try_resize`), and `setoption Hash`
/// and start-up halve the size (see `src/uci.rs`).
///
/// Tests: `zeroed_entries_are_zero_and_sized`, `zeroed_entries_reject_impossible_sizes`, and the
/// process test `hash_allocation_refusal_does_not_abort_the_engine`.
///
/// Benchmark: BENCHMARKING.md (first-`go` time and resident memory, before and after this change).
fn zeroed_entries(n: usize) -> Result<Box<[AtomicU64]>, TableAllocError> {
    if n == 0 {
        // A zero-size allocation is not valid for `alloc_zeroed` (invariant 1), so no allocation.
        return Ok(Vec::new().into_boxed_slice());
    }
    let bytes = n.saturating_mul(std::mem::size_of::<AtomicU64>());
    let layout =
        std::alloc::Layout::array::<AtomicU64>(n).map_err(|_| TableAllocError { bytes })?;
    // SAFETY: see the invariants above. `n >= 1` here, so `layout` has nonzero size. The null
    // check runs before the pointer is used.
    unsafe {
        let ptr = std::alloc::alloc_zeroed(layout) as *mut AtomicU64;
        if ptr.is_null() {
            return Err(TableAllocError { bytes });
        }
        Ok(Box::from_raw(std::ptr::slice_from_raw_parts_mut(ptr, n)))
    }
}

impl TranspositionTable {
    pub fn new(size_mb: usize) -> Self {
        let mut tt = TranspositionTable {
            entries: Box::new([]),
            len_mask: 0,
            generation: AtomicU8::new(1),
            #[cfg(test)]
            stores: AtomicU64::new(0),
            #[cfg(test)]
            probes: AtomicU64::new(0),
            #[cfg(test)]
            hits: AtomicU64::new(0),
        };
        tt.resize(size_mb);
        tt
    }

    pub fn resize(&mut self, size_mb: usize) {
        if let Err(e) = self.try_resize(size_mb) {
            panic!("transposition table allocation failed: {e}");
        }
    }

    /// Like [`TranspositionTable::new`], but reports a refused allocation instead of aborting.
    pub fn try_new(size_mb: usize) -> Result<Self, TableAllocError> {
        let mut tt = TranspositionTable {
            entries: Box::new([]),
            len_mask: 0,
            generation: AtomicU8::new(1),
            #[cfg(test)]
            stores: AtomicU64::new(0),
            #[cfg(test)]
            probes: AtomicU64::new(0),
            #[cfg(test)]
            hits: AtomicU64::new(0),
        };
        tt.try_resize(size_mb)?;
        Ok(tt)
    }

    /// Resizes the table to `size_mb` MiB. On a refused allocation the table is left unchanged.
    ///
    /// The new table is one fallible zeroed allocation (see `zeroed_entries`). Rust aborts the
    /// process when an allocation fails, so a probe-then-allocate pair would leave a window in
    /// which the second allocation can still abort (F-20). The zeroed allocation keeps the table
    /// lazily zeroed: pages are committed when first written, not at resize.
    pub fn try_resize(&mut self, size_mb: usize) -> Result<(), TableAllocError> {
        let entries = table_entries(size_mb);
        self.entries = zeroed_entries(entries)?;
        self.len_mask = entries - 1;
        // The entries are already zero; only the counters and the generation need resetting.
        // (`clear()` would write every entry and commit every page.)
        self.generation.store(1, Ordering::Relaxed);
        #[cfg(test)]
        {
            self.stores.store(0, Ordering::Relaxed);
            self.probes.store(0, Ordering::Relaxed);
            self.hits.store(0, Ordering::Relaxed);
        }
        Ok(())
    }

    pub fn clear(&self) {
        for entry in self.entries.iter() {
            entry.store(0, Ordering::Relaxed);
        }
        self.generation.store(1, Ordering::Relaxed);
        #[cfg(test)]
        {
            self.stores.store(0, Ordering::Relaxed);
            self.probes.store(0, Ordering::Relaxed);
            self.hits.store(0, Ordering::Relaxed);
        }
    }

    /// Called once before a new search: age entries into the next generation. SMP workers share
    /// the generation established by their coordinator and do not call this independently.
    pub fn new_search(&self) {
        let previous = self.generation.fetch_add(1, Ordering::Relaxed);
        if previous.wrapping_add(1) & 0b111111 == 0 {
            self.clear();
        }
    }

    #[inline]
    fn pack(e: &Entry) -> u64 {
        (e.key16 as u64)
            | ((e.move16 as u64) << 16)
            | (((e.score as u16) as u64) << 32)
            | (((e.depth as u8) as u64) << 48)
            | ((e.bound_gen as u64) << 56)
    }

    #[inline]
    fn unpack(v: u64) -> Entry {
        Entry {
            key16: (v & 0xFFFF) as u16,
            move16: ((v >> 16) & 0xFFFF) as u16,
            score: ((v >> 32) & 0xFFFF) as u16 as i16,
            depth: ((v >> 48) & 0xFF) as u8 as i8,
            bound_gen: ((v >> 56) & 0xFF) as u8,
        }
    }

    /// Mix the halfmove clock into the table key without changing `Position::hash`, which is
    /// also the repetition key and intentionally excludes clocks. SplitMix64's finalizer is a
    /// bijection; multiplying the u16 clock by an odd constant gives each clock a distinct input
    /// for a fixed position key.
    #[inline]
    fn contextual_key(key: u64, halfmove: u16, ext_remaining: u8) -> u64 {
        let mut z = key
            ^ (u64::from(halfmove).wrapping_mul(0x9E37_79B9_7F4A_7C15))
            ^ (u64::from(ext_remaining).wrapping_mul(0xC2B2_AE3D_27D4_EB4F));
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    #[inline]
    fn index(&self, contextual_key: u64) -> usize {
        (contextual_key as usize) & self.len_mask
    }

    #[inline]
    fn adjust_score_to_tt(score: i32, ply: i32) -> i16 {
        let s = if score > MATE_BOUND {
            score + ply
        } else if score < -MATE_BOUND {
            score - ply
        } else {
            score
        };
        s.clamp(i16::MIN as i32, i16::MAX as i32) as i16
    }

    #[inline]
    fn adjust_score_from_tt(score: i16, ply: i32) -> i32 {
        let s = score as i32;
        if s > MATE_BOUND {
            s - ply
        } else if s < -MATE_BOUND {
            s + ply
        } else {
            s
        }
    }

    /// Probe a position at its exact halfmove clock and remaining extension budget. Both are
    /// mixed into the TT key, so a bound searched under another clock or extension policy cannot
    /// be mistaken for this node's value.
    pub fn probe(&self, key: u64, ply: i32, halfmove: u16, ext_remaining: u8) -> ProbeResult {
        #[cfg(test)]
        self.probes.fetch_add(1, Ordering::Relaxed);
        let key = Self::contextual_key(key, halfmove, ext_remaining);
        let e = Self::unpack(self.entries[self.index(key)].load(Ordering::Relaxed));
        if e.bound() == BOUND_NONE || e.key16 != (key >> 48) as u16 {
            return ProbeResult {
                best_move: None,
                score: None,
                depth: 0,
                bound: BOUND_NONE,
            };
        }
        #[cfg(test)]
        self.hits.fetch_add(1, Ordering::Relaxed);
        let best_move = if e.move16 != 0 {
            Some(Move::from_u16(e.move16))
        } else {
            None
        };
        ProbeResult {
            best_move,
            score: Some(Self::adjust_score_from_tt(e.score, ply)),
            depth: e.depth_val(),
            bound: e.bound(),
        }
    }

    /// Permille of the probed region that holds a usable entry, for UCI `info ... hashfull`.
    ///
    /// The convention (and what GUIs display) is the occupancy of the first 1000 entries, which is
    /// a sample of the table rather than a full scan: a full scan of a 64 MiB table would cost
    /// megabytes of memory traffic in the middle of an iterative-deepening report. An entry counts
    /// as used when its bound is not `BOUND_NONE` AND its generation matches the current one — this
    /// engine ages entries by generation (`new_search`) and clears the table when the generation
    /// wraps, so a stale generation is a slot the replacement scheme will overwrite first.
    ///
    /// Bounded by the table length so a table smaller than 1000 entries reports its own occupancy
    /// instead of reading past the end.
    pub fn hashfull_permille(&self) -> u32 {
        let n = self.entries.len().min(1000);
        if n == 0 {
            return 0;
        }
        let gen = self.generation.load(Ordering::Relaxed);
        let used = (0..n)
            .filter(|&i| {
                let e = Self::unpack(self.entries[i].load(Ordering::Relaxed));
                e.bound() != BOUND_NONE && e.generation() == gen
            })
            .count();
        // Integer permille, rounded down: `hashfull` is documented as an approximation and never
        // exceeds 1000.
        ((used * 1000) / n) as u32
    }

    /// Cheap best-move probe in the same halfmove context (no stats, for PV extraction).
    pub fn probe_move(&self, key: u64, halfmove: u16, ext_remaining: u8) -> Option<Move> {
        let key = Self::contextual_key(key, halfmove, ext_remaining);
        let e = Self::unpack(self.entries[self.index(key)].load(Ordering::Relaxed));
        if e.bound() == BOUND_NONE || e.key16 != (key >> 48) as u16 || e.move16 == 0 {
            None
        } else {
            Some(Move::from_u16(e.move16))
        }
    }

    pub fn store(&self, req: StoreRequest) {
        let StoreRequest {
            key,
            best_move,
            score,
            depth,
            bound,
            ply,
            halfmove,
            ext_remaining,
        } = req;
        let depth_v = depth.clamp(0, DEPTH_VALUE_MASK as i32);
        // The contextual key ensures a bound is reused only at the same halfmove clock AND the
        // same remaining check-extension budget. The stored depth continues to describe the
        // alpha-beta search depth, not a clock- or extension-horizon estimate.
        let key = Self::contextual_key(key, halfmove, ext_remaining);
        let idx = self.index(key);
        let generation = self.generation.load(Ordering::Relaxed);
        let slot = &self.entries[idx];
        let old = Self::unpack(slot.load(Ordering::Relaxed));
        let replace = old.bound() == BOUND_NONE
            || depth_v >= old.depth_val()
            || old.generation() != generation;
        if !replace {
            return;
        }
        let entry = Entry {
            key16: (key >> 48) as u16,
            move16: best_move.map(|m| m.to_u16()).unwrap_or(0),
            score: Self::adjust_score_to_tt(score, ply),
            depth: depth_v as i8,
            bound_gen: (bound & 0b11) | ((generation & 0b111111) << 2),
        };
        // This is intentionally one relaxed atomic store, not a lock/CAS around the replacement
        // heuristic. Concurrent writers may occasionally let a shallower entry win a race, which
        // only reduces a future cutoff; the packed key, depth, bound, score and move are always read
        // from one complete, internally consistent 64-bit record.
        slot.store(Self::pack(&entry), Ordering::Relaxed);
        #[cfg(test)]
        self.stores.fetch_add(1, Ordering::Relaxed);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn store_and_probe_roundtrip() {
        let tt = TranspositionTable::new(1);
        let key = 0xDEADBEEFCAFEBABEu64;
        tt.store(StoreRequest {
            key,
            best_move: Some(Move::new(12, 28)),
            score: 150,
            depth: 7,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 0,
            ext_remaining: 0,
        });
        let p = tt.probe(key, 0, 0, 0);
        assert_eq!(p.score, Some(150));
        assert_eq!(p.depth, 7);
        assert_eq!(p.best_move, Some(Move::new(12, 28)));
    }

    #[test]
    fn concurrent_probes_never_observe_a_mixed_packed_entry() {
        use std::sync::Arc;
        use std::thread;

        let tt = Arc::new(TranspositionTable::new(1));
        let key = 0xA11C_E55E_D00D_F00Du64;
        let mut writers = Vec::new();
        for worker in 0..6u8 {
            let tt = Arc::clone(&tt);
            writers.push(thread::spawn(move || {
                for iteration in 0..4000u32 {
                    let marker = (worker.wrapping_add(iteration as u8)) & 63;
                    let mv = Move::new(marker, marker.wrapping_add(1) & 63);
                    tt.store(StoreRequest {
                        key,
                        best_move: Some(mv),
                        score: i32::from(marker),
                        depth: i32::from(marker),
                        bound: BOUND_EXACT,
                        ply: 0,
                        halfmove: 0,
                        ext_remaining: 0,
                    });
                    let probe = tt.probe(key, 0, 0, 0);
                    if let Some(score) = probe.score {
                        let marker = score as u8;
                        assert!((0..=63).contains(&score));
                        assert_eq!(probe.depth, score, "score/depth came from different stores");
                        assert_eq!(
                            probe.best_move,
                            Some(Move::new(marker, marker.wrapping_add(1) & 63)),
                            "move/score came from different stores"
                        );
                        assert_eq!(probe.bound, BOUND_EXACT);
                    }
                }
            }));
        }
        for writer in writers {
            writer.join().expect("TT writer panicked");
        }
    }

    #[test]
    fn concurrent_clear_and_store_never_publish_a_torn_entry() {
        use std::sync::Arc;
        use std::thread;

        let tt = Arc::new(TranspositionTable::new(1));
        let key = 0xC1EA_7E57_0000_0001u64;
        let mut workers = Vec::new();
        for worker in 0..4u8 {
            let tt = Arc::clone(&tt);
            workers.push(thread::spawn(move || {
                for iteration in 0..3000u32 {
                    let marker = (worker.wrapping_add(iteration as u8)) & 63;
                    tt.store(StoreRequest {
                        key,
                        best_move: Some(Move::new(marker, marker.wrapping_add(1) & 63)),
                        score: i32::from(marker),
                        depth: i32::from(marker),
                        bound: BOUND_EXACT,
                        ply: 0,
                        halfmove: 0,
                        ext_remaining: 0,
                    });
                    let probe = tt.probe(key, 0, 0, 0);
                    if let Some(score) = probe.score {
                        let marker = score as u8;
                        assert!((0..=63).contains(&score));
                        assert_eq!(probe.depth, score);
                        assert_eq!(
                            probe.best_move,
                            Some(Move::new(marker, marker.wrapping_add(1) & 63))
                        );
                        assert_eq!(probe.bound, BOUND_EXACT);
                    }
                }
            }));
        }
        let clear_tt = Arc::clone(&tt);
        let clearer = thread::spawn(move || {
            for _ in 0..16 {
                clear_tt.clear();
            }
        });
        for worker in workers {
            worker.join().expect("TT clear/store worker panicked");
        }
        clearer.join().expect("TT clearer panicked");
    }

    /// Regression (TT extension-budget context, 2026-12-03): a bound produced
    /// with `ext_remaining` extension budget left must not be reused in a node
    /// with a different remaining budget — the two nodes follow different
    /// extension policies and their values are not interchangeable. See the
    /// module docs ("Why the extension budget is part of the key").
    #[test]
    fn extension_budget_context_separates_entries() {
        let tt = TranspositionTable::new(1);
        let key = 0x0F1E2D3C4B5A6978u64;
        tt.store(StoreRequest {
            key,
            best_move: None,
            score: 42,
            depth: 7,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 0,
            ext_remaining: 3,
        });
        // Same key, clock, ply and extension budget: hit.
        assert_eq!(tt.probe(key, 0, 0, 3).score, Some(42));
        // Same key but a different remaining extension budget: miss.
        assert_eq!(tt.probe(key, 0, 0, 2).score, None);
        assert_eq!(tt.probe(key, 0, 0, 0).score, None);
        // A different halfmove clock is a different context, too.
        assert_eq!(tt.probe(key, 0, 5, 3).score, None);
    }

    #[test]
    fn mate_scores_are_ply_relative() {
        let tt = TranspositionTable::new(1);
        let key = 0x1122334455667788u64;
        tt.store(StoreRequest {
            key,
            best_move: None,
            score: MATE_BOUND + 5,
            depth: 10,
            bound: BOUND_EXACT,
            ply: 10,
            halfmove: 0,
            ext_remaining: 0,
        });
        let p = tt.probe(key, 10, 0, 0);
        assert_eq!(p.score, Some(MATE_BOUND + 5));
        let p_other = tt.probe(key, 3, 0, 0);
        assert_eq!(p_other.score, Some(MATE_BOUND + 5 + 7));
    }

    #[test]
    fn wrong_key_misses() {
        let tt = TranspositionTable::new(1);
        tt.store(StoreRequest {
            key: 0xAAAABBBBCCCCDDDDu64,
            best_move: None,
            score: 42,
            depth: 3,
            bound: BOUND_LOWER,
            ply: 0,
            halfmove: 0,
            ext_remaining: 0,
        });
        let p = tt.probe(0xBBBBCCCCDDDDEEEEu64, 0, 0, 0);
        assert_eq!(p.score, None);
    }

    /// Scores and moves may be reused at the exact clock searched, but not across clocks.
    /// This avoids assuming nominal depth bounds a continuation that can include check
    /// extensions and quiescence evasions.
    #[test]
    fn tt_entries_are_scoped_to_the_exact_halfmove_clock() {
        let key = 0x0102030405060708u64;
        let mv = Move::new(12, 28);
        let tt = TranspositionTable::new(1);
        tt.store(StoreRequest {
            key,
            best_move: Some(mv),
            score: 275,
            depth: 5,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 0,
            ext_remaining: 0,
        });

        let same_clock = tt.probe(key, 0, 0, 0);
        assert_eq!(same_clock.score, Some(275));
        assert_eq!(same_clock.best_move, Some(mv));
        assert_eq!(same_clock.depth, 5);
        for halfmove in [1, 97, 98, 99, u16::MAX] {
            let other_clock = tt.probe(key, 0, halfmove, 0);
            assert_eq!(other_clock.score, None, "cross-clock score at {halfmove}");
            assert_eq!(
                other_clock.best_move, None,
                "cross-clock move at {halfmove}"
            );
        }
        assert_eq!(tt.probe_move(key, 0, 0), Some(mv));
        assert_eq!(tt.probe_move(key, 97, 0), None);

        // Entries immediately before and at the claim boundary remain isolated by exact clock
        // context; no nominal-depth estimate is used to decide score reuse.
        let boundary = TranspositionTable::new(1);
        boundary.store(StoreRequest {
            key,
            best_move: Some(mv),
            score: 0,
            depth: 1,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 98,
            ext_remaining: 0,
        });
        assert_eq!(boundary.probe(key, 0, 98, 0).score, Some(0));
        assert_eq!(boundary.probe(key, 0, 97, 0).score, None);
        assert_eq!(boundary.probe(key, 0, 99, 0).score, None);
    }

    #[test]
    fn depth_preferred_replacement() {
        let tt = TranspositionTable::new(1);
        let key = 0x123456789ABCDEF0u64;
        tt.store(StoreRequest {
            key,
            best_move: None,
            score: 100,
            depth: 5,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 0,
            ext_remaining: 0,
        });
        tt.store(StoreRequest {
            key,
            best_move: None,
            score: 200,
            depth: 3,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 0,
            ext_remaining: 0,
        }); // shallower, must not replace
        let p = tt.probe(key, 0, 0, 0);
        assert_eq!(p.score, Some(100));
        tt.store(StoreRequest {
            key,
            best_move: None,
            score: 200,
            depth: 6,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 0,
            ext_remaining: 0,
        }); // deeper, replaces
        let p = tt.probe(key, 0, 0, 0);
        assert_eq!(p.score, Some(200));
    }
}

#[cfg(test)]
mod mate_score_range_tests {
    use super::*;
    use crate::eval::MATE_SCORE;

    /// R-05: mate scores stored ply-relative must round-trip exactly at the deepest ply
    /// (MAX_PLY = 128). The largest stored magnitude is MATE_SCORE + 128 = 30_128, which
    /// fits in i16; this test pins that invariant so a future constant change cannot clamp
    /// mate scores silently.
    #[test]
    fn mate_scores_round_trip_at_max_ply() {
        const MAX_PLY: i32 = 128;
        assert!(MATE_SCORE + MAX_PLY <= i16::MAX as i32);
        for ply in [0, 1, 64, MAX_PLY - 1] {
            for score in [MATE_SCORE - 1, MATE_SCORE - ply, -(MATE_SCORE - ply)] {
                let stored = TranspositionTable::adjust_score_to_tt(score, ply);
                let back = TranspositionTable::adjust_score_from_tt(stored, ply);
                assert_eq!(back, score, "round trip failed at ply {ply}, score {score}");
            }
        }
    }

    #[test]
    fn stored_mate_probe_returns_exact_score_at_high_ply() {
        let tt = TranspositionTable::new(1);
        let key = 0x9E37_79B9_7F4A_7C15u64;
        tt.store(StoreRequest {
            key,
            best_move: None,
            score: MATE_SCORE - 1,
            depth: 5,
            bound: BOUND_EXACT,
            ply: 127,
            halfmove: 0,
            ext_remaining: 0,
        });
        assert_eq!(tt.probe(key, 127, 0, 0).score, Some(MATE_SCORE - 1));
    }

    /// `hashfull_permille` is the only statistic that scans table memory, so its contract needs to
    /// be pinned precisely: an empty table reports 0, entries stored in the CURRENT generation
    /// count, and entries left behind by an older generation do not (they are the slots the
    /// replacement scheme overwrites first, so counting them would overstate saturation). It also
    /// never exceeds 1000 and never reads past a table smaller than the 1000-entry sample.
    #[test]
    fn hashfull_counts_only_current_generation_entries() {
        // Small table: the sample is capped by the table length, not by 1000.
        let tt = TranspositionTable::new(1);
        assert_eq!(tt.hashfull_permille(), 0, "fresh table is empty");
        let n = tt.entries.len().min(1000);
        let generation = tt.generation.load(Ordering::Relaxed);
        // Fill a known prefix of the sampled region directly, in the current generation.
        for i in 0..n {
            tt.entries[i].store(
                TranspositionTable::pack(&Entry {
                    key16: 1,
                    move16: 0,
                    score: 0,
                    depth: 1,
                    bound_gen: BOUND_EXACT | ((generation & 0b111111) << 2),
                }),
                Ordering::Relaxed,
            );
        }
        assert_eq!(
            tt.hashfull_permille(),
            1000,
            "fully occupied sampled region"
        );
        // Age every entry: they no longer describe this search, so saturation drops to zero.
        for i in 0..n {
            let word = tt.entries[i].load(Ordering::Relaxed);
            let bound = (word & 0b11) as u8;
            tt.entries[i].store(
                (word & !0xFF00_0000_0000_0000)
                    | ((u64::from(bound | ((generation + 1) & 0b111111) << 2)) << 56),
                Ordering::Relaxed,
            );
        }
        assert_eq!(
            tt.hashfull_permille(),
            0,
            "stale-generation entries must not count as filled"
        );
        // Half occupied, half stale: the rounding is floor, so 0.5 permille-of-1000 is 500.
        for i in 0..n / 2 {
            let word = tt.entries[i].load(Ordering::Relaxed);
            let bound = (word & 0b11) as u8;
            tt.entries[i].store(
                (word & !0xFF00_0000_0000_0000)
                    | ((u64::from(bound | (generation & 0b111111) << 2)) << 56),
                Ordering::Relaxed,
            );
        }
        if n > 1 {
            assert_eq!(tt.hashfull_permille(), ((n / 2) * 1000 / n) as u32);
        }
        assert!(tt.hashfull_permille() <= 1000);
        // An empty (zero-length) table must not divide by zero.
        let empty = TranspositionTable {
            entries: Box::new([]),
            len_mask: 0,
            generation: AtomicU8::new(1),
            stores: AtomicU64::new(0),
            probes: AtomicU64::new(0),
            hits: AtomicU64::new(0),
        };
        assert_eq!(empty.hashfull_permille(), 0);
    }

    #[test]
    fn zeroed_entries_are_zero_and_sized() {
        assert_eq!(std::mem::size_of::<AtomicU64>(), 8);
        assert_eq!(
            std::mem::align_of::<AtomicU64>(),
            std::mem::align_of::<u64>()
        );
        let t = zeroed_entries(4096).expect("4096 entries");
        assert_eq!(t.len(), 4096);
        assert!(t.iter().all(|entry| entry.load(Ordering::Relaxed) == 0));
        assert_eq!(zeroed_entries(0).expect("empty table").len(), 0);
    }

    #[test]
    fn zeroed_entries_reject_impossible_sizes() {
        // 2^61 u64 entries are 2^64 bytes: no Layout exists, so the allocator is never asked.
        assert!(zeroed_entries(1usize << 61).is_err());
    }

    #[test]
    fn try_resize_sets_the_entry_count_and_resets_counters() {
        let mut tt = TranspositionTable::try_new(1).expect("1 MiB");
        assert_eq!(tt.entries.len(), 1024 * 1024 / 8);
        tt.stores.store(5, Ordering::Relaxed);
        tt.hits.store(3, Ordering::Relaxed);
        tt.try_resize(2).expect("2 MiB");
        assert_eq!(tt.entries.len(), 2 * 1024 * 1024 / 8);
        assert_eq!(
            (
                tt.stores.load(Ordering::Relaxed),
                tt.hits.load(Ordering::Relaxed)
            ),
            (0, 0)
        );
        assert!(tt
            .entries
            .iter()
            .all(|entry| entry.load(Ordering::Relaxed) == 0));
    }
}

#[cfg(test)]
mod size_tests_f40 {
    use super::*;

    /// F-40: the allocated table never exceeds the requested size, and is at least half of it
    /// (up to the 1 GiB cap). Before the fix, 65 MiB allocated 128 MiB and 513 MiB allocated 1 GiB.
    #[test]
    fn allocated_table_never_exceeds_the_requested_size() {
        for mb in [
            1usize, 2, 3, 16, 33, 64, 65, 100, 129, 500, 513, 1000, 1023, 1024, 4096,
        ] {
            let mut tt = TranspositionTable::try_new(1).expect("1 MiB table");
            tt.try_resize(mb).expect("resize");
            let bytes = tt.entries.len() * 8;
            let want = mb.min(1024) * 1024 * 1024 / 1024 * 1024; // MiB → bytes, capped at 1 GiB
            assert!(bytes <= want, "{mb} MiB requested, {bytes} bytes allocated");
            assert!(
                bytes * 2 > want.min(1 << 30),
                "{mb} MiB requested, only {bytes} bytes allocated"
            );
        }
    }

    #[test]
    fn power_of_two_sizes_are_unchanged() {
        for mb in [1usize, 16, 64, 1024] {
            let mut tt = TranspositionTable::try_new(1).expect("1 MiB table");
            tt.try_resize(mb).expect("resize");
            assert_eq!(tt.entries.len() * 8, mb * 1024 * 1024, "{mb} MiB");
        }
    }

    /// Arithmetic bounds (review, 2026-11-22): extreme requests must not overflow before the cap.
    /// `usize::MAX` MiB is far beyond any `usize` byte count, so an unclamped product would panic in
    /// debug builds on every platform; the clamped count is the 1 GiB cap.
    #[test]
    fn table_entries_clamp_before_multiplying() {
        assert_eq!(table_entries(usize::MAX), 1 << 27);
        assert_eq!(table_entries(4096), 1 << 27);
        assert_eq!(table_entries(1024), 1 << 27);
        assert_eq!(table_entries(0), 1 << 17);
        assert_eq!(effective_table_mib(usize::MAX), 1024);
        // Boundary values around the largest power of two that is at most the request.
        // 3 MiB = 3 * 2^17 entries; the largest power of two below it is 2^18 (2 MiB).
        assert_eq!(table_entries(3), 1 << 18);
        // 1023 MiB rounds down to 512 MiB.
        assert_eq!(table_entries(1023), 1 << 26);
    }

    /// F-45: the size the engine reports is the size it allocates. `Hash 100` is 64 MiB, and the
    /// reported value must agree with the real entry count for every requested size.
    #[test]
    fn effective_table_mib_matches_the_allocation() {
        for (requested, effective) in [
            (1usize, 1usize),
            (2, 2),
            (64, 64),
            (65, 64),
            (100, 64),
            (513, 512),
            (1024, 1024),
        ] {
            assert_eq!(
                effective_table_mib(requested),
                effective,
                "reported size for {requested} MiB"
            );
            if effective <= 128 {
                let mut tt = TranspositionTable::try_new(1).expect("1 MiB table");
                tt.try_resize(requested).expect("resize");
                assert_eq!(
                    tt.entries.len() * 8,
                    effective * 1024 * 1024,
                    "allocation for {requested} MiB"
                );
            }
        }
    }
}
