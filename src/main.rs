//! CLI entry point for Flawless.

use flawless::eval::{ClassicalEvaluator, Evaluator};
use flawless::movegen;
use flawless::position::Position;
use std::time::Instant;

const ENGINE_NAME: &str = "Flawless";
const ENGINE_VERSION: &str = env!("CARGO_PKG_VERSION");

fn main() {
    let args: Vec<String> = std::env::args().collect();
    match args.get(1).map(|s| s.as_str()) {
        // Conventional UCI GUIs (e.g. CrispChess Extended) start a custom engine with
        // no command-line arguments and then speak UCI over stdin/stdout. A missing
        // argument therefore means "UCI mode", not "print usage and exit".
        None => flawless::uci::run_uci(),
        Some("uci") => flawless::uci::run_uci(),
        Some("-h") | Some("--help") => print_help(),
        Some("perft") => cmd_perft(&args[2..]),
        Some("divide") => cmd_divide(&args[2..]),
        Some("bench") => cmd_bench(&args[2..]),
        Some("eval") => cmd_eval(&args[2..]),
        Some("features") => cmd_features(),
        Some("bench_eval") => cmd_bench_eval(),
        Some("moves") => cmd_moves(&args[2..]),
        Some("pgn") => cmd_pgn(&args[2..]),
        Some("hash") => cmd_hash(&args[2..]),
        Some("kpk-init-status") => cmd_kpk_init_status(&args[2..]),
        Some("selfcheck") => cmd_selfcheck(),
        #[cfg(feature = "profile-search")]
        Some("search-profile") => cmd_search_profile(&args[2..]),
        Some("--version") | Some("version") => {
            flawless::out_line!("{ENGINE_NAME} {ENGINE_VERSION}")
        }
        Some(other) => {
            flawless::err_line!("unknown command: {other}");
            flawless::err_line!("run `{ENGINE_NAME} --help` for the list of commands");
            std::process::exit(2);
        }
    }
}

/// Explicit help (requested with `-h` / `--help`) goes to stdout, exit 0.
fn print_help() {
    flawless::out_line!("{ENGINE_NAME} {ENGINE_VERSION} — UCI chess engine");
    flawless::out_line!();
    flawless::out_line!(
        "With no arguments, {ENGINE_NAME} starts the UCI protocol loop on stdin/stdout."
    );
    flawless::out_line!();
    flawless::out_line!("usage: {ENGINE_NAME} [command]");
    flawless::out_line!("  (no command)              UCI mode (same as `uci`)");
    flawless::out_line!("  uci                       UCI mode");
    flawless::out_line!("  perft <depth> [fen]       count leaf nodes of the legal-move tree");
    flawless::out_line!("  divide <depth> [fen]      perft split by root move");
    flawless::out_line!("  bench [--threads N]       fixed-depth search benchmark + signature");
    flawless::out_line!(
        "  kpk-init-status [mode]    KPK table state; modes: --probe-only, --cold-go, --warm-go"
    );
    #[cfg(feature = "profile-search")]
    flawless::out_line!("  search-profile [depth]    search-counter profile over the bench set");
    flawless::out_line!("  eval [fen]                static evaluation breakdown");
    flawless::out_line!(
        "  selfcheck                 audit eval colour symmetry, perft gates and ordering"
    );
    flawless::out_line!("  bench_eval                evaluation timing benchmark");
    flawless::out_line!("  moves                     read FENs on stdin, print legal moves");
    flawless::out_line!("  pgn [--format text|json|uci] <file|->  validate/replay PGN games");
    flawless::out_line!("  hash [fen]                print Zobrist hash (FEN arg or stdin)");
    flawless::out_line!("  version | --version       print the engine version");
    flawless::out_line!("  -h | --help               print this help");
}

fn cmd_perft(args: &[String]) {
    let depth: u32 = args
        .first()
        .and_then(|s| s.parse().ok())
        .unwrap_or_else(|| {
            flawless::err_line!("usage: perft <depth> [fen]");
            std::process::exit(2);
        });
    let fen = args.get(1).map(|s| s.as_str());
    let mut pos = match fen {
        Some(f) => match Position::from_fen(f) {
            Ok(p) => p,
            Err(e) => {
                flawless::err_line!("error: {e}");
                std::process::exit(1);
            }
        },
        None => Position::startpos(),
    };
    flawless::attack::init_attacks();
    flawless::err_line!("magic sliders active: {}", flawless::attack::magic_ready());
    let t = Instant::now();
    let nodes = movegen::perft(&mut pos, depth);
    let dt = t.elapsed();
    flawless::out_line!(
        "perft({depth}) = {nodes}  ({:.3}s, {:.2}M nodes/s)",
        dt.as_secs_f64(),
        nodes as f64 / dt.as_secs_f64() / 1e6
    );
}

fn cmd_divide(args: &[String]) {
    // Depth 0 is refused (F-36): `perft_divide` gives each root move `perft(0) = 1`, so the total
    // (the number of root moves) would contradict `perft 0` = 1. A divide needs at least one ply.
    let depth: u32 = args
        .first()
        .and_then(|s| s.parse().ok())
        .filter(|&d| d >= 1)
        .unwrap_or_else(|| {
            flawless::err_line!("usage: divide <depth >= 1> [fen]");
            std::process::exit(2);
        });
    let fen = args.get(1).map(|s| s.as_str());
    let mut pos = match fen {
        Some(f) => Position::from_fen(f).unwrap_or_else(|e| {
            flawless::err_line!("error: {e}");
            std::process::exit(1);
        }),
        None => Position::startpos(),
    };
    flawless::attack::init_attacks();
    let t = Instant::now();
    let total: u64 = movegen::perft_divide(&mut pos, depth)
        .iter()
        .map(|(m, n)| {
            flawless::out_line!("{m}: {n}");
            n
        })
        .sum();
    let dt = t.elapsed();
    flawless::out_line!("total = {total}  ({:.3}s)", dt.as_secs_f64());
}

