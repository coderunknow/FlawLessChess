#!/usr/bin/env bash
# Hosted validation runner for the sandbox probe channel (session branch only).
# The development sandbox has no Rust toolchain (static.rust-lang.org is
# unreachable) and cannot read Actions logs, so this script runs the validation
# suite on the hosted runner and writes every diagnostic under probe-out/, which
# the workflow commits back to the session branch.
#
# Usage: scripts/arena_probe_run.sh <out_dir>
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:?usage: arena_probe_run.sh <out_dir>}"
mkdir -p "$OUT"
SUMMARY="$OUT/summary.txt"
: > "$SUMMARY"
cd "$ROOT" || exit 2

FAILS=0
step() {
    local name="$1"; shift
    local t0=$SECONDS
    "$@" > "$OUT/$name.log" 2>&1
    local rc=$?
    local dt=$((SECONDS - t0))
    echo "$name rc=$rc ${dt}s | $(tail -n 1 "$OUT/$name.log" | cut -c1-160)" >> "$SUMMARY"
    [ "$rc" -ne 0 ] && FAILS=$((FAILS + 1))
    return 0
}

E="$ROOT/target/release/flawless"
PY="${PY:-python3}"

echo "commit $(git rev-parse HEAD)" >> "$SUMMARY"
echo "request $(cat probe-request.txt 2>/dev/null)" >> "$SUMMARY"
echo "python $($PY --version 2>&1)" >> "$SUMMARY"

# --- Rust suites (the mandatory set) ---
step fmt cargo fmt --all -- --check
step clippy cargo clippy --release --all-targets -- -D warnings
step build cargo build --release --locked
step test cargo test --release --locked
step bench bash -c "./target/release/flawless bench | tail -3"

# --- Python harness suites (the same list CI runs) ---
for t in scripts/test_*.py; do
    step "py_$(basename "$t" .py)" "$PY" "$t"
done

# --- Engine probes (independent oracles) ---
step perft_startpos bash -c "\"$E\" perft 6 | tail -2"
step perft_random env FLAWLESS_ENGINE="$E" "$PY" scripts/perft_random_differential.py 11 20 3
step legal_differential env FLAWLESS_ENGINE="$E" "$PY" scripts/fuzz_legal_differential.py 31 40
step fen_extremes env FLAWLESS_ENGINE="$E" "$PY" scripts/fuzz_fen_extremes.py 101 400
step uci_protocol "$PY" scripts/uci_protocol_probe.py "$E"
step uci_malformed "$PY" scripts/uci_malformed_probe.py "$E"
step uci_extreme "$PY" scripts/uci_extreme_args_probe.py "$E"
step uci_grammar env FLAWLESS_ENGINE="$E" "$PY" scripts/fuzz_uci_grammar.py 201 100
step interleave "$PY" scripts/fuzz_interleave.py "$E" 25 300 11
step pv_legality "$PY" scripts/pv_legality_probe.py "$E" 120 5 81
step multipv "$PY" scripts/multipv_probe.py "$E" 30 92 4
step tt_bestmove "$PY" scripts/tt_bestmove_probe.py "$E" 400 6 41 1
step searchmoves "$PY" scripts/searchmoves_probe.py "$E" 300 51 3
step mate1 "$PY" scripts/mate1_probe.py "$E" 120 91
step negative_mate "$PY" scripts/negative_mate_probe.py "$E" 12 77
step clock_sweep "$PY" scripts/clock_sweep_probe.py "$E" 60 71
step time_budget "$PY" scripts/time_budget_probe.py "$E"
step fullgame_ep "$PY" scripts/fullgame_en_passant_probe.py "$E" --max-plies 400 --movetime-ms 20
step selfplay "$PY" scripts/selfplay_games.py "$E" /tmp/selfplay --tc 3000+50
step resource "$PY" scripts/resource_probe.py "$E" 1000 16 64 256

# --- Evidence verification against the committed campaign state ---
step verify_evidence "$PY" scripts/verify_evidence.py --plan benches/gate-plan.json --pool benches/anchor-pool.json

echo "FAILS=$FAILS" >> "$SUMMARY"
echo "FAILS=$FAILS"
exit 0
