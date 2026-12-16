# BENCHMARKING.md — measurement policy & infrastructure

## Measurement categories (never conflate)

1. Fixed-node search efficiency (nodes to reach depth at fixed search).
2. Fixed-time playing strength (games, Elo vs pool).
3. NPS / microbenchmarks (mach reproduces only the implementation, not strength).
4. Tactical suite results (e.g., WAC-style puzzles once wired).
5. Rating estimates vs a pinned opponent pool.

## Pinned environment template (record per experiment)

- Commit SHA, binary SHA-256, build flags (`-C target-cpu`? none — portable default), profile.
- UCI options: Hash, Threads, MultiPV.
- Opponent(s): name, version, binary SHA-256, options.
- Time control; opening suite + seed; color-reversal plan; adjudication rules.
- Hardware + OS; date; operator (agent session id).

## Rating policy (see ARCHITECTURE §9)

- Primary reference scale: CCRL 40/15 (i7-4770k equivalence; Stockfish 10 calibration reference;
  ponder disabled; same hash policy; generic opening books). As close as resources permit locally.
- Secondary: CEGT 40/20. **No cross-scale subtraction.**
- **Current gate status (2026-12-14):** `benches/gate-plan.json` preregisters a strict threshold
  whose unrounded calibrated 95% lower bound must exceed 2,000 for Batch A, Batch B, and combined;
  each anchor requires 240 counted games over 60 opening clusters at 40/900. Canonical verification
  is incomplete: `scripts/verify_evidence.py` fails closed at the missing
  `benches/evidence/batchA/topple-0.2.1/games.jsonl`; `benches/evidence/batchB/akimbo-0.1.1/` is
  also absent. The committed raw A/topple-0.2.1 runs cover 236/240 games (shard 5, slots 20–23,
  remains missing); B/akimbo-0.1.1 has no committed confirmatory runs. The other eight planned
  batch/anchor pairs have canonical artifacts, but the entire plan is not verified. The rating gate
  is **NOT PASSED**; no current absolute rating or official CCRL/CEGT claim is made. The current
  `benches/dispatch.json` revision 81 names the missing A/topple shard, but no execution of the
  workflow-dispatch-only `rating-run` is recorded; `benches/evidence-request.json` has an empty
  `runs` array and no collection is pending there. Do not treat benchmark/NPS output as rating
  evidence or create a canonical merge without complete, hash-verified run provenance.
- Earlier probes and estimates remain private, relative measurements. Only evidence meeting
  RATING_PROTOCOL §2–§6 (documented anchors, verified binary SHA-256, complete provenance/replay,
  and passing null controls) may be labelled a *CCRL-anchored (private)* estimate.
- **2026-12-14 audit NPS comparison:** the corrected five-pair pinned A/B preserved signature
  `3bf8b925538adbe2` and 49,989,600 nodes on both executables; ratio of mean NPS was +0.64%, with
  the candidate winning 3/5 pairs. This is inconclusive, not a robust performance gain or strength
  result. Exact binary identities, the raw run table, pair deltas, and the dirty-source fingerprint
  caveat are recorded in `benches/nps-ab-2026-12-14-audit-candidate/README.md`. The earlier
  `profile-search`-instrumented batch is discarded and must not be used.
- **2026-12-14 UCI-hardening follow-up:** frozen pre-change source `efb5dfb4b0bc4ceba0103767fe71f090eca9f6d6`, tree `15f090bdf49cc5527dcddef07a337545b6bb0362`, binary SHA-256 `6ad8809640e65bcebfbf281275d187d9a0ffe75aacd0f3667f1ee31ac92e1b36`. Five pinned baseline runs all had signature `3bf8b925538adbe2` and 49,989,600 nodes; mean 966,783 NPS, median 972,082, best 976,185. The candidate at source `a5bfd28202f562c90cd586e3aed414529e10c836` (binary SHA-256 `c8d1ce9dd7f6356c7abb6e2ad4785f55b2a35b707ebba6520574462f34d92099`) was measured in five interleaved pairs under identical conditions. Signature/nodes matched all 10 runs; mean NPS −0.82%, median +0.95%, 2/5 paired wins: **inconclusive / no demonstrated throughput change**. No strength claim. Exact configuration and raw outputs are in `benches/nps-ab-2026-12-14-followup-baseline/` and `benches/nps-ab-2026-12-14-followup-candidate/`.
- Paired openings, reversed colors, opening-clustered bootstrap CIs, ≥2 confirmation batches,
  staged sample sizes (200–500 / 1,000–2,000 / 4,000–6,600).
