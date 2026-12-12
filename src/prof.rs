//! Search profiling counters (feature `profile-search`).
//!
//! Diagnostic-only instrumentation: the engine built WITHOUT the feature compiles none
//! of this and pays nothing on the hot path. The `flawless search-profile` command runs
//! the fixed bench positions with the counters enabled and prints the collected
//! statistics (see `docs/SEARCH_PROFILE_2026-12-04.md` for the analysis and how it
//! drives the search-strength work).
//!
//! The quiet-move correlation buckets answer one specific question: **does the history
//! score of a quiet move predict a cutoff once the move's position in the ordering is
//! fixed?** Move ordering sorts by history, so move INDEX is a proxy for history; if the
//! history score still separates cutoff from non-cutoff moves *within* one index bucket,
//! an explicit history-aware reduction term carries information the index does not.

/// Maximum depth bucket index (deeper nodes fold into this bucket).
pub const DEPTH_BUCKETS: usize = 13;
/// Maximum move-index bucket index (later moves fold into this bucket).
pub const IDX_BUCKETS: usize = 17;

/// Cumulative wall-clock timers for hot-path components, used by `search-profile` to
/// attribute run time to eval / legality probing / make-unmake. Atomic relaxed adds so
/// the instrumentation stays correct if a future multi-thread run shares the module;
/// the production build (feature off) compiles none of this.
#[cfg(feature = "profile-search")]
pub mod timers {
    use std::sync::atomic::{AtomicU64, Ordering};

    pub static EVAL_CALLS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_NS: AtomicU64 = AtomicU64::new(0);
    pub static HLM_CALLS: AtomicU64 = AtomicU64::new(0);
    pub static HLM_NS: AtomicU64 = AtomicU64::new(0);
    pub static MAKE_CALLS: AtomicU64 = AtomicU64::new(0);
    pub static MAKE_NS: AtomicU64 = AtomicU64::new(0);
    pub static UNMAKE_NS: AtomicU64 = AtomicU64::new(0);
    // Temporary diagnostic: make_move calls broken down by caller category, to locate the
    // dominant make/unmake source (legality-test vs internal-search vs quiescence).
    pub static MAKE_LEGAL: AtomicU64 = AtomicU64::new(0);
    pub static MAKE_SEARCH: AtomicU64 = AtomicU64::new(0);
    pub static MAKE_QUIESCE: AtomicU64 = AtomicU64::new(0);
    pub static MAKE_OTHER: AtomicU64 = AtomicU64::new(0);
    // Eval sub-term timers: split the eval cost into the mobility/space attack-generation block,
    // the king-attack term, and everything else, to locate the next optimisation target. On the
    // search path the king-attack units are accumulated inside the mobility timer, and only the
    // final pricing (`king_attack::danger_from_units`) is timed here. The inline path
    // (`king_attack::danger`) is timed here as before, so the two never overlap.
    pub static EVAL_MOBILITY_NS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_KINGATTACK_NS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_OTHER_NS: AtomicU64 = AtomicU64::new(0);
    // Finer split of the eval "other" bucket: material+PST scan, pawn structure, outpost/rook-file
    // positional terms, and the SEE call inside move-ordering (per capture, every node).
    pub static EVAL_MATERIAL_NS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_PAWN_NS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_POS_NS: AtomicU64 = AtomicU64::new(0);
    pub static SEE_NS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_KPK_NS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_PHASE_NS: AtomicU64 = AtomicU64::new(0);
    pub static EVAL_FORT_NS: AtomicU64 = AtomicU64::new(0);
    // Draw-rule scans on the search hot path: the halfmove-bounded repetition scan
    // (`Position::is_repetition`) and the insufficient-material check, both called once per node.
    // These are the O(halfmove) / O(minors) terms the audit is investigating; timing them tells us
    // whether they justify algorithmic (vs constant-factor) optimisation.
    pub static REP_NS: AtomicU64 = AtomicU64::new(0);
    pub static REP_CALLS: AtomicU64 = AtomicU64::new(0);
    pub static IM_NS: AtomicU64 = AtomicU64::new(0);
    pub static IM_CALLS: AtomicU64 = AtomicU64::new(0);
    // Remaining per-node hot-path timers, to close the attribution gap between the timed
    // eval/make/unmake/HLM/draw-scan blocks and the ~50% of runtime still unattributed: the
    // transposition-table probe/store, move generation, and move ordering (including SEE, which
    // is also counted under eval_split).
    pub static TT_PROBE_NS: AtomicU64 = AtomicU64::new(0);
    pub static TT_STORE_NS: AtomicU64 = AtomicU64::new(0);
    pub static MOVEGEN_NS: AtomicU64 = AtomicU64::new(0);
    pub static MOVEGEN_CALLS: AtomicU64 = AtomicU64::new(0);
    pub static ORDER_NS: AtomicU64 = AtomicU64::new(0);
    pub static ORDER_CALLS: AtomicU64 = AtomicU64::new(0);

