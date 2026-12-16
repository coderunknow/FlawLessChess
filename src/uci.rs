//! UCI (Universal Chess Interface) protocol implementation — hand-rolled, no dependencies.
//!
//! Implemented commands: uci, isready, ucinewgame, position, go (depth/nodes/mate/movetime/
//! wtime..btime, winc/binc, movestogo, searchmoves, perft, infinite, ponder), stop, ponderhit,
//! quit, register, setoption (Hash, Threads, MultiPV, OwnBook, Move Overhead, Book File,
//! Clear Hash, Ponder, Skill Level, UCI_LimitStrength, UCI_Elo, UCI_ShowWDL, Debug Log File), debug.
//!
//! Search runs on a worker thread; `go` returns immediately. `bestmove` is printed exactly
//! once per `go`. `stop` / `ponderhit` act on the running search through shared, cheap
//! primitives (`AtomicBool` + `Arc<Mutex<SearchLimits>>`). The one exception is the standalone
//! `go perft <depth>` diagnostic: it runs synchronously on the protocol thread under a visit
//! cap (so it cannot monopolize the loop) and answers with `bestmove 0000`.

use crate::eval::{MATE_BOUND, MATE_SCORE};
use crate::movegen::generate_legal;
use crate::position::Position;
use crate::search::{SearchLimits, SearchProgress, SearchResult, Searcher};
use crate::tt::TranspositionTable;
use crate::types::Move;
use std::io::{BufRead, Write};
use std::sync::mpsc::{channel, Receiver};
use std::sync::{
    atomic::{AtomicBool, Ordering},
    Arc, Mutex,
};
use std::thread;
use std::time::Instant;

const WHITE: usize = crate::types::WHITE;
const ENGINE_NAME: &str = "Flawless";

/// `Debug Log File` sink (UCI option): when open, every protocol line is mirrored here —
/// stdout traffic via [`crate::out_line!`] as `<< …`, accepted input as `>> …` (direction
/// prefixes keep the two streams distinguishable; the stdout stream itself is unchanged).
/// A process-global sink is required because the search worker prints from its own thread.
/// Lock poisoning cannot occur (no panics while holding the lock), but the guard is taken
/// poison-ignoring anyway so a broken log file can never break the protocol. Write errors
/// are ignored: a full disk must not stall or kill a search.
static DEBUG_LOG: Mutex<Option<std::fs::File>> = Mutex::new(None);

fn debug_log_lock() -> std::sync::MutexGuard<'static, Option<std::fs::File>> {
    DEBUG_LOG.lock().unwrap_or_else(|e| e.into_inner())
}

/// Mirror one sent (engine → GUI) line to the debug log, if open.
pub fn debug_log_sent(line: &str) {
    let mut guard = debug_log_lock();
    if let Some(f) = guard.as_mut() {
        let _ = writeln!(f, "<< {line}");
        let _ = f.flush();
    }
}

/// Mirror one received (GUI → engine) line to the debug log, if open.
pub fn debug_log_received(line: &str) {
    let mut guard = debug_log_lock();
    if let Some(f) = guard.as_mut() {
        let _ = writeln!(f, ">> {line}");
        let _ = f.flush();
    }
}

/// Open (create/truncate) the debug log at `path`. On failure the previous log — if any —
/// stays active: a bad path must not silently discard an already-running log.
pub fn debug_log_set(path: &str) -> Result<(), String> {
    let f = std::fs::File::create(path).map_err(|e| format!("open {path:?}: {e}"))?;
    *debug_log_lock() = Some(f);
    Ok(())
}

/// Close the debug log (empty `Debug Log File` value).
pub fn debug_log_clear() {
    *debug_log_lock() = None;
}
/// Largest Hash the engine accepts. `TranspositionTable` caps its size at 2^27 eight-byte entries
/// (1 GiB), so larger requests would silently allocate 1 GiB; they are rejected instead.
pub const MAX_HASH_MB: usize = 1024;
/// Maximum supported SMP worker count (one primary plus up to 63 Lazy SMP helpers).
pub const MAX_THREADS: usize = 64;
/// `go perft` accepts depths 0..=64 (the same ceiling the search clamps `go depth` to); a
/// larger request is a malformed diagnostic, not a search bound.
const MAX_UCI_PERFT_DEPTH: u32 = 64;
/// Visit cap for `go perft`: the protocol thread runs the divide synchronously, so an
/// unusually branching FEN must not hold the loop for minutes. Interior visits cost a
/// generate + make/unmake (measured 2.9 M/s on the reference sandbox, faster on desktop
/// hardware), so 64 M bounds the worst-case block to ~22 s here and ~7–10 s on a typical
/// machine while still completing every practical divide (startpos `perft 6` = 5.1 M visits,
/// Kiwipete `perft 5` = 4.2 M). Deeper exact divides remain available through the uncapped
/// CLI `flawless divide`. On exhaustion the output is explicitly marked `status=visit-limit`
/// and every count is a lower bound.
const MAX_UCI_PERFT_VISITS: u64 = 64_000_000;

/// Full-strength skill level (no weakening, zero behaviour change vs. the pre-feature engine).
pub const SKILL_FULL_LEVEL: u32 = 20;
/// `UCI_Elo` bounds. The range is the GUI-conventional one; the mapping to skill is an
/// approximate internal interpolation for handicap play — NOT a calibrated rating claim.
pub const UCI_ELO_MIN: u32 = 1320;
pub const UCI_ELO_MAX: u32 = 2850;
pub const UCI_ELO_DEFAULT: u32 = 1500;
/// Maximum configurable reserve for GUI/network move overhead.
pub const MAX_MOVE_OVERHEAD_MS: u64 = 5_000;

/// Map a requested `UCI_Elo` to a skill level: linear interpolation over
/// [`UCI_ELO_MIN`]..=[`]UCI_ELO_MAX`] onto 0..=[`SKILL_FULL_LEVEL`], rounded to nearest.
/// This is a coarse handicap knob — the engine's actual strength at each level is whatever
/// it is; the mapping only makes GUI strength sliders behave monotonically.
pub fn elo_to_skill(elo: u32) -> u32 {
    let e = elo.clamp(UCI_ELO_MIN, UCI_ELO_MAX);
    let span = (UCI_ELO_MAX - UCI_ELO_MIN) as u64;
    let level = (u64::from(e - UCI_ELO_MIN) * u64::from(SKILL_FULL_LEVEL) + span / 2) / span;
    level.min(u64::from(SKILL_FULL_LEVEL)) as u32
}

/// Clock values parsed for one `go`, including the option value used to derive its budget.
/// Keeping the overhead snapshot prevents a later `setoption` from changing a ponder search
/// between `go ponder` and `ponderhit` or from subtracting the reserve twice.
#[derive(Clone, Copy, Debug)]
struct ClockSnapshot {
    wtime: u64,
    btime: u64,
    winc: u64,
    binc: u64,
    movestogo: Option<u64>,
    move_overhead_ms: u64,
}

impl Default for UciEngine {
    fn default() -> Self {
        Self::new()
    }
}

pub struct UciEngine {
    pos: Position,
    /// Set when the last `position` command was rejected (R-07). While set, `go` answers
    /// `bestmove 0000` instead of searching a silently truncated position.
    position_invalid: bool,
    tt: Option<TranspositionTable>,
    /// Evaluator generation for search-state invalidation (review 2026-12-05):
    /// 0 while this engine has not completed its one-time initialization (the
    /// KPK table warm-up at the first `isready`), 1 afterwards. TT bounds
    /// produced under an older generation were evaluated without the KPK
    /// overlay and must not leak past initialization (review 2026-12-04): they
    /// are dropped whenever the table changes hands — cleared here when the
    /// table is engine-owned at the first `isready`, or at worker re-homing via
    /// the generation the worker was spawned with (so a running or
    /// finished-but-uncollected worker cannot smuggle cold bounds in).
    /// Warm-generation state is always preserved.
    eval_gen: u64,
    /// Butterfly/continuation/capture histories (see `crate::history`). Persist across `go`
    /// commands within a game so the ordering heuristics learn across moves; aged (halved) at
    /// each new search and reset on `ucinewgame`. Handed to the search thread and returned
    /// with the TT.
    histories: Option<crate::history::Histories>,
    hash_mb: usize,
    threads: usize,
    multi_pv: usize,
    /// Opening book enable flag (UCI option `OwnBook`, default on). `Book` remains a
    /// compatibility alias for existing scripts; both names control this same state.
    book_enabled: bool,
    /// GUI/network time reserved outside the search budget. Snapshotted per `go`; fixed
    /// `movetime` requests remain exact and are not reduced by this option.
    move_overhead_ms: u64,
    /// Compiled opening book (see `crate::book`). Cheap to build; consulted only at the root of
    /// non-fixed searches.
    book: crate::book::Book,
    worker: Option<WorkerHandle>,
    /// Answer owed for a search that could not start (the OS refused the thread) and that the
    /// protocol holds until `stop` (`go infinite`, `go ponder`, bare `go`). Printed by
    /// `stop_and_join`, so `stop`, `quit`, EOF, and the next `go` all deliver it exactly once.
    pending_answer: Option<Option<Move>>,
    /// True when the held answer is for a `go ponder` that is finite after `ponderhit` (a clock,
    /// movetime, depth or node limit was given). Such an answer is due at `ponderhit`, not at `stop`.
    pending_due_on_hit: bool,
    last_clocks: Option<ClockSnapshot>,
    /// Banked think-time savings for the engine's own clock (ms), accrued across moves by
    /// [`UciEngine::accrue_time_bank`]. A critical position may draw on it through
    /// `SearchLimits::bank_ms` (RC3: the 2026-12-06 games overspent calm moves and then
    /// starved the game-deciding move; the bank spends calm-move savings where they matter
    /// and can never overspend the planned budget).
    time_bank_ms: u64,
    /// Start instant + planned soft budget of our-clock move in flight, for the bank accrual
    /// when its result arrives (charged to the search's end stamp, never to collection).
    /// Only set for clock moves we pay for (not `movetime`,
    /// not `ponder`); a `ponderhit` move is set at the hit (F-24: pondering was theirs).
    bank_move: Option<(std::time::Instant, u64)>,
    stderr_log: bool,
    /// `UCI_ShowWDL`: append `wdl <win> <draw> <loss>` (per mille, `crate::wdl` display model)
    /// to every `info` line carrying a score. Off by default (standard UCI output unchanged).
    show_wdl: bool,
    /// `Skill Level` (0..=20). 20 (default) is full strength and changes nothing; below 20 the
    /// engine plays weakened, handicapped moves (see [`crate::search::skill_pick`]).
    skill_level: u32,
    /// `UCI_LimitStrength` + `UCI_Elo`: an alternative, GUI-standard strength limit. When set,
    /// the effective skill is `min(skill_level, elo_to_skill(uci_elo))`.
    uci_limit_strength: bool,
    uci_elo: u32,
}

/// Longest accepted input payload, excluding LF and an optional CR in CRLF framing. Real GUIs send
/// far shorter lines (a 500-move `position` command is about 3 KB); longer lines are discarded
/// without unbounded buffering.
pub const MAX_INPUT_LINE_BYTES: usize = 64 * 1024;

/// Result of [`read_bounded_line`].
pub enum LineRead {
    Line,
    TooLong,
    Eof,
}

/// Read one `\n`-terminated line as bytes, keeping at most `max` content bytes. A single `\r`
/// immediately before `\n` is CRLF framing and does not count toward the limit or remain in `buf`.
/// A longer line is consumed completely and reported as `TooLong`. A final line without a newline
/// is returned as a line; end of input with nothing buffered is `Eof`.
pub fn read_bounded_line<R: BufRead>(
    reader: &mut R,
    buf: &mut Vec<u8>,
    max: usize,
) -> std::io::Result<LineRead> {
    buf.clear();
    let mut too_long = false;
    let mut saw_bytes = false;
    loop {
        let (finished, used, eof) = {
            let avail = reader.fill_buf()?;
            if avail.is_empty() {
                (false, 0, true)
            } else {
                saw_bytes = true;
                let (chunk, newline) = match avail.iter().position(|&b| b == b'\n') {
                    Some(i) => (&avail[..i], true),
                    None => (avail, false),
                };
                if !too_long {
                    // Allow one provisional byte for a CR that belongs to a CRLF terminator.
                    // It is removed below before enforcing the content limit.
                    if buf.len().saturating_add(chunk.len()) > max.saturating_add(1) {
                        too_long = true;
                        buf.clear();
                    } else {
                        buf.extend_from_slice(chunk);
                    }
                }
                (
                    newline,
                    if newline {
                        chunk.len() + 1
                    } else {
                        chunk.len()
                    },
                    false,
                )
            }
        };

        if eof {
            if !saw_bytes {
                return Ok(LineRead::Eof);
            }
            if too_long {
                return Ok(LineRead::TooLong);
            }
            return Ok(if buf.len() > max {
                buf.clear();
                LineRead::TooLong
            } else {
                LineRead::Line
            });
        }

        reader.consume(used);
        if finished {
            if too_long {
                return Ok(LineRead::TooLong);
            }
            if buf.last() == Some(&b'\r') {
                buf.pop();
            }
            return Ok(if buf.len() > max {
                buf.clear();
                LineRead::TooLong
            } else {
                LineRead::Line
            });
        }
    }
}

/// Takes the stdout ordering lock. The guarded value is `()`, so a poisoned lock (a panic while
/// another thread held it) carries no state to protect; recovering keeps the UCI loop alive.
fn lock_ignoring_poison(m: &Mutex<()>) -> std::sync::MutexGuard<'_, ()> {
    m.lock().unwrap_or_else(std::sync::PoisonError::into_inner)
}

/// Hash size at start-up, in MiB (the UCI default).
const DEFAULT_HASH_MB: usize = 64;