/// Fixed-depth search benchmark over a fixed set of positions.
///
/// Prints per-position depth/score/nodes, then a total: nodes + an FNV-1a
/// signature over (fen, depth, bestmove) — a deterministic regression signature
/// for the search implementation on this machine. Timing varies by machine;
/// node counts and the signature should not change for identical engine code.
/// The fixed bench position set (12 FENs; identical to every historical bench record).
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

fn cmd_bench(args: &[String]) {
    use flawless::search::{search_root_lazy_smp, SearchLimits, Searcher, SmpSearchParams};
    use flawless::tt::TranspositionTable;
    use std::sync::atomic::AtomicBool;
    use std::sync::{Arc, Mutex};

    const DEPTH: i32 = 10;
    let thread_count = match args {
        [] => 1,
        [flag, value] if flag == "--threads" => value
            .parse::<usize>()
            .ok()
            .filter(|&n| (1..=flawless::uci::MAX_THREADS).contains(&n))
            .unwrap_or_else(|| {
                flawless::err_line!("bench --threads expects 1..={}", flawless::uci::MAX_THREADS);
                std::process::exit(2);
            }),
        _ => {
            flawless::err_line!("usage: flawless bench [--threads N]");
            std::process::exit(2);
        }
    };
    let positions = BENCH_POSITIONS;

    flawless::attack::init_attacks();
    // The bench historically paid the (lazy) KPK table build on first use and then had the
    // overlay available. Initializing before the loop preserves the exact node counts of
    // every historical bench record.
    flawless::kpk::warm_up();
    // The depth-10 root search recurses through the quiescence search, which itself
    // recurses through tactical movegen. Windows defaults to a 1 MB thread stack, which
    // is too small for this recursion: the bench aborted with a stack overflow on
    // windows-latest (hosted run 48267069434) while the 8 MB Linux default passed. Run
    // the bench on a dedicated thread with an explicit, portable 16 MB stack so node
    // counts and the signature stay identical on every OS.
    let (dt, total_nodes, signature) = std::thread::Builder::new()
        .name("bench".into())
        .stack_size(16 * 1024 * 1024)
        .spawn(move || {
            let t = Instant::now();
            let mut total_nodes = 0u64;
            let mut signature: u64 = 0xcbf29ce484222325;
            let mut fnv = |bytes: &[u8]| {
                for &b in bytes {
                    signature ^= b as u64;
                    signature = signature.wrapping_mul(0x100000001b3);
                }
            };

            for (i, fen) in positions.iter().enumerate() {
                let mut pos = Position::from_fen(fen).unwrap_or_else(|e| {
                    flawless::err_line!("bench FEN {i} invalid: {e}");
                    std::process::exit(1);
                });
                let stop = Arc::new(AtomicBool::new(false));
                let limits = Arc::new(Mutex::new(SearchLimits {
                    max_depth: DEPTH,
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
                let tt = TranspositionTable::new(16);
                let result = if thread_count == 1 {
                    Searcher::new(&tt, &stop, limits, &mut flawless::history::Histories::new())
                        .search_root(&mut pos, None, 1, &mut |_| {})
                } else {
                    let node_counter =
                        Arc::new(flawless::search::SharedNodeCounter::new(u64::MAX, false));
                    let (result, _tt, _histories) = search_root_lazy_smp(
                        tt,
                        pos,
                        SmpSearchParams {
                            root_moves: None,
                            multi_pv: 1,
                            thread_count,
                            stop,
                            limits,
                            histories: flawless::history::Histories::new(),
                            book: None,
                            node_counter,
                        },
                        &mut |_| {},
                    );
                    result
                };
                total_nodes += result.nodes;
                let bm = result.best_move.to_uci();
                fnv(fen.as_bytes());
                fnv(b"|");
                fnv(&DEPTH.to_le_bytes());
                fnv(bm.as_bytes());
                fnv(b"\n");
                flawless::out_line!(
                    "bench [{i:2}]: depth {} score {:6} nodes {} pv {}",
                    result.depth,
                    result.score_cp,
                    result.nodes,
                    result
                        .pv
                        .iter()
                        .map(|m| m.to_uci())
                        .collect::<Vec<_>>()
                        .join(" ")
                );
            }

            let dt = t.elapsed().as_secs_f64();
            (dt, total_nodes, signature)
        })
        .expect("failed to spawn bench thread")
        .join()
        .expect("bench thread panicked");
    flawless::out_line!("bench signature: {signature:016x}");
    flawless::out_line!(
        "bench: {} positions at depth {} — {} nodes in {:.2}s ({} nps)",
        positions.len(),
        DEPTH,
        total_nodes,
        dt,
        (total_nodes as f64 / dt.max(1e-9)) as u64
    );

    // Evidence fingerprint (ENGINE identity evidence; PREREGISTRATION.md
    // ENGINE-9 registration). The legacy `bench signature` above is kept
    // byte-for-byte for existing parsers; this block is the stronger identity:
    // two experiments with identical legacy signatures are still
    // distinguishable by binary hash, source hash and node count. Match-based
    // evidence additionally records time control, opening set and seed in its
    // per-comparison manifest.
    let binary_sha = std::env::current_exe()
        .ok()
        .and_then(|p| std::fs::read(p).ok())
        .map(|bytes| flawless::sha256::sha256_hex(&bytes))
        .unwrap_or_else(|| "unreadable".to_string());
    flawless::out_line!("bench evidence fingerprint:");
    flawless::out_line!("  fingerprint_version: 1");
    flawless::out_line!("  binary_sha256: {binary_sha}");
    flawless::out_line!("  source_sha: {}", env!("FLAWLESS_GIT_SHA"));
    // The compile toolchain is part of the experiment identity: one source SHA
    // built by two compilers is two binaries (toolchain-upgrade validation
    // 2026-12-04). The legacy `bench signature` above does not depend on it.
    flawless::out_line!("  rustc: {}", env!("FLAWLESS_RUSTC"));
    flawless::out_line!("  bench_signature: {signature:016x}");
    flawless::out_line!("  nodes_total: {total_nodes}");
    flawless::out_line!(
        "  config: name=bench depth={DEPTH} positions={} threads={thread_count} hash_mb=16 tt_entries=2097152",
        positions.len()
    );
}

/// Batch mode: read FENs (one per line) from stdin; print the engine's legal moves for each.
/// Longest accepted batch line for `moves` and `hash`. A FEN is under 100 bytes.
const MAX_BATCH_LINE_BYTES: usize = 64 * 1024;

/// Calls `f` once per stdin line, in order. `Some(text)` is a valid UTF-8 line; `None` is a line
/// that is not valid UTF-8 or is longer than `MAX_BATCH_LINE_BYTES`. Such a line does not end the
/// batch: the caller answers it and reading continues (audit finding F-12).
fn for_each_stdin_line(mut f: impl FnMut(Option<String>)) {
    use flawless::uci::{read_bounded_line, LineRead};
    let stdin = std::io::stdin();
    let mut reader = stdin.lock();
    let mut buf: Vec<u8> = Vec::new();
    loop {
        match read_bounded_line(&mut reader, &mut buf, MAX_BATCH_LINE_BYTES) {
            Ok(LineRead::Eof) | Err(_) => break,
            Ok(LineRead::TooLong) => f(None),
            Ok(LineRead::Line) => match std::str::from_utf8(&buf) {
                Ok(text) => f(Some(text.to_string())),
                Err(_) => f(None),
            },
        }
    }
}

/// Run the fixed bench set with search-profiling counters (feature `profile-search`).
/// Usage: `flawless search-profile [depth]` (default depth 10). Prints one report over
/// all 12 positions: engine totals plus the quiet-move history correlation buckets.
#[cfg(feature = "profile-search")]
fn cmd_search_profile(args: &[String]) {
    use flawless::search::{SearchLimits, Searcher};
    use flawless::tt::TranspositionTable;
    use std::sync::atomic::AtomicBool;
    use std::sync::{Arc, Mutex};

    let depth: i32 = args
        .first()
        .map(|s| {
            s.parse().unwrap_or_else(|_| {
                flawless::err_line!("search-profile: depth must be an integer");
                std::process::exit(2);
            })
        })
        .unwrap_or(10);
    if depth < 1 {
        flawless::err_line!("search-profile: depth must be at least 1");
        std::process::exit(2);
    }
    flawless::attack::init_attacks();
    flawless::kpk::warm_up();
    let mut total = flawless::prof::Prof::default();
    let mut total_nodes = 0u64;
    let t = Instant::now();
    for fen in BENCH_POSITIONS {
        let mut pos = Position::from_fen(fen).expect("bench FEN");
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
        let tt = TranspositionTable::new(16);
        let mut hist = flawless::history::Histories::new();
        let mut searcher = Searcher::new(&tt, &stop, limits, &mut hist);
        let result = searcher.search_root(&mut pos, None, 1, &mut |_| {});
        total_nodes += result.nodes;
        total.add_from(&searcher.prof);
    }
    let dt = t.elapsed().as_secs_f64();
    #[cfg(feature = "profile-search")]
    {
        use flawless::prof::timers::*;
        use std::sync::atomic::Ordering;
        let eval_c = EVAL_CALLS.load(Ordering::Relaxed);
        let eval_ns = EVAL_NS.load(Ordering::Relaxed);
        let hlm_c = HLM_CALLS.load(Ordering::Relaxed);
        let hlm_ns = HLM_NS.load(Ordering::Relaxed);
        let mk_c = MAKE_CALLS.load(Ordering::Relaxed);
        let mk_ns = MAKE_NS.load(Ordering::Relaxed);
        let um_ns = UNMAKE_NS.load(Ordering::Relaxed);
        let mk_legal = MAKE_LEGAL.load(Ordering::Relaxed);
        let mk_search = MAKE_SEARCH.load(Ordering::Relaxed);
        let mk_quiesce = MAKE_QUIESCE.load(Ordering::Relaxed);
        let mk_other = MAKE_OTHER.load(Ordering::Relaxed);
        let rep_c = REP_CALLS.load(Ordering::Relaxed);
        let rep_ns = REP_NS.load(Ordering::Relaxed);
        let im_c = IM_CALLS.load(Ordering::Relaxed);
        let im_ns = IM_NS.load(Ordering::Relaxed);
        let tt_probe_ns = TT_PROBE_NS.load(Ordering::Relaxed);
        let tt_store_ns = TT_STORE_NS.load(Ordering::Relaxed);
        let mg_c = MOVEGEN_CALLS.load(Ordering::Relaxed);
        let mg_ns = MOVEGEN_NS.load(Ordering::Relaxed);
        let ord_c = ORDER_CALLS.load(Ordering::Relaxed);
        let ord_ns = ORDER_NS.load(Ordering::Relaxed);
        let run_ns = (dt * 1e9) as u64;
        let pct = |ns: u64| {
            if run_ns > 0 {
                100.0 * ns as f64 / run_ns as f64
            } else {
                0.0
            }
        };
        flawless::out_line!(
            "prof: timers: run_ns={run_ns} eval_calls={eval_c} eval_ns={eval_ns} ({:.1}%, {:.0} ns/call) hlm_calls={hlm_c} hlm_ns={hlm_ns} ({:.1}%, {:.0} ns/call) make_calls={mk_c} make_ns={mk_ns} unmake_ns={um_ns} ({:.1}% combined, {:.0} ns/make) | make_by_site: legal={mk_legal} search={mk_search} quiesce={mk_quiesce} other={mk_other}",
            pct(eval_ns),
            if eval_c > 0 { eval_ns as f64 / eval_c as f64 } else { 0.0 },
            pct(hlm_ns),
            if hlm_c > 0 { hlm_ns as f64 / hlm_c as f64 } else { 0.0 },
            pct(mk_ns + um_ns),
            if mk_c > 0 { (mk_ns + um_ns) as f64 / mk_c as f64 } else { 0.0 },
        );
        flawless::out_line!(
            "prof: draw_scans: is_repetition calls={rep_c} ns={rep_ns} ({:.1}%, {:.1} ns/call) insufficient_material calls={im_c} ns={im_ns} ({:.1}%, {:.1} ns/call)",
            pct(rep_ns),
            if rep_c > 0 { rep_ns as f64 / rep_c as f64 } else { 0.0 },
            pct(im_ns),
            if im_c > 0 { im_ns as f64 / im_c as f64 } else { 0.0 },
        );
        flawless::out_line!(
            "prof: core: tt_probe ns={tt_probe_ns} ({:.1}%) tt_store ns={tt_store_ns} ({:.1}%) movegen calls={mg_c} ns={mg_ns} ({:.1}%, {:.0} ns/call) ordering calls={ord_c} ns={ord_ns} ({:.1}%, {:.0} ns/call)",
            pct(tt_probe_ns),
            pct(tt_store_ns),
            pct(mg_ns),
            if mg_c > 0 { mg_ns as f64 / mg_c as f64 } else { 0.0 },
            pct(ord_ns),
            if ord_c > 0 { ord_ns as f64 / ord_c as f64 } else { 0.0 },
        );
        let mob_ns = EVAL_MOBILITY_NS.load(Ordering::Relaxed);
        let ka_ns = EVAL_KINGATTACK_NS.load(Ordering::Relaxed);
        let mat_ns = EVAL_MATERIAL_NS.load(Ordering::Relaxed);
        let pawn_ns = EVAL_PAWN_NS.load(Ordering::Relaxed);
        let pos_ns = EVAL_POS_NS.load(Ordering::Relaxed);
        let see_ns = SEE_NS.load(Ordering::Relaxed);
        let kpk_ns = EVAL_KPK_NS.load(Ordering::Relaxed);
        let phase_ns = EVAL_PHASE_NS.load(Ordering::Relaxed);
        let fort_ns = EVAL_FORT_NS.load(Ordering::Relaxed);
        let other_ns = eval_ns
            .saturating_sub(mob_ns)
            .saturating_sub(ka_ns)
            .saturating_sub(mat_ns)
            .saturating_sub(pawn_ns)
            .saturating_sub(pos_ns)
            .saturating_sub(kpk_ns)
            .saturating_sub(phase_ns)
            .saturating_sub(fort_ns);
        flawless::out_line!(
            "prof: eval_split: mobility={mob_ns} ({:.1}%; search path includes king-attack unit accumulation) king_attack={ka_ns} ({:.1}%; search path = final pricing only) material={mat_ns} ({:.1}%) pawn={pawn_ns} ({:.1}%) pos={pos_ns} ({:.1}%) see={see_ns} ({:.1}%) kpk={kpk_ns} ({:.1}%) phase={phase_ns} ({:.1}%) fort={fort_ns} ({:.1}%) other={other_ns} ({:.1}%) [of eval_ns={eval_ns}]",
            pct(mob_ns),
            pct(ka_ns),
            pct(mat_ns),
            pct(pawn_ns),
            pct(pos_ns),
            pct(see_ns),
            pct(kpk_ns),
            pct(phase_ns),
            pct(fort_ns),
            pct(other_ns),
        );
    }
    flawless::prof::report(
        &total,
        BENCH_POSITIONS.len(),
        depth,
        total_nodes,
        (total_nodes as f64 / dt.max(1e-9)) as u64,
        dt,
    );
}

/// Diagnostics for the KPK table initialization policy (see `src/kpk.rs`).
///
/// * (no args) — initialize, then report the resulting state (`ready` /
///   `disabled`).
/// * `--probe-only` — probe a legal KPK position WITHOUT initializing, then
///   report the state. A correct engine answers `not-initialized`: probing
///   must never build the table.
/// * `--cold-go` / `--warm-go` — run a small fixed-depth search over legal KPK
///   positions (the evaluation overlay reads the table during search) without /
///   with initializing first, then report the state and elapsed milliseconds.
///   A correct engine answers `not-initialized` for `--cold-go` and `ready`
///   for `--warm-go`: a search node must never build the table. The pair of
///   timings shows the (absent) cold/warm `go movetime 1` overrun.
fn cmd_kpk_init_status(args: &[String]) {
    use std::sync::atomic::AtomicBool;
    use std::sync::{Arc, Mutex};

    const KPK_FENS: &[&str] = &[
        "8/4P3/8/8/7k/8/8/K7 w - - 0 1",
        "8/8/8/8/K7/8/3P4/2k5 w - - 0 1",
    ];
    let mode = args.first().map(|s| s.as_str()).unwrap_or("");
    match mode {
        "" => flawless::kpk::warm_up(),
        "--probe-only" => {
            let pos = Position::from_fen(KPK_FENS[0]).expect("known-legal KPK fen");
            let _ = flawless::kpk::probe(&pos);
        }
        "--cold-go" | "--warm-go" => {
            if mode == "--warm-go" {
                flawless::kpk::warm_up();
            }
            flawless::attack::init_attacks();
            let t = Instant::now();
            for fen in KPK_FENS {
                let mut pos = Position::from_fen(fen).expect("known-legal KPK fen");
                let stop = Arc::new(AtomicBool::new(false));
                let limits = Arc::new(Mutex::new(flawless::search::SearchLimits {
                    max_depth: 4,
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
                let tt = flawless::tt::TranspositionTable::new(4);
                let result = flawless::search::Searcher::new(
                    &tt,
                    &stop,
                    limits,
                    &mut flawless::history::Histories::new(),
                )
                .search_root(&mut pos, None, 1, &mut |_| {});
                flawless::out_line!("kpk-go move={}", result.best_move.to_uci());
            }
            flawless::out_line!("kpk-go elapsed_ms={}", t.elapsed().as_millis());
        }
        other => {
            flawless::err_line!("kpk-init-status: unknown mode {other}");
            std::process::exit(2);
        }
    }
    flawless::out_line!("kpk-init: {}", flawless::kpk::init_state());
}

fn cmd_moves(_args: &[String]) {
    use std::io::Write;
    let stdout = std::io::stdout();
    let mut out = stdout.lock();
    flawless::attack::init_attacks();
    for_each_stdin_line(|line| {
        let Some(line) = line else {
            let _ = writeln!(out, "error input line is not valid UTF-8 or too long");
            return;
        };
        let fen = line.trim();
        if fen.is_empty() || fen.starts_with('#') {
            return;
        }
        match Position::from_fen(fen) {
            Ok(mut pos) => {
                let moves = movegen::generate_legal(&mut pos);
                let mut list: Vec<String> = moves.iter().map(|m| m.to_uci()).collect();
                list.sort();
                let _ = writeln!(out, "ok {} {}", moves.len(), list.join(" "));
            }
            Err(e) => {
                let _ = writeln!(out, "error {e}");
            }
        }
    });
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum PgnFormat {
    Text,
    Json,
    Uci,
}

fn parse_pgn_args(args: &[String]) -> Result<(PgnFormat, &str), String> {
    let mut format = PgnFormat::Text;
    let mut format_seen = false;
    let mut path: Option<&str> = None;
    let mut i = 0;
    while i < args.len() {
        let arg = args[i].as_str();
        let specified_format = if arg == "--format" {
            i += 1;
            let value = args
                .get(i)
                .ok_or_else(|| "pgn: --format needs text, json, or uci".to_string())?
                .as_str();
            i += 1;
            Some(value)
        } else if let Some(value) = arg.strip_prefix("--format=") {
            i += 1;
            Some(value)
        } else {
            None
        };
        if let Some(value) = specified_format {
            if format_seen {
                return Err("pgn: --format may be specified only once".to_string());
            }
            format = match value {
                "text" => PgnFormat::Text,
                "json" => PgnFormat::Json,
                "uci" => PgnFormat::Uci,
                _ => return Err(format!("pgn: unsupported output format {value:?}")),
            };
            format_seen = true;
            continue;
        }
        if arg == "-h" || arg == "--help" {
            return Err("pgn: use `flawless pgn --help` without an input file".to_string());
        }
        if arg.starts_with("--") && arg != "-" {
            return Err(format!("pgn: unknown option {arg:?}"));
        }
        if path.replace(arg).is_some() {
            return Err("pgn: exactly one input file is required".to_string());
        }
        i += 1;
    }
    let path = path.ok_or_else(|| "pgn: missing input file (use `-` for stdin)".to_string())?;
    Ok((format, path))
}

/// Append a valid JSON string without a serialization dependency in the shipped crate.
fn push_json_string(out: &mut String, value: &str) {
    use std::fmt::Write as _;

    out.push('"');
    for ch in value.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\u{08}' => out.push_str("\\b"),
            '\u{0c}' => out.push_str("\\f"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c <= '\u{1f}' => {
                write!(out, "\\u{:04x}", c as u32).expect("writing to String cannot fail");
            }
            c => out.push(c),
        }
    }
    out.push('"');
}

fn pgn_position_command(
    game: &flawless::pgn::PgnGame,
    uci_moves: &[String],
) -> Result<String, String> {
    let mut command = match game.header("FEN") {
        Some(fen) => format!("position fen {fen}"),
        None => "position startpos".to_string(),
    };
    if !uci_moves.is_empty() {
        command.push_str(" moves");
        for mv in uci_moves {
            command.push(' ');
            command.push_str(mv);
        }
    }
    if command.len() > flawless::uci::MAX_INPUT_LINE_BYTES {
        return Err(format!(
            "position command is {} bytes; UCI input limit is {} bytes",
            command.len(),
            flawless::uci::MAX_INPUT_LINE_BYTES
        ));
    }
    Ok(command)
}

#[cfg(test)]
mod pgn_position_command_tests {
    use super::pgn_position_command;
    use flawless::pgn::PgnGame;

    fn moves_for_command_len(target_len: usize) -> Vec<String> {
        let payload_len = target_len - "position startpos moves".len();
        let promotion_moves = (0..=payload_len / 6)
            .find(|&count| (payload_len - count * 6) % 5 == 0)
            .expect("the selected command length has a 4/5-byte token decomposition");
        let ordinary_moves = (payload_len - promotion_moves * 6) / 5;
        let mut moves = vec!["e2e4".to_string(); ordinary_moves];
        moves.extend(vec!["a7a8q".to_string(); promotion_moves]);
        moves
    }

    #[test]
    fn maximum_position_command_round_trips_with_crlf_framing() {
        let game = PgnGame {
            headers: Vec::new(),
            moves: Vec::new(),
            result: None,
        };
        let uci_moves = moves_for_command_len(flawless::uci::MAX_INPUT_LINE_BYTES);
        let command = pgn_position_command(&game, &uci_moves)
            .expect("a command at the input payload limit is exportable");
        assert_eq!(command.len(), flawless::uci::MAX_INPUT_LINE_BYTES);

        let wire = format!("{command}\r\n");
        let mut input = std::io::Cursor::new(wire.into_bytes());
        let mut buf = Vec::new();
        assert!(matches!(
            flawless::uci::read_bounded_line(
                &mut input,
                &mut buf,
                flawless::uci::MAX_INPUT_LINE_BYTES
            ),
            Ok(flawless::uci::LineRead::Line)
        ));
        assert_eq!(buf, command.as_bytes());
    }
}

fn pgn_json_record(
    index: usize,
    game: &flawless::pgn::PgnGame,
    uci_moves: &[String],
    position_command: &str,
    final_fen: &str,
) -> String {
    let mut out = String::new();
    out.push_str("{\"schema_version\":1,\"game\":");
    out.push_str(&index.to_string());
    out.push_str(",\"headers\":[");
    for (i, (name, value)) in game.headers.iter().enumerate() {
        if i != 0 {
            out.push(',');
        }
        out.push_str("{\"name\":");
        push_json_string(&mut out, name);
        out.push_str(",\"value\":");
        push_json_string(&mut out, value);
        out.push('}');
    }
    out.push_str("],\"result\":");
    if let Some(result) = &game.result {
        push_json_string(&mut out, result);
    } else {
        out.push_str("null");
    }
    out.push_str(",\"moves_san\":[");
    for (i, mv) in game.moves.iter().enumerate() {
        if i != 0 {
            out.push(',');
        }
        push_json_string(&mut out, mv);
    }
    out.push_str("],\"moves_uci\":[");
    for (i, mv) in uci_moves.iter().enumerate() {
        if i != 0 {
            out.push(',');
        }
        push_json_string(&mut out, mv);
    }
    out.push_str("],\"position_command\":");
    push_json_string(&mut out, position_command);
    out.push_str(",\"final_fen\":");
    push_json_string(&mut out, final_fen);
    out.push('}');
    out
}

/// Parse a PGN file (or `-` for stdin). `--format json` writes one JSON object per game;
/// `--format uci` writes a directly reusable UCI `position` command per game.
fn cmd_pgn(args: &[String]) {
    use std::io::Read as _;
    if args.len() == 1 && (args[0] == "--help" || args[0] == "-h") {
        flawless::out_line!("usage: pgn [--format text|json|uci] <file|->");
        return;
    }
    let (format, path) = match parse_pgn_args(args) {
        Ok(parsed) => parsed,
        Err(e) => {
            flawless::err_line!("error: {e}");
            flawless::err_line!("usage: pgn [--format text|json|uci] <file|->");
            std::process::exit(2);
        }
    };
    flawless::attack::init_attacks();
    let text = if path == "-" {
        let mut s = String::new();
        if std::io::stdin().read_to_string(&mut s).is_err() {
            flawless::err_line!("error: cannot read stdin");
            std::process::exit(1);
        }
        s
    } else {
        match std::fs::read_to_string(path) {
            Ok(t) => t,
            Err(e) => {
                flawless::err_line!("error: cannot read {path}: {e}");
                std::process::exit(1);
            }
        }
    };
    let games = match flawless::pgn::parse_games(&text) {
        Ok(g) => g,
        Err(e) => {
            flawless::err_line!("error: {e}");
            std::process::exit(1);
        }
    };
    let mut failed = false;
    for (i, game) in games.iter().enumerate() {
        match format {
            PgnFormat::Text => {
                // Number the SAN from a FEN start when available. If it is malformed, preserve
                // the existing partial text output; replay below reports the actual error.
                let start = flawless::pgn::start_position(game);
                let mut side = start
                    .as_ref()
                    .map_or(flawless::types::WHITE, |pos| pos.side);
                let mut fullmove = start.as_ref().map_or(1, |pos| pos.fullmove);
                flawless::out_line!("game {}", i + 1);
                for (name, value) in &game.headers {
                    flawless::out_line!("[{name} \"{value}\"]");
                }
                if let Some(result) = &game.result {
                    flawless::out_line!("result: {result}");
                }
                let mut line = String::from("moves:");
                for (i, mv) in game.moves.iter().enumerate() {
                    if side == flawless::types::WHITE {
                        line.push_str(&format!(" {fullmove}."));
                    } else if i == 0 {
                        // A PGN starting from a Black-to-move FEN needs its initial move marker.
                        line.push_str(&format!(" {fullmove}..."));
                    }
                    line.push(' ');
                    line.push_str(mv);
                    if side == flawless::types::BLACK {
                        fullmove = fullmove.saturating_add(1);
                    }
                    side = 1 - side;
                }
                flawless::out_line!("{line}");
                match flawless::pgn::replay(game) {
                    Ok(pos) => flawless::out_line!("final: {}", pos.to_fen()),
                    Err(e) => {
                        flawless::err_line!("error: {e}");
                        failed = true;
                    }
                }
            }
            PgnFormat::Uci | PgnFormat::Json => match flawless::pgn::replay_with_uci(game) {
                Ok((pos, uci_moves)) => {
                    let position = match pgn_position_command(game, &uci_moves) {
                        Ok(position) => position,
                        Err(e) => {
                            flawless::err_line!("game {}: {e}", i + 1);
                            failed = true;
                            continue;
                        }
                    };
                    if format == PgnFormat::Uci {
                        flawless::out_line!("{position}");
                    } else {
                        flawless::out_line!(
                            "{}",
                            pgn_json_record(i + 1, game, &uci_moves, &position, &pos.to_fen())
                        );
                    }
                }
                Err(e) => {
                    flawless::err_line!("game {}: {e}", i + 1);
                    failed = true;
                }
            },
        }
    }
    if failed {
        std::process::exit(1);
    }
}

/// Print the Zobrist hash of the given FEN (or stdin FENs, one per line).
fn cmd_hash(args: &[String]) {
    use std::io::Write;
    flawless::attack::init_attacks();
    let stdout = std::io::stdout();
    let mut out = stdout.lock();
    if let Some(fen) = args.first() {
        match Position::from_fen(fen) {
            Ok(pos) => flawless::out_line!("{:016x}", pos.hash),
            Err(e) => {
                flawless::err_line!("error: {e}");
                std::process::exit(1);
            }
        }
        return;
    }
    for_each_stdin_line(|line| {
        let Some(line) = line else {
            let _ = writeln!(out, "error input line is not valid UTF-8 or too long");
            return;
        };
        let fen = line.trim();
        if fen.is_empty() {
            return;
        }
        match Position::from_fen(fen) {
            Ok(pos) => {
                let _ = writeln!(out, "{:016x} {fen}", pos.hash);
            }
            Err(_) => {
                let _ = writeln!(out, "error {fen}");
            }
        }
    });
}

/// Batch feature dump for the Texel tuner (`scripts/texel_fit.py`). Reads one FEN per stdin
/// line and writes one line per position:
///
///   `phase fortress tempo_stm total_stm mg0 eg0 mg1 eg1 ... mg11 eg11`
///
/// `mg*`/`eg*` are per-term values in [`flawless::eval::TERM_NAMES`] order, White minus Black,
/// before phase interpolation. `fortress` is 1 when the fortress clamp applies. `total_stm` is
/// the engine's own side-to-move score, so the tuner can check its reconstruction exactly.
/// Module terms are reported only when enabled (`FLAWLESS_MODULES`), matching the engine.
fn cmd_features() {
    // Pure HCE breakdown/term rows: the KPK overlay is never consulted here, so
    // no table warm-up happens in this command (review 2026-12-04).
    use std::io::BufRead;
    flawless::attack::init_attacks();
    let stdin = std::io::stdin();
    for line in stdin.lock().lines() {
        let Ok(fen) = line else { break };
        let fen = fen.trim();
        if fen.is_empty() {
            continue;
        }
        let pos = match Position::from_fen(fen) {
            Ok(p) => p,
            Err(e) => {
                flawless::err_line!("error: {e}: {fen}");
                std::process::exit(1);
            }
        };
        let b = flawless::eval::breakdown(&pos);
        let terms = flawless::eval::term_vector(&pos);
        let fortress = flawless::eval::fortress_recognized(&pos) as i32;
        let mut row = format!("{} {} {} {}", b.phase, fortress, b.tempo, b.total);
        for (mg, eg) in terms {
            row.push_str(&format!(" {mg} {eg}"));
        }
        flawless::out_line!("{row}");
    }
}

fn cmd_eval(args: &[String]) {
    // Pure HCE breakdown: the KPK overlay is never consulted here, so no table
    // warm-up happens in this command (review 2026-12-04).
    let fen = args.first().map(|s| s.as_str());
    let pos = match fen {
        Some(f) => Position::from_fen(f).unwrap_or_else(|e| {
            flawless::err_line!("error: {e}");
            std::process::exit(1);
        }),
        None => Position::startpos(),
    };
    flawless::attack::init_attacks();
    let mut eval = ClassicalEvaluator::frozen();
    let b = eval.breakdown(&pos);
    flawless::out_line!("total      {:>6} cp", b.total);
    flawless::out_line!("material   {:>6}", b.material);
    flawless::out_line!("pst        {:>6}", b.pst);
    flawless::out_line!("mobility   {:>6}", b.mobility);
    flawless::out_line!("pawns      {:>6}", b.pawns);
    flawless::out_line!("king_safety{:>6}", b.king_safety);
    flawless::out_line!("king_danger{:>6}", b.king_danger);
    flawless::out_line!("king_attack{:>6}", b.king_attack);
    flawless::out_line!("bishop_pair{:>6}", b.bishop_pair);
    flawless::out_line!("rook_file  {:>6}", b.rook_file);
    flawless::out_line!("space      {:>6}", b.space);
    flawless::out_line!("outpost    {:>6}", b.outpost);
    flawless::out_line!("tempo      {:>6}", b.tempo);
    flawless::out_line!("mg         {:>6}", b.mg);
    flawless::out_line!("eg         {:>6}", b.eg);
    flawless::out_line!("phase      {:>6}", b.phase);
}

/// `selfcheck`: an end-to-end, dependency-free audit of the invariants this repository has
/// broken at least once.
///
/// The suite it mirrors is `tests/correctness.rs`, which needs the Rust test harness, a fixture
/// file and (for the fixture's provenance) python-chess. This command re-derives the same verdicts
/// from data compiled into the binary, so a released artifact can be audited on its own — e.g. on
/// a machine where the toolchain is not installed, or from the Windows artifact a GUI user
/// downloaded.
///
/// Three independent sections, each with its own pass/fail:
///
/// 1. **Eval colour symmetry.** For every position/mirror pair, the static evaluation of the
///    mirror must equal the evaluation of the original. The mirror swaps colours, flips ranks and
///    hands the move to the other side, so the side-relative score is invariant. A term that is
///    computed from absolute squares (this is how the ordering key once diverged, S-14) shows up
///    here as a non-zero difference. The pairs are the same fixture `tests/correctness.rs` uses.
/// 2. **Perft gates.** Fixed node counts for the standard positions. These are the numbers cited
///    everywhere in the repository's history, so a movegen change that alters the legal-move tree
///    fails here.
/// 3. **Movegen/legality agreement.** For every position, `generate_legal` must equal the list
///    produced by filtering `generate_pseudo_legal` with a full make-move/unmake-move king test.
///    That is the slow reference implementation the fast `keeps_legal` path replaced, so this is
///    the differential check that the fast path is exact.
///
/// Exit code 0 when every section passes, 1 otherwise, with a `::error::`-style line per failure
/// so CI logs stay greppable.
fn cmd_selfcheck() {
    flawless::attack::init_attacks();
    let mut failures = 0usize;

    // ---- 1. eval colour symmetry -----------------------------------------------------------------
    // Every non-comment, non-blank fixture row MUST be a `fen<TAB>mirror` pair and MUST parse. A
    // row that is silently dropped would let the command print PASS without completing the audit
    // it promises, so a malformed or unparsable row is a failure rather than a skip. (The mirror
    // branch below reported its own parse errors already; this covers the original FEN and the
    // shape of the row.)
    let pairs: Vec<(&str, &str)> = include_str!("../tests/data/eval_symmetry_fens.tsv")
        .lines()
        .filter(|l| !l.starts_with('#') && !l.trim().is_empty())
        .filter_map(|line| match line.split_once('\t') {
            Some(pair) => Some(pair),
            None => {
                flawless::err_line!(
                    "::error::selfcheck: fixture row is not fen<TAB>mirror: {line}"
                );
                failures += 1;
                None
            }
        })
        .collect();
    let mut sym_checked = 0usize;
    for (fen, mirror) in &pairs {
        let Ok(a) = Position::from_fen(fen.trim()) else {
            flawless::err_line!("::error::selfcheck: fixture FEN does not parse: {fen}");
            failures += 1;
            continue;
        };
        let Ok(b) = Position::from_fen(mirror.trim()) else {
            flawless::err_line!("::error::selfcheck: mirror fixture does not parse: {mirror}");
            failures += 1;
            continue;
        };
        let (ea, eb) = (flawless::eval::breakdown(&a), flawless::eval::breakdown(&b));
        if ea.total != eb.total {
            flawless::err_line!(
                "::error::selfcheck: eval asymmetry {fen} -> {} vs mirror -> {}",
                ea.total,
                eb.total
            );
            failures += 1;
        }
        sym_checked += 1;
    }
    if sym_checked == 0 {
        flawless::err_line!("::error::selfcheck: no symmetry pairs were checked");
        failures += 1;
    } else {
        flawless::out_line!("selfcheck: eval symmetry OK on {sym_checked} mirror pairs");
    }

    // ---- 2. perft gates -------------------------------------------------------------------------
    // (FEN, depth, expected nodes). The expected values are the classical perft references; they
    // are listed literally so this command is a gate, not a self-fulfilling comparison.
    const PERFT_GATES: [(&str, u32, u64); 4] = [
        (
            "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
            5,
            4_865_609,
        ),
        (
            "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
            4,
            4_085_603,
        ),
        ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 5, 674_624),
        (
            "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
            4,
            422_333,
        ),
    ];
    for (fen, depth, expected) in PERFT_GATES {
        let mut pos = Position::from_fen(fen).expect("perft gate FEN must parse");
        let got = movegen::perft(&mut pos, depth);
        if got == expected {
            flawless::out_line!("selfcheck: perft({depth}) OK = {got}");
        } else {
            flawless::err_line!(
                "::error::selfcheck: perft({depth}) = {got}, expected {expected} ({fen})"
            );
            failures += 1;
        }
    }

    // ---- 3. fast legality path vs the slow reference ----------------------------------------------
    // The reference applies every pseudo-legal move and asks whether the mover's own king is
    // attacked afterwards with the opponent to move. `generate_legal` answers the same question
    // through `keeps_legal`, which skips the make/unmake whenever it can prove legality
    // statically. Any disagreement is either a missed legal move (a bug that silently shortens
    // the move list) or an illegal move (a bug that corrupts the tree).
    let mut differentials = 0usize;
    for (fen, _mirror) in &pairs {
        // A row that section 1 already rejected cannot be audited here either; section 1 has
        // counted the failure, so this skip does not hide anything.
        let Some(mut pos) = Position::from_fen(fen.trim()).ok() else {
            continue;
        };
        let fast = movegen::generate_legal(&mut pos).moves().to_vec();
        let mut slow: Vec<flawless::types::Move> = Vec::new();
        let pseudo = movegen::generate_pseudo_legal(&pos);
        let mut i = 0;
        while i < pseudo.len() {
            let m = pseudo.move_at(i);
            i += 1;
            let undo = pos.make_move(m);
            let safe = !pos.is_attacked(pos.king_sq(1 - pos.side), pos.side);
            pos.unmake_move(m, &undo);
            if safe {
                slow.push(m);
            }
        }
        // Order-insensitive comparison: the fast path compacts in place and the reference pushes
        // in generation order, so compare as multisets rather than as sequences.
        let mut a = fast;
        let mut b = slow;
        a.sort_by_key(|m| (m.from, m.to, m.promo));
        b.sort_by_key(|m| (m.from, m.to, m.promo));
        if a != b {
            flawless::err_line!(
                "::error::selfcheck: legality differential mismatch ({fen}): fast {} vs slow {}",
                a.len(),
                b.len()
            );
            failures += 1;
        }
        differentials += 1;
    }
    flawless::out_line!("selfcheck: legality differential OK on {differentials} positions");

    if failures == 0 {
        flawless::out_line!("selfcheck: PASS");
    } else {
        flawless::err_line!("selfcheck: FAIL ({failures} failure(s))");
        std::process::exit(1);
    }
}

fn cmd_bench_eval() {
    // Evaluate with the exact KPK overlay available (the pre-init-policy lazy build
    // made it available on first use); keeps CLI output identical to historical runs.
    flawless::kpk::warm_up();
    flawless::attack::init_attacks();
    let fens = [
        "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
        "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
        "r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
    ];
    let mut eval = ClassicalEvaluator::frozen();
    for fen in fens {
        let pos = Position::from_fen(fen).unwrap();
        let t = Instant::now();
        let mut acc = 0i32;
        let n = 1000;
        for _ in 0..n {
            acc = acc.saturating_add(eval.evaluate(&pos));
        }
        flawless::out_line!(
            "{:>6} cp  avg over {} evals in {:.3}s ({} ns/eval, checksum {})",
            acc / n,
            n,
            t.elapsed().as_secs_f64(),
            t.elapsed().as_nanos() / n as u128,
            acc
        );
    }
}

#[cfg(test)]
mod metadata_tests {
    /// Read one `rustc -vV` field. Panics when `rustc -vV` cannot be produced:
    /// this test must never pass vacuously (the compile-time probe already fell
    /// back to `unknown` if the build could not run it).
    fn rustc_vv_field(key: &str) -> Option<String> {
        let out = std::process::Command::new("rustc")
            .arg("-vV")
            .output()
            .expect("rustc -vV must run in the test environment");
        assert!(out.status.success(), "rustc -vV must exit cleanly");
        let text = String::from_utf8_lossy(&out.stdout).into_owned();
        text.lines()
            .find_map(|l| l.strip_prefix(key).map(|r| r.trim().to_string()))
    }

    /// Review 2026-12-05: `FLAWLESS_RUSTC` must separate two compilers with the
    /// same release but different `commit-hash:` values — one source SHA built
    /// by two compilers is two experiments (see cmd_bench), so the recorded
    /// metadata keeps the compiler build, not just the release number.
    #[test]
    fn bench_compiler_metadata_records_release_and_commit_hash() {
        let recorded: &str = env!("FLAWLESS_RUSTC");
        let release = rustc_vv_field("release: ").expect("rustc -vV reports a release");
        assert!(
            recorded.starts_with(&release),
            "FLAWLESS_RUSTC {recorded:?} must start with the rustc release {release:?}"
        );
        let hash = rustc_vv_field("commit-hash: ").expect("rustc -vV reports a commit-hash");
        if hash != "unknown" {
            assert!(
                recorded.contains(&hash),
                "FLAWLESS_RUSTC {recorded:?} must contain the compiler commit {hash:?} \
                 so one release with two compilers stays separable"
            );
        }
    }
}
