# nps-ab-2026-12-14-final10 — final-head A/B vs frozen baseline

A = baseline binary at `1fef15b` (frozen identity `3bf8b925538adbe2` / 49,989,600).
B = the pre-merge head `7aa45b0` release build (F1–F4 + macro-opt + all review fixes).

Protocol: `run_ab.sh` — 10 interleaved pairs, core-0 pinned, odd pairs A→B / even B→A,
every run asserting the frozen signature + node total. Companion: `../nps-ab-2026-12-14-final/`
(5 pairs, same protocol, noisier small-sample).

Result: mean **+12.43%**, median +10.71%, wins **10/10**, range +6.38%..+21.65%.
Consistent with the macro-opt measurement (`../nps-ab-2026-12-13-macroopt/`: +11.69%
mean, 10/10) — the review fixes changed no bench-path work (identity held exactly).
