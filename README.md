# README — Flawless Chess Engine

An independent, from-scratch chess engine written in Rust. **Not a Stockfish derivative.**

- **Engine name (UCI):** `Flawless`
- **License:** Apache-2.0 (see `LICENSE`)
- **Product:** FlawLessChess · **UCI engine name:** Flawless · **Cargo package:** `flawless` · **Version:** 0.1.0 (pre-V1; tag and GitHub Release pending the gates in FINAL_AUDIT_PROGRESS.md)
- **Status:** pre-V1 (`0.x`). V1 gates NOT met — and **no calibrated absolute rating exists in
  either direction** (it has not been measured; see `STATUS.md`). In-sandbox relative probes vs pinned
  Stockfish 19 WASM (e.g. ~0.44–0.53 score vs Skill 5) are internal trend signals only, never an Elo
  rating. No official CCRL/CEGT rating exists. See `STATUS.md` for the live checklist and
  `CHANGELOG.md` for releases.

## Quick start

```bash
cargo build --release   # Rust ≥ 1.80 (MSRV); rust-toolchain.toml pins 1.100.1
cargo +1.80 build --release   # force the MSRV toolchain instead of the pinned one
./target/release/flawless                  # no arguments: UCI mode on stdin/stdout (for GUIs)
./target/release/flawless uci              # same as above, explicit
./target/release/flawless perft 6          # perft from startpos
./target/release/flawless bench            # fixed-depth-10 single-thread search benchmark
./target/release/flawless bench --threads 2 # same positions with two Lazy SMP workers
./target/release/flawless --help           # list the commands
```

Launching the executable **without arguments starts UCI mode** — the form conventional UCI GUIs use
when they start a custom engine. Explicit subcommands remain available and unchanged.

Commands (CLI): `perft <depth> [fen]` · `divide <depth> [fen]` · `bench [--threads N]` · `bench_eval` · `eval [fen]` · `features` · `moves` · `hash` · `pgn [--format text|json|uci] <file|->` · `kpk-init-status` · `selfcheck` · `uci` · `--version` · `--help` / `-h`.

### PGN import and export formats

`flawless pgn <file|->` validates and replays each game's main line (including games with a `FEN` start header). Comments, NAGs, move numbers, and nested variations are removed; malformed comments/variations and illegal SAN fail explicitly. The default `text` format prints the headers, main-line SAN, and final FEN; its move-number display follows the FEN's side to move and one-based fullmove number (for example, a Black-to-move FEN at move 42 starts with `42...`). FEN fullmove numbers of zero are rejected. `--format json` emits one versioned JSON object per game (JSON Lines) with headers, result, SAN/UCI moves, a ready-to-send UCI `position` command, and final FEN. `--format uci` emits that `position` command on each line, making PGN games easy to replay through the engine's UCI interface. Input `-` reads PGN from stdin.

```bash
./target/release/flawless pgn --format json games.pgn
./target/release/flawless pgn --format uci games.pgn
```

## Using FlawLessChess in a chess GUI

1. Build or download `flawless` (Windows: `flawless.exe`).
2. In the GUI (Arena, Cute Chess, or any UCI client), add an engine, choose the executable, protocol `UCI`.
3. Time controls and `go movetime` are supported. `go movetime N` searches for about N ms.
4. Windows GUI test instructions and a checklist: `docs/WINDOWS_GUI_TEST.md`.

Engine-level playability is checked with a standard UCI client (python-chess): full games play to a legal
end with a real clock, and option handling and protocol replies are tested (`scripts/selfplay_games.py`,
`scripts/uci_protocol_probe.py`). Playing in a graphical GUI has not been verified by the project; see the
release-candidate report.

### UCI book and clock options

`OwnBook` is the advertised, standard book toggle (default `true`); the former `Book` setter remains
accepted as an alias for existing clients. `Move Overhead` accepts 0–5000 ms (default `0`) and reserves
that amount from only the engine's side-to-move clock when deriving a clock-based search budget. It does
not reduce an explicit `go movetime N` budget. For `go ponder` with a clock, `ponderhit` uses the overhead
value captured when that `go` began. For example, a GUI can send `setoption name Move Overhead value 100`
to reserve 100 ms per move for communication and scheduling delay.

### Multithreaded search and benchmarking

The standard UCI `Threads` option accepts 1–64 workers (default 1). Values above the advertised
maximum are rejected without changing the current setting. With more than one worker, the engine
runs Lazy SMP: the primary search owns protocol output and the final result, while helpers use
private histories and share the transposition table and a search-wide node counter. Thus `go nodes N`
remains one aggregate node budget rather than N nodes per worker; a finite ponder budget is rebased at
`ponderhit`. Search scaling depends on the position and hardware, and multi-threaded search is not a
playing-strength claim.

