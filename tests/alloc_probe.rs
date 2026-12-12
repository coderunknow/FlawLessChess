// probe: does make/unmake allocate?
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering};

struct C;
static A: AtomicUsize = AtomicUsize::new(0);
unsafe impl GlobalAlloc for C {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        A.fetch_add(1, Ordering::Relaxed);
        System.alloc(l)
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        System.dealloc(p, l)
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        let r = System.realloc(p, l, n);
        if !r.is_null() {
            A.fetch_add(1, Ordering::Relaxed);
        }
        r
    }
}
#[global_allocator]
static ALLOC: C = C;

#[test]
fn probe_make_unmake_alloc() {
    use flawless::attack::init_attacks;
    use flawless::kpk::warm_up;
    use flawless::position::Position;
    use flawless::types::Move;

    init_attacks();
    warm_up();

    // Legal opening sequence: e2e4 d7d5 g1f3 c8g4.
    let moves = [
        Move::new(12, 28), // e2e4
        Move::new(51, 35), // d7d5
        Move::new(6, 21),  // g1f3
        Move::new(58, 30), // c8g4
    ];

    let mut pos = Position::startpos();
    A.store(0, Ordering::Relaxed);
    let mut undo = Vec::new();
    for m in moves {
        let u = pos.make_move(m);
        undo.push((m, u));
    }
    let after_make = A.load(Ordering::Relaxed);
    for (m, u) in undo.into_iter().rev() {
        pos.unmake_move(m, &u);
    }
    let after_unmake = A.load(Ordering::Relaxed);

    // Now 1000 make/unmake on the startpos (history capacity already grown by the
    // sequence above, then popped back — capacity is retained, so pushes are O(1)).
    A.store(0, Ordering::Relaxed);
    for _ in 0..1000 {
        let u = pos.make_move(moves[0]);
        pos.unmake_move(moves[0], &u);
    }
    let steady = A.load(Ordering::Relaxed);
    eprintln!(
        "probe: warm_make={} unmake_total={} steady_1000_make_unmake={}",
        after_make, after_unmake, steady
    );
    assert!(
        steady <= 10,
        "steady make/unmake allocated {} times (should be ~0 after capacity grown)",
        steady
    );
}
