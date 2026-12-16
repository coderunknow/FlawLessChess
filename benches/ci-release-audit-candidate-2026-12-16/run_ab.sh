#!/usr/bin/env bash
# Reproduce the frozen single-thread baseline vs. the committed candidate and its SMP mode.
# Run serially on an otherwise idle host; no benchmark may overlap a build or another run.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="$(cd "$(dirname "$0")" && pwd)"
BASELINE_BIN="${BASELINE_BIN:-/tmp/flawless-pr33-audit-baseline-target/release/flawless}"
CANDIDATE_BIN="${CANDIDATE_BIN:-$ROOT/target/release/flawless}"
EXPECTED_BASELINE_SHA="c8fc1d2db5b42d50c0135f66db6fe6f4a67958e2e946c3f856d6d3d467b9f65b"
EXPECTED_CANDIDATE_SHA="3833c984851ef0fd7b2c7da2275bfda7dae1028949d70cce51a0b9be0dd11121"

[[ -x "$BASELINE_BIN" ]] || { echo "baseline binary missing: $BASELINE_BIN" >&2; exit 2; }
[[ -x "$CANDIDATE_BIN" ]] || { echo "candidate binary missing: $CANDIDATE_BIN" >&2; exit 2; }
[[ "$(sha256sum "$BASELINE_BIN" | cut -d' ' -f1)" == "$EXPECTED_BASELINE_SHA" ]] || {
    echo "baseline binary hash does not match frozen evidence" >&2; exit 2;
}
[[ "$(sha256sum "$CANDIDATE_BIN" | cut -d' ' -f1)" == "$EXPECTED_CANDIDATE_SHA" ]] || {
    echo "candidate binary hash does not match this benchmark record" >&2; exit 2;
}
command -v taskset >/dev/null || { echo "taskset is required for the pinned comparison" >&2; exit 2; }

run_one() {
    local arm="$1"; shift
    local outfile="$OUT/$arm.txt"
    {
        printf 'started_utc=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        local command
        printf -v command '%q ' "$@"
        printf 'command=%s\n' "${command% }"
    } > "$outfile"
    "$@" >> "$outfile" 2>&1
    printf 'finished_utc=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$outfile"
}

# Rotate order across the three arms to reduce systematic warm-up and time-of-day bias.
# Single-thread jobs stay on logical CPU 0 (matching the frozen baseline protocol); SMP uses
# both visible logical CPUs. This VM exposes two logical CPUs on one physical core.
for i in $(seq 1 10); do
    case "$(((i - 1) % 3))" in
        0) order=(baseline thread1 thread2) ;;
        1) order=(thread1 thread2 baseline) ;;
        2) order=(thread2 baseline thread1) ;;
    esac
    for arm in "${order[@]}"; do
        case "$arm" in
            baseline)
                run_one "run-$i-baseline" taskset --cpu-list 0 "$BASELINE_BIN" bench
                ;;
            thread1)
                run_one "run-$i-thread1" taskset --cpu-list 0 "$CANDIDATE_BIN" bench --threads 1
                ;;
            thread2)
                run_one "run-$i-thread2" taskset --cpu-list 0,1 "$CANDIDATE_BIN" bench --threads 2
                ;;
        esac
    done
done
printf 'completed_utc=%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