`flawless bench --threads N` runs the same twelve fixed depth-10 positions with N workers (1–64); the
reported configuration includes the worker count. Compare runs only with matching source, toolchain,
position set, depth, Hash, and hardware. The benchmark is a throughput/reproducibility check, not a
rating measurement.

## What works (V1 scope)

Standard chess legal move generation · FEN · PGN import/replay (SAN main line, comments and nested variations) and PGN export from match tooling ·
UCI (MultiPV, Hash, Threads=1..64, ponder, OwnBook, Move Overhead, embedded and external opening books, Skill Level / UCI_LimitStrength / UCI_Elo, UCI_ShowWDL,
Debug Log File) · Lazy SMP with a shared atomic transposition table and aggregate node budget ·
perft · iterative-deepening alpha-beta with aspiration windows, transposition table, quiescence search,
move ordering, null-move pruning, late-move reductions · classical tapered evaluation · exact KPK endgame tablebase · benchmark CLI ·
Windows + Linux release builds · CI.

## What does NOT work / is deferred

NNUE (classical eval only; NNUE is a documented future step) · Chess960 · external Syzygy/DTZ
tablebases · any claim of an official
CCRL/CEGT rating (none exists — all probes so far are in-sandbox internal estimates with pinned
opponents; do not present them as official ratings).

## Documentation map

`ARCHITECTURE.md` (RFC) · `docs/adr/` · `TESTING.md` · `BENCHMARKING.md` · `RESEARCH_ROADMAP.md` ·
`DESIGN_LOG.md` · `AGENTS_LOG.md` · `FAILURE_LEDGER.md` · `STATUS.md` · `CHANGELOG.md` · `AGENTS.md`

## Known limitations (pre-V1)

- `Threads` defaults to 1 and accepts up to 64 workers. Lazy SMP can improve throughput on some
  hardware/positions, but scaling is workload-dependent and is not evidence of playing strength.
- `Hash` accepts 1–1024 MiB. The transposition table is capped at 1 GiB (2^27 entries), so larger values are rejected with an `info string` on stdout. The table size is a power of two, so a request is rounded down (`Hash 100` allocates 64 MiB); the engine prints an `info string` that states the size it allocated.
- A `setoption` sent while a search is running ends that search (its `bestmove` is printed) before the option is applied. UCI expects GUIs to send options only when idle.
- Optional strength/play-style features (all **off by default**; the full-strength search is untouched):
  `Skill Level 0..=20` (default 20 = full strength) weakens play on purpose: a depth cap
  (`6 + level`), a deterministic softmax over root-move scores (seeded by the position hash), and the
  opening book is bypassed below level 20. `UCI_LimitStrength` + `UCI_Elo 1320..=2850` are a GUI-facing
  alias for the same knob (the lower of the two mappings wins). Weak levels still take forced mates and
  only play legal moves.
- `UCI_ShowWDL` (default false) appends a `wdl W D L` per-mille triple to `info` lines (win/draw/loss
  from the engine score, calibrated for display only — never used inside the search).
- `Debug Log File <path>` mirrors the complete UCI traffic (`>> ` sent / `<< ` received) into the given
  file; an empty value closes it and a failure to open keeps the previous log active.
- `go searchmoves` is strict (owner decision, 2026-11-22): the search is restricted to the legal moves the list names. A list with no legal move (illegal, malformed, or stale) answers `bestmove 0000` with an `info string`, and nothing is searched; the engine never widens to other moves. A bare `searchmoves` with no move after it keeps the unrestricted search and is announced. The list ends at the next `go` keyword. The UCI text does not say what an empty intersection means; this is the chosen reading (see DESIGN_LOG 2026-11-22).
- Classical evaluation only; the only internal endgame tablebase is exact KPK; Syzygy/DTZ files are not supported.
- Search strength is not calibrated; no official rating exists.
- Windows artifact integrity and GUI playability are verified only when the release-candidate
  checklist in `docs/audit/2026-11-19-v0.1.0-release-candidate.md` is completed.

## Building on Windows

Install VS Build Tools (C++ workload) or MinGW-w64, plus Rust via rustup, then `cargo build --release`.
Windows builds are exercised by CI (fmt, clippy, tests, release build, UCI handshake, perft sanity).
CI also builds a Windows x64 executable (`x86_64-pc-windows-msvc`) and uploads it as a workflow
artifact named `flawless-windows-x64-<commit-sha>` containing `flawless.exe`, `SHA256SUMS.txt` and
`BUILD-MANIFEST.txt`. These are CI build artifacts, not a GitHub Release; the repository does not
publish binaries (see `.github/workflows/ci.yml`).
