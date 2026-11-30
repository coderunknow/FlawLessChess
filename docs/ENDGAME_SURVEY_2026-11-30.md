# Endgame tablebases and specialized solvers — survey (2026-11-30)

Registered scope (PR #6 roadmap, docs/ROADMAP_DESIGN_2026-11-30.md §4): survey first; optional
tablebase path with no bundled data and a safe fallback; CGT for pawn endgames only, and only
with provable independence plus tablebase cross-check; heuristics taken from tablebase-derived
data only after independent held-out validation. This document records the survey and the
decisions taken.

## 1. Tablebase formats and libraries

| option | format coverage | license | offline availability | notes |
|---|---|---|---|---|
| **Syzygy (Fathom-style probing)** | WDL (3-5 men) + DTZ (3-6 men), files `.rtbw/.rtbz` | the *specification* is public; Rust ports (`tbsys`/`syzygy-rs` family) are MIT/Apache | crates.io unreachable in the current build environment (allow-listed hosts only) | de-facto standard; probe-only, no generation |
| Nalimov DTZ | up to 6 men, proprietary-era `.emd` | historically encumbered | not considered | legacy |
| Gaviota `.gtb` | up to 5 men with DTM | MIT (libgtb) | C library, FFI needed | DTM useful for mate display |
| Own generation (retrograde) | whatever we generate | ours | fully local | huge effort above 4 men; only path to "heuristics from tablebase" with our own held-out validation |

**Decision:** the integration seam (`src/endgame.rs`) is format-agnostic and named for Syzygy
(`FLAWLESS_TABLEBASE_PATH`), the format most likely to arrive first via a dependency audit. The
reader itself cannot be vendored in this environment (crates.io blocked; a from-scratch Huffman
reader is a multi-thousand-line project that would dwarf the module), so the seam ships with its
safety properties proven and always reports `ProbeResult::Unavailable` until a reader lands.

## 2. Integration design (what shipped)

* **Root-only.** Probe information would classify ROOT moves (WDL) and nothing else: no search
  pruning, no eval constants, no reduction of the legal move set. This keeps the correctness
  contract (all legal moves searched) intact even under a wrong probe.
* **Safe fallback.** Every failure mode — variable unset, path missing, reader absent, position
  out of coverage — returns `Unavailable` and the engine plays exactly as before. Tested.
* **No bundled data.** Tablebases are external user data; the engine never ships any.
* **One read per process.** The path is captured in a `OnceLock` at startup, like the ablation
  mask: no environment re-read mid-search.

## 3. Specialized solvers (survey)

| solver | status in this PR | value | risk |
|---|---|---|---|
| KPK (KP v K) exact win/draw | registered next step | the most common pawn endgame; exact rules are classical (key squares, Réti/Svenni counting) | subtle wrong-win claims would mis-steer root moves — needs a textbook test battery (>= 20 curated positions) + property tests before any use |
| KNK / KBK / KBBK | trivial — already covered by `insufficient_material()` | none beyond FIDE dead positions | none |
| KQK, KRK forced mates | covered by search at low depth | little | none |
| Pawn-only CGT (opposition, triangulation, breakthrough) | **reserved, unimplemented** per scope | provable independence is achievable for isolated families | scope says: only with tablebase cross-check; a generated pawn tablebase is prerequisite |
| "Heuristics from tablebase statistics" | **blocked** | could extend HCE weights | scope requires independent held-out validation first; requires our own generated data (license clean) |

## 4. Registered follow-ups (in order)

1. KPK exact solver + curated test battery + root-only wiring behind the same seam.
2. Dependency audit for a Syzygy probe library once the registry is reachable; wire as the
   first real `ProbeResult` producer with the fallback matrix unchanged.
3. Own retrograde pawn-tablebase generation (4-6 men pawn endings) for the CGT families, with
   tablebase cross-check before any heuristic extraction.
4. Heuristic extraction from (3) with held-out validation per the roadmap §4 gate.

Every stage keeps the seam's fail-closed contract; nothing here may ever alter search
correctness — only root move choice, only with classified information, always falling back.