/// Allocates a transposition table of `mb` MiB, halving the size while the allocator refuses it.
/// Returns the table and the size actually allocated. A refusal at 1 MiB is fatal: there is no
/// memory for any search, and this is reported on the process's stderr before exiting.
fn allocate_tt(mb: usize) -> (TranspositionTable, usize) {
    let mut size = mb.clamp(1, MAX_HASH_MB);
    loop {
        match TranspositionTable::try_new(size) {
            Ok(tt) => {
                if size < mb {
                    crate::out_line!(
                        "info string hash table reduced from {mb} MiB to {size} MiB (memory limit)"
                    );
                }
                return (tt, size);
            }
            Err(e) if size > 1 => {
                crate::out_line!("info string table of {size} MiB refused ({e}); trying half");
                size /= 2;
            }
            Err(e) => {
                crate::out_line!("info string fatal: no memory for even a 1 MiB table ({e})");
                std::process::exit(1);
            }
        }
    }
}

/// Reads the value after a `go` keyword at `args[i]` (F-26). The value is consumed only if it
/// parses; a missing or bad value (or another keyword, as in `go depth wtime 1000`) is reported on
/// stdout and only the keyword is skipped, so the next keyword is not lost. Returns the value and
/// the number of tokens consumed (1 or 2).
/// The keywords that can follow `go` (and end a `searchmoves` list).
fn is_go_keyword(token: &str) -> bool {
    matches!(
        token,
        "searchmoves"
            | "ponder"
            | "infinite"
            | "wtime"
            | "btime"
            | "winc"
            | "binc"
            | "movestogo"
            | "depth"
            | "nodes"
            | "movetime"
            | "mate"
            | "perft"
    )
}

fn take_go_value<T>(
    args: &[&str],
    i: usize,
    key: &str,
    parse: impl Fn(&str) -> Option<T>,
) -> (Option<T>, usize) {
    match args.get(i + 1).and_then(|s| parse(s)) {
        Some(v) => (Some(v), 2),
        None => {
            crate::out_line!(
                "info string go {key}: missing or invalid value {:?}; ignored",
                args.get(i + 1).copied().unwrap_or("")
            );
            (None, 1)
        }
    }
}

/// Parses a `go depth` value (F-39). A digit-only value beyond the `i32` range saturates like the
/// time and node values do (a positive one to `i32::MAX`, clamped to 64 by the caller); a negative one
/// saturates to `i32::MIN` (clamped to 1). Before this, `go depth 4294967296` and `go depth
/// -4294967296` were ignored, which made the search unlimited, while `go depth 100` stopped at 64.
fn parse_depth(text: &str) -> Option<i32> {
    if let Ok(v) = text.parse::<i32>() {
        return Some(v);
    }
    let (negative, digits) = match text.strip_prefix('-') {
        Some(d) => (true, d),
        None => (false, text),
    };
    if !digits.is_empty() && digits.bytes().all(|b| b.is_ascii_digit()) {
        Some(if negative { i32::MIN } else { i32::MAX })
    } else {
        None
    }
}

/// Parses a `go mate N` value: a positive move count no greater than [`crate::eval::MAX_PLY`].
/// A mate longer than `MAX_PLY` cannot be represented by the search's ply-relative mate scores,
/// and `N <= 0` is not a meaningful "mate in N" request; both are rejected (reported by
/// `take_go_value`) so the `mate` token is ignored rather than silently changing the search.
fn parse_mate(text: &str) -> Option<i32> {
    let v = parse_depth(text)?;
    (1..=crate::eval::MAX_PLY).contains(&v).then_some(v)
}

/// Parses a `go` time value in milliseconds (`wtime`, `btime`, `winc`, `binc`, `movetime`) and,
/// since F-39, a `go nodes` count.
///
/// A negative value means the time is already gone (a GUI reports a flagged clock this way), so
/// it is 0: the search answers at once. Before this, `-1000` failed to parse and the token was
/// dropped, so the search had no time limit at all and never answered. A value above `u64::MAX`
/// saturates. Anything else that is not a number is `None`, as before.
/// Parses a move count (`go movestogo`). A digit-only value beyond `u64` saturates, as the time
/// values do (DESIGN_LOG: "overflow already saturates"). Negative or non-numeric text is rejected.
fn parse_count_saturating(text: &str) -> Option<u64> {
    text.parse::<u64>().ok().or_else(|| {
        (!text.is_empty() && text.bytes().all(|b| b.is_ascii_digit())).then_some(u64::MAX)
    })
}

fn parse_time_ms(text: &str) -> Option<u64> {
    let digits = text.strip_prefix('-');
    match digits {
        Some(d) if !d.is_empty() && d.bytes().all(|b| b.is_ascii_digit()) => Some(0),
        Some(_) => None,
        None => match text.parse::<u64>() {
            Ok(v) => Some(v),
            Err(_) if !text.is_empty() && text.bytes().all(|b| b.is_ascii_digit()) => {
                Some(u64::MAX)
            }
            Err(_) => None,
        },
    }
}

fn print_bestmove(result: &SearchResult) {
    // The total spent on the search, including any iteration that was aborted by a limit. The
    // last `info depth` line reports only the last completed iteration (S-08).
    crate::out_line!("info nodes {}", result.nodes);
    match result.ponder_move {
        Some(p) => crate::out_line!("bestmove {} ponder {}", result.best_move, p),
        None => crate::out_line!("bestmove {}", result.best_move),
    }
}

struct WorkerHandle {
    join: thread::JoinHandle<()>,
    // The fourth payload element is when the search result was produced: the bank
    // accrual measures the move's think time up to that instant, never up to
    // collection (see `UciEngine::accrue_time_bank`).
    done: Receiver<(
        SearchResult,
        TranspositionTable,
        crate::history::Histories,
        std::time::Instant,
    )>,
    stop: Arc<AtomicBool>,
    limits: Arc<Mutex<SearchLimits>>,
    /// Shared aggregate node cap for SMP; `ponderhit` rebases its finite budget here.
    parallel_nodes: Option<Arc<crate::search::SharedNodeCounter>>,
    /// True while `go infinite` / `go ponder` / a bare `go` is waiting for an external
    /// signal: bestmove must NOT be printed until `stop`/`ponderhit` (UCI).
    hold: Arc<AtomicBool>,
    /// Exactly-once guard for printing bestmove (worker or main thread prints it).
    printed: Arc<AtomicBool>,
    /// Legal move used if the search thread panics before producing one.
    fallback: Option<Move>,
    /// Result was already received (via ponderhit's try_recv); stop_and_join should not
    /// treat a later channel disconnect as an error.
    consumed: Arc<AtomicBool>,
    /// Serializes "release the hold" with "publish the result" between the worker thread
    /// and `ponderhit`, so exactly one of them prints the bestmove regardless of order.
    flush: Arc<Mutex<()>>,
    /// Evaluator generation this search was spawned under (frozen at `go`).
    /// Its TT bounds are valid only for that generation; if the engine has
    /// initialized since (first `isready`), the bounds are dropped when the
    /// table is re-homed (review 2026-12-05).
    eval_gen: u64,
}

/// Re-home a search worker's transposition table into the engine.
///
/// Bounds stored under an older evaluator generation — a search spawned before
/// the engine's one-time initialization, evaluated without the KPK overlay —
/// are dropped: the TT key does not encode evaluator state, so cold scores
/// would silently poison warm searches (review 2026-12-05). This runs however
/// the table arrives: collected from a running worker at `stop`, or from a
/// finished-but-uncollected worker's result channel. Warm-generation state is
/// preserved as-is.
fn rehome_worker_tt(
    tt: TranspositionTable,
    worker_eval_gen: u64,
    engine_eval_gen: u64,
) -> TranspositionTable {
    if worker_eval_gen < engine_eval_gen {
        tt.clear();
    }
    tt
}

impl UciEngine {
    pub fn new() -> Self {
        let (tt, hash_mb) = allocate_tt(DEFAULT_HASH_MB);
        UciEngine {
            pos: Position::startpos(),
            position_invalid: false,
            tt: Some(tt),
            histories: Some(crate::history::Histories::new()),
            hash_mb,
            threads: 1,
            multi_pv: 1,
            book_enabled: true,
            move_overhead_ms: 0,
            book: crate::book::Book::compile(),
            worker: None,
            pending_answer: None,
            pending_due_on_hit: false,
            last_clocks: None,
            time_bank_ms: 0,
            bank_move: None,
            stderr_log: false,
            show_wdl: false,
            skill_level: SKILL_FULL_LEVEL,
            uci_limit_strength: false,
            uci_elo: UCI_ELO_DEFAULT,
            eval_gen: 0,
        }
    }

    pub fn run(&mut self) {
        let stdin = std::io::stdin();
        let mut reader = stdin.lock();
        let mut buf: Vec<u8> = Vec::new();
        loop {
            match read_bounded_line(&mut reader, &mut buf, MAX_INPUT_LINE_BYTES) {
                Ok(LineRead::Eof) | Err(_) => break,
                Ok(LineRead::TooLong) => {
                    // Oversized input is dropped as a whole line; the session stays in sync.
                    // The reader cannot tell which command it was, so a dropped `position`
                    // would leave the old position in place. Mark the position invalid, as a
                    // rejected `position` does: `go` then answers `bestmove 0000` until a valid
                    // `position` command arrives (the next valid one clears the flag).
                    self.position_invalid = true;
                    if self.stderr_log {
                        crate::err_line!(
                            "info string input line exceeds {MAX_INPUT_LINE_BYTES} bytes; ignored"
                        );
                    }
                    crate::out_line!(
                        "info string input line exceeds {MAX_INPUT_LINE_BYTES} bytes; ignored"
                    );
                    let _ = std::io::stdout().flush();
                }
                Ok(LineRead::Line) => {
                    // Invalid UTF-8 is replaced rather than treated as end of input.
                    let text = String::from_utf8_lossy(&buf);
                    let line = text.trim();
                    if line.is_empty() {
                        continue;
                    }
                    // Mirror accepted input to the Debug Log File sink (if open) before
                    // dispatch, so the log shows the exact command that produced the reply.
                    debug_log_received(line);
                    if !self.handle_line(line) {
                        break;
                    }
                }
            }
        }
        self.stop_and_join();
    }

    /// Returns false to quit.
    fn handle_line(&mut self, line: &str) -> bool {
        let tokens: Vec<&str> = line.split_whitespace().collect();
        let Some(&cmd) = tokens.first() else {
            return true;
        };
        match cmd {
            "uci" => {
                crate::out_line!("id name {ENGINE_NAME}");
                crate::out_line!("id author coderunknow (Apache-2.0)");
                crate::out_line!("option name Hash type spin default 64 min 1 max 1024");
                crate::out_line!("option name Threads type spin default 1 min 1 max {MAX_THREADS}");
                crate::out_line!("option name MultiPV type spin default 1 min 1 max 256");
                crate::out_line!("option name OwnBook type check default true");
                crate::out_line!(
                    "option name Move Overhead type spin default 0 min 0 max {MAX_MOVE_OVERHEAD_MS}"
                );
                // No `default` token: the empty string is the default (the embedded book).
                crate::out_line!("option name Book File type string");
                crate::out_line!("option name Clear Hash type button");
                crate::out_line!("option name Ponder type check default false");
                crate::out_line!(
                    "option name Skill Level type spin default {SKILL_FULL_LEVEL} min 0 max {SKILL_FULL_LEVEL}"
                );
                crate::out_line!("option name UCI_LimitStrength type check default false");
                crate::out_line!(
                    "option name UCI_Elo type spin default {UCI_ELO_DEFAULT} min {UCI_ELO_MIN} max {UCI_ELO_MAX}"
                );
                crate::out_line!("option name UCI_ShowWDL type check default false");
                // No `default` token: the empty string is the default (logging off).
                crate::out_line!("option name Debug Log File type string");
                crate::out_line!("uciok");
                let _ = std::io::stdout().flush();
            }
            "isready" => {
                // One-time engine initialization that must not happen inside a
                // search deadline: the KPK table build (see `kpk::warm_up`).
                if self.eval_gen == 0 {
                    crate::kpk::warm_up();
                    self.eval_gen = 1;
                    // A `go` before the first `isready` searched with cold
                    // evaluation (no KPK overlay) and stored those scores in the
                    // TT. The TT key does not encode the evaluator state, so
                    // those bounds are stale once the overlay is live: drop
                    // them (review 2026-12-04). When the table is away with a
                    // worker — searching, or finished but not yet collected —
                    // there is nothing to clear here: that state carries the
                    // generation it was spawned under and is invalidated when
                    // it is re-homed (review 2026-12-05). `isready` never
                    // stops or aborts an active search.
                    if let Some(tt) = self.tt.as_mut() {
                        tt.clear();
                    }
                }
                crate::out_line!("readyok");
                let _ = std::io::stdout().flush();
            }
            "ucinewgame" => {
                self.stop_and_join();
                if let Some(tt) = self.tt.as_mut() {
                    tt.clear();
                }
                // Histories are game state: learning must not leak between games.
                self.histories = Some(crate::history::Histories::new());
                // The think-time bank is game state too (2026-12-07 lifecycle audit):
                // savings must not leak across games in a persistent UCI process.
                self.time_bank_ms = 0;
                self.bank_move = None;
                self.pos = Position::startpos();
                self.position_invalid = false;
            }
            "position" => self.cmd_position(&tokens[1..]),
            "go" => self.cmd_go(&tokens[1..]),
            "stop" => self.stop_and_join(),
            "ponderhit" => self.cmd_ponderhit(),
            "setoption" => {
                // Preserve the ORIGINAL value text: rejoining whitespace-separated
                // tokens would rewrite runs inside a string value (a file path with a
                // double space) and open the wrong file.
                let value_raw = setoption_value_substring(line);
                self.cmd_setoption(&tokens[1..], value_raw);
            }
            "register" => crate::out_line!("registration ok"),
            "debug" => {
                self.stderr_log = tokens.get(1).map(|&s| s == "on").unwrap_or(false);
            }
            "quit" => {
                self.stop_and_join();
                return false;
            }
            other => {
                if self.stderr_log {
                    crate::err_line!("info string unknown command: {other}");
                }
            }
        }
        true
    }