- Null controls included (e.g., baseline vs itself must score ≈ 50%).

## Infrastructure in this repo

- `cargo run --release -- bench` — fixed-depth-10 search benchmark over 12 fixed positions; prints
  per-position depth/score/nodes and a total + FNV-1a `bench signature` (deterministic for identical
  engine code; node counts are the regression signal). Early signature history (2026-11-14; later
  results are recorded in their dated `benches/nps-ab-*` artifacts):
  `d790483532d87af0` → `3086f65159758c9d` (2,317,474 nodes; audit fixes) → `f1aceef5a9dbc812`
  (2,367,196 nodes; FIDE ep-hash semantics + castling-origin-king guard) → `fc907eba40b7869f`
  (3,899,001 nodes; draw/TT/delta-prune corrections — NPS cost accepted for soundness) → **re-measured
  2026-11-14 on db174e4 (restored npm toolchain; `cargo run --release --locked -- bench`): signature
  unchanged (`fc907eba40b7869f`, i.e. depth/score/PV line stable) but 2,221,199 nodes @ d10 — a 43%
  node reduction from the per-capture delta-pruning rework — 8.56 s, 259,619 nps on this 2-vCPU
  sandbox. Current CI runs the fixed-depth bench fail-closed and uploads its signature evidence.**
  The stale
  "2,326,103 nodes in ~3.1 s" line was a mixed-build measurement error and has been removed.
- `cargo run --release -- bench_eval` — fixed-node eval micro-benchmark (1000 evals/FEN, ~100–500 ns/eval in sandbox).
- `cargo run --release -- perft <depth> [fen]`.
- `cargo run --release -- uci [uci|perft ...]` — full UCI engine; `go movetime/depth/clocks`, `ucinewgame`, MultiPV, ponder.
- `scripts/match.py` — game runner (UCI subprocess), writes PGN + JSONL records, supports opening files
  (`name|moves` UCI lines), color reversal (paired mode), adjudication via python-chess outcomes,
  timeout/illegal-move forfeits, and wall-clock accounting. Verified end-to-end.
- `scripts/stats.py` — score, Elo difference (logistic model), opening-clustered 95% bootstrap CI
  (bootstrap over opening clusters, not games).
- `scripts/diftest.py` — differential correctness vs python-chess.

## Pinned benchmark opponents

- **Stockfish 19 WASM (lite-single, single-threaded)**, npm package `stockfish@19.0.1`
  (`buildVersion 19`, GPL-3.0), files at `node_modules/stockfish/bin/stockfish-19-lite-single.*`.
  SHA-256 (recorded 2026-11-14): `stockfish-19-lite-single.js` ccb130d7ff29408531c47d859a49f91d59d4f482d05a53eb1a3231a4f624c91a,
  `stockfish-19-lite-single.wasm` ee4f115bdb2d32cadf96cada104a05b5ec257d7ad6f57582190b49bc71f096de.
  (Full-strength `stockfish-19.js` also present: 623ee70a10d6dc202375127b49e2e1822635f9ab07693ae7be28e50a787f6218; `stockfish-19.wasm`: a599d78d72e0722d8895be84aca8b492d12e8bba3cdfcbcbc4a64017888c6667).
  Run via `node`. Used ONLY as a pinned benchmark opponent, never as a code source.
  Invoked with `setoption name Skill Level value <0..20>` to build a strength ladder; CCRL-equivalence
  of any skill level is NOT claimed.
- Location on disk: `/home/user/opponents/` (outside the repository; not committed).

## Completed probes (2026-11-14)

