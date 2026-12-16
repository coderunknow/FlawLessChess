# Fresh benchmark comparison — Lazy SMP candidate

## Exact identities and reproducibility

- Frozen baseline source: commit `6f86a1393267ad0573f256a134c49d77766ee039`, tree `4d6ea751c996be6463333fe5f58827e0e4211db3`; binary SHA-256 `c8fc1d2db5b42d50c0135f66db6fe6f4a67958e2e946c3f856d6d3d467b9f65b`.
- Candidate engine source: commit `02285f81703b12e9ae908239f83c0868feedebfd`, tree `7a0844408b7f7fa79abfce7070dc0bca73a3f6c4`; binary SHA-256 `3833c984851ef0fd7b2c7da2275bfda7dae1028949d70cce51a0b9be0dd11121`.
- Both built with Rust 1.100.1 (`20ddd01716a87c0fcf06ae4752d85a4abc15bcdf`), the same `Cargo.lock` SHA-256 `2ed964d13ea02b0aed4aa3646027e3ed3c596790514d69833cf7c3207acccf0f`, release profile (`lto=fat`, one codegen unit), offline/locked dependencies, and no optional features.
- Fixed suite: the same 12 built-in FENs, depth 10, 16 MiB Hash (2,097,152 TT entries). The baseline and both candidate modes used the same host: x86_64 Linux 6.1.158+, Intel Xeon @ 2.60 GHz, two logical CPUs sharing one physical core.
- Ten interleaved triplets were run serially with rotating arm order. Baseline and candidate Threads 1 were pinned to logical CPU 0; candidate Threads 2 was pinned to CPUs 0–1. No build or other benchmark overlapped the runs.
- Reproduction: build baseline commit `6f86a1393267ad0573f256a134c49d77766ee039` and candidate commit `02285f81703b12e9ae908239f83c0868feedebfd` with the command above, then run `./benches/ci-release-audit-candidate-2026-12-16/run_ab.sh`. The script refuses binaries whose SHA-256 differs from the recorded identities.

## Results

Each primary arm has ten interleaved runs. `runs.tsv` contains the per-run elapsed time, printed NPS, node count, and signature; raw output is `run-<pair>-<arm>.txt`. The prior frozen baseline's ten sequential raw runs remain in `../ci-release-audit-baseline-2026-12-16/`.

| Arm | Runs | Best verified elapsed (s, lower is better) | Best verified NPS (higher is better) | Median elapsed (s) | Median printed NPS | Signature / nodes |
|---|---:|---:|---:|---:|---:|---|
| Frozen baseline, Threads 1 (20 runs including paired recheck) | 20 | **37.71** | **1,325,460** | 39.89 | 1,253,201 | `3bf8b925538adbe2`, 49,989,600 every run |
| Candidate, Threads 1 | 10 | **38.95** | **1,283,439** | 40.70 | 1,228,236.5 | `3bf8b925538adbe2`, 49,989,600 every run |
| Candidate, Threads 2 | 10 | **30.15** | **2,540,885** | 32.37 | 2,395,639 | four observed signatures; helper-work node totals vary |

The frozen baseline's 20-run range combines its pre-implementation ten-run freeze and the ten same-binary baseline arms interleaved with the candidate. For the required best-value comparison, the candidate's best Threads-1 elapsed is 3.29% slower than the baseline minimum, and its maximum NPS is 3.17% below the baseline maximum. More informative paired comparisons show no meaningful single-thread gain: candidate Threads 1 was faster in 4/10 pairs; median paired elapsed speed ratio (baseline/candidate) was 0.9934× and mean was 0.9949× (about 0.5% lower throughput by the paired ratio). The search identity is intact (same signature and exact nodes), but this data does not support a single-thread performance-improvement claim.

Threads 2 completed the same depth-10 suite faster in all ten matched candidate pairs: median paired elapsed ratio (Threads 1 / Threads 2) was **1.267×** (mean 1.243×, range 1.085–1.292×). Its median printed aggregate NPS was 2,395,639 versus 1,228,236.5 for Threads 1. SMP performs additional helper search, so aggregate NPS is not a fixed-work speedup ratio; this result is a sandbox throughput/scaling observation on two hyperthreads of one physical core, not a claim about other processors or chess strength.

The multi-thread signature varied across runs because workers search against a shared table; the one-thread signature and node count stayed identical to the baseline. No strength or rating conclusion follows from this fixed-depth benchmark.

## Non-comparable/preflight runs (retained, not silently discarded)

- `preflight-unpinned-thread1.txt` ran the candidate without CPU affinity (42.60 s, 1,173,432 NPS). It is excluded from the comparison because the frozen baseline protocol pins CPU 0; its output still had the expected one-thread signature and node total.
- `preflight-thread1.txt` is an additional CPU-0-pinned candidate run (41.73 s, 1,198,068 NPS). It is reported separately from the ten preplanned triplets.
- `preflight-thread2.txt` is an additional CPUs-0,1-pinned candidate run (35.07 s, 2,430,427 NPS). It is reported separately from the ten preplanned triplets.

The maximum/minimum comparison above uses all verified same-config baseline runs and the ten preplanned candidate runs; the separately recorded pinned preflights do not change any selected best value. No run was removed from the ten-run paired sample.