    fn cmd_position(&mut self, args: &[&str]) {
        self.stop_and_join();
        let moves_idx = args.iter().position(|&t| t == "moves");
        let (fen_tokens, move_tokens): (&[&str], &[&str]) = match moves_idx {
            Some(i) => (&args[..i], &args[i + 1..]),
            None => (args, &[]),
        };
        // All-or-nothing (R-07): a rejected command keeps the previous position out of the
        // search and makes the next `go` answer `bestmove 0000`, so a GUI or runner error
        // is visible instead of silently searching a different position.
        let stderr_log = self.stderr_log;
        let rejected = |why: String, flag: &mut bool| {
            // stderr only with `debug on`: an undrained stderr pipe must never stall the engine (F-30).
            if stderr_log {
                crate::err_line!("info string position error: {why}");
            }
            crate::out_line!("info string position error: {why}");
            *flag = true;
        };
        // `startpos` may be followed only by `moves`: `position startpos e2e4` is a missing `moves`,
        // which used to search the start position and drop e2e4 without a notice (F-26).
        let startpos_extra = fen_tokens.first() == Some(&"startpos") && fen_tokens.len() > 1;
        let base = if fen_tokens.is_empty() {
            // `position` alone, or `position moves ...`: no startpos or fen to start from. The old
            // code searched the start position silently (F-26 class).
            let why = if args.is_empty() {
                "position needs `startpos` or `fen`"
            } else {
                "moves given without `startpos` or `fen`"
            };
            rejected(why.to_string(), &mut self.position_invalid);
            None
        } else if startpos_extra {
            rejected(
                "startpos takes no tokens before `moves`".to_string(),
                &mut self.position_invalid,
            );
            None
        } else if fen_tokens[0] == "startpos" {
            Some(Position::startpos())
        } else {
            let fen = if fen_tokens[0] == "fen" {
                fen_tokens[1..].join(" ")
            } else {
                fen_tokens.join(" ")
            };
            match Position::from_fen(&fen) {
                Ok(p) => Some(p),
                Err(e) => {
                    rejected(e, &mut self.position_invalid);
                    None
                }
            }
        };
        let Some(mut pos) = base else { return };
        for mv in move_tokens {
            let Some(m) = Move::from_uci(mv) else {
                rejected(format!("malformed move {mv}"), &mut self.position_invalid);
                return;
            };
            let legal = generate_legal(&mut pos);
            match legal.iter().find(|&&x| x == m) {
                Some(&legal_m) => {
                    pos.make_move(legal_m);
                }
                None => {
                    rejected(format!("illegal move {mv}"), &mut self.position_invalid);
                    return;
                }
            }
        }
        self.pos = pos;
        self.position_invalid = false;
    }

    /// UCI perft extension: `go perft <depth>` divides the CURRENT position (on a clone — an
    /// early exit never changes the GUI's position) under [`MAX_UCI_PERFT_VISITS`] visits and
    /// answers `bestmove 0000`, because a diagnostic has no best move. Depth must be exactly
    /// `perft <0..=64>`; anything else (missing/extra/non-numeric/out-of-range tokens, mixed
    /// `go` forms) is reported on stdout and fails closed with `bestmove 0000` — it never
    /// degrades into a search. Counts arrive as `info string perft <move>: <nodes>` lines in
    /// Move order, then one summary line whose `status=` is `complete` (exact counts) or
    /// `visit-limit` (budget exhausted; counts are lower bounds).
    fn cmd_go_perft(&mut self, args: &[&str]) {
        if args.len() != 2 || args[0] != "perft" {
            crate::out_line!(
                "info string go perft syntax: go perft <depth> (standalone, depth 0..={MAX_UCI_PERFT_DEPTH})"
            );
            crate::out_line!("bestmove 0000");
            let _ = std::io::stdout().flush();
            return;
        }
        let depth = match args[1].parse::<u32>() {
            Ok(depth) if depth <= MAX_UCI_PERFT_DEPTH => depth,
            _ => {
                crate::out_line!(
                    "info string go perft depth must be an integer in 0..={MAX_UCI_PERFT_DEPTH}"
                );
                crate::out_line!("bestmove 0000");
                let _ = std::io::stdout().flush();
                return;
            }
        };
        let mut pos = self.pos.clone();
        let started = Instant::now();
        let result = crate::movegen::perft_divide_limited(&mut pos, depth, MAX_UCI_PERFT_VISITS);
        for (mv, nodes) in &result.divide {
            crate::out_line!("info string perft {mv}: {nodes}");
        }
        let status = if result.complete {
            "complete"
        } else {
            "visit-limit"
        };
        crate::out_line!(
            "info string perft depth {depth} nodes {} visited {} status={status} visit_limit={MAX_UCI_PERFT_VISITS} time_ms={}",
            result.nodes,
            result.visited,
            started.elapsed().as_millis()
        );
        crate::out_line!("info nodes {}", result.nodes);
        crate::out_line!("bestmove 0000");
        let _ = std::io::stdout().flush();
    }