See STATUS.md "Measured strength probes" for the table. Raw evidence: `benches/probe-001-sf19lite-skill0/`
(40 games), `benches/probe-003-sf19lite-skill5/` (40, pre-RFP/CE build, 2026-11-14T03:28:59Z),
`benches/probe-002-sf19lite-skill10/` (40), `benches/probe-004-sf19lite-skill5-rfp/` (40, RFP+CE
build, 2026-11-14T04:26:01Z), `benches/ab-004-rfp-checkext/`
(40 A/B vs pre-change build, movetime 50 ms), `benches/probe-005-postfix-validation/`
(40, post-refactor builds, 100 ms/move; Flawless 24/40 = 0.600, 95% CI [0.463, 0.725],
logistic +70 CI [−26, +168]; engine binary SHA-256 9d7b22d5d1af0c56b0d56f908edd679b8628d90126d2fe5efc3c4faf24144208, git commit 45f8507 in meta.json) — PGN + games.jsonl + meta.json committed.
**Binary-hash caveat:** probe-003 and probe-004 meta.json predate the binary-hashing instrumentation
(added 2026-11-14); they record the probe command line but NOT the probed binary's SHA-256 or the
git commit — their engine identity rests on the recorded cmd + timestamps, not a verifiable hash.
New batches record `white_artifact`/`black_artifact` ({binary path, sha256}) and `git_commit` in
meta.json (see `scripts/match.py`). Method limitations (honest): fixed 100 ms/move, single pinned
WASM opponent, no CCRL-equivalent TC, Skill Level ≠ Elo, 2 vCPU sandbox, bootstrap CIs over 20 opening
clusters only.

## Historical status snapshot (2026-11-14; superseded)

At this date no anchor games had been run and the anchor pool was only a template. This snapshot is
preserved as historical context; the current gate-plan/evidence status is documented under the
`Rating policy` section above.

## Raw evidence retention

`benches/<experiment-id>/` contains: PGN, JSONL, match config (meta.json incl. binary SHA-256 +
git commit for new batches), engine logs, stats output. Never overwrite; `scripts/match.py` refuses
to write into a directory holding non-empty batch artifacts, and new batches go in new directories.

## Initial rating pre-registration snapshot (2026-11-14; superseded)

The initial template below was later superseded by the committed `benches/anchor-pool.json` and
`benches/gate-plan.json` (see the current status under `Rating policy` above). Historical files
remain for provenance.

- `benches/rating-openings-batchA.txt`, `benches/rating-openings-batchB.txt` — 60 distinct,
  FEN-legality-verified opening lines each, curated 2026-11-14 from standard opening theory,
  **mutually disjoint**; every line is played as an AB/BA pair (exact color reversal). Batch B is
  used for the independent confirmation batch.
- `benches/anchor-pool.template.json` — schema template for the anchor descriptor embedded in
  batch manifests via `scripts/match.py --anchor-json`. Contains NO anchor values; filling it with
  independently verified CCRL 40/15 or CEGT 40/20 data is a prerequisite for any gate run.
- Batch manifest (`meta.json`) now records: binary SHA-256 for launcher AND every hashed artifact
  (including WASM loaded dynamically, via `--white-artifact`/`--black-artifact`), git commit, CPU/RAM/OS,
  hostname, python version, full adjudication rules, color-pairing rule, and (with `--anchor-json`)
  the complete anchor-pool descriptor. `scripts/match.py` refuses to start unless the anchor pool
  passes the schema check.
## 2026-11-17 — reduced sample design and runner telemetry

RATING-100 reduces the proposed counted sample from 2,040 to 100 games per anchor per batch: 50 opening clusters × one paired repetition × AB/BA. For three anchors and two disjoint batches the arithmetic is 12,240 → 600 counted games (95.0980%). This is a design/sample-count reduction only; it is not evidence of faster chess search, higher games-per-hour, or a stronger engine.

The new workflow records per-shard `/usr/bin/time -v` output and pre/post cgroup values including CPU quota (`cpu.max`), throttling counters (`cpu.stat`), effective cpuset and memory limit. Future throughput reports must compare elapsed wall time, user/system CPU, peak RSS, cpu throttling, runner model/image, actual shard count/concurrency and counted-game totals. Do not infer a concurrency win from vCPU labels alone.

The 100-game design is currently **BLOCKED** for confirmatory use: selected-subset variance is available for only two screening anchors; the third-anchor covariance and disjoint Batch-B cluster distribution remain unmeasured. Near a 2,100 Elo true-rating alternative, the sensitivity analysis shows only ~63–77% power for all three lower-bound conditions without variance inflation, ~22–31% at 1.5× cluster SD and ~8.7–12.4% at 2×. The registered strict 95% lower-bound rule and both null controls are unchanged.

## 2026-11-17 — ENGINE-2 SEE-ordering candidate (preliminary hosted build)

