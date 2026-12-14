# nps-ab-2026-12-13-macroopt — A/B: baseline vs make-free legality macro-opt build

A = baseline binary at `1fef15b` (frozen identity `3bf8b925538adbe2` / 49,989,600).
B = this branch's release build: F-1..F-4 + search-side fixes + eval cache + the
make-free legality macro-opt (geometric `keeps_legal`; castling candidates keep the
exact make/unmake test — the bench-identity gate caught a wrong-destination-verdict
class in the first geometric version).

Protocol: `run_ab.sh` — 10 interleaved pairs, core-0 pinned, odd pairs A→B / even B→A.
Every run asserts the frozen signature + node total or aborts, so all 20 bench runs
also serve as identity stress tests of the macro-opt build.

Result: mean **+11.69%**, median +11.84%, wins 10/10, range +8.51%..+14.04%.