    fn cmd_go(&mut self, args: &[&str]) {
        self.stop_and_join();
        if self.position_invalid {
            crate::out_line!("bestmove 0000");
            return;
        }
        // `go perft` is a standalone diagnostic, not a search: any `perft` token routes here
        // before the search-limit parser, so a malformed perft request fails closed with
        // `bestmove 0000` instead of falling through to an unintended (possibly unbounded)
        // search. Mixed forms (`go depth 3 perft 2`) are rejected the same way.
        if args.contains(&"perft") {
            self.cmd_go_perft(args);
            return;
        }
        let mut movetime: Option<u64> = None;
        let mut depth: Option<i32> = None;
        let mut nodes: Option<u64> = None;
        let mut wtime: Option<u64> = None;
        let mut btime: Option<u64> = None;
        let mut winc: u64 = 0;
        let mut binc: u64 = 0;
        let mut movestogo: Option<u64> = None;
        let mut search_moves: Option<Vec<Move>> = None;
        let mut ponder = false;
        let mut infinite = false;
        // `go mate N`: search for a forced mate in at most N moves. `None` for every other form.
        let mut mate_in: Option<i32> = None;

        let mut i = 0;
        while i < args.len() {
            match args[i] {
                "searchmoves" => {
                    // UCI: the move list runs until the next `go` keyword. Every token up to that
                    // keyword belongs to the list; a malformed token is reported and dropped, and
                    // it never ends the list early (which used to leak it into `other`).
                    i += 1;
                    let mut named = 0usize;
                    let mut list = Vec::new();
                    while i < args.len() && !is_go_keyword(args[i]) {
                        named += 1;
                        match Move::from_uci(args[i]) {
                            Some(m) => list.push(m),
                            None => crate::out_line!(
                                "info string searchmoves: malformed move {:?} ignored",
                                args[i]
                            ),
                        }
                        i += 1;
                    }
                    if named == 0 {
                        // A bare keyword names no move. That is a protocol ambiguity, not an empty
                        // intersection, so it keeps the unrestricted search and says so.
                        crate::out_line!(
                            "info string searchmoves names no move; searching all legal moves"
                        );
                        search_moves = None;
                    } else {
                        // Strict (owner decision, 2026-11-22): the search is restricted to the
                        // legal moves in this list. An empty list (nothing legal or parseable)
                        // means no legal root; it is never widened to all legal moves.
                        search_moves = Some(list);
                    }
                    continue;
                }
                "ponder" => {
                    ponder = true;
                    i += 1;
                }
                "infinite" => {
                    infinite = true;
                    i += 1;
                }
                "wtime" => {
                    let (v, used) = take_go_value(args, i, "wtime", parse_time_ms);
                    wtime = v;
                    i += used;
                }
                "btime" => {
                    let (v, used) = take_go_value(args, i, "btime", parse_time_ms);
                    btime = v;
                    i += used;
                }
                "winc" => {
                    let (v, used) = take_go_value(args, i, "winc", parse_time_ms);
                    winc = v.unwrap_or(0);
                    i += used;
                }
                "binc" => {
                    let (v, used) = take_go_value(args, i, "binc", parse_time_ms);
                    binc = v.unwrap_or(0);
                    i += used;
                }
                "movestogo" => {
                    let (v, used) = take_go_value(args, i, "movestogo", parse_count_saturating);
                    movestogo = v;
                    i += used;
                }
                "depth" => {
                    let (v, used) = take_go_value(args, i, "depth", parse_depth);
                    depth = v;
                    i += used;
                }
                "nodes" => {
                    let (v, used) = take_go_value(args, i, "nodes", parse_time_ms);
                    nodes = v;
                    i += used;
                }
                "movetime" => {
                    let (v, used) = take_go_value(args, i, "movetime", parse_time_ms);
                    movetime = v;
                    i += used;
                }
                "mate" => {
                    // `go mate N` is a standard UCI limit: search for a forced mate in at most N
                    // moves. A missing/invalid/out-of-range value is reported by `take_go_value`
                    // and the token is then treated as an ordinary ignored token (bare `go`).
                    let (v, used) = take_go_value(args, i, "mate", parse_mate);
                    mate_in = v;
                    i += used;
                }
                other => {
                    // F-26: visible on stdout. An unrecognized `go` token is ignored, never fatal.
                    crate::out_line!("info string go token ignored: {other}");
                    i += 1;
                }
            }
        }

        // Remember clock fields only when the GUI sent a clock. `ponderhit` recalculates the
        // budget from these; a movetime-only or bare `go ponder` must not recalculate from zeros
        // (that gave a ~20 ms budget and an immediate bestmove).
        // Only the side to move's clock limits the search. A GUI that sends a single clock, or that
        // omits the opponent's clock, must still get a bounded search; the missing opponent clock is
        // never read, so it takes the side-to-move value. Without the side-to-move clock the search
        // is unlimited (until stop/ponderhit), as for a bare `go`.
        let own_clock = if self.pos.side == WHITE { wtime } else { btime };
        let clock_pair = own_clock.map(|own| (wtime.unwrap_or(own), btime.unwrap_or(own)));
        self.last_clocks = clock_pair.map(|(wt, bt)| ClockSnapshot {
            wtime: wt,
            btime: bt,
            winc,
            binc,
            movestogo,
            move_overhead_ms: self.move_overhead_ms,
        });

        let (soft_ms, hard_ms) = if let Some(mt) = movetime {
            (mt, mt)
        } else if let Some((wt, bt)) = clock_pair {
            clock_limits_with_overhead(
                self.pos.side,
                wt,
                bt,
                winc,
                binc,
                movestogo,
                self.move_overhead_ms,
            )
        } else {
            (u64::MAX, u64::MAX)
        };
        // Our-clock moves draw on the think-time bank when the position turns critical:
        // any search budgeted by the clock pair, including depth/nodes/infinite-limited
        // ones. Movetime (the request IS the budget), `go ponder` (opponent's clock) and
        // searches without a clock pair do not.
        let bank_ms = if clock_pair.is_some() && movetime.is_none() && !ponder {
            self.time_bank_ms
        } else {
            0
        };
        let max_depth = depth.unwrap_or(64).clamp(1, 64);
        // Handicapped play (Skill Level / UCI_LimitStrength+UCI_Elo): below full strength the
        // search is depth-capped and the final move choice is weakened (see
        // `crate::search::skill_pick`). Full strength (the default) is bit-identical to the
        // pre-feature engine. The cap is 6 + skill plies: level 0 searches at most 6 plies,
        // level 19 at 25 — deep enough to stay legal and sensible, shallow enough to beat.
        let skill = self.effective_skill();
        let max_depth = if skill < SKILL_FULL_LEVEL {
            max_depth.min(crate::search::SKILL_DEPTH_BASE + skill as i32)
        } else {
            max_depth
        };
        let max_nodes = nodes.unwrap_or(u64::MAX);
        // Opening book is consulted only for a real clock search: a `go wtime/btime` request with
        // no explicit depth/nodes/movetime bound and not held open (no `infinite`/`ponder`). A
        // fixed-depth or fixed-node search is an explicit "search to this bound" request (the
        // exact-node tests depend on it actually searching), a fixed movetime is a timed search
        // that must spend its budget, and `go infinite` / `go ponder` / a bare `go` are
        // "search until stopped" requests that must keep searching — so none of them take the book
        // shortcut. Only the game-clock case (the GUI's normal per-move request) does.
        // Weakened play never takes the book: a book move plays at full strength and would
        // silently override the handicap.
        let book_ok = clock_pair.is_some()
            && !infinite
            && !ponder
            && depth.is_none()
            && nodes.is_none()
            && movetime.is_none()
            && mate_in.is_none()
            && skill >= SKILL_FULL_LEVEL;

        let limits = SearchLimits {
            max_depth,
            max_nodes,
            soft_ms,
            hard_ms,
            bank_ms,
            fixed_time: movetime.is_some(),
            infinite: infinite
                || ponder
                || (own_clock.is_none()
                    && movetime.is_none()
                    && depth.is_none()
                    && nodes.is_none()
                    && mate_in.is_none()),
            ponder,
            // Parse-time snapshot: `go infinite` / bare `go` only. `ponderhit` mutates
            // `infinite`/`ponder` below, so this must not be recomputed from live fields.
            endless: (infinite
                || (own_clock.is_none()
                    && movetime.is_none()
                    && depth.is_none()
                    && nodes.is_none()
                    && mate_in.is_none()))
                && !ponder,
            clock_origin: None,
            rebase_nodes_on_hit: false,
            mate_in,
            skill_level: skill,
        };
        let shared_limits = Arc::new(Mutex::new(SearchLimits {
            max_depth: limits.max_depth,
            max_nodes: limits.max_nodes,
            soft_ms: limits.soft_ms,
            hard_ms: limits.hard_ms,
            bank_ms: limits.bank_ms,
            infinite: limits.infinite,
            ponder: limits.ponder,
            endless: limits.endless,
            fixed_time: limits.fixed_time,
            clock_origin: None,
            rebase_nodes_on_hit: false,
            mate_in: limits.mate_in,
            skill_level: limits.skill_level,
        }));

        // The root set: every legal move, or (with `searchmoves`) only the legal moves that the list
        // names (owner decision, strict). An empty intersection never widens (see below).
        let legal_for_fallback = generate_legal(&mut self.pos);
        let root_set: Vec<Move> = legal_for_fallback
            .iter()
            .copied()
            .filter(|m| {
                search_moves
                    .as_ref()
                    .map_or(true, |named| named.contains(m))
            })
            .collect();
        if search_moves.is_some() && root_set.is_empty() {
            // `searchmoves` names no legal move here (illegal, malformed, or a stale list). Searching
            // unrestricted legal moves would return a move the GUI did not ask for, so no search runs.
            crate::out_line!(
                "info string searchmoves names no legal move in this position; no move searched"
            );
            crate::out_line!("bestmove 0000");
            let _ = std::io::stdout().flush();
            return;
        }
        // Fallback move for a search thread that dies or cannot be spawned: the first root move, so
        // it honours `searchmoves` too (F-21). `None` only when the position has no legal move.
        let fallback_move = root_set.first().copied();
        // go infinite / go ponder / bare go: bestmove is held until stop/ponderhit.
        let hold = Arc::new(AtomicBool::new(limits.infinite));
        let printed = Arc::new(AtomicBool::new(false));
        let flush = Arc::new(Mutex::new(()));
        let stop = Arc::new(AtomicBool::new(false));
        let consumed = Arc::new(AtomicBool::new(false));
        let tt = match self.tt.take() {
            Some(tt) => tt,
            None => {
                let (tt, mb) = allocate_tt(self.hash_mb);
                self.hash_mb = mb;
                tt
            }
        };
        let mut pos = self.pos.clone();
        let stop_for_search = stop.clone();
        let multi_pv = self.multi_pv;
        let threads = self.threads;
        let show_wdl = self.show_wdl;
        let book = if book_ok && self.book_enabled {
            Some(self.book.clone())
        } else {
            None
        };
        let start_instant = Instant::now();
        if threads > 1 {
            // SMP helper creation happens before the primary's first node. Preserve one common
            // clock origin so allocating/spawning the requested workers is charged to the move.
            if let Ok(mut limits) = shared_limits.lock() {
                limits.clock_origin = Some(start_instant);
            }
        }
        let (tx, rx) = channel();
        let mut histories = self.histories.take().unwrap_or_default();
        let parallel_nodes = if threads > 1 {
            Some(Arc::new(crate::search::SharedNodeCounter::new(
                limits.max_nodes,
                limits.infinite,
            )))
        } else {
            None
        };

        let limits_for_thread = shared_limits.clone();
        let parallel_nodes_for_thread = parallel_nodes.clone();
        let hold_for_thread = hold.clone();
        let printed_for_thread = printed.clone();
        let flush_for_thread = flush.clone();
        let spawned = thread::Builder::new()
            .stack_size(SEARCH_STACK_BYTES)
            .spawn(move || {
                let searched = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
                    let mut report = |progress: &SearchProgress| {
                        let elapsed = start_instant.elapsed().as_millis() as u64;
                        let nps = nps_of(progress.nodes, elapsed);
                        // `hashfull` is the standard UCI field for TT saturation in permille; the
                        // searcher samples it at each depth boundary.
                        let hashfull = progress.hashfull;
                        // `UCI_ShowWDL`: append the display-model triple right after `score`
                        // (Stockfish field placement), so GUIs that parse wdl find it next to
                        // the score it derives from. Off by default: standard output unchanged.
                        let wdl_field = if show_wdl {
                            let (w, d, l) = crate::wdl::wdl_per_mille(progress.score_cp);
                            format!(" wdl {w} {d} {l}")
                        } else {
                            String::new()
                        };
                        crate::out_line!(
                            "info depth {} seldepth {} multipv {} score {}{} nodes {} nps {} hashfull {} time {} pv {}",
                            progress.depth,
                            progress.seldepth,
                            progress.multipv,
                            format_score(progress.score_cp),
                            wdl_field,
                            progress.nodes,
                            nps,
                            hashfull,
                            elapsed,
                            progress.pv.iter().map(|m| m.to_uci()).collect::<Vec<_>>().join(" ")
                        );
                        let _ = std::io::stdout().flush();
                    };
                    if threads > 1 {
                        let node_counter = parallel_nodes_for_thread
                            .expect("SMP search has a shared node counter");
                        let (result, tt, searched_histories) = crate::search::search_root_lazy_smp(
                            tt,
                            pos,
                            crate::search::SmpSearchParams {
                                root_moves: search_moves,
                                multi_pv,
                                thread_count: threads,
                                stop: Arc::clone(&stop_for_search),
                                limits: limits_for_thread.clone(),
                                histories: std::mem::take(&mut histories),
                                book,
                                node_counter,
                            },
                            &mut report,
                        );
                        histories = searched_histories;
                        (result, tt, histories)
                    } else {
                        let result = {
                            let mut searcher = Searcher::new(
                                &tt,
                                &stop_for_search,
                                limits_for_thread.clone(),
                                &mut histories,
                            );
                            searcher.set_book(book);
                            searcher.search_root(
                                &mut pos,
                                search_moves,
                                multi_pv,
                                &mut report,
                            )
                        };
                        (result, tt, histories)
                    }
                }));
                // Print bestmove directly from the worker so it appears as soon as the
                // search ends, even if the GUI sends no further commands (UCI protocol).
                match searched {
                    Ok((result, tt, histories)) => {
                        // The search is over: stamp it so the bank accrual can charge only
                        // the move's own think time, never the wait for collection.
                        let ended = std::time::Instant::now();
                        // One critical section covers the hold-check/print AND the channel
                        // publish, so a concurrent ponderhit can never see "not printed yet"
                        // and "no message yet" at the same time: exactly one side prints.
                        let _g = lock_ignoring_poison(&flush_for_thread);
                        // For infinite/ponder searches the main thread prints bestmove
                        // after stop/ponderhit; otherwise we print as soon as we're done.
                        if !hold_for_thread.load(Ordering::Acquire)
                            && !printed_for_thread.swap(true, Ordering::AcqRel)
                        {
                            print_bestmove(&result);
                            let _ = std::io::stdout().flush();
                        }
                        let _ = tx.send((result, tt, histories, ended));
                    }
                    Err(_) => {
                        // Search thread panicked; unblock the GUI with a legal fallback.
                        // The marker goes to stdout so GUIs and the match runner can see it.
                        crate::out_line!("info string search thread panicked; emitting fallback bestmove");
                        let _g = lock_ignoring_poison(&flush_for_thread);
                        if !hold_for_thread.load(Ordering::Acquire)
                            && !printed_for_thread.swap(true, Ordering::AcqRel)
                        {
                            match fallback_move {
                                Some(m) => crate::out_line!("bestmove {m}"),
                                None => crate::out_line!("bestmove 0000"),
                            }
                            let _ = std::io::stdout().flush();
                        }
                        // TT is lost; the main thread recreates it on join failure.
                    }
                }
            });
        let handle = match spawned {
            Ok(handle) => handle,
            Err(e) => {
                // The OS refused the search thread (for example under a memory limit). Answer now
                // with the fallback move (the first legal move) and say so on stdout, instead of
                // panicking. The table was moved into the thread's closure and is dropped with it;
                // the next `go` allocates a new one.
                crate::out_line!(
                    "info string search thread unavailable ({e}); answering without a search"
                );
                if limits.infinite {
                    // `go infinite`, `go ponder`, and bare `go` hold bestmove until `stop` (UCI).
                    // Answering now would send a bestmove before the GUI asked for one (F-22).
                    // A `go ponder` with a limit is finite after `ponderhit`: its answer is due
                    // at `ponderhit` (no search is running to wait for), so it is not held to `stop`.
                    self.pending_answer = Some(fallback_move);
                    self.pending_due_on_hit = ponder
                        && (movetime.is_some()
                            || own_clock.is_some()
                            || depth.is_some()
                            || nodes.is_some());
                } else {
                    match fallback_move {
                        Some(m) => crate::out_line!("bestmove {m}"),
                        None => crate::out_line!("bestmove 0000"),
                    }
                }
                let _ = std::io::stdout().flush();
                return;
            }
        };

        // The move is now ours to account: the bank accrual measures from here until its
        // result is produced (`accrue_time_bank`). Only our-clock moves accrue.
        // `start_instant` is captured before the worker is spawned: the accrual must
        // measure the move's full think time, not the tail after the spawn.
        self.bank_move = if clock_pair.is_some() && movetime.is_none() && !ponder {
            Some((start_instant, soft_ms))
        } else {
            None
        };

        self.worker = Some(WorkerHandle {
            join: handle,
            done: rx,
            stop,
            limits: shared_limits,
            parallel_nodes,
            hold,
            printed,
            fallback: fallback_move,
            consumed,
            flush,
            eval_gen: self.eval_gen,
        });
    }

    fn cmd_ponderhit(&mut self) {
        if self.worker.is_none() && self.pending_due_on_hit {
            // The refused ponder search is over at the hit: release the held answer now.
            self.pending_due_on_hit = false;
            if let Some(answer) = self.pending_answer.take() {
                match answer {
                    Some(m) => crate::out_line!("bestmove {m}"),
                    None => crate::out_line!("bestmove 0000"),
                }
                let _ = std::io::stdout().flush();
            }
        }
        // Result end stamp for the bank accrual: Some when this hit finished the move.
        let mut move_end: Option<std::time::Instant> = None;
        if let Some(worker) = self.worker.as_ref() {
            // Set after this block (borrow rules): the post-hit move accrues to the bank.
            let mut hit_bank_move: Option<(std::time::Instant, u64)> = None;
            // Only a real ponder hit may replace the pending accrual of a move: a stray
            // `ponderhit` (nothing is pondering, or a repeated hit) must not discard it
            // (2026-12-07 accrual audit).
            let mut was_ponder = false;
            if let Ok(mut lim) = worker.limits.lock() {
                if lim.ponder {
                    was_ponder = true;
                    match self.last_clocks {
                        // Clock-based ponder: the budget becomes a clock slice now, so the
                        // growth-prediction stop applies again.
                        Some(clock) if !lim.fixed_time => {
                            let (soft, hard) = clock_limits_with_overhead(
                                self.pos.side,
                                clock.wtime,
                                clock.btime,
                                clock.winc,
                                clock.binc,
                                clock.movestogo,
                                clock.move_overhead_ms,
                            );
                            lim.soft_ms = soft;
                            lim.hard_ms = hard;
                            // The slice counts from the hit (F-24): time spent pondering on the
                            // opponent's clock is not ours to spend.
                            // One instant for BOTH stamps: the search clock and the
                            // bank accrual must share the hit as their origin, or a
                            // scheduling gap between two `now()` calls is credited as
                            // unused time (CodeRabbit review 2026-12-07).
                            let hit_origin = std::time::Instant::now();
                            lim.clock_origin = Some(hit_origin);
                            lim.infinite = false;
                            lim.bank_ms = self.time_bank_ms;
                            hit_bank_move = Some((hit_origin, soft));
                        }
                        // Fixed movetime ponder: keep the movetime deadline (counted from the
                        // start of the search) and stop there.
                        _ if lim.fixed_time => {
                            lim.infinite = false;
                        }
                        // Bare `go ponder`: keep searching until an explicit `stop`. A node cap
                        // (`go ponder nodes N`) is still a limit, so it must be enforced after
                        // ponderhit; clearing `infinite` is what lets should_stop_now check it.
                        _ => {
                            if lim.max_nodes != u64::MAX {
                                lim.infinite = false;
                            }
                        }
                    }
                    // A node cap on a ponder search counts from the hit in every branch (F-52).
                    if lim.max_nodes != u64::MAX {
                        lim.rebase_nodes_on_hit = true;
                        if let Some(counter) = worker.parallel_nodes.as_ref() {
                            counter.rebase_after_ponderhit();
                            // SMP's shared counter owns the exact aggregate rebase; the legacy
                            // per-searcher rebase remains active only for the one-worker path.
                            lim.rebase_nodes_on_hit = false;
                        }
                    }
                    lim.ponder = false;
                }
            }
            if was_ponder {
                self.bank_move = hit_bank_move;
            }
            // Synchronize with the worker's end-of-search flush: whichever side gets the
            // mutex first decides, so the bestmove is printed exactly once regardless of
            // ordering. `hold` is cleared inside the critical section.
            let _g = lock_ignoring_poison(&worker.flush);
            worker.hold.store(false, Ordering::Release);
            // If the search already ended while bestmove was held (rare, e.g. hit max_depth
            // territory before the GUI reacted), flush the suppressed result now.
            match worker.done.try_recv() {
                Ok((result, tt, hist, ended)) => {
                    worker.consumed.store(true, Ordering::Relaxed);
                    self.tt = Some(rehome_worker_tt(tt, worker.eval_gen, self.eval_gen));
                    self.histories = Some(hist);
                    if !worker.printed.swap(true, Ordering::AcqRel) {
                        print_bestmove(&result);
                        let _ = std::io::stdout().flush();
                    }
                    move_end = Some(ended);
                }
                Err(std::sync::mpsc::TryRecvError::Empty) => {}
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    worker.consumed.store(true, Ordering::Relaxed);
                    if !worker.printed.swap(true, Ordering::AcqRel) {
                        match worker.fallback {
                            Some(m) => crate::out_line!("bestmove {m}"),
                            None => crate::out_line!("bestmove 0000"),
                        }
                        let _ = std::io::stdout().flush();
                    }
                    move_end = Some(std::time::Instant::now());
                }
            }
        }
        if let Some(ended) = move_end {
            self.accrue_time_bank(ended);
        }
    }

    fn cmd_setoption(&mut self, args: &[&str], value_raw: &str) {
        // A malformed `setoption` used to be dropped without a word (F-26 class): say so on stdout.
        if args.is_empty() || args[0] != "name" {
            crate::out_line!("info string setoption expects `name <option> [value <x>]`; ignored");
            return;
        }
        let value_idx = args.iter().position(|&t| t == "value");
        let name_tokens: &[&str] = match value_idx {
            Some(i) => &args[1..i],
            None => &args[1..],
        };
        if name_tokens.is_empty() {
            crate::out_line!("info string setoption names no option; ignored");
            return;
        }
        let name = name_tokens.join(" ").to_ascii_lowercase();
        // The value comes from the original line (whitespace runs inside it preserved),
        // not from rejoining tokens — see `setoption_value_substring`.
        let value = value_raw;
        match name.as_str() {
            "hash" => match value
                .parse::<usize>()
                .ok()
                .filter(|&v| (1..=MAX_HASH_MB).contains(&v))
            {
                Some(mb) => {
                    self.stop_and_join();
                    let effective = crate::tt::effective_table_mib(mb);
                    let resized = match self.tt.as_mut() {
                        Some(tt) => tt.try_resize(mb).is_ok(),
                        None => match TranspositionTable::try_new(mb) {
                            Ok(tt) => {
                                self.tt = Some(tt);
                                true
                            }
                            Err(_) => false,
                        },
                    };
                    if resized {
                        // Store the size that was really allocated, not the request (F-45).
                        self.hash_mb = effective;
                        if effective != mb {
                            crate::out_line!(
                                "info string option Hash {mb} MiB allocates {effective} MiB (table sizes are powers of two, rounded down)"
                            );
                        }
                    } else {
                        // Keep the previous table: the engine must stay usable.
                        let (tt, kept) = match self.tt.take() {
                            Some(tt) => (tt, self.hash_mb),
                            None => allocate_tt(self.hash_mb),
                        };
                        self.tt = Some(tt);
                        self.hash_mb = kept;
                        crate::out_line!(
                            "info string option Hash {mb} MiB could not be allocated; keeping {kept} MiB"
                        );
                    }
                }
                None => {
                    crate::out_line!(
                        "info string option Hash expects 1..{MAX_HASH_MB} MiB, got {value:?}"
                    )
                }
            },
            "threads" => match value
                .trim()
                .parse::<usize>()
                .ok()
                .filter(|&n| (1..=MAX_THREADS).contains(&n))
            {
                Some(n) => {
                    if n != self.threads {
                        self.stop_and_join();
                        self.threads = n;
                    }
                    crate::out_line!("info string Threads set to {n}");
                }
                None => crate::out_line!(
                    "info string option Threads expects 1..={MAX_THREADS}, got {value:?}"
                ),
            },
            "multipv" => match value
                .parse::<usize>()
                .ok()
                .filter(|&v| (1..=256).contains(&v))
            {
                Some(n) => self.multi_pv = n,
                None => {
                    crate::out_line!("info string option MultiPV expects 1..256, got {value:?}")
                }
            },
            "book" | "ownbook" => {
                let label = if name == "ownbook" { "OwnBook" } else { "Book" };
                match value.trim().to_ascii_lowercase().as_str() {
                    "true" | "1" | "on" => self.book_enabled = true,
                    "false" | "0" | "off" => self.book_enabled = false,
                    other => crate::out_line!(
                        "info string option {label} expects true/false, got {other:?}"
                    ),
                }
            }
            "move overhead" => match value.trim().parse::<u64>() {
                Ok(ms) if ms <= MAX_MOVE_OVERHEAD_MS => {
                    self.move_overhead_ms = ms;
                    crate::out_line!("info string Move Overhead set to {ms} ms");
                }
                _ => crate::out_line!(
                    "info string option Move Overhead expects 0..={MAX_MOVE_OVERHEAD_MS} ms, got {value:?}; keeping {} ms",
                    self.move_overhead_ms
                ),
            },
            // External book file (empty value = back to the embedded book). A rejected file
            // keeps the previous book: a typo must never leave the engine with no book at all.
            "book file" => {
                if value.is_empty() {
                    self.book = crate::book::Book::compile();
                    crate::out_line!("info string Book File cleared; embedded book active");
                } else {
                    match crate::book::Book::from_file(std::path::Path::new(&value)) {
                        Ok(loaded) => {
                            let n = loaded.len();
                            self.book = loaded;
                            crate::out_line!(
                                "info string Book File loaded {n} entries from {value}"
                            );
                        }
                        Err(e) => {
                            crate::out_line!(
                                "info string book file rejected: {e}; keeping previous book"
                            )
                        }
                    }
                }
            }
            // Standard UCI button: drop the transposition table's contents. The search owns
            // the table while it runs, so — exactly like a Hash resize — the running search
            // is joined first; a GUI sends this between analyses, not mid-search.
            "clear hash" => {
                self.stop_and_join();
                if let Some(tt) = self.tt.as_mut() {
                    tt.clear();
                }
                crate::out_line!("info string hash cleared");
            }
            // Standard UCI check option, advertised so GUIs stop seeing it as unknown.
            // Pondering itself is always available through `go ponder` / `ponderhit`; the
            // GUI decides whether to use it, so the value is acknowledged, not enforced.
            "ponder" => match value.to_ascii_lowercase().as_str() {
                "true" | "1" | "on" | "false" | "0" | "off" => {}
                other => {
                    crate::out_line!("info string option Ponder expects true/false, got {other:?}")
                }
            },
            // Handicapped play (0..=20). Values above the maximum are clamped to full strength
            // instead of rejected: GUI strength sliders overshoot, and clamping keeps the
            // engine playing legally either way.
            // Strength knobs stop the active search first (the `hash`/`clear hash`
            // precedent): `cmd_go` snapshots the effective strength at spawn, so a
            // running search would otherwise finish under the old setting (Codex review,
            // PR #32). The superseded search answers `bestmove` as usual.
            "skill level" => match value.parse::<u32>() {
                Ok(v) => {
                    self.stop_and_join();
                    self.skill_level = v.min(SKILL_FULL_LEVEL);
                }
                Err(_) => {
                    crate::out_line!(
                        "info string option Skill Level expects 0..{SKILL_FULL_LEVEL}, got {value:?}"
                    )
                }
            },
            "uci_limitstrength" => match value.to_ascii_lowercase().as_str() {
                "true" | "1" | "on" => {
                    self.stop_and_join();
                    self.uci_limit_strength = true;
                }
                "false" | "0" | "off" => {
                    self.stop_and_join();
                    self.uci_limit_strength = false;
                }
                other => {
                    crate::out_line!(
                        "info string option UCI_LimitStrength expects true/false, got {other:?}"
                    )
                }
            },
            "uci_elo" => match value.parse::<u32>() {
                Ok(v) => {
                    self.stop_and_join();
                    self.uci_elo = v.clamp(UCI_ELO_MIN, UCI_ELO_MAX);
                }
                Err(_) => {
                    crate::out_line!(
                        "info string option UCI_Elo expects {UCI_ELO_MIN}..{UCI_ELO_MAX}, got {value:?}"
                    )
                }
            },
            // `cmd_go` snapshots this display option into the search worker; stop and join before
            // mutating it so the active search cannot outlive the value it captured.
            "uci_showwdl" => match value.to_ascii_lowercase().as_str() {
                "true" | "1" | "on" => {
                    self.stop_and_join();
                    self.show_wdl = true;
                }
                "false" | "0" | "off" => {
                    self.stop_and_join();
                    self.show_wdl = false;
                }
                other => {
                    crate::out_line!(
                        "info string option UCI_ShowWDL expects true/false, got {other:?}"
                    )
                }
            },
            // UCI standard: mirror the protocol conversation to a file. Empty value closes
            // the log. A bad path keeps any previous log running (the `Book File` policy).
            "debug log file" => {
                if value.is_empty() {
                    debug_log_clear();
                    crate::out_line!("info string Debug Log File closed");
                } else {
                    match debug_log_set(value) {
                        Ok(()) => {
                            crate::out_line!("info string Debug Log File logging to {value}");
                        }
                        Err(e) => {
                            crate::out_line!(
                                "info string Debug Log File {e}; previous log state kept"
                            );
                        }
                    }
                }
            }
            other => {
                // F-26: a UCI-visible notice on stdout (as for other rejected input).
                crate::out_line!("info string unknown option: {other}");
            }
        }
    }

    /// The skill level the next search runs at: `min(Skill Level, elo_to_skill(UCI_Elo))`
    /// when `UCI_LimitStrength` is set, else `Skill Level`. [`SKILL_FULL_LEVEL`] means
    /// full strength (the search path is bit-identical to the pre-feature engine).
    fn effective_skill(&self) -> u32 {
        if self.uci_limit_strength {
            self.skill_level.min(elo_to_skill(self.uci_elo))
        } else {
            self.skill_level
        }
    }

    /// Fold the finished move's think-time saving into the bank (RC3). A move that came in
    /// under its soft budget banks the difference; one that overspent draws it back down
    /// (never below zero). See [`update_time_bank`].
    ///
    /// `ended` is when the move's search result was produced — NOT when the engine got
    /// around to collecting it (2026-12-07 accrual-window audit): collection happens at
    /// the next `position`/`go`/`stop`/`isready`, which in real play is after the
    /// opponent has thought. Charging that gap against the bank drained it to zero every
    /// move and silently disabled the criticality extension outside replay scripts.
    fn accrue_time_bank(&mut self, ended: std::time::Instant) {
        if let Some((t0, soft)) = self.bank_move.take() {
            let spent = ended.saturating_duration_since(t0).as_millis() as u64;
            self.time_bank_ms = update_time_bank(self.time_bank_ms, soft, spent);
        }
    }

    fn stop_and_join(&mut self) {
        if let Some(answer) = self.pending_answer.take() {
            // A held answer for a search that never started (see `cmd_go`, F-22).
            self.pending_due_on_hit = false;
            match answer {
                Some(m) => crate::out_line!("bestmove {m}"),
                None => crate::out_line!("bestmove 0000"),
            }
            let _ = std::io::stdout().flush();
            return;
        }
        if self.worker.is_none() {
            return;
        }
        self.worker
            .as_ref()
            .unwrap()
            .stop
            .store(true, Ordering::Relaxed);
        let worker = self.worker.take().unwrap();
        let _ = worker.join.join();
        // When the move's search result was produced: the bank accrual charges up to
        // here, not up to collection (the panic path has no stamp and uses now).
        let mut accrue_at = std::time::Instant::now();
        match worker.done.recv() {
            Ok((result, tt, hist, ended)) => {
                accrue_at = ended;
                self.tt = Some(rehome_worker_tt(tt, worker.eval_gen, self.eval_gen));
                self.histories = Some(hist);
                if !worker.printed.swap(true, Ordering::AcqRel) {
                    print_bestmove(&result);
                }
            }
            Err(_) => {
                if !worker.consumed.load(Ordering::Relaxed) {
                    crate::out_line!("info string search thread ended without result");
                }
                if self.tt.is_none() {
                    let (tt, mb) = allocate_tt(self.hash_mb);
                    self.hash_mb = mb;
                    self.tt = Some(tt);
                }
                if self.histories.is_none() {
                    self.histories = Some(crate::history::Histories::new());
                }
                if !worker.printed.swap(true, Ordering::AcqRel) {
                    match worker.fallback {
                        Some(m) => crate::out_line!("bestmove {m}"),
                        None => crate::out_line!("bestmove 0000"),
                    }
                }
            }
        }
        // The move ended in every arm above: fold its time saving into the bank (RC3).
        self.accrue_time_bank(accrue_at);
        let _ = std::io::stdout().flush();
    }
}