- Candidate source: the RATING-100 / SEE-ordering implementation commit. The SEE change is limited to capture ordering; no SEE-based quiescence pruning is used.
- Hosted Ubuntu fixed-depth-10 bench signature: `141943aa23b3fc68` (12 fixed positions, 2,530,885 nodes in 7.09 s on the recorded runner). This is a deterministic implementation fingerprint, not a playing-strength or throughput comparison.
- The earlier `fc907eba40b7869f` signature belongs to the pre-SEE ordering candidate and is retained only as historical evidence. The anchor verifier now expects the new signature.
- The new candidate binary SHA-256 remains pending a successful exact-head anchor-verification run. No rating games have been dispatched for this candidate.

## 2026-11-17 — reduced-suite byte-integrity correction

The initial reduced-suite bytes were rejected by the Python standard-library selector verifier in CI; no confirmatory work ran. Corrected selector uses hashlib.sha256 over the documented domain-separated normalized original line, selecting the 50 lowest digests and retaining source order. Corrected suite byte hashes: Batch A 5abdcdbddec0f22d7e6eff8974ee402363c8c3df318b8110d7204adf69f5c1df; Batch B ccb4901742eca25b0b10f1a3c9fdfc17b2967a1939c2d7e466c2c5495b6d4253. The power assessment remains BLOCKED; no dispatch is authorized.


## 2026-11-17 — ENGINE-2 identity and power-report scope

- Exact branch tree: source commit 5b63e273d77cfb097f0ad73bc28dda05cc19adad, tree 75bc5633e1466d5abf1f4c7d5999bc4a3915e193.
- Anchor verification run 44066217113 built the matching PR merge tree: bench signature 141943aa23b3fc68; binary SHA-256 168dc0ab22749f8dc7a6be5248cd7426f9f2bfd3fda8077bc6218959ad6e41d7. This is a source/binary identity, not a strength or throughput comparison.
- Current RATING-100 power inputs belong to ENGINE-1 SHA-256 9663697da62e33229d516af3681c442e268287c59d6b97ff2cd13256b564d428. The report is now engine-pinned; the generator checks both SCREEN-2 manifests and raw data hashes, and dispatch tooling refuses any binary SHA mismatch. It cannot authorize ENGINE-2.
- ENGINE-2-specific screening and controls are still absent. No game-count or games/hour performance result has been measured for this candidate.

## 2026-11-20 — S-14 colour-relative move tie-break (current bench reference)

- Change: `relative_move_key` in `src/search.rs` orders equal-score moves by a colour-relative key, so the search
  no longer depends on the side's raw square numbering. Found by `scripts/eval_symmetry_probe.py` (see FAILURE_LEDGER S-14).
- Historical pre-F-56 reference: fixed-depth-10 bench signature `849a85bf7e8e1eba` (12 fixed positions; node counts varied across revisions and machines). It replaced `141943aa23b3fc68` at the time, before the F-56 search correction below.
- Comparison on this change: disabling LMR also makes the depth-4 probe symmetric (0/120), but needs 45,805,850 nodes
  for the same bench (about 18× more nodes, 117 s). LMR stays enabled.
- The `141943aa23b3fc68` entry above is historical and is kept unchanged.


### 2026-11-21 — TT allocation change (F-20, `unsafe` in `src/tt.rs`): before/after

- Script: `/tmp/audit/tt_bench.py` (scratch; not in the repo). For each size: 5 cold starts; `setoption Hash N`, `isready`;
  the first `go movetime 1` is timed (the table is allocated at the first `go`); RSS is read at idle and after a
  `go movetime 500` search. Linux, 2 vCPU sandbox (not the reference machine).
- Before: release build of the pre-change `src/tt.rs` (`52d6510`). After: working tree at this change.

| Hash MiB | first-go ms before (median) | first-go ms after (median) | idle RSS MiB before / after | RSS after 500 ms before / after |
|---|---|---|---|---|
| 64 | 2.2 | 1.9 | 4.9 / 4.8 | 38.3 / 39.8 |
| 256 | 1.8 | 2.9 | 4.8 / 4.8 | 50.2 / 44.9 |
| 1024 | 2.2 | 2.9 | 4.8 / 4.8 | 49.8 / 33.2 |

- Reading: the allocation stays lazy in both builds (about 2 ms for a table of up to 1 GiB, so pages are not written).
  The RSS-after-search columns vary from run to run in both builds (33–50 MiB); no systematic difference is shown.
  This is a sandbox measurement, not a claim about the reference machine.

## 2026-11-23 — F-56: do not LMR-reduce quiet checking moves