    /// Time one closure, adding its duration to `counter` and returning its value.
    #[inline]
    pub fn time<T>(counter: &AtomicU64, f: impl FnOnce() -> T) -> T {
        let t0 = std::time::Instant::now();
        let v = f();
        counter.fetch_add(t0.elapsed().as_nanos() as u64, Ordering::Relaxed);
        v
    }

    /// Bump a call counter only.
    #[inline]
    pub fn bump(counter: &AtomicU64) {
        counter.fetch_add(1, Ordering::Relaxed);
    }
}

/// Counters collected over one `search-profile` run. Plain `u64`/`i64` adds on fields of
/// the `Searcher` — never shared, never atomic.
#[derive(Default)]
pub struct Prof {
    pub nodes: u64,
    pub qnodes: u64,
    /// Quiescence nodes handled by the fast-leaf path (no queen layers, not in check,
    /// no inherited move list): draws → `has_legal_move` → stand-pat → tactical search.
    pub q_fast_leaf: u64,
    /// Fast-leaf nodes that returned at the stand-pat beta cutoff without any generation.
    pub q_standpat_cutoff: u64,
    /// Fast-leaf nodes that searched the tactical list (below the stand-pat margin).
    pub q_fast_search: u64,
    pub tt_probes: u64,
    pub tt_cutoffs: u64,
    pub nmp_tries: u64,
    pub nmp_cutoffs: u64,
    pub futility_prunes: u64,
    pub rfp_prunes: u64,
    pub check_extensions: u64,
    pub singular_extensions: u64,
    pub asp_fail_low: u64,
    pub asp_fail_high: u64,
    pub moves_tried: u64,
    pub quiet_tried: u64,
    pub capture_tried: u64,
    pub promo_tried: u64,
    pub cutoffs: u64,
    pub first_move_cutoffs: u64,
    pub lmr_reduced: u64,
    pub lmr_failhigh: u64,
    pub lmr_researches: u64,
    /// Internal nodes by ply (folded at 31).
    pub nodes_by_ply: [u64; 32],
    /// Quiet non-promotion moves tried per (depth, move-index) bucket.
    pub q_tried: [[u64; IDX_BUCKETS]; DEPTH_BUCKETS],
    /// Of those, the move caused a beta cutoff.
    pub q_cutoff: [[u64; IDX_BUCKETS]; DEPTH_BUCKETS],
    /// Sum of the history score (butterfly + continuation) of each tried move.
    pub q_hist_sum: [[i64; IDX_BUCKETS]; DEPTH_BUCKETS],
    /// Sum of the history score of the cutoff moves.
    pub q_hist_cutoff_sum: [[i64; IDX_BUCKETS]; DEPTH_BUCKETS],
    /// Moves searched with an LMR reduction.
    pub q_reduced: [[u64; IDX_BUCKETS]; DEPTH_BUCKETS],
    /// Of those, the reduced search raised alpha (fail-high).
    pub q_reduced_failhigh: [[u64; IDX_BUCKETS]; DEPTH_BUCKETS],
    /// Sum of the history score of the reduced moves.
    pub q_hist_reduced_sum: [[i64; IDX_BUCKETS]; DEPTH_BUCKETS],
    /// Sum of the history score of the reduced moves whose reduced search failed high.
    pub q_hist_reduced_fh_sum: [[i64; IDX_BUCKETS]; DEPTH_BUCKETS],
}