/// The original text after the first standalone `value` token of a `setoption` line
/// (empty when there is none). Tokenizing and rejoining the value would collapse runs
/// of whitespace inside it — e.g. `setoption name Book File value /tmp/my  book.txt`
/// must open the path with its double space intact (CodeRabbit review on PR #31).
fn setoption_value_substring(line: &str) -> &str {
    let mut pos = 0usize;
    for tok in line.split_whitespace() {
        let start = match line[pos..].find(tok) {
            Some(i) => pos + i,
            None => return "", // unreachable: tok came from this very line
        };
        let end = start + tok.len();
        if tok == "value" {
            return line[end..].trim();
        }
        pos = end;
    }
    ""
}

/// Stack for the search worker: recursion reaches MAX_PLY plies, and each ply holds move lists.
pub(crate) const SEARCH_STACK_BYTES: usize = 16 * 1024 * 1024;

/// Cap on the accrued think-time bank. Per-decision drawing is additionally bounded by
/// half the soft→hard headroom (`search::effective_soft_ms`), so the cap only limits how
/// far ahead of schedule a long game can bank.
pub const TIME_BANK_CAP_MS: u64 = 300_000;

/// Accrue one finished move into the think-time bank: `bank + soft - spent`, clamped to
/// `[0, TIME_BANK_CAP_MS]`. Pure and unit-tested; the engine calls it exactly once per
/// completed own-clock move ([`UciEngine::accrue_time_bank`]).
///
/// Banked savings fund soft-budget extensions for critical positions (the 2026-12-06
/// game-deciding move got 2.0 s while opening moves burned 14 s); the per-decision draw
/// is additionally bounded by half the soft→hard headroom (`search::effective_soft_ms`).
/// A move that overspends an empty bank is not recorded or repaid — the bank bounds the
/// extension policy, not cumulative spending over a game.
pub fn update_time_bank(bank_ms: u64, soft_ms: u64, spent_ms: u64) -> u64 {
    // The saving (or overspend) is applied to the bank, not computed as
    // `bank + soft - spent` in one pass: a saturating intermediate sum destroyed
    // the credit when `bank` and `spent` were both extreme
    // (`update_time_bank(u64::MAX, 1_000, u64::MAX)` documents 1000 and used to
    // return 0). Ordinary magnitudes are unchanged (CodeRabbit review 2026-12-07).
    if soft_ms >= spent_ms {
        bank_ms
            .saturating_add(soft_ms - spent_ms)
            .min(TIME_BANK_CAP_MS)
    } else {
        bank_ms
            .saturating_sub(spent_ms - soft_ms)
            .min(TIME_BANK_CAP_MS)
    }
}

