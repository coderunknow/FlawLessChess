use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::Mutex;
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
fn mutex_lock_alloc() {
    let m = Mutex::new(0u64);
    A.store(0, Ordering::Relaxed);
    for _ in 0..1_000_000 {
        let _g = m.lock().unwrap();
    }
    let a = A.load(Ordering::Relaxed);
    eprintln!("mutex 1M locks -> allocs={}", a);
}
