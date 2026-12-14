# UCI-hardening follow-up — pinned release A/B

## Question and source identities

Does the UCI option compatibility work alter the fixed-depth search's behavior or throughput at
its defaults? The experiment compares the exact pre-change release binary with the candidate
release binary from the source commit that contains the feature changes.

| Arm | Source commit | Binary SHA-256 |
|---|---|---|
| Baseline | `efb5dfb4b0bc4ceba0103767fe71f090eca9f6d6` | `6ad8809640e65bcebfbf281275d187d9a0ffe75aacd0f3667f1ee31ac92e1b36` |
| Candidate | `a5bfd28202f562c90cd586e3aed414529e10c836` | `c8d1ce9dd7f6356c7abb6e2ad4785f55b2a35b707ebba6520574462f34d92099` |

Candidate source tree at the measured commit: `733509b7b341b8e82f14af7f9d3a12cb744fa9a1`.
The recorded candidate includes the UCI implementation/tests, synchronized docs, and the frozen
pre-change baseline artifact. The benchmark does not exercise UCI option handling during search;
all options are at their defaults.

## Fixed conditions

- Rust `1.100.1 (20ddd01716a87c0fcf06ae4752d85a4abc15bcdf)`, Linux x86_64.
- `taskset -c 0 <binary> bench`; each run executes the same 12 positions at depth 10, one search
  thread, 16 MiB TT (2,097,152 entries), portable release build.
- Five adjacent pairs, alternating order: baseline→candidate, candidate→baseline, repeated.
- Every run was checked against its executable's SHA-256 and embedded source SHA. All 10 runs
  returned signature `3bf8b925538adbe2` and exactly 49,989,600 nodes.
- Raw stdout: `pair-01-baseline.txt` through `pair-05-candidate.txt`; machine-readable values:
  `runs.tsv`.

## Results

| Arm | Mean NPS | Median NPS | Range |
|---|---:|---:|---:|
| Baseline (5 runs) | 976,447 | 966,468 | 959,343–998,969 |
| Candidate (5 runs) | 968,441 | 975,628 | 943,662–986,361 |

Candidate/baseline ratio of means: **−0.82%**. Median ratio: **+0.95%**. Candidate won **2/5**
paired runs; paired deltas were +1.41%, −4.04%, −0.69%, +0.95%, −1.63%. With five noisy sandbox
samples, this is **inconclusive / no demonstrated throughput change**, not a regression or speedup
claim. Fixed-benchmark signature and node-count identity hold in all runs. This is not a strength,
Elo, or rating measurement.