/// Derive the normal clock budget after reserving `move_overhead_ms` from the engine's own clock.
/// The opponent's clock is untouched; `movetime` bypasses this helper because its value is already
/// an explicit search-time budget.
pub fn clock_limits_with_overhead(
    side: usize,
    wtime: u64,
    btime: u64,
    winc: u64,
    binc: u64,
    movestogo: Option<u64>,
    move_overhead_ms: u64,
) -> (u64, u64) {
    let (wtime, btime) = if side == WHITE {
        (wtime.saturating_sub(move_overhead_ms), btime)
    } else {
        (wtime, btime.saturating_sub(move_overhead_ms))
    };
    clock_limits(side, wtime, btime, winc, binc, movestogo)
}

pub fn clock_limits(
    side: usize,
    wtime: u64,
    btime: u64,
    winc: u64,
    binc: u64,
    movestogo: Option<u64>,
) -> (u64, u64) {
    let (t, inc) = if side == WHITE {
        (wtime, winc)
    } else {
        (btime, binc)
    };
    let mtg = movestogo.unwrap_or(40).max(1);
    // ENGINE-1 reserve-bearing budget (registered 2026-11-15 in PREREGISTRATION.md
    // before implementation; supersedes the soft-clamp(20, 30_000)/hard=6*soft formula
    // whose late-period overspend produced ~95% flag falls at 40/15 — see
    // FAILURE_LEDGER 2026-11-15):
    //   reserve = clamp(t/16, 300 ms, 8 s)   — safety margin for per-move overhead,
    //   soft    = max(min(20 ms, t/(4*mtg)), (t - reserve)/mtg)  (CLOCK-1 floor, F-32) — full-period utilization is correct
    //              for repeating 'add' schedules, but planned spend never passes the
    //              period budget, and there is no upper clamp (the old 30 s cap made
    //              soft exceed the remaining plan and starved the period end),
    //   hard    = min(4*soft, (t - reserve)/2, t - reserve/2), floored at soft —
    //              a single move can never consume the whole usable clock.
    // Invariants (regression-tested): planned period spend <= t - reserve; after any
    // hard-limited move at least reserve/2 of the clock survives; hard >= soft; the
    // engine never plans past the remaining clock.
    let reserve = (t / 16).clamp(300, 8_000);
    let usable = t.saturating_sub(reserve);
    // Per-move floor (CLOCK-1 amendment, F-32): a quarter of the clock per planned move, capped at
    // 20 ms and never below 1 ms. The former fixed 20 ms floor spent 20 ms per move on short clocks
    // and drained the reserve to a flag. The floor reaches 20 ms at t >= 80 ms * movestogo (3.2 s at
    // the default of 40), so it changes only the short-clock range.
    let floor = (t / mtg.saturating_mul(4)).clamp(1, 20);
    // The increment share is part of the plan only within the usable clock (F-23): an increment
    // larger than the clock must not make soft (or hard) the whole clock.
    let soft = usable
        .saturating_div(mtg)
        .saturating_add(inc / 2)
        .min(usable)
        .max(floor)
        .min(t);
    let cap = t.saturating_sub(reserve / 2).max(soft);
    let hard = soft
        .saturating_mul(4)
        .min(usable / 2)
        .min(cap)
        .max(soft)
        .min(t);
    (soft, hard)
}

/// Nodes per second for an `info nps` value. A search that has taken 0 ms is reported as if it took
/// 1 ms, so the value is always a rate. The old fallback printed the bare node count (F-35).
fn nps_of(nodes: u64, elapsed_ms: u64) -> u64 {
    nodes.saturating_mul(1000) / elapsed_ms.max(1)
}

/// The UCI score string for a search score: `mate N` inside the mate band, else `cp N`.
pub fn format_score(score: i32) -> String {
    // Scores at/above MATE_SCORE are forced-mate scores; anything beyond MATE_SCORE
    // (or far below) is clamped — it cannot represent a real position evaluation.
    // The mate band is the shared `eval::MATE_BOUND` (MATE_SCORE - MAX_PLY): every mate the
    // search can reach is inside it, so a long mate is reported as `mate N`, never as `cp`.
    if score >= MATE_BOUND {
        let d = ((MATE_SCORE - score + 1) / 2).max(0);
        format!("mate {d}")
    } else if score <= -MATE_BOUND {
        let d = ((MATE_SCORE + score + 1) / 2).max(0);
        format!("mate -{d}")
    } else {
        format!("cp {score}")
    }
}

