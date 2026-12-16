# Fresh benchmark audit — reviewed Lazy SMP candidate

This report is the post-review rerun for PR #33. The earlier
`ci-release-audit-candidate-2026-12-16/` report remains preserved as evidence for the original
`02285f8` candidate; it is superseded for this reviewed-source comparison.

## Exact identities and protocol

- Frozen baseline: commit `6f86a1393267ad0573f256a134c49d77766ee039`, tree
  `4d6ea751c996be6463333fe5f58827e0e4211db3`, binary SHA-256
  `c8fc1d2db5b42d50c0135f66db6fe6f4a67958e2e946c3f856d6d3d467b9f65b`.
- Reviewed candidate build: commit `0573549f6f0cc2f74faac50eef3ef793eabd2908`, tree
  `cc59f7fdbf3596c62118ad43bdc630071f902a33`, `src/` tree
  `2fc502a0d542605e21b59d304f4f90a71ae00d9c`, binary SHA-256
  `ef5357de6d9d379854b8e6f5a2ae84a5e87698cd0129f52db6a146717668df10`. The last source-changing
  commit is `30c56b2bddc571c4542fca580542ed1743b88951`; the build commit is a later STATUS-only
  descendant with the same `src/` tree.
- Both builds used Rust 1.100.1 (`20ddd01716a87c0fcf06ae4752d85a4abc15bcdf`), the same
  `Cargo.lock` SHA-256 `2ed964d13ea02b0aed4aa3646027e3ed3c596790514d69833cf7c3207acccf0f`, release
  profile (`lto=fat`, one codegen unit), locked/offline dependencies, and no optional features.
- The candidate was built in a clean detached worktree at the exact PR-head commit because the
  in-repository evidence files are untracked during collection. Every measured candidate run
  reports the clean `source_sha` `0573549f6f0cc2f74faac50eef3ef793eabd2908` (no `-dirty` marker).
- Host: x86_64 Linux 6.1.158+, Intel Xeon Processor @ 2.60 GHz. CPUs 0 and 1 are sibling logical
  CPUs on one physical core; the VM exposes two logical CPUs.
- Workload: the same 12 built-in FENs, depth 10, 16 MiB Hash (2,097,152 TT entries), release build.
  Baseline and candidate Threads 1 were pinned to CPU 0; candidate Threads 2 was pinned to CPUs
  0–1.
- Planned sample: ten serial, interleaved baseline/Threads-1/Threads-2 triplets, with the starting
  arm order rotated each pair. No build or other benchmark overlapped the 30-run sample. All raw
  outputs are retained as `run-<pair>-<arm>.txt`.
- `validate_runs.py` verifies all 30 binary/source/toolchain/configuration identities, baseline and
  Threads-1 signature and exact node totals, serial non-overlap, and the prior baseline runs used
  for the aggregate baseline statistics. It regenerates `runs.tsv` and `summary.txt`.
- Reproduction: build the exact baseline commit and candidate build commit above with
  `cargo build --release --locked --offline`, set `BASELINE_BIN` and `CANDIDATE_BIN` to those
  release executables, then run `./run_ab.sh`. The script refuses binary hashes that differ from
  this report.

## Results

| Arm | Runs | Best elapsed (s) | Best printed NPS | Median elapsed (s) | Median printed NPS | Signature / nodes |
|---|---:|---:|---:|---:|---:|---|
| Frozen baseline, Threads 1 (all three baseline samples) | 30 | **37.71** | **1,325,460** | 40.40 | 1,237,260.5 | `3bf8b925538adbe2`, 49,989,600 every run |
| Reviewed candidate, Threads 1 | 10 | **39.31** | **1,271,719** | 41.95 | 1,191,612.5 | `3bf8b925538adbe2`, 49,989,600 every run |
| Reviewed candidate, Threads 2 | 10 | **30.57** | **2,562,607** | 33.02 | 2,363,674 | five observed signatures; helper-work nodes vary |

The 30 baseline runs comprise the ten-run frozen baseline in
`../ci-release-audit-baseline-2026-12-16/`, the ten paired baseline arms in the preserved
pre-review report, and the ten paired baseline arms in this reviewed-candidate sample. All use the
same baseline binary hash, toolchain, workload, host, and CPU-0 affinity. Paired conclusions below
use only the ten baseline/candidate pairs from this report.

Candidate Threads 1 retained the baseline signature and exact node total in all ten runs. It was
faster in five of ten matched pairs. The paired baseline/candidate elapsed ratio (baseline divided
by candidate) had median **0.9970×**, mean **1.0037×**, and range 0.9428×–1.0700×. The paired results
are mixed and close to parity; they do **not** support a single-thread performance-improvement
claim. The candidate best elapsed is 4.24% slower than the 30-run baseline minimum, and its maximum
printed NPS is 4.06% below the baseline maximum; these extrema have unequal sample counts and are
not a substitute for the paired comparison.

Threads 2 completed faster than Threads 1 in all ten matched pairs. The median paired elapsed ratio
(Threads 1 / Threads 2) was **1.2591×** (mean 1.2648×, range 1.1909×–1.3464×). Its median printed
aggregate NPS was 2,363,674 versus 1,191,612.5 for Threads 1. SMP performs additional helper
search, and the two logical CPUs share one physical core, so this is sandbox throughput/scaling
data—not a fixed-work speedup, a claim about other processors, or chess-strength evidence.

The multi-thread signature varied across runs because workers search against a shared table; helper
node totals likewise varied. No strength, rating, or V1-gate conclusion follows from this fixed-depth
benchmark. The V1 registered rating gate remains separate and NOT PASSED.

## Separate preflights and retained diagnostics

- `preflight-thread1.txt`: clean candidate binary, CPU 0, signature `3bf8b925538adbe2`, exactly
  49,989,600 nodes, 43.22 s and 1,156,715 NPS.
- `preflight-thread2.txt`: clean candidate binary, CPUs 0–1, signature `e8df534ec142d30d`, 79,243,965
  total nodes, 30.43 s and 2,604,412 NPS.
- The two `diagnostic-preflight-*-dirty-build.txt` files are intentionally retained but excluded from
  every result above: they came from an earlier local build while the new evidence directory was
  untracked (`source_sha` ended in `-dirty`, binary SHA-256 `5d0be172...`). The reviewed sample and
  clean preflights all use the exact clean binary hash recorded at the top.
- The earlier pre-review sample is not dropped; its raw data remains in the sibling
  `ci-release-audit-candidate-2026-12-16/` directory and its ten baseline arms are included in the
  30-run baseline aggregate above.
