#!/usr/bin/env bash
set -euo pipefail
source /home/user/.toolchain/sysroot-1.100.1/share/rust-portable/env.sh

ROOT=/home/user/FlawLessChess
BIN=/home/user/FlawLessChess/target/release/flawless
OUT="$ROOT/benches/smp-comparison-2026-12-14"
BASELINE_DIR="$ROOT/benches/nps-ab-2026-12-14-smp-freeze"
RUNS=10
PIN_SINGLE=0
PIN_SMP=0,1
EXPECTED_HEAD=6f86a1393267ad0573f256a134c49d77766ee039
EXPECTED_BIN=8633da6bbf37e336bf9e20d26ec4781f8a41d053a6b2067c40e0bcfccc659364
EXPECTED_SINGLE_SIG=3bf8b925538adbe2
EXPECTED_SINGLE_NODES=49989600

[[ -x "$BIN" ]]
[[ "$(git -C "$ROOT" rev-parse HEAD)" == "$EXPECTED_HEAD" ]]
[[ "$(sha256sum "$BIN" | awk '{print $1}')" == "$EXPECTED_BIN" ]]
[[ -f "$BASELINE_DIR/summary.md" ]]
[[ ! -e "$OUT/environment.txt" ]]

mkdir -p "$OUT"
{
  printf 'captured_utc=%s\n' "$(date -u +%FT%TZ)"
  printf 'experiment=interleaved candidate fixed-depth comparison; no starting-point baseline rerun\n'
  printf 'starting_point_baseline_artifacts=%s\n' "$BASELINE_DIR"
  printf 'starting_point_commit=%s\n' "$EXPECTED_HEAD"
  printf 'starting_point_binary_sha256=%s\n' c8fc1d2db5b42d50c0135f66db6fe6f4a67958e2e946c3f856d6d3d467b9f65b
  printf 'starting_point_median_seconds=46.08\nstarting_point_median_nps=1084953\n'
  printf 'candidate_head=%s\n' "$(git -C "$ROOT" rev-parse HEAD)"
  printf 'candidate_worktree_status=dirty (source changes under test are uncommitted)\n'
  printf 'candidate_source_patch_sha256=%s\n' "$(git -C "$ROOT" diff --binary HEAD -- src tests | sha256sum | awk '{print $1}')"
  printf 'candidate_binary=%s\ncandidate_binary_sha256=%s\n' "$BIN" "$EXPECTED_BIN"
  printf 'bench_command=flawless bench [--threads N]\n'
  printf 'bench_config=depth=10; positions=12; hash_mb=16; fresh table per position\n'
  printf 'arms=Threads 1 pinned to CPU %s; Threads 2 pinned to CPUs %s\n' "$PIN_SINGLE" "$PIN_SMP"
  printf 'runs=%s paired runs; order alternates Threads 1/2 then 2/1\n' "$RUNS"
  printf 'primary_metric=fixed-depth elapsed seconds; parallel NPS is not directly comparable because helpers do additional work\n'
  printf 'build_profile=release; features=default; target=x86_64-unknown-linux-gnu; LTO=fat; codegen-units=1\n'
  printf '\n--- rustc ---\n'; rustc -Vv
  printf '\n--- cargo ---\n'; cargo -V
  printf '\n--- host ---\n'; uname -a
  lscpu | grep -E '^(Model name|CPU\(s\)|Thread\(s\) per core|Core\(s\) per socket|Socket\(s\))'
  printf 'online_cpus='; getconf _NPROCESSORS_ONLN
  printf 'allowed_cpus='; taskset -pc $$ | sed 's/.*: //'
  printf 'load_average='; cat /proc/loadavg
  printf '\n--- starting point baseline summary ---\n'
  cat "$BASELINE_DIR/summary.md"
} > "$OUT/environment.txt"

run_arm() {
  local run="$1" threads="$2" pin="$3" label="$4"
  local output="$OUT/run-${run}-threads-${threads}.txt"
  if [[ "$threads" == 1 ]]; then
    taskset -c "$pin" "$BIN" bench > "$output" 2>&1
    grep -q "bench signature: $EXPECTED_SINGLE_SIG" "$output"
    grep -q "nodes_total: $EXPECTED_SINGLE_NODES" "$output"
    grep -q 'config: name=bench depth=10 positions=12 threads=1 hash_mb=16 tt_entries=2097152' "$output"
  else
    taskset -c "$pin" "$BIN" bench --threads "$threads" > "$output" 2>&1
    grep -q "config: name=bench depth=10 positions=12 threads=$threads hash_mb=16 tt_entries=2097152" "$output"
  fi
  grep -q "binary_sha256: $EXPECTED_BIN" "$output"
  printf 'completed pair %s/%02d: %s\n' "$run" "$RUNS" "$label"
}