/// Entry point: run the UCI loop on stdin/stdout.
pub fn run_uci() {
    let mut engine = UciEngine::new();
    engine.run();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn elo_to_skill_maps_the_documented_range_linearly() {
        assert_eq!(elo_to_skill(UCI_ELO_MIN), 0);
        assert_eq!(elo_to_skill(UCI_ELO_MAX), SKILL_FULL_LEVEL);
        // Out-of-range requests clamp to the endpoints, never panic.
        assert_eq!(elo_to_skill(0), 0);
        assert_eq!(elo_to_skill(u32::MAX), SKILL_FULL_LEVEL);
        // Monotone non-decreasing across the whole range (a GUI strength slider must
        // never make the engine weaker by asking for a stronger opponent).
        let mut prev = 0u32;
        for elo in (UCI_ELO_MIN..=UCI_ELO_MAX).step_by(17) {
            let s = elo_to_skill(elo);
            assert!(s >= prev, "elo {elo} regressed the skill mapping");
            prev = s;
        }
    }

    #[test]
    fn effective_skill_honors_both_knobs() {
        let mut e = UciEngine::new();
        assert_eq!(
            e.effective_skill(),
            SKILL_FULL_LEVEL,
            "default is full strength"
        );
        e.skill_level = 5;
        assert_eq!(e.effective_skill(), 5, "Skill Level alone");
        e.uci_limit_strength = true;
        e.uci_elo = UCI_ELO_MAX; // maps to full skill: min() keeps the explicit level
        assert_eq!(
            e.effective_skill(),
            5,
            "UCI_Elo cannot RAISE the skill above Skill Level"
        );
        e.uci_elo = UCI_ELO_MIN; // maps to skill 0
        assert_eq!(e.effective_skill(), 0, "UCI_Elo can lower the skill");
    }

    /// CodeRabbit review on PR #31: the value must be taken from the original line —
    /// rejoining whitespace-separated tokens collapses runs inside a path.
    #[test]
    fn setoption_value_substring_preserves_internal_whitespace() {
        assert_eq!(
            setoption_value_substring("setoption name Book File value /tmp/my  book.txt"),
            "/tmp/my  book.txt",
            "double spaces inside the value must survive"
        );
        assert_eq!(
            setoption_value_substring("setoption name Book File value   /tmp/x.txt  "),
            "/tmp/x.txt",
            "separator runs around the value are trimmed, inner runs are not"
        );
        assert_eq!(
            setoption_value_substring("setoption name Ponder value true"),
            "true"
        );
        assert_eq!(setoption_value_substring("setoption name Clear Hash"), "");
        assert_eq!(
            setoption_value_substring("setoption name Book File value"),
            ""
        );
        assert_eq!(
            setoption_value_substring("setoption name Hash value 64"),
            "64"
        );
    }

    /// RC3 think-time bank: a move that comes in under its soft budget banks the saving.
    #[test]
    fn time_bank_accrues_sub_soft_savings() {
        assert_eq!(update_time_bank(0, 5_300, 3_400), 1_900);
        assert_eq!(update_time_bank(1_000, 5_300, 3_400), 2_900);
    }

    /// A move that overspends its soft budget draws the bank back down, never below zero.
    #[test]
    fn time_bank_repays_overspend_but_never_goes_negative() {
        assert_eq!(update_time_bank(2_000, 5_300, 7_000), 300);
        assert_eq!(update_time_bank(2_000, 5_300, 40_000), 0);
    }

    /// The bank is capped: a long game cannot bank unbounded credit.
    #[test]
    fn the_bank_math_survives_extreme_arguments_without_losing_credit() {
        // The documented formula is `bank + soft - spent` clamped to [0, CAP]:
        // computing the saving first keeps the credit when the intermediate sum
        // would saturate (CodeRabbit review 2026-12-07).
        assert_eq!(update_time_bank(u64::MAX, 1_000, u64::MAX), 1_000);
        assert_eq!(update_time_bank(u64::MAX, 500, u64::MAX), 500);
        // Ordinary savings, debit and floor behavior are unchanged.
        assert_eq!(update_time_bank(100, 50, 20), 130);
        assert_eq!(update_time_bank(100, 20, 50), 70);
        assert_eq!(update_time_bank(100, 20, 500), 0);
    }

    #[test]
    fn time_bank_is_capped() {
        assert_eq!(
            update_time_bank(TIME_BANK_CAP_MS - 1, 5_300, 0),
            TIME_BANK_CAP_MS
        );
        assert_eq!(
            update_time_bank(TIME_BANK_CAP_MS, 5_300, 0),
            TIME_BANK_CAP_MS
        );
    }

    /// The RC3 budget invariant over a game: total overspend is bounded by total savings.
    /// Calm opening moves bank; the critical move may then draw the bank and more is
    /// impossible — this is the shape of the 2026-12-06 evidence (14 s burned on stable
    /// opening moves while the game-deciding move got 2.0 s).
    #[test]
    fn time_bank_bounds_the_game_level_overspend() {
        let mut bank = 0u64;
        let mut net = 0i64; // sum of (spent - soft) across moves
                            // 5 calm moves: each banks 1.9 s (soft 5.3, spent 3.4).
        for _ in 0..5 {
            bank = update_time_bank(bank, 5_300, 3_400);
            net += 3_400 - 5_300;
        }
        assert_eq!(bank, 9_500);
        // The critical move draws the whole bank (spends 5.3 + 9.5 = 14.8 s).
        bank = update_time_bank(bank, 5_300, 14_800);
        net += 14_800 - 5_300;
        assert_eq!(bank, 0);
        // Net over the 6 moves: the overspend never exceeded the earlier savings.
        assert_eq!(net, 0);
    }

    /// The think-time bank is game state: `ucinewgame` must reset it, or banked
    /// savings leak across games in a persistent UCI process (uci-lifecycle audit
    /// 2026-12-07).
    #[test]
    fn ucinewgame_resets_the_think_time_bank() {
        let mut e = UciEngine::new();
        e.handle_line("ucinewgame");
        e.handle_line("position startpos");
        e.handle_line("go depth 3 wtime 12000 btime 12000 winc 1000 binc 1000");
        std::thread::sleep(std::time::Duration::from_millis(30));
        e.handle_line("stop");
        assert!(e.time_bank_ms > 0, "the move accrued some bank");
        e.handle_line("ucinewgame");
        assert_eq!(e.time_bank_ms, 0, "bank leaked across games");
    }

    /// The accrual must charge the move's own think time only. The result is
    /// collected later — in a real game after the opponent's think — and that gap
    /// must not drain the bank. Before 2026-12-07 the window ran from search start
    /// to collection, so the opponent's think silently clamped the bank at 0 and
    /// disabled the criticality extension outside replay scripts.
    #[test]
    fn bank_accrual_excludes_the_time_after_bestmove() {
        let mut e = UciEngine::new();
        e.handle_line("ucinewgame");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4");
        // wtime 20 s: soft = (20000 - 1250)/40 + inc/2 = 968 ms.
        e.handle_line("go depth 3 wtime 20000 btime 20000 winc 1000 binc 1000");
        // The search completes almost immediately, but its result is collected 5 s
        // later — the way a real game collects it after the opponent's think.
        std::thread::sleep(std::time::Duration::from_millis(5_000));
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4 g8f6");
        let bank = e.time_bank_ms;
        assert!(bank > 600, "the window charged the opponent think");
        // Six more seconds of opponent think after collection must not touch it.
        std::thread::sleep(std::time::Duration::from_millis(6_000));
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4 g8f6");
        assert_eq!(e.time_bank_ms, bank, "post-collection think drained bank");
    }

    /// `search_stop_and_rerun` (F-24) replaced a pure stop with `ponderhit` to
    /// reuse the search. An UNCONVERTED ponderhit (nothing pondering) must not
    /// touch `bank_move`: before 2026-12-07 it wrote the hit's pair
    /// unconditionally, and for a stray hit that pair is `None` (it is only
    /// prepared for a real ponder hit), so the move in flight's pending accrual
    /// was silently discarded.
    #[test]
    fn a_stray_ponderhit_does_not_discard_the_move_in_flights_accrual() {
        let mut e = UciEngine::new();
        e.handle_line("ucinewgame");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4");
        // wtime 20 s: soft = (20000 - 1250)/40 + inc/2 = 968 ms. Only our-clock
        // moves arm the accrual (cmd_go), which is what the stray hit must not eat.
        e.handle_line("go depth 3 wtime 20000 btime 20000 winc 1000 binc 1000");
        e.handle_line("ponderhit");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4 g8f6");
        let bank = e.time_bank_ms;
        assert!(bank > 600, "the stray ponderhit consumed the accrual");
        e.handle_line("ucinewgame");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4");
        // Depth 30 cannot finish inside the assertion window (milliseconds), so the
        // pending accrual is still in flight when the hits arrive: a completed worker's
        // collection empties `bank_move` legitimately and would race the assertion.
        e.handle_line("go depth 30 wtime 20000 btime 20000 winc 1000 binc 1000");
        e.handle_line("ponderhit");
        e.handle_line("ponderhit");
        assert!(e.bank_move.is_some(), "a repeated hit clobbered it");
        // Teardown: the depth-30 search is still running; stop it before the test ends.
        e.handle_line("stop");
    }

    /// The accrual happens exactly once per move: collecting the same result twice
    /// cannot double-credit the bank. Pinned after the 2026-12-07 audit verified
    /// `bank_move.take()` + the single collection funnel (`cmd_position`/`cmd_go`/
    /// `cmd_stop`/`cmd_ponderhit` all call `stop_and_join`, which takes the pair).
    #[test]
    fn bank_accrual_happens_exactly_once_per_move() {
        let mut e = UciEngine::new();
        e.handle_line("ucinewgame");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4");
        e.handle_line("go depth 3 wtime 12000 btime 12000 winc 1000 binc 1000");
        e.handle_line("stop");
        let bank1 = e.time_bank_ms;
        assert!(bank1 > 0, "no accrual happened on collection");
        // A second collection without a new search must not accrue again.
        e.handle_line("stop");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4 g8f6");
        let bank2 = e.time_bank_ms;
        assert_eq!(bank2, bank1, "collection double-accrued");
    }

    /// A restarted `go` accrues the interrupted move exactly once, before the next
    /// move's accrual (search_stop_and_rerun, F-24).
    #[test]
    fn a_restarted_search_accrues_the_completed_move_before_the_next() {
        let mut e = UciEngine::new();
        e.handle_line("ucinewgame");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4");
        e.handle_line("go depth 3 wtime 12000 btime 12000 winc 1000 binc 1000");
        // The restart `go` collects and accrues the interrupted move first.
        e.handle_line("go depth 3 wtime 12000 btime 12000 winc 1000 binc 1000");
        let bank1 = e.time_bank_ms;
        assert!(bank1 > 0, "the restart lost the interrupted move");
        e.handle_line("stop");
        let bank2 = e.time_bank_ms;
        assert!(bank2 > bank1, "the second move did not accrue");
        e.handle_line("position startpos moves e2e4 e7e5 g1f3 b8c6 f1c4 g8f6");
        assert_eq!(e.time_bank_ms, bank2, "later collection double-accrued");
    }

    #[test]
    fn movestogo_overflow_saturates_instead_of_falling_back_to_40() {
        // Regression (F-52): a digit-only `movestogo` beyond u64 was rejected and ignored, so the
        // clock planner fell back to 40 moves. It must saturate, like the time values.
        assert_eq!(
            parse_count_saturating("18446744073709551616"),
            Some(u64::MAX)
        );
        assert_eq!(parse_count_saturating("1"), Some(1));
        assert_eq!(parse_count_saturating("-1"), None);
        assert_eq!(parse_count_saturating("abc"), None);
        assert_eq!(parse_count_saturating(""), None);
    }

    #[test]
    fn move_overhead_zero_preserves_the_existing_clock_plan() {
        for side in [WHITE, WHITE + 1] {
            for &(wtime, btime, inc, mtg) in &[
                (0u64, 0u64, 0u64, Some(40u64)),
                (250, 1_000, 20, Some(40)),
                (900_000, 600_000, 30_000, Some(1)),
                (u64::MAX, u64::MAX / 2, u64::MAX, Some(u64::MAX)),
            ] {
                assert_eq!(
                    clock_limits_with_overhead(side, wtime, btime, inc, inc, mtg, 0),
                    clock_limits(side, wtime, btime, inc, inc, mtg),
                    "zero Move Overhead changed the legacy plan"
                );
            }
        }
    }

    #[test]
    fn move_overhead_is_reserved_from_only_the_engine_clock() {
        assert_eq!(
            clock_limits_with_overhead(WHITE, 20_000, 12_000, 100, 200, Some(20), 500),
            clock_limits(WHITE, 19_500, 12_000, 100, 200, Some(20))
        );
        assert_eq!(
            clock_limits_with_overhead(WHITE + 1, 20_000, 12_000, 100, 200, Some(20), 500),
            clock_limits(WHITE + 1, 20_000, 11_500, 100, 200, Some(20))
        );
        assert_eq!(
            clock_limits_with_overhead(WHITE, 1_000, 2_000, 0, 0, Some(40), u64::MAX),
            clock_limits(WHITE, 0, 2_000, 0, 0, Some(40))
        );
    }

    #[test]
    fn move_overhead_option_is_bounded_and_invalid_values_keep_the_previous_setting() {
        let mut engine = UciEngine::new();
        assert_eq!(engine.move_overhead_ms, 0);
        engine.handle_line("setoption name Move Overhead value 5000");
        assert_eq!(engine.move_overhead_ms, MAX_MOVE_OVERHEAD_MS);
        for value in ["5001", "-1", "not-a-number", "18446744073709551616"] {
            engine.handle_line(&format!("setoption name Move Overhead value {value}"));
            assert_eq!(
                engine.move_overhead_ms, MAX_MOVE_OVERHEAD_MS,
                "invalid value {value:?} replaced the valid setting"
            );
        }
        engine.handle_line("setoption name Move Overhead value 0");
        assert_eq!(engine.move_overhead_ms, 0);
    }

    #[test]
    fn ponderhit_uses_the_clock_overhead_snapshotted_at_go() {
        let mut engine = UciEngine::new();
        engine.handle_line("isready");
        engine.handle_line("setoption name Move Overhead value 500");
        engine.handle_line("go ponder wtime 60000 btime 60000 winc 0 binc 0 movestogo 40");
        let limits = engine
            .worker
            .as_ref()
            .expect("ponder search worker")
            .limits
            .clone();
        let expected = clock_limits_with_overhead(WHITE, 60_000, 60_000, 0, 0, Some(40), 500);
        {
            let current = limits.lock().expect("search limits");
            assert_eq!((current.soft_ms, current.hard_ms), expected);
            assert!(current.ponder);
        }
        engine.handle_line("setoption name Move Overhead value 2500");
        engine.handle_line("ponderhit");
        {
            let current = limits.lock().expect("search limits");
            assert_eq!(
                (current.soft_ms, current.hard_ms),
                expected,
                "ponderhit must reuse the setting from the original go command"
            );
            assert!(!current.ponder);
        }
        engine.handle_line("stop");
    }

    #[test]
    fn move_overhead_does_not_change_an_explicit_movetime_budget() {
        let mut engine = UciEngine::new();
        engine.handle_line("setoption name Move Overhead value 5000");
        engine.handle_line("go ponder movetime 10000");
        let limits = engine
            .worker
            .as_ref()
            .expect("ponder search worker")
            .limits
            .clone();
        {
            let current = limits.lock().expect("search limits");
            assert_eq!((current.soft_ms, current.hard_ms), (10_000, 10_000));
            assert!(current.fixed_time);
        }
        engine.handle_line("stop");
    }

    #[test]
    fn clock_limits_never_plan_past_the_usable_clock_with_large_increment() {
        // Regression (F-23): `inc/2` was added after the division and only clamped to the whole
        // clock, so with an increment larger than the clock, soft (and hard) equalled the whole
        // remaining time. A GUI adds the increment only after the move, so such a move could flag.
        // The planned spend must stay within `t - reserve` (the usable clock), for any increment.
        for &(t, inc, mtg) in &[
            (1_000u64, 2_000u64, Some(40u64)),
            (10_000, 20_000, Some(40)),
            (900, 5_000, Some(1)),
            (3_000, 60_000, None),
            (250, 10_000, Some(40)),
        ] {
            let reserve = (t / 16).clamp(300, 8_000);
            let usable = t.saturating_sub(reserve);
            for side in [WHITE, WHITE + 1] {
                let (s, h) = clock_limits(side, t, t, inc, inc, mtg);
                assert!(
                    s <= usable.max(20),
                    "soft {s} plans past usable {usable} (t={t} inc={inc})"
                );
                assert!(
                    h <= usable.max(20),
                    "hard {h} plans past usable {usable} (t={t} inc={inc})"
                );
                assert!(h >= s, "hard {h} below soft {s}");
            }
        }
    }

    #[test]
    fn clock_limits_respect_remaining_time() {
        // 40 moves in 15 minutes (the rating-schedule shape): reserve = 8 s,
        // usable = 892 s, soft = 22.3 s/move, hard = 4*soft = 89.2 s.
        let (soft, hard) = clock_limits(WHITE, 900_000, 900_000, 0, 0, Some(40));
        assert_eq!(soft, 22_300);
        assert_eq!(hard, 89_200);
        // Never exceed the remaining clock; hard >= soft; hard keeps reserve/2 alive.
        for &(t, inc, mtg) in &[
            (0u64, 0u64, Some(40u64)),
            (1, 0, Some(40)),
            (250, 0, Some(40)),
            (3_000, 0, Some(40)),
            (900_000, 0, Some(40)),
            (900_000, 0, Some(1)),
            (900_000, 100, Some(10)),
            (5_000, 0, None),
            (900_000, 0, Some(0)), // movestogo 0 must not panic; treated as >= 1
        ] {
            let (s, h) = clock_limits(WHITE, t, t, inc, inc, mtg);
            assert!(s <= t, "soft {s} exceeds remaining {t}");
            assert!(h >= s, "hard {h} below soft {s}");
            assert!(h <= t, "hard {h} exceeds remaining {t}");
        }
        // Side symmetry: black gets the same limits from its own clock.
        let (sw, hw) = clock_limits(WHITE, 3_000, 250, 0, 0, Some(40));
        let (sb, hb) = clock_limits(WHITE + 1, 3_000, 250, 0, 0, Some(40));
        // t=3000: reserve clamps to 300 ms -> usable 2700 -> soft 67, hard 4*soft=268.
        assert_eq!((sw, hw), (67, 268));
        // t=250: reserve floor 300 > t -> usable 0 -> per-move floor min(20, 250/(4*40)) = 1 ms.
        // (CLOCK-1 amendment F-32: this was (20, 20) under the fixed 20 ms floor, which drained
        // a 250 ms clock; the change is owner-approved and recorded in PREREGISTRATION.md.)
        assert_eq!((sb, hb), (1, 1));
    }

    #[test]
    fn clock_limits_saturate_instead_of_wrapping() {
        // AUDIT-SEARCH-02: `usable / movestogo + increment / 2` overflowed u64 with a huge clock.
        let (soft, hard) = clock_limits(WHITE, u64::MAX, u64::MAX, u64::MAX, u64::MAX, Some(1));
        assert!(hard >= soft);
        assert!(soft > 1_000_000_000, "soft budget wrapped to {soft}");
    }

    #[test]
    fn go_value_parsers_follow_the_documented_boundary_policy() {
        // Pins the policy the comments above state, so a change to it is a deliberate, reviewed edit.
        // A negative time is "already gone": 0 (answer at once), not a dropped token (no limit at all).
        assert_eq!(parse_time_ms("-1000"), Some(0));
        assert_eq!(parse_time_ms("0"), Some(0));
        // A digit-only value past u64 saturates; a non-number is rejected, not guessed.
        assert_eq!(parse_time_ms("18446744073709551616"), Some(u64::MAX));
        assert_eq!(parse_time_ms("abc"), None);
        assert_eq!(parse_time_ms("-"), None);
        assert_eq!(parse_time_ms(""), None);
        // Depth: an overflowing digit string saturates to the i32 range; the caller clamps it.
        assert_eq!(parse_depth("4294967296"), Some(i32::MAX));
        assert_eq!(parse_depth("-4294967296"), Some(i32::MIN));
        assert_eq!(parse_depth("x"), None);
        assert_eq!(parse_depth("-"), None);
        // Move counts: a negative or non-numeric count is refused, never saturated.
        assert_eq!(parse_count_saturating("-5"), None);
        assert_eq!(parse_count_saturating(""), None);
        assert_eq!(
            parse_count_saturating("99999999999999999999999"),
            Some(u64::MAX)
        );
        // `go mate N`: a positive move count no greater than MAX_PLY. Zero, negative, non-numeric
        // and too-large values are refused so the token is ignored (never a silent depth change).
        assert_eq!(parse_mate("1"), Some(1));
        assert_eq!(parse_mate("2"), Some(2));
        assert_eq!(parse_mate("128"), Some(crate::eval::MAX_PLY));
        assert_eq!(parse_mate("0"), None);
        assert_eq!(parse_mate("-3"), None);
        assert_eq!(parse_mate("129"), None);
        assert_eq!(parse_mate("abc"), None);
        assert_eq!(parse_mate(""), None);
    }

    #[test]
    fn bounded_line_reader_splits_lines_and_survives_bad_bytes() {
        use std::io::Cursor;
        let mut input = Cursor::new(b"uci\n\xff\xfe x\r\nlast".to_vec());
        let mut buf = Vec::new();
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, 64),
            Ok(LineRead::Line)
        ));
        assert_eq!(buf, b"uci");
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, 64),
            Ok(LineRead::Line)
        ));
        assert_eq!(
            buf, b"\xff\xfe x",
            "CRLF framing is not part of the line content"
        );
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, 64),
            Ok(LineRead::Line)
        ));
        assert_eq!(buf, b"last", "unterminated final line is still delivered");
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, 64),
            Ok(LineRead::Eof)
        ));
    }

    #[test]
    fn bounded_line_reader_discards_oversized_line_and_resyncs() {
        use std::io::Cursor;
        let mut data = vec![b'a'; 200];
        data.extend_from_slice(b"\nok\n");
        let mut input = Cursor::new(data);
        let mut buf = Vec::new();
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, 50),
            Ok(LineRead::TooLong)
        ));
        assert!(buf.is_empty());
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, 50),
            Ok(LineRead::Line)
        ));
        assert_eq!(buf, b"ok", "the line after an oversized one is read intact");
    }

    #[test]
    fn bounded_line_reader_accepts_max_content_bytes_with_crlf() {
        use std::io::Cursor;
        const MAX: usize = 64;
        let mut data = vec![b'a'; MAX];
        data.extend_from_slice(b"\r\nnext\r\n");
        let mut input = Cursor::new(data);
        let mut buf = Vec::new();

        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, MAX),
            Ok(LineRead::Line)
        ));
        assert_eq!(buf, vec![b'a'; MAX]);
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, MAX),
            Ok(LineRead::Line)
        ));
        assert_eq!(buf, b"next", "the CR is framing, not command content");
    }

    #[test]
    fn bounded_line_reader_rejects_oversized_crlf_content_and_resyncs() {
        use std::io::Cursor;
        const MAX: usize = 64;
        let mut data = vec![b'a'; MAX + 1];
        data.extend_from_slice(b"\r\nnext\r\n");
        let mut input = Cursor::new(data);
        let mut buf = Vec::new();

        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, MAX),
            Ok(LineRead::TooLong)
        ));
        assert!(buf.is_empty());
        assert!(matches!(
            read_bounded_line(&mut input, &mut buf, MAX),
            Ok(LineRead::Line)
        ));
        assert_eq!(buf, b"next");
    }

    #[test]
    fn clock_limits_engine1_no_flag_death_march() {
        // ENGINE-1 regression (FAILURE_LEDGER 2026-11-15): the old clamp(20, 30_000)
        // soft cap pinned soft at 30 s while the remaining clock shrank below the
        // plan, and hard = 6*soft allowed spending down to a ~30 ms clock — ~95% of
        // rating games ended in flag falls. The reserve-bearing budget must complete
        // a full 40-move period with a positive reserve, and no single move may be
        // able to consume the whole usable clock.
        let reserve_of = |t: u64| (t / 16).clamp(300, 8_000);
        // (1) Simulate a full period: spend exactly soft per move (the plan), charge
        //     60 ms of per-move overhead on top (engine elapsed = search + IO).
        let mut t: u64 = 900_000;
        for mtg in (1..=40).rev() {
            let (s, _) = clock_limits(WHITE, t, t, 0, 0, Some(mtg));
            let spent = s + 60; // overhead beyond the planned search time
            assert!(spent < t, "move with mtg={mtg} plans {spent} ms of {t} ms");
            t -= spent;
        }
        assert!(
            t >= 300,
            "period plan spent past the 300 ms reserve floor: {t} ms left"
        );
        // (2) A hard-limited move can never drop the clock below reserve/2.
        for &(tt, mtg) in &[
            (900_000u64, 40u64),
            (900_000, 1),
            (120_000, 7),
            (20_000, 40),
            (1_000, 3),
            (250, 40),
        ] {
            let (s, h) = clock_limits(WHITE, tt, tt, 0, 0, Some(mtg));
            let floor = (reserve_of(tt) / 2).min(tt.saturating_sub(1)).max(1);
            assert!(
                tt.saturating_sub(h) >= floor || h == tt.saturating_sub(1) || h >= tt,
                "hard {h} of {tt} (mtg={mtg}) can flag: survives only {} ms",
                tt - h
            );
            assert!(h >= s, "hard below soft at t={tt} mtg={mtg}");
        }
        // (3) Sudden-death shape (no movestogo, mtg defaults to 40) stays safe as
        //     the clock drains: plan sums stay within the remaining time.
        let mut t: u64 = 60_000;
        for _ in 0..30 {
            let (s, _) = clock_limits(WHITE, t, t, 0, 0, None);
            let spent = s + 20;
            assert!(spent < t, "sudden-death move plans {spent} of {t} ms");
            t -= spent;
        }
        assert!(t > 0);
        // (4) The old death-march trigger: late-period small clock with large mtg
        //     (movestogo lost) must NOT pin soft above the remaining budget.
        let (s, h) = clock_limits(WHITE, 45_000, 45_000, 0, 0, Some(40));
        assert!(s <= 45_000 / 8 + 1, "soft {s} overspends a starved period");
        assert!(
            h <= 45_000u64.saturating_sub(300),
            "hard {h} unsafe at 45 s/40"
        );
    }

    #[test]
    fn info_nps_is_a_rate_when_no_time_has_passed() {
        // F-35: `info ... nodes 43 nps 43 time 0` printed the node count as the rate.
        assert_eq!(nps_of(43, 0), 43_000);
        assert_eq!(nps_of(146, 1), 146_000);
        assert_eq!(nps_of(146, 2), 73_000);
        assert_eq!(nps_of(u64::MAX, 0), u64::MAX);
    }

    #[test]
    fn clock_floor_f32_short_clock_keeps_reserve_over_a_period() {
        // F-32 regression (FAILURE_LEDGER F-32; CLOCK-1 amendment). With the fixed 20 ms floor,
        // a 300 ms or 1000 ms sudden-death clock spent 20 ms per move (plus overhead) and flagged
        // in self-play (300 ms: 3 of 3 games; 1000 ms: 2 of 3). Over a 40-move period at 2 ms
        // overhead per move, the clock must keep at least half of its reserve.
        for &t0 in &[300u64, 500, 800, 1_000, 1_100] {
            let reserve = (t0 / 16).clamp(300, 8_000);
            let mut t = t0;
            for _ in 0..40 {
                let (s, _) = clock_limits(WHITE, t, t, 0, 0, None);
                let spent = s + 2;
                assert!(spent < t, "move plans {spent} ms of {t} ms (start {t0})");
                t -= spent;
            }
            assert!(
                t >= reserve / 2,
                "40 moves from {t0} ms left {t} ms, below half the {reserve} ms reserve"
            );
        }
    }

    #[test]
    fn clock_floor_f32_exact_values_below_the_old_floor_range() {
        // Values from the formula (reserve, usable, floor = clamp(t/(4*mtg), 1, 20)):
        //  300 ms: reserve 300, usable 0 -> floor 1 -> soft 1; hard 1.
        // 1000 ms: reserve 300, usable 700 -> soft 700/40 = 17 (floor 6 does not bind); hard 68.
        // 800 ms: reserve 300, usable 500 -> soft 12; hard 48.
        assert_eq!(clock_limits(WHITE, 300, 300, 0, 0, Some(40)), (1, 1));
        assert_eq!(clock_limits(WHITE, 1_000, 1_000, 0, 0, Some(40)), (17, 68));
        assert_eq!(clock_limits(WHITE, 800, 800, 0, 0, Some(40)), (12, 48));
        // The floor is capped at 20 ms and does not change clocks at or above 3.2 s (default 40).
        assert_eq!(clock_limits(WHITE, 3_000, 3_000, 0, 0, None), (67, 268));
    }

    #[test]
    fn clock_floor_f32_huge_movestogo_does_not_overflow() {
        // The floor computes 4 * movestogo; a huge movestogo must saturate, not overflow.
        let (s, h) = clock_limits(WHITE, 1_000, 1_000, 0, 0, Some(u64::MAX));
        assert!(s >= 1 && s <= h && h <= 1_000, "soft {s} hard {h}");
        let (s0, h0) = clock_limits(WHITE, 0, 0, 0, 0, Some(40));
        assert_eq!((s0, h0), (0, 0));
    }

    #[test]
    fn ponderhit_requests_node_cap_rebase() {
        const CAP: u64 = 100_000;
        let mut engine = UciEngine::new();
        let limits = Arc::new(Mutex::new(SearchLimits {
            max_nodes: CAP,
            infinite: true,
            ponder: true,
            ..SearchLimits::default()
        }));
        let (done_tx, done) = channel();
        let worker_thread = thread::spawn(|| {});
        let eval_gen = engine.eval_gen;
        engine.worker = Some(WorkerHandle {
            join: worker_thread,
            done,
            stop: Arc::new(AtomicBool::new(false)),
            limits: limits.clone(),
            parallel_nodes: None,
            hold: Arc::new(AtomicBool::new(true)),
            printed: Arc::new(AtomicBool::new(false)),
            fallback: None,
            consumed: Arc::new(AtomicBool::new(false)),
            flush: Arc::new(Mutex::new(())),
            eval_gen,
        });

        engine.handle_line("ponderhit");

        let shared = limits.lock().unwrap();
        assert!(!shared.ponder, "ponderhit must clear the ponder state");
        assert!(
            !shared.infinite,
            "a finite node cap must become active after ponderhit"
        );
        assert!(
            shared.rebase_nodes_on_hit,
            "ponderhit must signal the search thread to rebase the spent node cap"
        );
        drop(shared);
        let worker = engine.worker.take().expect("fake worker");
        worker.join.join().expect("fake worker thread exits");
        drop(done_tx);
    }
}