#[inline]
fn db(depth: i32) -> usize {
    (depth.max(0) as usize).min(DEPTH_BUCKETS - 1)
}

#[inline]
fn ib(index: i32) -> usize {
    (index.max(0) as usize).min(IDX_BUCKETS - 1)
}

impl Prof {
    /// Record one quiet non-promotion move tried at an internal node.
    #[inline]
    pub fn record_quiet(&mut self, depth: i32, index: i32, hist_score: i32) {
        self.q_tried[db(depth)][ib(index)] += 1;
        self.q_hist_sum[db(depth)][ib(index)] += hist_score as i64;
    }

    /// Record that the move recorded above caused a cutoff.
    #[inline]
    pub fn record_cutoff(&mut self, depth: i32, index: i32, hist_score: i32) {
        self.q_cutoff[db(depth)][ib(index)] += 1;
        self.q_hist_cutoff_sum[db(depth)][ib(index)] += hist_score as i64;
    }

    /// Record a reduced quiet move and whether its reduced search raised alpha.
    #[inline]
    pub fn record_reduced(&mut self, depth: i32, index: i32, hist_score: i32, failhigh: bool) {
        self.q_reduced[db(depth)][ib(index)] += 1;
        self.q_hist_reduced_sum[db(depth)][ib(index)] += hist_score as i64;
        if failhigh {
            self.q_reduced_failhigh[db(depth)][ib(index)] += 1;
            self.q_hist_reduced_fh_sum[db(depth)][ib(index)] += hist_score as i64;
        }
    }
}

impl Prof {
    /// Accumulate another searcher's counters (one `Searcher` per bench position).
    pub fn add_from(&mut self, o: &Prof) {
        self.nodes += o.nodes;
        self.qnodes += o.qnodes;
        self.q_fast_leaf += o.q_fast_leaf;
        self.q_standpat_cutoff += o.q_standpat_cutoff;
        self.q_fast_search += o.q_fast_search;
        self.tt_probes += o.tt_probes;
        self.tt_cutoffs += o.tt_cutoffs;
        self.nmp_tries += o.nmp_tries;
        self.nmp_cutoffs += o.nmp_cutoffs;
        self.futility_prunes += o.futility_prunes;
        self.rfp_prunes += o.rfp_prunes;
        self.check_extensions += o.check_extensions;
        self.singular_extensions += o.singular_extensions;
        self.asp_fail_low += o.asp_fail_low;
        self.asp_fail_high += o.asp_fail_high;
        self.moves_tried += o.moves_tried;
        self.quiet_tried += o.quiet_tried;
        self.capture_tried += o.capture_tried;
        self.promo_tried += o.promo_tried;
        self.cutoffs += o.cutoffs;
        self.first_move_cutoffs += o.first_move_cutoffs;
        self.lmr_reduced += o.lmr_reduced;
        self.lmr_failhigh += o.lmr_failhigh;
        self.lmr_researches += o.lmr_researches;
        for i in 0..32 {
            self.nodes_by_ply[i] += o.nodes_by_ply[i];
        }
        for d in 0..DEPTH_BUCKETS {
            for x in 0..IDX_BUCKETS {
                self.q_tried[d][x] += o.q_tried[d][x];
                self.q_cutoff[d][x] += o.q_cutoff[d][x];
                self.q_hist_sum[d][x] += o.q_hist_sum[d][x];
                self.q_hist_cutoff_sum[d][x] += o.q_hist_cutoff_sum[d][x];
                self.q_reduced[d][x] += o.q_reduced[d][x];
                self.q_reduced_failhigh[d][x] += o.q_reduced_failhigh[d][x];
                self.q_hist_reduced_sum[d][x] += o.q_hist_reduced_sum[d][x];
                self.q_hist_reduced_fh_sum[d][x] += o.q_hist_reduced_fh_sum[d][x];
            }
        }
    }
}

fn avg(sum: i64, n: u64) -> f64 {
    if n == 0 {
        0.0
    } else {
        sum as f64 / n as f64
    }
}