The search now leaves a late quiet move unreduced when it gives check. Independently verified random-game tactical samples showed that LMR hid forced mates in legal positions with more than six pieces; the existing sparse-position exemption did not cover them. The depth-10 fixed benchmark now reports signature `141943aa23b3fc68` and 4,677,558 nodes on this sandbox (vs `849a85bf7e8e1eba` and 4,135,406 nodes immediately before the change, +13.1%). This is a deterministic best-move/node benchmark change and an observed tactical-search correction, not an Elo or general strength claim. Hosted exact-head identity verification is pending until the change is committed and pushed.

## 2026-11-23 — F-57 stop after a proven mate in one

The F-56 follow-up adds a safe single-PV iterative-deepening stop when a completed iteration proves a mate in one; MultiPV still searches alternatives. This resolves a seed-41 gate timeout where the engine had already found mate in one but continued into deeper iterations. The fixed-depth-10 benchmark still has signature `141943aa23b3fc68`; it reports 2,853,010 nodes on this sandbox because mate-in-one positions now stop before depth 10. This node count is not directly comparable with builds that always searched every benchmark position through depth 10.

## 2026-11-23 — F-59 isolated sparse-reply LMR probe

A temporary candidate exempting a quiet move from LMR only when there are at most eight pieces on board and at most two legal replies after the move retained the fixed depth-10 bench signature `141943aa23b3fc68` and 2,853,010 nodes. An all-position reply-count experiment recovered the target but changed performance; it was discarded. Measurements are sandbox-specific and not an Elo claim.

## 2026-11-23 — F-60 root-only low-reply LMR experiment

On the same three legal-game tactical samples (272 oracle-proven mates in one/two), F-59: 144,806,495 nodes, 5 score mismatches; root-only <=11-piece/<=4-reply safeguard: 133,933,543 nodes, 0 mismatches. A full-tree low-reply guard used 241,350,555 nodes on the same sample and was rejected. A separate 100-position sample remained imperfect (F-59 3 misses; root-only candidate 1 miss; 30.95M vs 32.42M nodes). Fixed bench remains `141943aa23b3fc68`, 2,853,010 nodes. These capture-biased legal-game tactical samples are not representative strength tests; timings/nodes are sandbox-specific.

## 2026-11-23 — F-60/F-61 follow-up samples

On two additional seeded legal-game samples (71 oracle-proven mates each), the root-only <=13-piece/<=10-reply safeguard changed mate-score mismatches from 3→0 and 4→1. Against F-59 across all five samples (443 correlated positions), misses were 12→1, nodes 189.2M→209.7M, elapsed ~235s→248s. A remaining 14-piece mate-in-two is recovered by depth 7 but missed at depth 6. Broader root LMR removal was rejected: 21,391,393 nodes vs 2,853,010 on fixed bench, signature changed. Search results are sandbox-specific tactical evidence; no Elo claim.

## 2026-11-23 — F-62 14-piece root guard

The 14-piece safeguard recovered `Bh3 Kh1 Qg2#` at depth 6. On five legal-game oracle samples (443 correlated mate-in-one/two positions), F-62 scored all correctly vs 12 F-59 mismatches, at 211.18M vs 189.19M nodes (+11.6%). Sixth sample had one shared residual in 68 cases. Fixed bench remains `141943aa23b3fc68`, 2,853,010 nodes. Measurement is sandbox-specific; no Elo claim.

## 2026-11-22 — F-67 draw-rule correctness fix

A focused depth-1 UCI regression for an announced fifty-move claim now returns 0 cp where the prior build reported +1268 cp. No benchmark was run to attribute a throughput effect; the change performs a one-time legal move generation at halfmove clock 99 and reuses it through the main-search/qsearch boundary when available. Do not infer performance or Elo impact from this correctness probe. The comprehensive final gate is pending.

### F-67 validation addendum

The updated TT claim-boundary guard and search regression passed targeted tests; no dedicated throughput run was made. The 24-position holdout and saved tactical FEN reruns are correctness probes only and do not support Elo, strength, or broad performance conclusions.

### F-67 comprehensive-gate note

The exact code head passed the full local gate with release SHA-256 `686235c9d5171182fc60668dfa23e518149fce9f6054497a9b4b43aaa0486df0`. This correctness gate does not contain a dedicated performance comparison for F-67; no throughput or Elo attribution is made.

### F-67 audit-head gate rerun

The audit-note-only head also passed the comprehensive local gate and reproduced release SHA-256 `686235c9d5171182fc60668dfa23e518149fce9f6054497a9b4b43aaa0486df0`; this adds no new performance evidence.