#[cfg(test)]
mod init_tests {
    use super::*;
    use crate::tt::{StoreRequest, BOUND_EXACT, BOUND_NONE};

    fn req() -> StoreRequest {
        StoreRequest {
            key: 0x1234_5678_9abc_def0,
            best_move: None,
            score: 42,
            depth: 3,
            bound: BOUND_EXACT,
            ply: 0,
            halfmove: 0,
            ext_remaining: 3,
        }
    }

    fn has_entry(engine: &mut UciEngine) -> bool {
        let r = req();
        engine
            .tt
            .as_mut()
            .expect("tt allocated")
            .probe(r.key, r.ply, r.halfmove, r.ext_remaining)
            .bound
            != BOUND_NONE
    }

    /// A `go` before the first `isready` stores cold-evaluation scores (no KPK
    /// overlay) in the TT; the TT key does not encode the evaluator state. The
    /// first `isready` of an engine must drop those entries (review 2026-12-04),
    /// while later `isready` handshakes leave the TT alone.
    #[test]
    fn the_first_isready_drops_pre_init_search_state() {
        let mut e = UciEngine::new();
        e.tt.as_mut().expect("tt allocated").store(req());
        assert!(has_entry(&mut e), "the pre-init search state is stored");
        e.handle_line("isready");
        assert!(
            !has_entry(&mut e),
            "the first isready invalidates pre-init entries"
        );
        e.tt.as_mut().expect("tt allocated").store(req());
        e.handle_line("isready");
        assert!(has_entry(&mut e), "a later isready keeps the TT intact");
    }

    /// Scenario 1 (2026-12-05 lifecycle review): engine-owned cold TT
    /// invalidation through the generation bookkeeping that also drives the
    /// worker-side cases below.
    #[test]
    fn engine_owned_cold_tt_is_invalidated_at_the_first_isready() {
        let mut e = UciEngine::new();
        assert_eq!(e.eval_gen, 0, "a fresh engine is pre-init");
        e.tt.as_mut().expect("tt allocated").store(req());
        e.handle_line("isready");
        assert_eq!(e.eval_gen, 1, "the first isready completes initialization");
        assert!(
            !has_entry(&mut e),
            "engine-owned cold entries are dropped at initialization"
        );
    }

    /// Scenario 2 (2026-12-05 lifecycle review): the first `isready` arrives
    /// while a worker owns the TT. The warm-up must not interrupt the active
    /// search, and the cold-evaluator bounds the worker returns must be
    /// invalidated at collection instead of poisoning the warm TT.
    #[test]
    fn cold_tt_in_an_active_worker_is_invalidated_at_collection() {
        let mut e = UciEngine::new();
        e.tt.as_mut().expect("tt allocated").store(req());
        e.handle_line("go infinite");
        assert!(e.tt.is_none(), "the table travels with the worker");
        let stop = e.worker.as_ref().expect("worker").stop.clone();
        e.handle_line("isready");
        assert!(
            !stop.load(Ordering::Relaxed),
            "isready must not stop an active search"
        );
        assert!(
            e.worker.is_some(),
            "isready must not collect or abort an active worker"
        );
        e.handle_line("stop");
        assert!(e.tt.is_some(), "the table is re-homed at stop");
        assert!(
            !has_entry(&mut e),
            "cold-evaluator entries returned by the worker are invalidated"
        );
    }

    /// Scenario 3 (2026-12-05 lifecycle review): the worker has finished and
    /// its TT sits in the result channel uncollected when the first `isready`
    /// initializes the engine. The table is returned after initialization and
    /// must be invalidated then.
    #[test]
    fn cold_tt_in_a_finished_uncollected_worker_is_invalidated_after_init() {
        let mut e = UciEngine::new();
        e.tt.as_mut().expect("tt allocated").store(req());
        e.handle_line("go movetime 1");
        let printed = e.worker.as_ref().expect("worker").printed.clone();
        // A finite search prints bestmove from the worker when it ends, while
        // the result (and the TT) stays in the channel until the engine
        // collects it: that is the finished-but-uncollected state.
        let deadline = Instant::now() + std::time::Duration::from_secs(30);
        while !printed.load(Ordering::Acquire) {
            assert!(Instant::now() < deadline, "the movetime search must finish");
            std::thread::sleep(std::time::Duration::from_millis(1));
        }
        e.handle_line("isready"); // initialization while the TT sits in the channel
        e.handle_line("stop"); // collects the finished worker's state
        assert!(
            !has_entry(&mut e),
            "cold-evaluator entries from an uncollected worker are invalidated"
        );
    }

    /// Scenario 4 (2026-12-05 lifecycle review): repeated `isready` after
    /// initialization never discards valid warm-state TT entries.
    #[test]
    fn repeated_isready_preserves_warm_state() {
        let mut e = UciEngine::new();
        e.handle_line("isready");
        assert_eq!(e.eval_gen, 1, "initialized");
        e.tt.as_mut().expect("tt allocated").store(req());
        e.handle_line("isready");
        e.handle_line("isready");
        assert!(
            has_entry(&mut e),
            "warm-state entries survive repeated isready"
        );
    }
}
