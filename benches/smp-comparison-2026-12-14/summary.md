# Controlled SMP benchmark comparison

- Runs: 10 interleaved pairs; 12 fixed positions at depth 10, 16 MiB Hash.
- The frozen starting-point baseline was **not rerun**; its raw evidence remains in `../nps-ab-2026-12-14-smp-freeze/`.
- Threads 1 is pinned to CPU 0; Threads 2 is pinned to CPUs 0–1. This host exposes two logical CPUs on one physical core.
- Primary comparison metric is elapsed time to complete the same fixed-depth suite. The SMP arm does additional helper work, so its total NPS is not a direct speedup measure.

| Arm | Median seconds | Mean seconds | Min–max seconds | Median NPS | Median nodes | Median fixed-depth time vs frozen baseline |
|---|---:|---:|---:|---:|---:|---:|
| Threads 1 | 47.79 | 47.72 | 45.42–49.08 | 1046081 | 49,989,600.0 | 0.964x |
| Threads 2 | 38.30 | 39.58 | 36.39–47.86 | 2077182 | 79,190,058.5 | 1.203x |

- Candidate Threads 1 signature(s): `3bf8b925538adbe2`.
- Candidate Threads 2 signature(s): `2a212e70a6bb0dd6, 75e06c58df3776ee, a5705924fdd4b5d1, e8df534ec142d30d`.
- Candidate Threads 1 median NPS vs frozen-baseline median NPS: 0.964x.
- Candidate Threads 2 median fixed-depth latency relative to candidate Threads 1: 1.248x (greater than 1 means less elapsed time).
- Interpret these as results for this fixed bench and VM only; they are not chess-strength evidence or a claim about other processors.

| Pair | Threads 1 seconds | Threads 2 seconds | Threads 1 nodes | Threads 2 nodes |
|---:|---:|---:|---:|---:|
| 1 | 49.07 | 39.44 | 49,989,600 | 81,927,706 |
| 2 | 48.78 | 37.95 | 49,989,600 | 80,538,343 |
| 3 | 49.08 | 36.42 | 49,989,600 | 75,659,724 |
| 4 | 46.52 | 36.59 | 49,989,600 | 75,598,357 |
| 5 | 47.69 | 41.58 | 49,989,600 | 80,055,150 |
| 6 | 48.50 | 36.39 | 49,989,600 | 76,951,907 |
| 7 | 47.89 | 44.35 | 49,989,600 | 86,008,398 |
| 8 | 45.42 | 47.86 | 49,989,600 | 77,785,908 |
| 9 | 46.67 | 36.55 | 49,989,600 | 78,324,967 |
| 10 | 47.58 | 38.66 | 49,989,600 | 80,511,068 |
