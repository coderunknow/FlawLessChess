//! Allocation audit: count heap allocations made by the engine during a full
//! bench-shaped search (the same 12 positions / depth 10 / hash 16 MB as
//! `flawless bench`). This is the measurement harness for the "eliminate heap
//! allocations" audit goal. It does not assert a number; it prints the counts so
//! optimizations can be compared under identical conditions.
//!
//! The global allocator is set to a counting wrapper around `System` for this
//! test binary only. Counts are reset immediately before the search loop and read
//! immediately after, so the reported numbers are the engine's own heap traffic
//! (the test harness and reporting allocations outside the window are excluded).

use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering};

struct CountingAlloc;

static ALLOCS: AtomicUsize = AtomicUsize::new(0);
static ALLOC_BYTES: AtomicUsize = AtomicUsize::new(0);
static DEALLOCS: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for CountingAlloc {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Ordering::Relaxed);
        ALLOC_BYTES.fetch_add(layout.size(), Ordering::Relaxed);
        unsafe { System.alloc(layout) }
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        DEALLOCS.fetch_add(1, Ordering::Relaxed);
        unsafe { System.dealloc(ptr, layout) }
    }
    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, new_size: usize) -> *mut u8 {
        // A realloc that grows allocates a fresh block and frees the old one;
        // count one allocation of the new size plus the implicit free of the old.
        unsafe {
            let p = System.realloc(ptr, layout, new_size);
            if !p.is_null() {
                ALLOCS.fetch_add(1, Ordering::Relaxed);
                ALLOC_BYTES.fetch_add(new_size, Ordering::Relaxed);
                DEALLOCS.fetch_add(1, Ordering::Relaxed);
            }
            p
        }
    }
}

#[global_allocator]
static ALLOC: CountingAlloc = CountingAlloc;

const DEPTH: i32 = 10;
const BENCH_POSITIONS: [&str; 12] = [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
    "rn1q1rk1/pb4pp/1p2pn2/3p2b1/2PP3B/2N2N2/PP2QPPP/R2R1K2 w - - 2 16",
    "2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1",
    "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
    "3r2k1/ppq2pp1/2n1pn1p/3p2P1/2PP2P1/P1N2N2/1PQ1R2P/2R3K1 w - - 7 22",
    "8/8/8/8/8/8/8/K6k w - - 0 1",
    "6k1/8/6K1/8/8/8/8/1Q6 w - - 0 1",
    "r1b1kb1r/pp1p1ppp/2n2n2/q1pp4/3P4/2PB1N2/PP3PPP/RNBQ1RK1 w kq - 0 1",
];

#[test]
fn bench_search_heap_allocation_audit() {
    use flawless::history::Histories;
    use flawless::search::{SearchLimits, Searcher};
    use flawless::tt::TranspositionTable;
    use std::sync::atomic::AtomicBool;
    use std::sync::{Arc, Mutex};

    flawless::attack::init_attacks();
    flawless::kpk::warm_up();

    let (result, per_pos) = std::thread::Builder::new()
        .name("alloc-audit".into())
        .stack_size(16 * 1024 * 1024)
        .spawn(|| {
            let mut total_nodes = 0u64;
            let mut per_pos: Vec<(u64, usize, usize, usize)> = Vec::new();
            for (i, fen) in BENCH_POSITIONS.iter().enumerate() {
                let setup_start = ALLOCS.load(Ordering::Relaxed);
                let mut pos = flawless::position::Position::from_fen(fen).expect("bench FEN");
                let stop = Arc::new(AtomicBool::new(false));
                let limits = Arc::new(Mutex::new(SearchLimits {
                    max_depth: DEPTH,
                    max_nodes: u64::MAX,
                    soft_ms: u64::MAX,
                    hard_ms: u64::MAX,
                    bank_ms: 0,
                    infinite: false,                    ponder: false,                    endless: false,                    fixed_time: false,
                    clock_origin: None,
                    rebase_nodes_on_hit: false,
                    mate_in: None,
                    skill_level: flawless::uci::SKILL_FULL_LEVEL,
                }));
                let mut tt = TranspositionTable::new(16);
                let mut hist = Histories::new();
                let mut searcher = Searcher::new(&mut tt, &stop, limits, &mut hist);
                let setup_allocs = ALLOCS.load(Ordering::Relaxed) - setup_start;
                ALLOCS.store(0, Ordering::Relaxed);
                ALLOC_BYTES.store(0, Ordering::Relaxed);
                let result = searcher.search_root(&mut pos, None, 1, &mut |_| {});
                let a = ALLOCS.load(Ordering::Relaxed);
                let b = ALLOC_BYTES.load(Ordering::Relaxed);
                total_nodes += result.nodes;
                per_pos.push((result.nodes, a, b, setup_allocs));
                eprintln!(
                    "alloc-audit pos[{i}]: nodes={} setup_allocs={} search_allocs={} search_bytes={}",
                    result.nodes, setup_allocs, a, b
                );
            }
            (total_nodes, per_pos)
        })
        .expect("spawn audit thread")
        .join()
        .expect("audit thread panicked");

    let allocs: usize = per_pos.iter().map(|(_, a, _, _)| *a).sum();
    let setup_allocs: usize = per_pos.iter().map(|(_, _, _, s)| *s).sum();
    let bytes: usize = per_pos.iter().map(|(_, _, b, _)| *b).sum();
    let deallocs = DEALLOCS.load(Ordering::Relaxed);
    eprintln!(
        "alloc-audit: nodes={} setup_allocs={} search_allocs={} total_search_allocs={} deallocs={} bytes={} avg_bytes_per_alloc={}",
        result,
        setup_allocs,
        allocs,
        allocs + setup_allocs,
        deallocs,
        bytes,
        if allocs == 0 {
            0
        } else {
            bytes.saturating_div(allocs)
        }
    );
    // Sanity: the search must actually visit nodes, otherwise the count is meaningless.
    assert!(result > 0, "search visited no nodes; audit is invalid");
}
