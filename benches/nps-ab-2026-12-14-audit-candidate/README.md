# Corrected audit A/B — baseline vs. candidate

Date: 2026-12-14 UTC. This is the corrected paired run set; an earlier batch was discarded because
it used a `profile-search`-instrumented binary and mislabeled one run. The five standalone baseline
measurements in `benches/nps-ab-2026-12-14-audit-baseline/` established the reference summary, but
are not substituted for the fresh baseline runs in this pair study. All ten paired outputs (both
executables) and the only measurements used below are `runs.tsv` and `run-01.txt` through `run-10.txt`
in this directory.

## Configuration and identities

- Baseline source: clean commit `a8463006e320986057f6e618bc27afd136ef5282`.
- Baseline binary SHA-256: `ac09103ec9bcb9d21ff1e9ab14de71ffbf6adecfda8c30524a903abf09b2432e`.
- Candidate binary SHA-256: `7edbdb802d95e2107bfc2dc44dfcc1fe1a31a58c10f46b29178a7dd1fe63363e`;
  benchmark fingerprint reports source `a8463006e320986057f6e618bc27afd136ef5282-dirty` because the
  candidate had not yet been committed when the binary was built. The candidate executable hash and
  every output are retained; the timing comparison is not a rating or release claim.
- Both binaries were built with Rust 1.100.1, `cargo build --release --locked`, default features,
  the portable target, and no profiling instrumentation. Runs use `taskset -c 0`, one search thread,
  16 MiB hash, the 12-position depth-10 benchmark. Host: Linux x86_64, Intel Xeon Processor @ 2.60
  GHz, 2 visible CPUs.
- All ten outputs report benchmark signature `3bf8b925538adbe2` and exactly 49,989,600 nodes.
- `runs.tsv` gives all ten measurements; `run-01.txt` through `run-10.txt` preserve raw outputs.
  Adjacent pairs alternate execution order (base/candidate, candidate/base, base/candidate,
  candidate/base, base/candidate).

## Results

| Pair | Baseline NPS | Candidate NPS | Candidate change |
|---:|---:|---:|---:|
| 1 | 1,269,822 | 1,277,482 | +0.60% |
| 2 | 1,233,436 | 1,313,372 | +6.48% |
| 3 | 1,238,449 | 1,293,522 | +4.45% |
| 4 | 1,297,022 | 1,271,591 | −1.96% |
| 5 | 1,356,818 | 1,280,814 | −5.60% |

The ratio of mean NPS is **+0.64%** (baseline 1,279,109; candidate 1,287,356); the candidate won
3/5 pairs. This is inconclusive and does **not** establish a robust throughput gain. Preserve the
value-identical signature/node count separately from the noisy wall-time measurement; do not infer
playing strength or Elo from this benchmark.
