# Mission audit — exact-head pinned A/B (baseline vs current PR candidate)

Five interleaved pairs captured 2026-12-15T05:41:10+00:00; this uses only the ten runs in this directory. The separately frozen baseline runs are not mixed into the paired analysis.

## Identities and common conditions

| Arm | Source | Tree | Binary SHA-256 |
|---|---|---|---|
| Baseline | `a8463006e320986057f6e618bc27afd136ef5282` | `66630ca7d84be634a6697e5d356a6e05794f6bb5` | `ac09103ec9bcb9d21ff1e9ab14de71ffbf6adecfda8c30524a903abf09b2432e` |
| Candidate | `e85a122a635520d5232f282404d2fa3552a42bd9` | `424a9668cc4270a5cc47aba0dd7fc273db8e20fb` | `6dc9eddb1ecc8a59299026ae4b189d525b4f20a28e48659a97e383f3d47601ab` |

Rust 1.100.1 (20ddd01716a87c0fcf06ae4752d85a4abc15bcdf); `cargo build --release --locked --offline`; default features; fat LTO; one codegen unit; portable CPU target. Each run used `taskset -c 0 <binary> bench`, one search thread, 12 fixed positions, depth 10, 16 MiB TT. Host and compiler records: `environment.txt`. Order alternates baseline→candidate and candidate→baseline. Raw output and all run metrics are retained here.

## Results

- All ten runs preserved signature `3bf8b925538adbe2` and 49,989,600 nodes: `True`.
- NPS ratio of means: **-0.30%**; ratio of medians: **-0.63%**.
- Median paired candidate NPS change: **-0.63%**; candidate wins **2/5** pairs. Pair deltas: `[-1.125, -0.631, -1.417, 1.641, 0.152]`.
- Interpretation: fixed-benchmark value identity is preserved. Five paired timings are a small, noisy sandbox sample; report only the measured comparison and no general speedup or strength claim.

This benchmark is not playing-strength or rating evidence. It measures only this fixed benchmark on this sandbox. `Move Overhead` affects clock budgeting, not this depth-limited benchmark.