for i in $(seq 1 "$RUNS"); do
  idx=$(printf '%02d' "$i")
  if (( i % 2 == 1 )); then
    run_arm "$idx" 1 "$PIN_SINGLE" 'Threads 1 first'
    run_arm "$idx" 2 "$PIN_SMP" 'Threads 2 second'
  else
    run_arm "$idx" 2 "$PIN_SMP" 'Threads 2 first'
    run_arm "$idx" 1 "$PIN_SINGLE" 'Threads 1 second'
  fi
done

python3 - "$OUT" "$RUNS" <<'PY'
import pathlib, re, statistics, sys
out = pathlib.Path(sys.argv[1])
runs = int(sys.argv[2])
pattern = re.compile(r"bench: 12 positions at depth 10 — (\d+) nodes in ([0-9.]+)s \(([0-9]+) nps\)")
rows = {1: [], 2: []}
for run in range(1, runs + 1):
    for threads in rows:
        path = out / f"run-{run:02}-threads-{threads}.txt"
        text = path.read_text()
        m = pattern.search(text)
        assert m, f"missing fixed-depth timing in {path}"
        nodes, elapsed, nps = int(m.group(1)), float(m.group(2)), int(m.group(3))
        sig = re.search(r"bench signature: ([0-9a-f]{16})", text)
        assert sig, f"missing signature in {path}"
        rows[threads].append({"nodes": nodes, "seconds": elapsed, "nps": nps, "signature": sig.group(1)})

baseline_seconds = 46.08
lines = [
    "# Controlled SMP benchmark comparison",
    "",
    f"- Runs: {runs} interleaved pairs; 12 fixed positions at depth 10, 16 MiB Hash.",
    "- The frozen starting-point baseline was **not rerun**; its raw evidence remains in `../nps-ab-2026-12-14-smp-freeze/`.",
    "- Threads 1 is pinned to CPU 0; Threads 2 is pinned to CPUs 0–1. This host exposes two logical CPUs on one physical core.",
    "- Primary comparison metric is elapsed time to complete the same fixed-depth suite. The SMP arm does additional helper work, so its total NPS is not a direct speedup measure.",
    "",
    "| Arm | Median seconds | Mean seconds | Min–max seconds | Median NPS | Median nodes | Median fixed-depth time vs frozen baseline |",
    "|---|---:|---:|---:|---:|---:|---:|",
]
for threads in (1, 2):
    vals = rows[threads]
    seconds = [r["seconds"] for r in vals]
    nps = [r["nps"] for r in vals]
    nodes = [r["nodes"] for r in vals]
    median_s = statistics.median(seconds)
    ratio = baseline_seconds / median_s
    lines.append(
        f"| Threads {threads} | {median_s:.2f} | {statistics.mean(seconds):.2f} | {min(seconds):.2f}–{max(seconds):.2f} | {statistics.median(nps):.0f} | {statistics.median(nodes):,} | {ratio:.3f}x |"
    )

single_s = statistics.median(r["seconds"] for r in rows[1])
smp_s = statistics.median(r["seconds"] for r in rows[2])
lines.extend([
    "",
    f"- Candidate Threads 1 signature(s): `{', '.join(sorted({r['signature'] for r in rows[1]}))}`.",
    f"- Candidate Threads 2 signature(s): `{', '.join(sorted({r['signature'] for r in rows[2]}))}`.",
    f"- Candidate Threads 1 median NPS vs frozen-baseline median NPS: {statistics.median(r['nps'] for r in rows[1]) / 1084953:.3f}x.",
    f"- Candidate Threads 2 median fixed-depth latency relative to candidate Threads 1: {single_s / smp_s:.3f}x (greater than 1 means less elapsed time).",
    "- Interpret these as results for this fixed bench and VM only; they are not chess-strength evidence or a claim about other processors.",
    "",
    "| Pair | Threads 1 seconds | Threads 2 seconds | Threads 1 nodes | Threads 2 nodes |",
    "|---:|---:|---:|---:|---:|",
])
for i in range(runs):
    a, b = rows[1][i], rows[2][i]
    lines.append(f"| {i + 1} | {a['seconds']:.2f} | {b['seconds']:.2f} | {a['nodes']:,} | {b['nodes']:,} |")
(out / "summary.md").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
PY
