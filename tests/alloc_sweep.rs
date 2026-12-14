#![cfg(feature = "alloc-probe")]
// Allocation depth-sweep on Kiwipete, with in-body localisation: the shared
// `flawless::ALLOC_COUNT` is incremented by the counting allocator, and the
// `alloc-probe` drop-guards inside `search`/`quiesce_core` accumulate the heap
// traffic that occurs inside those bodies into `flawless::search::BODY_ALLOCS`.
// The remainder (search_root's per-iteration code: roots, extract_pv, callback)
// is `total - BODY_ALLOCS`.
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering};

struct C;
static A: AtomicUsize = AtomicUsize::new(0);
unsafe impl GlobalAlloc for C {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        A.fetch_add(1, Ordering::Relaxed);
        flawless::ALLOC_COUNT.fetch_add(1, Ordering::Relaxed);
        System.alloc(l)
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        System.dealloc(p, l)
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        let r = System.realloc(p, l, n);
        if !r.is_null() {
            A.fetch_add(1, Ordering::Relaxed);
            flawless::ALLOC_COUNT.fetch_add(1, Ordering::Relaxed);
        }
        r
    }
}
#[global_allocator]
static ALLOC: C = C;

const KWIPETE: &str = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1";

#[test]
fn alloc_depth_sweep() {
    use flawless::attack::init_attacks;
    use flawless::history::Histories;
    use flawless::kpk::warm_up;
    use flawless::position::Position;
    use flawless::search::alloc_probe;
    use flawless::search::{SearchLimits, Searcher};
    use flawless::tt::TranspositionTable;
    use std::sync::atomic::AtomicBool;
    use std::sync::{Arc, Mutex};

    init_attacks();
    warm_up();

    for depth in [1i32, 2, 3, 4, 5, 6, 8, 10] {
        for s in [
            &alloc_probe::ROOTS,
            &alloc_probe::SEARCH_CALL,
            &alloc_probe::MAKE,
            &alloc_probe::MAKE_ALL,
            &alloc_probe::GEN_LEGAL,
            &alloc_probe::GEN_TACT,
            &alloc_probe::EVAL,
            &alloc_probe::TT_PROBE,
            &alloc_probe::TT_STORE,
            &alloc_probe::ORDER,
            &alloc_probe::SEE,
            &alloc_probe::REP,
            &alloc_probe::QUSER,
            &alloc_probe::QMATE,
            &alloc_probe::EXTRACT_PV,
            &alloc_probe::CALLBACK,
        ] {
            s.store(0, Ordering::Relaxed);
        }
        let mut pos = Position::from_fen(KWIPETE).expect("fen");
        let stop = Arc::new(AtomicBool::new(false));
        let limits = Arc::new(Mutex::new(SearchLimits {
            max_depth: depth,
            max_nodes: u64::MAX,
            soft_ms: u64::MAX,
            hard_ms: u64::MAX,
            bank_ms: 0,
            infinite: false,
            ponder: false,
            endless: false,
            fixed_time: false,
            clock_origin: None,
            rebase_nodes_on_hit: false,
            mate_in: None,
            skill_level: flawless::uci::SKILL_FULL_LEVEL,
        }));
        let mut tt = TranspositionTable::new(16);
        let mut hist = Histories::new();
        let mut searcher = Searcher::new(&mut tt, &stop, limits, &mut hist);
        flawless::ALLOC_COUNT.store(0, Ordering::Relaxed);
        let r = searcher.search_root(&mut pos, None, 1, &mut |_| {});
        let total = flawless::ALLOC_COUNT.load(Ordering::Relaxed);
        let roots = alloc_probe::ROOTS.load(Ordering::Relaxed);
        let scall = alloc_probe::SEARCH_CALL.load(Ordering::Relaxed);
        let mka = alloc_probe::MAKE_ALL.load(Ordering::Relaxed);
        let gl = alloc_probe::GEN_LEGAL.load(Ordering::Relaxed);
        let ev = alloc_probe::EVAL.load(Ordering::Relaxed);
        let ttp = alloc_probe::TT_PROBE.load(Ordering::Relaxed);
        let tts = alloc_probe::TT_STORE.load(Ordering::Relaxed);
        let ord = alloc_probe::ORDER.load(Ordering::Relaxed);
        let see = alloc_probe::SEE.load(Ordering::Relaxed);
        let rep = alloc_probe::REP.load(Ordering::Relaxed);
        let qu = alloc_probe::QUSER.load(Ordering::Relaxed);
        let qm = alloc_probe::QMATE.load(Ordering::Relaxed);
        let epv = alloc_probe::EXTRACT_PV.load(Ordering::Relaxed);
        eprintln!(
            "sweep d={} nodes={} total={} roots={} scall={} make_all={} gen_legal={} eval={} tt_probe={} tt_store={} order={} see={} rep={} quiesce={} quiet_mates={} epv={}",
            depth, r.nodes, total, roots, scall, mka, gl, ev, ttp, tts, ord, see, rep, qu, qm, epv
        );
    }
}