/// Print the collected statistics (human-readable plus machine-parsable `prof:` lines).
pub fn report(p: &Prof, positions: usize, depth: i32, nodes_total: u64, nps: u64, secs: f64) {
    println!("search-profile: positions={positions} depth={depth} nodes={nodes_total} nps={nps} secs={secs:.2}");
    println!(
        "prof: nodes={} qnodes={} tt_probes={} tt_cutoffs={} ({}% of probes)",
        p.nodes,
        p.qnodes,
        p.tt_probes,
        p.tt_cutoffs,
        100.0 * p.tt_cutoffs as f64 / p.tt_probes.max(1) as f64
    );
    println!(
        "prof: q_fast_leaf={} ({}% of qnodes) q_standpat_cutoff={} ({}% of fast leaf) q_fast_search={}",
        p.q_fast_leaf,
        100.0 * p.q_fast_leaf as f64 / p.qnodes.max(1) as f64,
        p.q_standpat_cutoff,
        100.0 * p.q_standpat_cutoff as f64 / p.q_fast_leaf.max(1) as f64,
        p.q_fast_search
    );
    println!(
        "prof: nmp_tries={} nmp_cutoffs={} futility_prunes={} rfp_prunes={} check_ext={} singular_ext={}",
        p.nmp_tries, p.nmp_cutoffs, p.futility_prunes, p.rfp_prunes, p.check_extensions, p.singular_extensions
    );
    println!(
        "prof: aspiration fail_low={} fail_high={}",
        p.asp_fail_low, p.asp_fail_high
    );
    println!(
        "prof: moves_tried={} quiet={} capture={} promo={} cutoffs={} first_move_cutoffs={} ({}% of cutoffs on move 1)",
        p.moves_tried,
        p.quiet_tried,
        p.capture_tried,
        p.promo_tried,
        p.cutoffs,
        p.first_move_cutoffs,
        100.0 * p.first_move_cutoffs as f64 / p.cutoffs.max(1) as f64
    );
    println!(
        "prof: moves_per_node={:.2} cutoffs_per_node={:.3}",
        p.moves_tried as f64 / p.nodes.max(1) as f64,
        p.cutoffs as f64 / p.nodes.max(1) as f64
    );
    println!(
        "prof: lmr_reduced={} lmr_failhigh={} ({}%) lmr_researches={} ({}% of reduced)",
        p.lmr_reduced,
        p.lmr_failhigh,
        100.0 * p.lmr_failhigh as f64 / p.lmr_reduced.max(1) as f64,
        p.lmr_researches,
        100.0 * p.lmr_researches as f64 / p.lmr_reduced.max(1) as f64
    );
    println!("prof: nodes_by_ply={:?}", &p.nodes_by_ply[..]);

    // Quiet-move history correlation: does history separate cutoff from non-cutoff moves
    // within one move-index bucket? Per bucket: tried, cutoff rate, avg history of all
    // tried moves, avg history of the cutoff moves, reduced fail-high rate.
    println!("# quiet-move history correlation (per depth bucket x move-index bucket)");
    println!("# depth idx tried cutoff% avg_hist avg_hist_cutoff red red_fh% avg_hist_red avg_hist_red_fh");
    for d in 0..DEPTH_BUCKETS {
        for i in 0..IDX_BUCKETS {
            let t = p.q_tried[d][i];
            if t == 0 {
                continue;
            }
            println!(
                "prof: corr d={} i={} tried={} cutoff%={:.1} avg_hist={:.0} avg_hist_cutoff={:.0} red={} red_fh%={:.1} avg_hist_red={:.0} avg_hist_red_fh={:.0}",
                d,
                i,
                t,
                100.0 * p.q_cutoff[d][i] as f64 / t as f64,
                avg(p.q_hist_sum[d][i], t),
                avg(p.q_hist_cutoff_sum[d][i], p.q_cutoff[d][i]),
                p.q_reduced[d][i],
                100.0 * p.q_reduced_failhigh[d][i] as f64 / p.q_reduced[d][i].max(1) as f64,
                avg(p.q_hist_reduced_sum[d][i], p.q_reduced[d][i]),
                avg(p.q_hist_reduced_fh_sum[d][i], p.q_reduced_failhigh[d][i]),
            );
        }
    }
}
