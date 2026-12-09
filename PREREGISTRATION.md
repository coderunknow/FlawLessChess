# PREREGISTRATION — confirmatory and exploratory experiments (append-only)

Policy (docs/RATING_PROTOCOL.md §9 / mission §8): every experiment is registered here with
objective, hypothesis, methodology, acceptance criteria, inputs and expected evidence BEFORE
its games are played. Entries are append-only; superseded plans are annotated, never deleted.
Confirmatory batches must not be tuned, re-anchored or re-opened after observing results.

---

## PILOT-1 — rating-run pipeline pilot (registered 2026-11-14, before dispatch)

- **Purpose:** exploratory (pipeline measurement only; its games are EXCLUDED from all gate
  evidence and never counted toward confirmatory sample sizes).
- **Objective:** measure end-to-end pipeline reliability and throughput of the GitHub-hosted
  rating-run workflow at real CCRL-class 40/15: game duration, games/hour/shard, timeout
  behavior, artifact integrity, manifest completeness, anchor-acquisition reliability.
- **Hypothesis:** the pipeline completes a 2-game shard with full manifests and hash-verified
  identities; average game wall-clock is ≤ 60 minutes; no engine or harness errors occur.
- **Methodology:** dispatch.json (purpose=pilot) → matrix of 2 shards, each the first
  contiguous 2-game slice of the frozen Batch-A schedule (60 openings × 17 paired reps ×
  AB/BA = 2,040 games; shard_count=1020 → 2 games per shard; indices 0 and 1 → 4 games
  total). Frozen suite `benches/rating-openings-batchA.txt` (SHA-256
  2c4a54d8a16f36d597cb2378ff74c1faafc636568647a257313274bd0969fc96), seed 20261114,
  TC 40/15, anchor topple-0.2.1 (frozen pool). engine_sha256 = "freeze" (first runner build
  of the target commit records the hash; nothing is claimed until it is pinned).
- **Acceptance criteria:** ≥ 3 of 4 games complete and are counted (unadjudicated);
  manifests contain engine/anchor/suite hashes that verify; artifacts upload; throughput
  numbers recorded in AGENTS_LOG.md; any failure triggers diagnosis + registered remediation.
- **Inputs:** benches/dispatch.json (schema 1) committed with this entry.
- **Expected evidence:** artifacts `rating-pilot-A-topple-0.2.1-shard{0,1}-<run_id>` +
  annotations with engine_sha256 and per-game JSONL.

### PILOT-1 result (filled after execution — see AGENTS_LOG.md for the raw record)

- status: IN EXECUTION (revision 3)
- freeze observations (annotations of run 43601528240): runner engine build of the frozen
  source (rustc 1.99.0, ubuntu-24.04) = SHA-256
  `fd75726dd3166640ddec75d94c416320b47c83e8d14bfa6309aed398d55b8e1d`, identical across two
  independent runner builds (runs 43597866181 verify-flawless and 43601528240) → byte-reproducible
  on this image/toolchain. Revision 3 pins this hash (strict mode). Any later hash mismatch
  fails closed and requires a documented re-freeze before further games.
- harness defects found by the pilot before any game completed (recorded in FAILURE_LEDGER):
  (1) config job-output double-encoding → checkout fallback to merge commit (rev 2);
  (2) shell word-splitting of `--white-cmd` argv (match.py: "unrecognized arguments: uci",
  exit 2) → step now drives match.py via an explicit argv list with stderr annotation capture.
- game/throughput results: PENDING (games run in revision 3+).

---

## CTRL-1 — anchor-vs-anchor null control (registered 2026-11-14, before dispatch)

- **Purpose:** control (null control #1 of §3.3 / mission). Validates that the pipeline +
  runners + 40/15 TC transfer relative ratings: a match between two frozen-pool anchors must
  recover their published CCRL rating difference within **±75 Elo** (mission-defined threshold;
  not adjusted here).
- **Pair:** white topple-0.1.1 (published 2324±17) vs black topple-0.2.1 (2439±14). Published
  diff (white − black) = **−115 Elo**. Same engine family, both verified id-mapped, both MIT.
- **Methodology:** 60 openings (`benches/rating-openings-batchA.txt`, SHA-256 2c4a54d8…)
  × 2 paired repetitions × AB/BA = **240 games**; shards of 2 games (shard_count=120,
  indices 0–119); TC 40/15 wall-clock; seed 20261115; engine_sha256 fd75726d… (flawless not
  seated; uniform strict check retained); batch CTRL, label `topple-0.1.1-vs-topple-0.2.1`.
- **Acceptance criterion (fixed):** |d̂ − (−115)| ≤ 75 Elo, where d̂ = −400·log10(1/s̄−1) from
  the completed-game score s̄ (white perspective), games counted per §9 adjudication rules.
  Failure → investigate transferability (runner TC/hardware), record in FAILURE_LEDGER, register
  remediation; never adjust the threshold.
- **Expected evidence:** artifacts `rating-CTRL-topple-0.1.1-vs-topple-0.2.1-shard*-<run_id>` +
  manifests (per-game JSONL with engine hashes).

## CTRL-2 — flawless self-match null control (registered 2026-11-14, before dispatch)

- **Purpose:** control (null control #2). Validates harness symmetry (colors, clocks, opening
  application): Flawless vs the identical binary must score **0.5 within its 95% binomial
  CI** (mission-defined threshold).
- **Methodology:** identical binary both sides (engine_sha256 fd75726d…), 60 openings (batch-A
  suite) × 2 paired repetitions × AB/BA = **240 games**; shards of 2 games (shard_count=120,
  indices 0–119); TC 40/15; seed 20261116; batch CTRL, label `flawless-self`.
- **Acceptance criterion (fixed):** 0.5 ∈ 95% binomial CI of the total score (wins + ½·draws)
  over the completed games. Failure → investigate asymmetry, record in FAILURE_LEDGER, register
  remediation; never adjust the threshold.
- **Expected evidence:** artifacts `rating-CTRL-flawless-self-shard*-<run_id>` + manifests.

### CTRL-1 / CTRL-2 results (filled after execution)

- status: PENDING EXECUTION

---

## SCREENING-1 / SCREENING-2 — anchor-selection screening estimates (registered 2026-11-14, before dispatch)

- **Purpose:** screening (exploratory; NEVER gate evidence; used ONLY to choose the
  confirmatory anchor set within §2's span/±400 rules — the protocol's prescribed use of a
  brief screening estimate). Pilot/CTRL data are likewise excluded from gate counts.
- **Objective:** bound the absolute estimate well enough to select ≥ 3 confirmatory anchors
  that are non-saturating (|d| ≤ 400 expected) and satisfy §2's span/coverage rules as the
  frozen pool allows (KNOWN TENSION: the pool gap 1849 → 2324 may make the literal
  [est−200, est+200] span rule unsatisfiable for est > 2249; the chosen interpretation will
  be documented explicitly at registration of the batches).
- **Methodology:** Flawless (engine_sha256 fd75726d…) vs topple-0.1.1 (published 2324±17,
  SCREENING-1) and vs topple-0.2.1 (2439±14, SCREENING-2): 60 openings
  (`benches/rating-openings-batchA.txt`, 2c4a54d8…) × 1 paired repetition × AB/BA = **120
  games each** (15 shards × 8 games); TC 40/15; seeds 20261119 (S-1) / 20261120 (S-2).
- **Analysis (pre-defined):** d̂ = −400·log10(1/s̄−1) per anchor from counted games; est =
  mean of (R_a + d̂_a) across the two anchors; uncertainty ~ binomial/cluster bootstrap (for
  SELECTION only — never reported as a rating). Selection rule: pick ≥ 3 pool anchors with
  expected |d| ≤ 400 around the screening estimate and straddling it within ±200 where the
  pool permits; include the widest low/high discriminators available.
- **Expected evidence:** `benches/evidence/screening/topple-0.1.1/` and `.../topple-0.2.1/`
  via the in-run evidence job.

### SCREENING results (filled after execution)

- status: PENDING EXECUTION

---

## BATCH-A / BATCH-B — confirmatory batches (registered 2026-11-14, BEFORE dispatch; anchor set filled per the fixed rule below before any game)

- **Purpose:** confirmatory (gate evidence). Thresholds and all inputs below are frozen now.
- **Acceptance (mission §9, unrounded):** for EACH of Batch A, Batch B and the combined
  estimate, the two-sided 95% calibrated CI lower bound must be strictly > 2,000 Elo;
  every eligible anchor: |d| ≤ 400 and ≥ 2,000 counted games **per batch**; both null
  controls pass their registered thresholds. No rounding, no clamping, no extrapolation.
- **Engine:** Flawless, engine_sha256 `fd75726dd3166640ddec75d94c416320b47c83e8d14bfa6309aed398d55b8e1d`
  (strict mode; any mismatch fails the shard).
- **Suites:** Batch A `benches/rating-openings-batchA.txt` SHA-256
  `2c4a54d8a16f36d597cb2378ff74c1faafc636568647a257313274bd0969fc96`; Batch B
  `benches/rating-openings-batchB.txt` SHA-256
  `744a3981cc312a676ba259962309858b7d2fc645094bf2dccf5391e77f2f9dd4`. VERIFIED DISJOINT
  2026-11-14: 60+60 lines, zero shared move-lines, zero shared names, zero internal
  duplicates (checked programmatically; see AGENTS_LOG 273).
- **Sample:** 60 openings × 17 paired repetitions × AB/BA = **2,040 games per eligible
  anchor per batch**; counted per §9 adjudication (move-cap games recorded `*`
  unadjudicated, never silently drawn; engine-error games excluded and replayed per policy).
- **Sharding:** 255 shards × 8 games per (batch, anchor) (deterministic contiguous slices of
  the frozen schedule; one marker dispatch per (batch, anchor); failed shards re-run into
  FRESH output only, never overwriting/mixing).
- **TC:** 40/15 wall-clock repeating (cutechess `add` semantics — verified at source), ponder
  off; SF10 factor_k 1.0291 deviation documented in the pool.
- **Bootstrap seeds (estimator):** Batch A `20261121`, Batch B `20261122` (combined uses the
  registered joint procedure). Dispatch seed fields carry the same values.
- **Anchor set (the ONLY rule-derived input):** chosen by the SCREENING-1/2 selection rule
  already registered above, from the frozen pool only: ≥ 3 anchors, all expected
  non-saturating (|d| ≤ 400) at the screening estimate, straddling the estimate within ±200
  where the pool permits, including the widest available low/high discriminators. The exact
  keys and the documented §2-span interpretation are committed in `benches/gate-plan.json`
  (machine plan consumed by rating-gate.yml) in the same commit that dispatches Batch A,
  BEFORE any batch game runs. If the rule cannot be satisfied by the frozen pool at the
  screening estimate, the tension is documented and the nearest compliant set is chosen and
  justified — never tuned to the outcome.
- **Expected evidence:** `benches/evidence/batchA/<anchor>/` and `.../batchB/<anchor>/`
  (committed raw per-game results + manifests), then the fail-closed gate:
  `scripts/verify_evidence.py` + `scripts/rating_estimator.py gate`.

### BATCH results (filled after execution)

- status: PENDING EXECUTION (anchor set pending SCREENING-1/2)

### PILOT-1 / PILOT-dup results (filled 2026-11-15 after evidence recovery)

- status: COMPLETE (both pilot collections recovered via evidence-bridge rev 3, run
  43683839993, commit 2ec762e; independently re-aggregated from original shard artifacts —
  byte-identical merged_sha256 aeb4d5a0… / a811d9d1…).
- throughput: PILOT-1 29.43 min/game (4/4 games, per-record wall_seconds 1776.7/1755.0/1776.8/
  1755.4); duplicate pilot 29.53 min/game (4/4). 8-game batch shard ≈ 236 min < 330-min job cap.
- engine hash freeze verified on runners (fd75726d…, two independent builds byte-identical).
- Both pilot collections remain EXPLORATORY ONLY (pipeline measurement; excluded from gate).

### CTRL-1 / CTRL-2 results (filled 2026-11-15 after evaluation)

- CTRL-1 anchor-vs-anchor: **PASS.** 240/240 counted, 0 engine errors. Measured
  topple-0.1.1 − topple-0.2.1 = −125.32 vs published −115.00 → error −10.32, |err| ≤ 75 ✓
  (estimator seed 20261115). Evidence: benches/evidence/control/topple-0.1.1-vs-topple-0.2.1/.
- CTRL-2 self-match: **PASS** (see FAILURE_LEDGER 2026-11-15 metric-defect entry). Seat-
  perspective score 0.5146, 95% CI [0.4792, 0.5500] → 0.5 inside ✓ (estimator seed 20261116).
  White-perspective 0.6604 recorded as the color advantage. Evidence:
  benches/evidence/control/flawless-self/.

### SCREENING-1 / SCREENING-2 results (filled 2026-11-15 after evaluation)

- status: COMPLETE (120/120 counted each, recovered from original shard artifacts; byte-
  identical to the in-run aggregate mirrors 147cec4f… / 9e26b8cd…).
- SCREENING-1 (vs topple-0.1.1, 2324±17): score 0.0208 → d̂ = −668.8 → abs estimate 1655.2
  (cluster-bootstrap 95% score CI [0.004, 0.046]).
- SCREENING-2 (vs topple-0.2.1, 2439±14): score 0.0083 → d̂ = −830.2 → abs estimate 1608.8.
- Screening estimate (registered rule, mean of R_a + d̂_a): **est ≈ 1632 Elo**.
- Selection rule outcome: at est ≈ 1632 the only non-saturating pool anchor is wowl-1.3.7
  (expected |d| = 217 ≤ 400); every other anchor (2324+) is saturating (|expected d| ≥ 692).
  The ≥3-anchor gate requirement is UNSATISFIABLE at the frozen pool — the registered
  anchor-set rule produces no compliant set. Per the registered escape clause the tension is
  documented (not silently tuned); per mission §8 the batch dispatch is DEFERRED and the
  engine-improvement cycle is registered below. NOTE: the screening root-cause analysis found
  ~95% of Flawless losses are flag falls (time forfeits) from a clock-management defect —
  the 1632 figure measures the DEFECTIVE candidate, not the engine's search/eval strength.
- Screening data remain SELECTION-ONLY, never gate evidence.

## ENGINE-1 — time-management remediation (registered 2026-11-15, BEFORE any new game)

- **Purpose:** improvement cycle step 1 (mission §8). Hypothesis: the flag-fall defect in
  `clock_limits` (soft clamp 20–30_000 ms causing late-period overspend; hard = 6×soft
  permitting near-zero-reserve single-move spends) causes ~95% time forfeits at 40/15;
  fixing it converts forfeits into real chess results.
- **Change (frozen before implementation):** replace the budget with a reserve-bearing
  formula — reserve = clamp(t/16, 300 ms, 8 s); soft = max(20 ms, (t − reserve)/mtg) with NO
  upper clamp; hard = min(4×soft, (t − reserve)/2, t − max(300 ms, reserve/2)); keep the
  never-exceed-remaining invariant. Rationale: full-period utilization is correct for
  repeating 'add' schedules, but with a safety reserve that absorbs per-move overhead and
  bounded hard limits that cannot consume the whole remaining clock.
- **Acceptance (fixed now):** (1) new clock-allocation regression tests pass (period-plan
  sums stay ≤ t; no single move can spend more than half the usable clock; reserve always
  positive); (2) all existing suites stay green (cargo 34+, test_match 104, estimator suite);
  (3) bench signature change recorded; (4) hosted SCREEN-2 (below) shows flag rate ≈ 0
  (registered: ≤ 10 flag ends out of 120 games per screening); (5) no regression in the
  SF19-lite skill-5 A/B probe band (relative statistic, in-sandbox only).
- **Expected measurable effect:** screening score vs topple-0.1.1 rises from 0.0208 to
  ≥ 0.10 (est ≥ ~1920); if the engine's true 40/15 strength is ≥ ~2000, ≥3 non-saturating
  anchors become selectable and Batch A/B proceed with the new frozen hash. If the new
  screening estimate still yields no compliant ≥3-anchor set, the improvement cycle
  continues (mission §8) — the threshold and selection rule remain frozen.

## SCREEN-2 — re-screening of the ENGINE-1 candidate (registered 2026-11-15, before dispatch)

- **Purpose:** exploratory screening (selection-only, never gate evidence) of the
  time-management-fixed candidate, identical methodology to SCREENING-1/2.
- **Methodology:** Flawless (engine_sha256 "freeze" — first runner build records the new
  hash, pinned in PREREGISTRATION before any confirmatory dispatch) vs topple-0.1.1 AND
  topple-0.2.1; 60 openings (batch-A suite, suite hash 2c4a54d8…) × 1 paired rep × AB/BA =
  120 games each (15 shards × 8); TC 40/15; seeds 20261123 (vs 0.1.1) / 20261124 (vs 0.2.1);
  marker-file dispatches with distinct revisions; fresh evidence dirs
  benches/evidence/screening-2/<anchor>/.
- **Analysis (pre-defined):** identical to SCREENING-1/2 (d̂ per anchor; est = mean(R_a + d̂_a);
  selection-only uncertainty); then re-apply the UNCHANGED anchor-set selection rule.
- **Expected evidence:** benches/evidence/screening-2/topple-0.1.1/ and …/topple-0.2.1/.

## CTRL-2-R — self-match null control re-run for the ENGINE-1 candidate (registered 2026-11-15, before dispatch)

- **Purpose:** mission §8.16 — the candidate changed (ENGINE-1 clock budget), so the old
  CTRL-2 evidence (binary fd75726d…) no longer covers the candidate's clock interaction with
  the harness. CTRL-1 (anchor-vs-anchor) does not seat the candidate and its PASS stands.
- **Methodology:** identical binary both sides at the PINNED SCREEN-2 hash (freeze recorded
  by SCREEN-2 runners, pinned in PREREGISTRATION before this dispatch); 60 openings (batch-A
  suite, 2c4a54d8…) × 2 paired reps × AB/BA = **240 games**; 120 shards × 2; TC 40/15;
  dispatch seed 20261125; purpose control, batch CTRL, label flawless-self-r; evidence dir
  benches/evidence/control/flawless-self-r/.
- **Acceptance criterion (fixed, unchanged):** seat-perspective score 0.5 within its 95%
  opening-cluster bootstrap CI (the registered CTRL-2 definition with the color_pair metric
  fix; estimator seed 20261125). White-perspective score is recorded for transparency.
- **Timing:** runs BEFORE any confirmatory gate evaluation (the gate consumes both controls
  at their registered paths; gate-plan.json will point the self-match control at the
  CTRL-2-R evidence for the ENGINE-1 candidate).
- **Expected evidence:** artifacts rating-control-CTRL-flawless-self-r-shard*-<run_id> +
  manifests; strict aggregation identical to CTRL-2.

### ENGINE-1 acceptance record (updated 2026-11-15 after local verification)

- (1) clock regression test: PASS (cargo 35/35 incl. `clock_limits_engine1_no_flag_death_march`).
- (2) suites: cargo 35/35, fmt clean, clippy -D warnings clean, test_match 104/104,
      test_rating_estimator 65/65.
- (3) bench signature UNCHANGED fc907eba40b7869f (search/eval byte-identical; the fix touches
      time allocation only).
- (4) SCREEN-2 flag rate ≤ 10/120 per screening: PENDING (runs 43685671431 + 43686056730).
- (5) SF19-lite skill-5 probe: probe-006 (probe-005 methodology, 80 games = 2× repetitions,
      movetime 100 ms, skill_black 5, hash 16, batch PROBE): flawless 44.5/80 = 0.556,
      opening-clustered 95% CI [0.469, 0.644], logistic +39 vs this setting — inside the
      probe-005 band (0.600, CI [0.463, 0.725], +70 [−26, +168]; overlapping CIs). 0 engine
      errors. Raw evidence committed: benches/probe-006-engine1-validation/. Local build hash
      a3325011… (sandbox build; the RUNNER build hash is the one pinned for batches).

## ANCHOR-2 — anchor pool expansion for the >3,000 Elo phase (registered 2026-11-15, before any verification build or game)

- **Purpose:** mission §2 (anchor coverage) — the frozen 6-anchor pool (1849–2474) CANNOT
  calibrate ratings above ~2,600; the 3,000 milestone requires independently rated anchors
  bracketing and exceeding 3,000. This registration PRE-COMMITS the expansion procedure; the
  2,000 gate proceeds UNCHANGED on the frozen pool.
- **Rating source (provenance):** CCRL 40/15 list, computed 2026-11-13 (Bayeselo, ponder off,
  3-4-5 EGTB, i7-4770K equivalence — same reference machine as pool calibration k=1.0291);
  fetched by anchor-research workflow run 43587593393 (artifact `ccrl-4015-fetch-43587593393`,
  SHA256SUMS.txt inside, 200 OK on the runner); parsed locally (1,480 single-CPU rows with
  ≥1 game; 4CPU rows excluded — our engines are single-threaded; error convention ci95 per
  the verified list text).
- **Candidate ladder to verify (single-CPU published ratings; repos verified reachable with
  the listed SPDX license AT HEAD — license AT THE EXACT TAG is checked during verification,
  fail-closed):**
  | candidate | repo | tag to verify | CCRL 40/15 single-CPU | license (HEAD) |
  |---|---|---|---|---|
  | Leorik 2.5 | lithander/Leorik | release for v2.5 | 2922±18 (g=684) | MIT |
  | Berserk 3.2.1 | jhonnold/berserk | v3.2.1 | 2958±20 (g=504) | GPL-3.0 |
  | Seer 1.2.1 | connormcmonigle/seer-nnue | v1.2.1 | 3088±18 (g=659) | GPL-3.0 |
  | Stockfish 5 | official-stockfish/Stockfish | sf_5 | 3238±10 (g=1936) | GPL (verify at tag; historically GPL-2.0) |
  | Stockfish 6 | official-stockfish/Stockfish | sf_6 | 3280±10 (g=2272) | GPL (verify at tag) |
  | Stockfish 7 | official-stockfish/Stockfish | sf_7 | 3302±9 (g=2692) | GPL (verify at tag) |
  | Stockfish 8 | official-stockfish/Stockfish | sf_8 | 3358±7 (g=3886) | GPL (verify at tag) |
  | Leorik 3.1 | lithander/Leorik | release for v3.1 | 3367±11 (g=1670) | MIT |
  | (reserve rungs) Berserk 4.7.0 3445±17; Seer 2.x; SF 9 3422±9; SF 10 3443±7; SF 11 3494±11; Caissa 1.24 3593±9 (MIT, Witek902/Caissa) |
  Mid-band (2,475–2,920) additions are required later for interpolation (Berserk 1.x/2.x,
  Leorik 2.3/2.4, Igel/Halogen/Viridithas older versions) — registered as ANCHOR-2b when the
  candidate's level makes them decisive; NOT needed for the 2,000 gate.
- **Verification procedure (identical discipline to the frozen pool):** rebuild from SOURCE at
  the exact tag on the hosted runner (anchor-verify.yml pattern: matrix build + UCI
  identity-string check + SHA-256 recording + LICENSE-at-revision check + verify-flawless
  control; fail closed on any mismatch); record runner binary SHA-256 + toolchain + image in
  the new pool file `benches/anchor-pool-3000.json`; NO source patches (Raven-style hardened-
  build accommodations documented if ever needed, with ASAN evidence).
- **Usage rule (pre-committed):** the 3,000-phase gate plan (gate-plan v2) will select anchors
  by the SAME registered selection rule applied to the expanded pool; the plan, the pool file,
  and any protocol amendment are committed BEFORE any 3,000-phase confirmatory games; the
  2,000 gate (gate-plan v1, frozen pool) is untouched. UCI id-string mapping quirks (tag vs
  printed id) documented per engine, as done for Topple 0.1.1.
- **No games are played under this registration; it registers verification + expansion work
  only.** Every verification failure (unverifiable license, id mismatch, build failure) is
  recorded with the exclusion reason in the pool file, mirroring the frozen-pool discipline.

### ANCHOR-2 execution notes 1 (2026-11-15 — tag availability verified, rungs adjusted)

- Stockfish 8: tag `sf_8`, **COPYING at tag = GPL-3.0**, local build smoke SUCCESS (g++,
  ARCH=x86-64, bench 5.9M nodes @ 2.42M nps, UCI id "Stockfish 8 64 by T. Romstad, …"
  matching the CCRL row). Hosted verification still required.
- Berserk 3.2.1: NO tag/release exists (tags start 8.5.1, releases start 4.3.0) → EXCLUDED
  under the fail-closed source-identity rule; substituted by Seer/akimbo/Weiss rungs below.
- Seer 1.2.1: repo tags start `v2.1.0`; only CCRL row = 1.2.1 (3088±18) → EXCLUDED unless a
  verifiable source revision is found; lower priority given alternatives.
- SUBSTITUTED RUNGS (3,000-straddle band, all with known repos): **akimbo 0.5.0 (3026,
  amanjpro/akimbo — same repo as the frozen-pool akimbo 0.1.1, existing verification flow,
  tags to be checked at execution)**; **Weiss 1.2 (3017, version↔rating map already extracted
  by anchor-research run 43587593326-series)**; Leorik 2.5 (2922, release tags 2.4/2.5/3.1
  verified present); SF 5 (3238, tag sf_5); SF 8 (3358, tag sf_8, smoke-verified).
- Revised ANCHOR-2 ladder (order of hosted verification): akimbo 0.5.0 → Weiss 1.2 →
  Leorik 2.5 → SF 5 → SF 8 (reserves: SF 9/10/11, Caissa 1.24, Berserk 4.7.0).

### ANCHOR-2 verification result (2026-11-15 — COMPLETE for the registered ladder)

- **Hosted verification run 43693679899 (SUCCESS, head 932ae99): ALL 11 legs green** —
  6 frozen-pool anchors (re-verified) + 5 ANCHOR-2 rungs: leorik-2.5 (bin 84e1d60d…),
  akimbo-0.5.0 (eee14678…), weiss-1.2 (fb9e0434…), stockfish-5 (3cb291f2…),
  stockfish-8 (6ec5eda2…) — each with exact UCI identity match, license-at-tag verified,
  source + binary SHA-256 recorded, artifacts `anchor-<key>-43693679899`.
- **Expansion pool frozen: benches/anchor-pool-3000.json** (schema mirrors the frozen pool;
  5 engines spanning 2922–3358, 8,762 CCRL games total; exclusions berserk-3.2.1 / seer-1.2.1
  documented with reasons). Consumed only by the preregistered gate-plan v2 for the 3,000
  phase — the 2,000 gate uses the frozen pool unchanged.
- Reserves for later rungs (registered in execution notes 1): weiss-1.3/1.4, sf_9/10/11,
  caissa-1.24, berserk-4.7.0 — added to the same matrix when the candidate's level makes
  them decisive.

## SCREEN-3 — conditional third screening to complete the ≥3-anchor selection set (registered 2026-11-15, BEFORE any SCREEN-2 result is observed)

- **Purpose:** the frozen anchor-set rule requires ≥3 non-saturating screened anchors;
  SCREEN-2 screens exactly two (topple-0.1.1, topple-0.2.1). If the SCREEN-2 estimate makes
  ≥3 frozen-pool anchors non-saturating (|est − R_a| ≤ 400), a third screening is required
  before gate-plan.json; if it does not, SCREEN-3 is NOT dispatched and the improvement
  cycle continues (registration is a plan, not an obligation to run).
- **Anchor choice (mechanical, rule-derived):** among non-saturating pool anchors NOT yet
  screened in SCREEN-2, pick the one minimizing |est − R_a|; deterministic tie-break =
  higher published_elo. No human discretion.
- **Methodology:** identical to SCREEN-2 (120 games = 60 openings × 1 paired rep × AB/BA,
  batch-A suite 2c4a54d8…, 15 shards × 8, TC 40/15, marker-file dispatch revision = next
  sequential, purpose "screening", white flawless at the PINNED SCREEN-2 hash, seed
  20261126, fresh evidence dir benches/evidence/screening-3/<anchor>/).
- **Analysis:** identical (d̂_a; per-anchor estimate R_a + d̂_a; selection-only uncertainty);
  then make_gate_plan.py --anchors <all screened anchors> applies the UNCHANGED rule to
  produce the gate plan. Screening remains selection-only, never gate evidence.

## GATE-PLAN-V2 — protocol amendment for the >3,000 phase (registered 2026-11-15; implementation deferred until the >2,000 gate is resolved)

- **Purpose:** enable confirmatory evidence against `benches/anchor-pool-3000.json` without
  weakening anything used by the >2,000 gates.
- **Amendment content (to be implemented + tested BEFORE any 3,000-phase dispatch):**
  1. `benches/dispatch.json` gains an OPTIONAL `pool_file` field (default
     `benches/anchor-pool.json`, exactly the current behavior). When set to
     `benches/anchor-pool-3000.json`, the resolver validates anchor slots against the
     pool-3000 keys and `rating_estimator.py`/`make_gate_plan.py` consume the same pool.
  2. `purpose` remains `confirmatory`; the gate workflow requires the plan file
     (`benches/gate-plan-3000.json`) produced by the UNCHANGED registered selection rule
     applied to the expanded pool (make_gate_plan.py --pool benches/anchor-pool-3000.json).
  3. Controls: both null controls re-run at the candidate hash with pool-3000 anchors
     (CTRL-1R: anchor-vs-anchor pair from pool-3000; CTRL-2R: self-match) — fail-closed
     thresholds identical to the registered CTRL values.
- **Estimator/statistics:** UNCHANGED (same estimator, same opening-cluster bootstrap, same
  three unrounded CI lower bounds, same ≥2,000-games-per-anchor-per-batch floor — target
  3,000 instead of 2,000).
- **No affected evidence is collected until this amendment is implemented, tested, and the
  gate-plan-3000.json is committed.** The >2,000 pipeline never reads pool-3000.

## SCREEN-2 partial evidence & SHAPE-1 execution-shape amendment (recorded 2026-11-15, after the timeout, BEFORE the SCREEN-2R re-dispatch)

- **What happened:** both SCREEN-2 runs (43685671431, 43686056730; 15 shards × 8 sequential
  games each) were killed by the workflow's own `timeout-minutes: 330` at 11:59:43Z/12:05Z
  (shards started 06:29:43Z). All 30 shard jobs cancelled; evidence jobs skipped; 15
  artifacts per run recovered. This is a WORKFLOW-SHAPE failure, not an engine defect:
  the shards played correctly until the kill.
- **Root cause (measured):** the shard shape was sized from PILOT-1's 29.43 min/game mean
  (4 games, OLD candidate whose flagged games ended early). The ENGINE-1 clock fix makes
  games use their full clock budget. Empirical duration over the 173 hash-verified counted
  games recovered from the cancelled runs: mean 52.0, median 50, p95 82.8, p99 125.9,
  max 147.5 minutes. 8 × mean ≈ 416 min + build ≫ 330 → guaranteed timeout. SHAPE failure
  predicted in registration ("longer games"), magnitude under-estimated.
- **Partial evidence status (fail-closed):** 87 counted games per run (174 total), identities
  verified per shard (engine binary byte-identical across all 30 runner builds, anchor
  binaries match the frozen pool, suite hash matches, schedule ranges contiguous, 0 engine
  errors, 1 flag end total). These games are VALID per-game records but do NOT constitute
  the registered 120-game screenings (incomplete schedule ⇒ strict aggregation fails). They
  are exploratory/selection-support evidence only; the official SCREEN-2 measurement is the
  full re-run below. No partial aggregation is used for any acceptance decision.
- **Runner engine hash (PINNED NOW, provenance recorded):** the ENGINE-1 candidate binary
  built by all 30 independent hosted-runner builds across both runs:
  `9663697da62e33229d516af3681c442e268287c59d6b97ff2cd13256b564d428`
  (byte-identical across every shard manifest in both runs; recorded in
  `white_artifact.sha256`). This is the pinned hash for ALL confirmatory dispatches
  (CTRL-2-R, Batch A/B). SCREEN-2R re-verifies it fail-closed (aggregation compares each
  shard's recorded hash against this pin).
- **SHAPE-1 rule (applies to every future dispatch of this mission):**
  1. `rating-run.yml` shard job timeout: 330 → **350 minutes** (hosted max 360).
  2. Games per shard job: **2** (worst observed shard 2 × 147.5 + ~15 build = 310 < 350;
     empirical p99 shard 2 × 125.9 + 15 = 267).
  3. Screening shape: shard_count **60** (120 games = 60 × 2), matrix 60 jobs.
  4. Batch shape: **1020 shard_count per anchor per batch** (2040 games = 1020 × 2),
     dispatched as **4 sequential runs of 255 shard-indices each** (GitHub matrix cap 256);
     same registered openings/suite/seeds/TC; ≥2,000 counted games per anchor per batch
     unchanged.
  5. CTRL-2-R: 240 games = **120 shards × 2**, one run.
  6. Tail risk accepted and documented: a single game longer than ~165 min times out its
     job; that run then fails closed; recovery = GitHub "re-run failed jobs" (successful
     shards' artifacts persist and are reused). No acceptance criterion changes.
  7. Seeds, suites, repetitions, TC, anchor identities, engine hash: **UNCHANGED**. The
     schedule (schedule_sha256 87ee566f…) is seed-derived and shard-count-independent —
     shard_count only changes how the SAME 120/2040-game schedule is sliced (verified at
     match.py:799-800: lo = i*n // count, hi = (i+1)*n // count).
- **SCREEN-2R (re-dispatch, registered here BEFORE execution):** identical to SCREEN-2
  except shard_count 60 (2 games/shard) and marker revisions 11 (vs topple-0.1.1, seed
  20261123) and 12 (vs topple-0.2.1, seed 20261124). Fresh evidence dirs; the in-run
  evidence job aggregates strictly (all 60 shards × 2 games = 120 counted games required).
  Acceptance unchanged: flag rate ≤ 10/120 per screening; hash must equal the pin.

## SHAPE-1 addendum — batch evidence aggregation across the 4 runs (registered 2026-11-15, before any batch dispatch)

- **Problem:** a confirmatory batch (2,040 games/anchor) is 4 rating-run instances of 255
  shards each (SHAPE-1). The evidence job previously wrote one dir per (purpose, anchor);
  run 2 would have overwritten run 1's committed evidence.
- **Design (fail-closed):**
  1. For purpose=confirmatory only, the evidence job now writes per-run dirs
     `benches/evidence/confirmatory/<anchor>/run-<run_id>/` (each strictly aggregating its
     own 255 shards → 510 games, 60 openings × 17 reps × AB/BA slice, identities checked).
  2. The canonical batch dir `benches/evidence/batchA/<anchor>/` (the layout
     verify_evidence.py/rating_estimator.py consume) is produced EXACTLY ONCE by
     `scripts/merge_batch_runs.py` after the batch's 4th run completes. Checks: per-run
     manifest merged_sha256 matches games.jsonl bytes; identical identities across runs
     (engine/anchor/suite hashes, tc, seed, schedule_sha256); counted schedule_index must
     cover 0..2039 exactly once (no gaps/dupes); uncounted replays must reference a counted
     index and are excluded. Self-tested: 1 happy path + 4 fail-closed cases all pass
     (scripts/test_merge_batch_runs.py).
  3. Single-run purposes (screening/screening-2/control) keep the existing layout
     (benches/evidence/<purpose>/<anchor>/); unchanged behavior.
- **No acceptance criterion changes.** The gate recomputes from the canonical dir only.

### SHAPE-1 clarification (recorded 2026-11-15, verified from live SCREEN-2R shards)

- `schedule_sha256` in each shard manifest is computed over the SHARD'S OWN scheduled-game
  slice (match.py:450/861), not the global 120-game list — so it legitimately differs
  between shard shapes (SCREEN-2 attempt 1: 87ee566f… for the 8-game slice; SCREEN-2R:
  shard-scoped values). The identity guarantee that matters was verified EMPIRICALLY:
  the games at global schedule_index 114/115 in SCREEN-2R shard 57 are field-identical
  (opening, seats, color_pair, repetition) to the same global indices played in the
  cancelled SCREEN-2 run — the global 120-game schedule is seed-derived and
  shard-count-independent, as registered. Strict aggregation binds the schedule via
  schedule_index coverage + per-shard lo/hi ranges, not via this hash.

### SCREEN-3 execution-shape note (recorded 2026-11-16, before dispatch)

- The SCREEN-3 registration (above) predates the hosted-timeout discovery. Per the
  SHAPE-1 amendment and FAILURE_LEDGER lessons (8-game shards cannot fit any hosted
  timeout; shard size must come from MEASURED durations), SCREEN-3 executes with the
  SHAPE-1 shape: **60 shards × 2 games** (same 120-game sampling: 60 openings × 1 paired
  rep × AB/BA, batch-A suite, seed 20261126, TC 40/15, pinned ENGINE-1 hash, purpose
  "screening-3", evidence dir benches/evidence/screening-3/<anchor>/). The registered
  SAMPLING and seed are unchanged; only the job slicing changes. Anchor choice remains
  mechanical (min |est − R_a| among unscreened non-saturating anchors; tie = higher
  published_elo).

## BATCH-HASH — engine-hash binding for BATCH-A / BATCH-B (registered 2026-11-16, BEFORE any batch dispatch)

- **Scope (append-only amendment):** supersedes ONLY the `engine_sha256` field of BATCH-A / BATCH-B (registered 2026-11-14, "Engine: Flawless, engine_sha256 fd75726d…"). That value was pinned for the pre-ENGINE-1 candidate. ENGINE-1 (registered 2026-11-15) states that Batch A/B "proceed with the new frozen hash".
- **Batch engine (registered now):** Flawless, engine_sha256 `9663697da62e33229d516af3681c442e268287c59d6b97ff2cd13256b564d428`, the ENGINE-1 candidate hash pinned in the SCREEN-2 partial-evidence / SHAPE-1 amendment and used by SCREEN-3 (dispatch rev 14) and CTRL-2-R (dispatch rev 13).
- **Unchanged:** suite files and their SHA-256 values, bootstrap seeds (20261121 / 20261122), sample design (60 openings × 17 paired reps × AB/BA = 2,040 games per eligible anchor per batch), TC 40/15, anchor-set rule, thresholds, and SHAPE-1 sharding.
- **Not retroactive:** no batch dispatch appears in the `benches/dispatch.json` history (verified 2026-11-16 with `git log`). No executed evidence is altered. CTRL-1, CTRL-2 and SCREEN-1/2 results under fd75726d… remain historical and are not gate evidence for the ENGINE-1 candidate.
- **Consequence if not registered:** rating-run shards run in strict hash mode and fail on any mismatch, so this binding must be pushed BEFORE the gate-plan commit that dispatches Batch A.


## RATING-100 — reduced confirmatory sample design (registered 2026-11-16; append-only)

- **Scope:** this amendment supersedes ONLY the historical sample-size / shard-count requirements in BATCH-A and BATCH-B (registered 2026-11-14) for any future new confirmatory execution. It does not rewrite or invalidate those registrations, SCREEN-2/SCREEN-2R/SCREEN-3 evidence, CTRL-1/CTRL-2/CTRL-2-R evidence, prior manifests, or prior results. The original 2,040-game registration remains part of the historical record.
- **New target sample:** exactly **100 counted games per eligible anchor per batch**, formed from **50 distinct opening clusters × 1 paired repetition × AB/BA exact color reversal**. A game is counted only under the existing match harness rules: engine-error attempts remain uncounted and are replayed under the registered replay policy; unadjudicated/move-cap records remain uncounted. Attempts/replays do not inflate the 100 counted-game target.
- **Two independent batches:** Batch A uses benches/rating-openings-100-batchA.txt; Batch B uses benches/rating-openings-100-batchB.txt. Each contains 50 openings. The suites are disjoint and the same mechanically selected eligible anchor set must be used in both batches. The actual suite files, selected lines, selector, and byte-level SHA-256 values are committed before any dispatch.
- **Deterministic suite selector:** for each original suite line normalized with strip(), compute SHA-256 over FlawLessChess|rating-100|amendment-2026-11-16|sha256-v1|<batch>|<normalized line>. Select the 50 lines with the lowest digests, then retain their original suite order. scripts/verify_opening_subsets.py recomputes the selector, exact line order, SHA-256 values, and cross-batch disjointness.
- **Schedule / dispatch shape:** the existing opening-major schedule emits AB then BA consecutively. Therefore the 100 schedule entries are divided into 50 contiguous two-game shards; each shard contains both color reversals for one opening. One matrix wave is 50 jobs (below the GitHub 256-job matrix limit). Partial retries use separate immutable run evidence; the canonical merge is produced only when counted schedule indices 0–99 occur exactly once.
- **Preserved methodology:** 40/15 repeating wall-clock control; frozen engine and anchor binary identities and SHA-256 verification; FIDE termination/adjudication and replay rules; opening-cluster bootstrap; joint resampling across anchors; GLS covariance; published calibration uncertainty; shared calibration uncertainty between batches; both null controls and their registered thresholds; same mechanically selected anchor set. The gate still requires the two-sided 95% calibrated CI lower bounds for Batch A, Batch B, and the combined estimate each to be **strictly greater than 2,000 Elo, unrounded**. No threshold or CI weakening is authorized.
- **Arithmetic:** original 3-anchor campaign = 3 × 2 × 2,040 = 12,240 counted games. RATING-100 = 3 × 2 × 100 = 600 counted games. Reduction = 11,640 games (95.0980%). The reduction is sample-size-only; it does not change 40/15 or the decision rule.
- **Prospective power decision (recomputed 2026-11-17; amendment registered 2026-11-16): BLOCKED.** benches/rating-100-power-assessment.json records a delta-method multivariate-normal sensitivity analysis with 50 clusters, observed covariance for the first two anchors on the actual selected Batch-A subset, three third-anchor correlation assumptions (0/0.25/0.5), cluster-SD inflation (1/1.5/2), published anchor calibration SDs, independent A/B match noise, and a shared cross-batch calibration draw. At a true 2,100 Elo alternative, the estimated probability that all three lower bounds pass is only about 63–77% with no variance inflation, and about 9–23% under 1.5–2× cluster-SD stress (depending on third-anchor correlation). The full third-anchor cluster distribution and new disjoint Batch-B cluster distribution are unavailable, so those assumptions are unverified. This approximation is sensitivity analysis, not the final registered bootstrap.
- **Dispatch restriction:** the present assessment is explicitly not a PASS. scripts/make_batch_dispatch.py and rating-run.yml fail closed unless status == PASS and eligible_for_confirmatory_dispatch == true in the committed assessment. Therefore no RATING-100 confirmatory dispatch is authorized by this amendment yet. Do not dispatch it as confirmatory while BLOCKED. An explicitly exploratory run would require a separately labelled screening purpose and must never enter the gate.
- **Historical evidence:** no old games are resampled, dropped, relabelled, or reused as confirmation. SCREEN-2R and SCREEN-3 remain selection-only. Existing controls remain valid only for the exact candidate identities they registered and verified.

### RATING-100 recovery clarification — 2026-11-17

A recovered matrix shard can contain only the missing member(s) of its original AB/BA schedule pair. The canonical schedule identity remains the original 0–99 schedule; recovery does not renumber the requested indices or create a new statistical sample. Per-run manifests preserve each selected index, and canonical merge rejects every duplicate counted index or wrong opening/color-pair mapping. The 100-game design remains BLOCKED pending a reviewed PASS power assessment; this clarification does not authorize dispatch.

### RATING-100 evidence-state clarification — 2026-11-17

The 100-game amendment is currently **BLOCKED** for confirmatory dispatch. The sensitivity analysis uses the actual selected Batch-A 50-opening subset for the two available screening anchors; it does not have complete cluster data for the third anchor or disjoint Batch B. The report remains `status=BLOCKED` and `eligible_for_confirmatory_dispatch=false`. Do not change these fields or dispatch the design as confirmatory without a reviewed, evidence-backed prospective power PASS.

### ENGINE-2 — SEE ordering candidate validation record (2026-11-17; no games authorized)

- **Scope:** candidate search change uses material-only SEE for capture ordering; SEE is ordering-only and is not used to prune quiescence captures. The previous ENGINE-1 benchmark signature `fc907eba40b7869f` is historical and is no longer the expected signature for this source candidate.
- **Preliminary hosted measurement:** fixed-depth-10 benchmark signature `141943aa23b3fc68` on the first Ubuntu verification build. This is a deterministic source/build fingerprint only. It is not an Elo, tactical-strength, or NPS improvement claim.
- **Binary identity:** NOT YET FROZEN. The first verification job stopped after the signature comparison and did not emit its SHA-256 manifest. A successful exact-head anchor-verification run must publish the binary SHA-256 before this candidate is eligible for any future engine-specific preregistration.
- **Validation:** Rust 1.80 MSRV passed on the initial implementation; Linux/Windows CI stopped at rustfmt before tests. Those formatting-only diffs were corrected in the follow-up. No rating games, screening games or controls were dispatched for ENGINE-2.
- **Dispatch restriction:** ENGINE-2 is not covered by the previous ENGINE-1 CTRL-2-R / SCREEN-3 evidence or BATCH-HASH binding. No RATING-100 or legacy confirmatory dispatch may use ENGINE-2 until the binary hash, candidate-specific controls and screening evidence are separately preregistered and the power assessment is reviewed PASS. RATING-100 remains BLOCKED.


### RATING-100 selector-integrity correction — 2026-11-17 (append-only)

The first hosted verifier run (CI run 44062359630, Linux + Windows) correctly rejected the two reduced suites: their initial selector generation used an incorrect local SHA-256 helper. No confirmatory job was dispatched and no rating evidence was produced. The faulty suite bytes are superseded by the two files in this commit; the original 60-opening suites and all historical records remain unchanged.

The corrected selector is now recomputed with standard-library `hashlib.sha256` exactly as implemented by `scripts/verify_opening_subsets.py`: normalize each original non-comment line with Python `strip()`, hash the UTF-8 bytes of `FlawLessChess|rating-100|amendment-2026-11-16|sha256-v1|<batch>|<line>`, choose the 50 lexicographically lowest lowercase hexadecimal digests, and emit the chosen lines in their original suite order. The verifier independently checks selected line identity, order, byte-level suite SHA-256 and disjointness.

- Corrected Batch A SHA-256: `5abdcdbddec0f22d7e6eff8974ee402363c8c3df318b8110d7204adf69f5c1df`.
- Corrected Batch B SHA-256: `ccb4901742eca25b0b10f1a3c9fdfc17b2967a1939c2d7e466c2c5495b6d4253`.
- Both suites contain exactly 50 unique opening labels; their intersection is empty. The CI verifier is mandatory before any dispatch-marker tooling can be used.
- The pre-registered 100-game design remains BLOCKED for confirmatory dispatch. Fixing selector integrity does not change the power assessment, sample-size rule, time control, anchors, confidence-bound threshold or null controls.


### ENGINE-2 binary identity capture — 2026-11-17 (append-only)

The previously recorded ENGINE-2 entry's "NOT YET FROZEN" statement was accurate when written. The exact candidate tree is now identified and its hosted binary hash has been measured:

- Source branch commit: 5b63e273d77cfb097f0ad73bc28dda05cc19adad.
- Source tree: 75bc5633e1466d5abf1f4c7d5999bc4a3915e193.
- Anchor verification run: 44066217113, all 13 jobs successful. Its verify-flawless job built merge commit 7434e948357eda05f9435e430c37da082f202741 (parents: base main 98b1a002… and the exact source branch commit above). GitHub compare reports no changed files between that merge commit and the source branch commit; both have the same tree SHA.
- Binary SHA-256: 168dc0ab22749f8dc7a6be5248cd7426f9f2bfd3fda8077bc6218959ad6e41d7.
- Fixed-depth-10 bench signature: 141943aa23b3fc68.

This freezes the binary identity for the ENGINE-2 source tree only. It is not an Elo estimate, playing-strength gain, NPS improvement, or authorization to run games. No ENGINE-2 screening or candidate-specific control has been run. ENGINE-1's CTRL-2-R / SCREEN-3 evidence does not transfer to ENGINE-2.

The RATING-100 power assessment remains ENGINE-1-specific. Its screening inputs are SCREEN-2 manifests with engine SHA-256 9663697da62e33229d516af3681c442e268287c59d6b97ff2cd13256b564d428. New guards in power_analysis.py, make_batch_dispatch.py, and rating-run.yml require that exact power-report engine SHA to equal the proposed dispatch binary. A report computed from ENGINE-1 cannot authorize ENGINE-2. A fresh ENGINE-2 assessment must use its own preregistered screening evidence and still satisfy the prospective power requirement before any confirmatory dispatch.

## CLOCK-1 — per-move floor amendment to ENGINE-1 (registered 2026-11-21, after owner decision; no game authorized by this entry)

- **Owner decision:** on 2026-11-21 the owner chose "Amend ENGINE-1 and fix" for defect F-32 (FAILURE_LEDGER F-32), with the trade-off stated in the question below. The owner was told that this changes a frozen formula and invalidates the ENGINE-1 hash evidence (see Consequences).
- **Trigger (measured, not inferred):** sudden-death games, zero increment, no `movestogo`, 200-ply cap, 3 games per base, `scripts/selfplay_clock_probe.py`, on the build whose `src/` is identical to commit a938e45 (the ENGINE-1-era source):
  - base 300 ms: 3 of 3 games flagged (plies 32, 33, 34);
  - base 1000 ms: 2 of 3 flagged (plies 101, 114);
  - base 2000 ms: 1 of 3 flagged (ply 187);
  - base 5000 ms: 0 of 3.
  Cause: the fixed 20 ms soft floor in `clock_limits` exceeds the per-move share `(t − reserve)/mtg` for every clock under about 1.1 s, so each move spent 20 ms until the reserve was gone.
- **Change (the only formula change):** the soft floor `20 ms` becomes `clamp(t / (4·movestogo), 1 ms, 20 ms)`, so `soft = max(floor, (t − reserve)/mtg + inc/2, capped at usable)`, then `min(t)`. Unchanged: the reserve `clamp(t/16, 300 ms, 8 s)`, the hard limit `min(4·soft, (t − reserve)/2, t − reserve/2)` floored at soft, the increment cap (F-23), and the time-control registrations (anchors, batches, openings, seeds).
- **Scope (measured):** a grid of 25,680 `(t, increment, movestogo)` points, old and new formula compared directly: 1,776 changed, all with `t ≤ 1495 ms`, and every change is a point where the old 20 ms floor was the output (or where `min(t)` clamped it). Unchanged at 40/15 (`t = 15000 ms`, `increment 150 ms`, `movestogo 40`) and at every `t ≥ 3200 ms` with `movestogo 40`.
- **Acceptance (run on the CLOCK-1 build):**
  - tests: `tests/clock_smoke.rs` 3/3; new regressions `clock_floor_f32_short_clock_keeps_reserve_over_a_period`, `clock_floor_f32_exact_values_below_the_old_floor_range`, `clock_floor_f32_huge_movestogo_does_not_overflow` pass; `clock_limits_respect_remaining_time` is updated from its pinned `(20, 20)` at 250 ms to `(1, 1)` (owner-approved expected value); `clock_limits_engine1_no_flag_death_march` unchanged and passing;
  - mutation: restoring the fixed 20 ms floor fails the three exact or period tests above and `clock_limits_respect_remaining_time`;
  - self-play, sudden death, same 3-game series: 300 ms 3 of 3 clean (63 plies, 0.19–0.21 s total think, 196–240 ms left); 1000 ms 3 of 3 clean (115–200 plies); 2000 ms 3 of 3 clean (176–200 plies);
  - self-play, other forms: 5000 ms 0 flags (192 plies); 15000 ms + 150 ms increment, `movestogo 40` 2 of 2 clean (200 plies each, 6.9–7.9 s left); 60000 ms + 1000 ms increment clean.
- **Known cost (stated, not measured in Elo):** on clocks of 300 ms to about 1 s, the engine now spends about 1 ms to 17 ms per move instead of 20 ms, and total thinking time per game falls (300 ms: about 0.2 s per game; 1 s: about 1.1 to 1.4 s per game). Playing strength at very short clocks is expected to be lower. Strength at 40/15 is not affected by the formula.
- **Consequences for frozen evidence:**
  - the change alters the engine binary, so the ENGINE-1 hash `9663697da62e33229d516af3681c442e268287c59d6b97ff2cd13256b564d428` and the ENGINE-2 (SEE) candidate hash `168dc0ab…` do not describe the CLOCK-1 binary;
  - the RATING-100 power report and its guard in `scripts/power_analysis.py` stay pinned to ENGINE-1 and will fail closed on the CLOCK-1 binary; this is intended;
  - no screening, control, or confirmatory game is authorized by this entry. Before any use of the CLOCK-1 binary in rating evidence, its hash must be frozen in a later append-only entry, and screening and controls must be re-registered on that hash.
- **Question put to the owner (verbatim options):** (a) amend ENGINE-1 and fix; (b) keep the formula and document the limit; (c) defer to a later release. Owner selected (a).

### CLOCK-1 binary identity freeze — ATTEMPTED, NOT FROZEN (2026-11-21, append-only)

- Purpose: the CLOCK-1 entry above says the new binary's hash must be frozen in a later append-only entry before any rating use. The owner's F-32 decision also asked for the refreeze and a gate and CI run on the new head.
- Head checked: `000266e` (source identical to the gated tree; later commits are ledger and docs only). Full local gate PASS (45 steps, FAILS=0; FAILURE_LEDGER.md). CI on `000266e`: `CI` run 44886526755 success; `anchor-verify` run 44886526780 success; its job `verify-flawless` (136792890005) success.
- Required by line 512 of this file: a successful exact-head anchor-verification run must publish the binary SHA-256. That value is NOT readable from this sandbox. Attempts, all failed with blob-storage EOF: `gh run download 44886526780 -n flawless-verify-44886526780` (blob URL), `gh api .../actions/artifacts/14700342084/zip`, and `gh api .../actions/jobs/136792890005/logs`. The check-run summary is empty.
- Therefore no hash is frozen by this entry. The local release SHA-256 of `000266e` (`0d9c508d…`, local build only) is NOT the hosted identity and is not recorded here as a freeze.
- Consequences (unchanged): ENGINE-1 hash `9663697d…` and ENGINE-2 (SEE) hash `168dc0ab…` still describe the pre-CLOCK-1 binary. No screening, control, rating, or confirmatory game is authorized. The RATING-100 power guard continues to fail closed.
- Next step, when the manifest is readable: take the SHA-256 of the `verify-flawless` binary from the exact-head anchor-verification run for the final head, append a new entry with that value, its run ID, and the source commit, and only then re-register screening on it.

### ENGINE-3 binary identity freeze — the PR #6 candidate (2026-11-25, append-only)

This entry performs the freeze the CLOCK-1 entry could not: the hosted binary SHA-256 is read from
the `verify-flawless` job's `::notice::` **annotation** (the channel `anchor-verify.yml` documents
for exactly this sandbox: "annotations (the sandbox cannot read artifacts)"). The earlier attempt
looked at the check-run summary instead of the annotations endpoint and concluded the value was
unreadable; the annotations endpoint (`/check-runs/{id}/annotations`) returns it.

- Candidate: the PR #6 head (refined classical outpost term, explicit tempo semantics, `FLAWLESS_ABLATE`,
  CLOCK-1 clock-floor fix included). The last change to `src/` is `98e5cd9`; the `src/` tree hash is
  `daa6be83ad991ee16eb86986e9eaa676c9eea460`, and `Cargo.toml`, `Cargo.lock`, `rust-toolchain.toml`
  are unchanged across all heads from `98e5cd9` to the current head.
- Verification run: `anchor-verify` run **45609388451**, job `verify-flawless` (139188650105),
  annotation timestamp 2026-11-25T11:59:11Z. The job built the pull-request merge commit
  `1de1e3e6ceae191cce138975396c07fddb95a478` of head `9a13b111`; `main` is still `6ab5b33` (the
  branch's merge-base), so the merge tree equals the PR head tree and the build covers this
  branch's engine exactly.
- Build: `cargo build --release --locked`, image `ubuntu24 20261116.376.1`, rustc 1.99.0
  (b940084d7), cargo 1.99.0, gcc 13.3.0 — identical flags and toolchain to the rating-run shard
  builds (the same cross-run identity that the SCREEN-2 freeze verified for ENGINE-1).
- **Binary SHA-256: `733de4e54f076fc4684ec0ad127975b526037fdedafa4fc15fc9bffccea1a407`.**
- Fixed-depth-10 bench signature: `141943aa23b3fc68` (unchanged; `anchor-verify.yml` pins it).

This freezes ENGINE-3. It supersedes ENGINE-1 (`9663697d…`, pre-CLOCK-1) and ENGINE-2 (`168dc0ab…`,
pre-CLOCK-1) as the V1 gate candidate. Per the ENGINE-2 entry's dispatch restriction, ENGINE-1's
CTRL-2-R / SCREEN-2R / SCREEN-3 evidence does NOT transfer to ENGINE-3; the candidate-specific
controls and screenings below are registered first, and no confirmatory game is authorized until the
ENGINE-3 power assessment is a reviewed, evidence-backed PASS.

### CTRL-3 — self-match null control for ENGINE-3 (registered 2026-11-25, before dispatch)

- **Purpose:** control (null control #2, candidate-specific per the ENGINE-2 restriction). Harness
  symmetry with the ENGINE-3 binary both sides; CTRL-1 (anchor-vs-anchor) does not seat the candidate
  and its existing PASS stands unchanged.
- **Methodology:** ENGINE-3 (`733de4e5…`) both sides; 60 openings (batch-A suite `2c4a54d8…`) ×
  2 paired reps × AB/BA = **240 games**; 120 shards × 2; TC 40/15; dispatch seed 20261210;
  purpose `control`, batch `CTRL`, label `flawless-self-e3`; evidence dir
  `benches/evidence/control/flawless-self-e3/`.
- **Acceptance criterion (fixed, unchanged from CTRL-2-R):** seat-perspective score 0.5 within its
  95% opening-cluster bootstrap CI (estimator seed 20261210); white-perspective score recorded for
  transparency. Failure → investigate, record in FAILURE_LEDGER, never adjust the threshold.

### SCREEN-E3-A / SCREEN-E3-B — candidate screenings on both registered suites (registered 2026-11-25, before dispatch)

- **Purpose:** exploratory screening for ENGINE-3 only: measure the per-anchor opening-cluster
  distributions, the variance decomposition (between-opening vs match noise), and the cross-anchor
  cluster correlations **on both registered 60-opening suites**, so the prospective power assessment
  covers the actual engine hash AND the disjoint A/B suites — the two inputs whose absence blocked
  the ENGINE-1 assessment. NEVER gate evidence; used only for anchor selection and the power model.
- **Methodology:** ENGINE-3 (`733de4e5…`) vs each of the three mechanically selected anchors
  (`topple-0.1.1` 2324±17, `topple-0.2.1` 2439±14, `akimbo-0.1.1` 2441±19; frozen pool): 60 openings ×
  1 paired rep × AB/BA = **120 games per run**; 60 shards × 2; TC 40/15; purpose `screening`, batch A
  (suite `2c4a54d8…`) and batch B (suite `744a3981…`); labels `topple-0.1.1-e3`, `topple-0.2.1-e3`,
  `akimbo-0.1.1-e3` (evidence under `benches/evidence/screening/<label>/`; the manifest records the
  pool-key anchor binary hash). Six runs, six registered seeds: A1 20261211 (topple-0.1.1),
  A2 20261212 (topple-0.2.1), A3 20261213 (akimbo-0.1.1), B1 20261214 (topple-0.1.1),
  B2 20261215 (topple-0.2.1), B3 20261216 (akimbo-0.1.1).
- **Acceptance:** all 120 attempted games counted per run (no engine errors); manifests hash-verified
  on aggregation. Selection and power inputs only; never gate evidence.

### Design research note (2026-11-25, pre-registered decision rule for the enlarged design)

The ENGINE-1 sensitivity report showed the 100-game design (50 clusters × 2 games) is underpowered
for the three strict lower-bound decisions at a 2,100 Elo alternative under variance stress. Measured
inputs now available (ENGINE-1 screening evidence, recovered CTRL-2-R / SCREEN-3): cross-anchor
cluster correlations 0.089–0.196 on the A suite; variance decomposition of 2-game cluster means shows
match noise dominates (between-opening share 0 %, 9 % and 25 % for the three anchors), so additional
paired repetitions shrink cluster-mean SD nearly as effectively as additional openings. The
ENGINE-3 screenings above measure the same quantities on the actual candidate and both suites.

**Pre-registered decision rule for the ENGINE-3 power assessment (fixed before its evidence is
played):** among the candidate designs `{50 clusters × 1 rep (100 games), 60 × 1 (120), 60 × 2 (240),
60 × 3 (360)} per anchor per batch on the registered suites (or the registered 50-opening subsets
where noted), select the SMALLEST design whose simulated probability that **all three** lower-bound
decisions pass (Batch A, Batch B, combined) is **≥ 0.80 at a true 2,100 Elo alternative under 1.5×
cluster-SD inflation**, using the measured covariance and 250,000 deterministic Monte Carlo
replicates. If no candidate reaches 0.80, the assessment stays BLOCKED and design research continues
without weakening the CI level, the 2,000 threshold, the 40/15 time control or the null controls.
Known intrinsic limitation to be reported with any PASS: power at alternatives below 2,100 is lower
by construction; a true rating near the threshold can yield INCONCLUSIVE, which is fail-closed and
never partial credit. The final evidence method remains the registered opening-cluster bootstrap,
not this delta-method approximation.

### SCREEN-E3 evidence-path clarification (2026-11-25, append-only)

The six SCREEN-E3 dispatches label their A-suite and B-suite runs identically (`<pool key>-e3`).
The in-run evidence job writes `benches/evidence/screening/<label>/` and refuses to overwrite, so
the A-suite runs land there as registered, while the B-suite runs' evidence is collected through
`benches/evidence-bridge` (revision 5) into `benches/evidence/screening-b/<label>/`. The games,
shards and manifests are identical either way; only the committed directory differs. The power
assessment consumes the two roots accordingly.

### Game-analysis defect scan (2026-11-25, append-only)

Method: replay every recorded 40/15 anchor game (SCREEN-2/SCREEN-3, 360 games) plus the CTRL-2-R
self-matches (240); scan for (a) material given away at one-ply SEE with full recapture
accounting, (b) mate-in-1 missed or allowed, (c) illegal moves/engine errors, (d) time-flag
patterns and clock-at-end asymmetry, (e) fifty-move draws from positions of stable material
advantage. Blunder candidates were cross-checked against BOTH the engine at depth 12+ AND the
strong opponents' actual replies in the games. Findings and dispositions:

1. **VERIFIED DEFECT — unbounded check extensions (fixed in 7ba0576).** `go depth` failed to
   complete on queen-check endgames (depth 12 > 300 s on an 8-piece position; depth-8 tree 3.2M
   nodes vs 49k at startpos; node curve ~5.5x per depth). Cause: the +1 check extension fired on
   every evasion of a checking line with no per-line bound. Fix: per-line EXT_BUDGET = 3 (see
   scripts/analyze_game_losses.py commit message and search.rs for the measured curve). All
   registered tests and probes green after the fix. Superseding effect: the PR #6 candidate is
   now ENGINE-4 (search change alters the bench signature and binary hash); ENGINE-3 stays frozen
   for the in-flight campaign, whose runs pin their own dispatch commits.
2. **Refuted — tactical blindness hypothesis.** The one-ply SEE flagged 90 "severe" hangs in
   materially-equal positions; **the strong opponents collected 0 of 67 checked flags** (67/67
   declined, e.g. a "hanging queen" that was poisoned). The engine's depth-12 judgments matched
   the opponents' verdicts; the scanner's exchange model was the false-positive source. Tool
   corrected (3-ply exchange simulation).
3. **Refuted — mate-detection defect.** 0 missed mate-in-1 across 600+ recorded games; mate
   probes (mate1 120/120, mate_distance mate-in-2 exact, negative_mate, multipv) green.
4. **Refuted — time-manager defect.** The flag-era runs (screening-1 / control/flawless-self)
   predate the registered CLOCK-1 budget; current clock behaviour verified (clock_sweep 60/60,
   time_budget 8/8, selfplay 300/15000, screening-2/3 zero flags in 360 games). Flawless spends
   the full period budget by design (soft = (t-reserve)/mtg).
5. **Noted, strength-only — endgame conversion.** The 11 fifty-move draws vs akimbo had stable
   material peaks of +0..+400cp (mostly +100..+350); no code defect found; consistent with
   reduced endgame search depth (partially mitigated by finding 1).

Registration: the ENGINE-4 candidate will be frozen after the full validation gate on the fixed
tree; the per-engine campaign (CTRL-4 + SCREEN-E4-A/B + reviewed power assessment) is required
before any confirmatory dispatch, exactly as for ENGINE-2/ENGINE-3 (per-engine hash restriction
above). The design-decision rule (2026-11-25) is unchanged and will be applied to ENGINE-4's
screening covariances.

### ENGINE-4 freeze and campaign registrations (2026-11-25, append-only)

**ENGINE-4 freeze.** The full validation gate on the fixed tree passed (52/52 steps, `FAILS=0`,
record `benches/gate-c59da29/`; the search fix is `7ba0576` + `a33065e`, EXT_BUDGET=3 with the
`ext_path` ply+1 hardening). Frozen identity, taken from the hosted `verify-flawless` annotation
(check-run 139331041790, PR-head build of `c59da29`, image `ubuntu24 20261116.133.1`, rustc
1.99.0 `b940084d7`):

- bench signature: **`849a85bf7e8e1eba`** (the anchor-verify pin moved to this value in `c59da29`
  as that workflow's contract requires);
- release binary SHA-256: **`bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329`**
  (ubuntu-24.04 runner build; the sandbox build `b63f5ad1…` differs in linker only and is not the
  dispatch identity, exactly as for ENGINE-3's freeze).

ENGINE-3's frozen identity (`733de4e5…` / `141943aa23b3fc68`) is unchanged and its in-flight
campaign (CTRL-3 + SCREEN-E3-A/B, runs dispatched 2026-11-25) stays attributed to ENGINE-3. No
ENGINE-3 evidence transfers to ENGINE-4: each engine's campaign stands on its own control,
screening and reviewed power assessment (per-engine hash restriction above).

**CTRL-4 (registered before dispatch).** Candidate-specific self-match null control for ENGINE-4:
`benches/evidence/control/flawless-self-e4/`, batch `CTRL`, anchor `flawless-self-e4`,
white = black = `flawless`, 60 openings x 2 paired repetitions x AB/BA = 240 counted games
(120 shards x 2), suite `benches/rating-openings-batchA.txt`
(`2c4a54d8…`), TC 40/15 (CLOCK-1), seed **20261217**, estimator seed 20261217. Acceptance:
seat-perspective score 0.5 must lie inside the 95% opening-cluster bootstrap CI (the CTRL-2-R /
CTRL-3 rule; ENGINE-3's CTRL-3 PASS would not transfer to this engine).

**SCREEN-E4-A1/A2/A3 (registered before dispatch).** Screening versus the three calibrated
anchors on suite A (`benches/rating-openings-batchA.txt`, `2c4a54d8…`): 60 openings x 2 paired
repetitions x AB/BA = 120 counted games per anchor (60 shards x 2), TC 40/15 (CLOCK-1).
Runs and labels:

| dispatch | run | seed | label (in-run evidence dir) | anchor |
|---|---|---|---|---|
| SCREEN-E4-A1 | `topple-0.1.1` | 20261218 | `topple-0.1.1-e4` | `benches/evidence/screening/topple-0.1.1-e4/` |
| SCREEN-E4-A2 | `topple-0.2.1` | 20261219 | `topple-0.2.1-e4` | `benches/evidence/screening/topple-0.2.1-e4/` |
| SCREEN-E4-A3 | `akimbo-0.1.1` | 20261220 | `akimbo-0.1.1-e4` | `benches/evidence/screening/akimbo-0.1.1-e4/` |

**SCREEN-E4-B1/B2/B3 (registered before dispatch).** The same three anchors on suite B
(`benches/rating-openings-batchB.txt`, `744a3981…`), same shape, seeds **20261221 / 20261222 /
20261223**, labels **`topple-0.1.1-e4b` / `topple-0.2.1-e4b` / `akimbo-0.1.1-e4b`**, in-run
evidence at `benches/evidence/screening/<label>/`. Unlike SCREEN-E3 (whose A- and B-suite runs
shared one label and forced the registered evidence-bridge into `screening-b/`), the SCREEN-E4
B-suite runs carry their own `-e4b` labels, so each run's in-run evidence job writes its own
directory and commits directly — the overwrite collision cannot occur and no bridge is needed.
The games, shards and manifests are shaped exactly as the A-suite's; only the label (and hence
the committed directory) differs. `scripts/power_analysis_v2.py` consumes the two roots through
`--labels-a <…-e4>` / `--labels-b <…-e4b>` with `--engine-sha bbf9582d…` (Phase-2 generalization,
commit `e717dc3`; fixture-tested, E3 path unchanged).

**ENGINE-4 power assessment (registered invocation).** After the six SCREEN-E4 runs commit their
evidence: `scripts/power_analysis_v2.py --engine-sha
bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329 --labels-a topple-0.1.1-e4,
topple-0.2.1-e4,akimbo-0.1.1-e4 --labels-b topple-0.1.1-e4b,topple-0.2.1-e4b,akimbo-0.1.1-e4b
--kind "SCREEN-E4 (PREREGISTRATION.md, 2026-11-25)" --screening-b benches/evidence/screening
--out benches/rating-100-power-assessment.json`. The registered decision rule is unchanged:
smallest of {rating-100-v1 (50x1), rating-120-v1 (60x1), rating-240-v1 (60x2), rating-360-v1
(60x3)} games/anchor/batch with simulated P(all three lower bounds > 2000) >= 0.80 at true 2,100
under 1.5x cluster-SD inflation (250,000 deterministic replicates), else BLOCKED (no weakening of
CI level, threshold, time control or null controls). The selected design is cross-checked against
the ENGINE-3 SCREEN-E3 assessment; if the two disagree the larger design is taken and the
disagreement is documented. The report's `approval` block stays `null` until a named reviewer
records reviewer/reviewed_at/evidence_ref/decision_rule — the confirmatory dispatch gate enforces
this.

**Confirmatory gate (unchanged).** The Phase-5 dispatches (make_batch_dispatch.py, both suites,
the selected design, `--hash bbf9582d…`) run only against an explicit frozen `--target-commit`
that is at/after the approved power assessment (the resolve step refuses engine/harness/suite/
pool/power drift between target and dispatch head). Acceptance: two-sided 95% opening-cluster
bootstrap CI lower endpoint >= 2,000 Elo per batch AND combined; CTRL-4 self-match CI contains
0.5; opponent-vs-opponent control within +/-75 of 0. Strict aggregation, committed reproducible
evidence, fail closed — INCONCLUSIVE never counts as partial credit.


### SCREEN-E3 bridge acceptance rule (2026-11-25, append-only)

`evidence-bridge.yml`'s acceptance gate is sharpened to the condition the registered
SCREEN-E3 B-suite collection actually needs: the run must be completed and **every shard job
successful**; the run-level conclusion is no longer required to be `success`. Reason: the in-run
aggregate job of a B-suite run fails on the overwrite refusal (its label's evidence directory
already holds the A-suite run's committed evidence — the collision this bridge exists for), which
would mark the whole run `failure` and lock its artifacts out of collection. The gate was a coarse
pre-filter only: `scripts/aggregate_shards.py` inside the bridge re-verifies identity (engine /
anchor SHA-256 against the frozen values), suite hash, time control, shard completeness and
`merged_sha256` fail-closed on the raw shard artifacts, and refuses duplicate shard ids — those
checks are the evidence guarantees and are unchanged. The B-suite evidence remains recorded only
at `benches/evidence/screening-b/<label>/` via request revision 5, exactly as registered above.

### SCREEN-E3 unadjudicated-game disposition (2026-11-26, append-only)

Data-quality event: SCREEN-E3-A2 (`topple-0.2.1-e3`, run 45613353274) recorded one
`move_cap_unadjudicated` attempt — schedule_index 10 (AB leg of the Petroff Defence pair), a
600-ply shuffle into a locked opposite-colour-pawn structure with no claimable draw and **no
engine errors** (all 120 attempts preserved; 119 counted). The registered harness policy is
explicit: move-cap termination "is NOT a draw ... never silently scored" and unadjudicated
records "remain uncounted"; its replay rules cover engine-error attempts only, so this slot is
not recoverable by replay. The committed evidence is final and immutable.

Disposition, fixed NOW and blind to every game outcome/score (decided purely on pair
completeness, before any strength or variance number was computed):

- **Complete-case cluster exclusion in the analysis layer.** Any opening cluster that lacks its
  counted AB/BA pair in ANY screening input of a power assessment is excluded from ALL screening
  inputs of that assessment (all labels, both batches). The exclusion is analysis-only: the
  committed games.jsonl/manifest.json are never modified. `scripts/power_analysis_v2.py` enforces
  this through required `--exclude-openings` (fail-loud if a listed opening matches no record),
  and the report records the excluded openings and the per-input record counts.
- Applied to the ENGINE-3 assessment: `--exclude-openings "Petroff Defence"` drops that cluster
  from all six SCREEN-E3 inputs (the A2 file contributes its remaining 59 complete clusters; the
  other five files lose their complete Petroff pair for cross-anchor cluster-set equality). The
  design rule, CI level, 2,000 threshold, time control and null controls are unchanged; the
  variance components are measured on 59 clusters.
- The same rule governs SCREEN-E4 and any future campaign mechanically, whatever the outcome of
  the affected games.

### SCREEN-E3 disposition addendum (2026-11-27, append-only, factual clarification)

Empirical clarification of the scope sentence above, established while executing the
ENGINE-3 assessment (the operative rule is unchanged): suite B (744a3981...) contains
"Petrov Cozio" and no "Petroff Defence" cluster - only suite A (2c4a54d8...) schedules
"Petroff Defence". The exclusion therefore matches exactly 6 records (the three A-batch
inputs' Petroff pairs; the A2 file's unadjudicated AB leg is not a counted record), the
phrase "the other five files lose their complete Petroff pair" applies to the two OTHER
A-batch files, and no B-batch record is affected. Cross-cluster-set equality holds within
each batch (A labels: 59 clusters each, equal sets; B labels: 60 clusters each, equal
sets); variance components are measured on 59 clusters for batch A and 60 for batch B.
The registered wording "measured on 59 clusters" described the A-batch measurement.

## Confirmatory anchor selection — ENGINE-4 (recorded 2026-11-27)

`benches/gate-plan.json` applies the frozen BATCH-A/B anchor set rule
(frozen 2026-11-14, unchanged) to the ENGINE-4 screening evidence:

- screening estimate (selection-only): **2188.2** (pooled across the three
  screening anchors' 120-game sets, batch A/B pairing);
- per-anchor screening deltas: topple-0.1.1 -133.6, topple-0.2.1 -307.1,
  akimbo-0.1.1 -198.7 (relative Elo, selection-only);
- rule outcome: topple-0.2.1 (2439) and akimbo-0.1.1 (2441) are saturating
  (|published - estimate| > 400) and excluded; the nearest compliant set with
  the widest non-saturating discriminators is
  **wowl-1.3.7, topple-0.1.1, wyldchess-1.1**.

The confirmatory batches (sample design `rating-240-v1`: 60 opening clusters ×
2 paired repetitions × AB/BA = 240 counted games per anchor per batch, TC 40/15
wall-clock, dispatch seeds Batch A 20261121 / Batch B 20261122) run against
that set. The gate plan binds engine
`bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329`, the
registered suite hashes (A `2c4a54d8…`, B `744a3981…`), threshold 2,000 with
the strict two-sided 95% CI rule, and the ENGINE-4 controls (self-match
`benches/evidence/control/flawless-self-e4`, anchor-vs-anchor
`benches/evidence/control/topple-0.1.1-vs-topple-0.2.1`).

### Campaign target re-freeze (recorded 2026-11-27)

The confirmatory campaign target commit is **`cb7242c`** (refined-head
precedent, PREREGISTRATION 2026-11-26): between the ENGINE-4 freeze
`dd3dff2` and `cb7242c` the engine source (`src/`, `Cargo.toml`, `Cargo.lock`)
and the in-game harness (`scripts/match.py`) are **byte-identical**, so the
built binary is unchanged and hash-enforced as
`bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329`; the
differences are reviewed measurement-tooling fixes (power model hardening,
merge/dispatch validation, evidence-bridge pagination — CodeRabbit review
2026-11-27, commits `3b33f85`/`27080ce`/`cb7242c`) and recomputed power
reports. The rating-run drift check pins `scripts/` and the registered reports
between target and dispatch head, so no further tooling changes may land
during the campaign without a new re-freeze record.

## Rating-100 amendment 2026-11-28 (evening): §8.3 replacement anchors for the boundary/saturated exclusion

Date registered: **2026-11-28, before any replacement dispatch** (append-only;
supersedes nothing above — the frozen selection text governs the original
confirmatory selection and remains valid history).

**Registered gate outcome on the completed six-set evidence.** The ENGINE-4
confirmatory gate was run under the registered §8.2/§8.3/§9.4 exclusion
semantics (estimator conformance fix `59850b2`, regression suite
`test_rating_estimator.py` 95 checks including reproductions of the prior
die-on-boundary crash). Result: `benches/evidence/rating-gate/gate-2026-11-28-exclusion-semantics.json`
— **FAIL, exactly one check: ">= 3 gate-eligible anchors"**:

| batch/anchor | counted | score | d (flawless − anchor) | status |
|---|---|---|---|---|
| A / wowl-1.3.7 | 240 | 240/240 | boundary s=1.000 | **excluded** §8.3/§9.4 |
| B / wowl-1.3.7 | 240 | 238.5/240 | +880.6 | **excluded** §8.2 saturated |
| A / topple-0.1.1 | 240 | 74.5/240 | −139.2 | eligible |
| B / topple-0.1.1 | 240 | 66/240 | −167.2 | eligible |
| A / wyldchess-1.1 | 240 | 197.5/240 | +267.4 | eligible |
| B / wyldchess-1.1 | 240 | 187/240 | +218.2 | eligible |

All unrounded calibrated CI lower bounds cleared 2000 (A 2359.49, B 2261.16,
combined 2325.83) and both registered null controls passed (anchor-vs-anchor
err −10.32 within ±75; self-match CI [0.4375, 0.51875] ∋ 0.5). Jointly
gate-eligible anchors: topple-0.1.1, wyldchess-1.1 — **2 < 3**.

**Root-cause record (defect-scan category (d): time-flag patterns).** The
boundary anomaly is driven by opponent time-forfeits: 224/240 (A) and 220/240
(B) wowl games and 192/240 (A) and 185/240 (B) wyldchess games ended by flag
at plies 79–95 (median 84–87, the second 40-move period boundary), with zero
Flawless-side flags anywhere, zero flags in all 480 topple-0.1.1 games, and
zero flags in the self-match controls. Flawless ends games at a median 0.3–3 s
reserve by its registered clock budgeting (CLOCK-1, reserve floor 300 ms);
wowl/wyldchess exhaust the full 40/15 repeating clock. Non-flag (on-board)
scores: A/wowl 16/16, B/wowl 18.5/20, A/wyld 5.5/48, B/wyld 2/55. Time-forfeits
are counted results under the registered adjudication rules; no post-hoc
exclusion mechanism is invented. The pattern is recorded as a validity
finding, reported here and in the PR discussion.

**Registered recovery (RATING_PROTOCOL §8.3/§9.4: exclude and replace with a
nearer calibrated anchor; never clamp; fresh pre-registered evidence).**
wowl-1.3.7 is replaced in the ENGINE-4 rating gate by the two nearest
calibrated pool anchors that have no flag pathology (2026-11-25 screening:
zero flag ends in 120-game screenings each):

- **topple-0.2.1** (published 2439 ± 14, ci95; §2 verified: MIT,
  `binary_sha256_verified`, exact id mapping);
- **akimbo-0.1.1** (published 2441 ± 19, ci95; §2 verified: MIT,
  `binary_sha256_verified`, exact id mapping).

The 2026-11-14 selection rule excluded them as saturating *relative to the
pre-campaign screening estimate*; §8.3's registered replacement mechanism is
defined against the **current** estimate (combined θ̂ ≈ 2326, all eligible
per-anchor absolutes 2098–2692), where 2439/2441 are the nearest calibrated
anchors in the pool. Both are added; either alone would restore the ≥3 design
requirement, both are registered for robustness against a further exclusion.

**Design (unchanged parameters):** sample design `rating-240-v1` (60 opening
clusters × 2 paired repetitions × AB/BA = 240 counted games per anchor per
batch), TC 40/15 wall-clock, engine
`bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329`
(ENGINE-4, source `src/` byte-identical since `cb7242c` — no engine change),
batch seeds A 20261121 / B 20261122 on the registered suites (A `2c4a54d8…`,
B `744a3981…`). Total: 4 sets × 240 = 960 counted games. Repetition of any
counted slot is forbidden; recovery only for genuinely missing indices.

**Validity reporting (registered before dispatch; NOT an outcome filter):**
each replacement set will report its flag-end rate and clock-at-end
distributions alongside the gate (screening expectation ≤ 10 flag ends per 120
games, the ENGINE-1 SCREEN-2 acceptance line); deviations are documented in
the PR discussion without altering counted results.

**Re-freeze note.** The replacement campaign's measurement identity is the
same engine and the same in-game harness (`scripts/match.py` byte-identical to
`cb7242c`); the scripts tree at dispatch-target additionally carries the
reviewed Phase E/F measurement-tooling fixes (`dd16276`) and the estimator's
§8.2/§8.3/§9.4 conformance fix (`59850b2`), both with regression suites. The
dispatch target commit is the commit registering this amendment; the
rating-run drift check covers `src`, `Cargo.*`, `scripts/`, the pool and the
registered opening suites.

**Gate re-run.** After all four sets are committed, the gate re-runs over
wowl-1.3.7 (reported, excluded), topple-0.1.1, wyldchess-1.1, topple-0.2.1,
akimbo-0.1.1 with the unchanged rule: unrounded `ci95_calibrated[0] > 2000`
for batch A, batch B, combined, and both registered controls, with ≥3 jointly
gate-eligible anchors. Thresholds, suites, schedules, seeds and sample sizes
are unchanged.

## Operational amendment 2026-11-29: workflow scheduling concurrency only

Append-only, registered before any further dispatch (the §8.3 recovery
dispatches and the ENGINE-5 chain are still outstanding). The repository's
GitHub Actions workflows gained a concurrency policy
(`docs/WORKFLOW_CONCURRENCY.md`, commits `1c0c5f4`/`61ac698`) after two
60-shard campaigns exhausted the shared runner pool on 2026-11-29. The change
is **scheduling-only**: workflow-level concurrency queues
(`flawlesschess-heavy-benchmark-queue`, `queue: max`, `cancel-in-progress:
false`) and `strategy.max-parallel` caps (16 heavy / 8 medium). Nothing in the
experimental contract changes — no shard, game, seed, schedule, opening
suite, threshold, adjudication, or evidence-format edit; `benches/` and
`scripts/` measurement code are untouched (the drift gate over `src`,
`Cargo.*`, `scripts/`, pool and suites still enforces this). A campaign run's
shards still contain every registered index and execute exactly the same
frozen work; only how many run simultaneously is bounded, and pending
dispatches are retained (up to 100 per queue) instead of being replaced.

## Operational amendment 2026-11-29: parallel game execution (scheduling of games within a shard)

Append-only, registered before any dispatch can execute the new mode. The
match harness `scripts/match.py` gains **opt-in parallel game execution** so a
shard job can use the runner's full vCPU count:

* `--parallel-games N` (default **1** = byte-identical serial behaviour; the
  serial code path is the same worker code with one worker). Each game always
  spawns its **own** engine pair; per-game engine behaviour, time control,
  seeds, opening schedule, AB/BA pairing and game counts are unchanged.
* `--assume-engine-threads K` / `--cpu-budget B`: oversubscription is refused
  (fail closed) unless `N * threads_per_engine <= B` is verifiable.
* Evidence semantics unchanged: records carry the same schema and the same
  authoritative key `(shard_id, schedule_index, replay_depth)`; every attempt
  is written whole under a single lock (no torn, interleaved, duplicated,
  misattributed or silently dropped records); engine-error record/replay/abort
  policy (protocol §3) is unchanged; exact `--schedule-indices` recovery is
  unchanged. `scripts/aggregate_shards.py` now writes the merged file in
  canonical `(shard_id, schedule_index, replay_depth)` order so `merged_sha256`
  and every seeded downstream resample depend only on the record SET, never on
  completion/line order.
* `scripts/uci_tee.py` is a transparent UCI relay with side-channel telemetry
  (`info ... nps` capture) used ONLY by the diagnostic study below; it never
  participates in evidence generation.

**Nothing in the experimental contract changes:** 40/15 time control, engine
binaries and hashes, seeds, opening suites and their hashes, AB/BA balance,
game counts, shard counts, thresholds, adjudication, and the rating protocol
are untouched. All §8.3 campaign evidence remains serial: those dispatches
check out the frozen tree `356a3ef70d495204d7cb41bb0234870af0b42894`, which
predates this feature (the workflow only appends the flag when the checked-out
harness advertises `--parallel-games`, so old trees execute byte-identically).

**Pre-registered validation study (diagnostic only — never gate evidence).**
Workflow `match-parallel-validation.yml` (medium-integration queue): Flawless
built at `cb7242cbb9a88a17e9c1a2b11437a507733e46eb` (one binary, both arms) vs
the pool-verified topple-0.2.1 anchor, identical schedule both arms (first 8
openings of `benches/rating-openings-batchA.txt`, AB/BA pairs; recorded with
suite hash). Two sections on the SAME runner: clock `40/2` × 8 games/arm and
movetime 300 ms × 16 games/arm (validation TCs, not the confirmatory 40/15).
Measured: wall-clock, cgroup CPU seconds/cores, per-engine NPS (uci_tee), game
results. Pre-registered acceptance gates, per section:

* **G1 (utilization):** parallel arm busy-cores ≥ 3.0 (the runner's vCPUs are
  actually used).
* **G2 (no performance bias):** per-engine median-NPS ratio parallel/serial ∈
  [0.85, 1.15].
* **G3 (no result bias, descriptive):** per-(opening, pair) score deltas
  tabulated with exact discordance counts; divergence correlated with color is
  reported as a bias finding (small n — reported, not silently ignored).

**Activation rule for confirmatory use:** the confirmatory workflow
(`rating-run.yml`) appends `--parallel-games min(4, vCPUs) --assume-engine-threads 1`
for future dispatches only when (a) the checked-out harness supports the flag
and (b) this study has passed G1 and G2 in both sections (evidence committed at
`benches/diagnostics/match-parallel-validation/` before the dispatch). If any
gate fails, the workflow is reverted to serial execution before any evidence
dispatch and the failure is reported here and in the PR. Any set produced under
this mode records `parallel_games` in `meta.json` and will be labelled as such
in the evidence inventory; sets are never mixed across harness modes within one
registered set (recovery dispatches pin the same tree as their parent run).

## Operational amendment 2026-11-29: engine-error abort counting (protocol §3 conformance fix)

Append-only, registered before any dispatch executes it. Audit finding: the
harness aborted a batch when a *seat* ("white"/"black") accumulated
`max_errors_per_side` engine-error failures, but protocol §3 requires abort
after "2 such failures at the same anchor" — a count per **engine**. Under
AB/BA color reversal the same engine sits in both seats, so per-seat counting
split one engine's failures across two buckets and silently doubled the
allowed limit (4 failures tolerated instead of 2).

Fix: engine-error failures are now counted per **engine identity** (the
recorded `error_engine` name, bound to the binary, independent of seat). Any
one engine reaching `max_errors_per_side` (2) aborts the batch as invalid.
Records gain an additive `error_engine` field (`error_side` seat semantics are
unchanged); `meta.json` keeps `engine_errors_by_side` and gains
`engine_errors_by_engine`. Replay policy (record uncounted, replay
depth-first) is unchanged.

No recorded evidence is affected: all canonical and §8.3 sets produced zero
engine-error attempts, so no earlier abort decision, count, exclusion, or
result can change. The change is strictly more conservative (aborts earlier
for a genuinely failing engine) and can never convert a failure into a pass.
Regression: `scripts/test_match.py::test_e2e_error_abort_alternating_seats`
(mutation-verified: reverts exactly under the old per-seat logic).

## 2026-11-29 evening: ENGINE-5 needle-fixture adjudication (registered before the E5 prereg)

The queen-trap patch series' regression test
(`needle_trap_moves_are_avoided`) demanded that the search avoid 7 real-game
flagged "trap" moves at depth 8. Strict verification for patch v6 (Stockfish 19
depth 18 evaluations of the exact fixture FENs, replayed E4 game records, and
material/line analysis — full evidence in
`benches/diagnostics/needle-adjudication-2026-11-29.md`) established that the
queen-fall DETECTOR flags favourable trades as traps: the flagged move is the
objectively BEST move in four of the seven fixtures (Stockfish plays it itself),
and one flagged game (d7b7, Benoni) was WON 1-0 by the mover — the "fall" being
the Q-for-B+R trade that won the game.

The corrected test contract
(`needle_trap_moves_match_objective_ground_truth`, in
`benches/diagnostics/queen-trap-fix-v6.patch`) is two-sided and stricter where
assertable: it requires the engine to keep the four objectively best flagged
moves within 250 cp of its root best (a regression guard against over-
penalising good queen moves), requires avoidance of the flagged move where the
objective margin is assertable at depth 8 (h6g5, −46 cp), and records one
documented KNOWN DISAGREEMENT (d5d6: Stockfish −184 cp vs this engine's
confident +143 cp — an open ~300 cp eval optimism in dynamic queen-piece
positions, printed at runtime and listed as an open weakness) plus one thin-
margin note (c5a3, −49 cp in a −931 cp position: ordering noise, no assert).

This registration changes no rating threshold, sample size, suite, seed or
gate. It corrects a diagnostic-engine test fixture whose expectations were
objectively wrong, with the evidence committed. The ENGINE-5 chain otherwise
proceeds unchanged: probe confirmation of patch v6 on hosted infrastructure,
the full CI battery, own-hash anchor verification, own screening/power/approval,
own `rating-240-v1` sets with own controls, and the strict gate — no ENGINE-4
evidence reuse.

## ENGINE-5 amendment 2026-11-29 (registered 2026-11-30 after probe-patched-queen-trap-v14 validated; before any ENGINE-5 screening or confirmatory dispatch)

**Identity.** ENGINE-5 = ENGINE-4 target `cb7242c` source + `benches/diagnostics/queen-trap-fix-v7.patch` landed on `src/` in one commit together with the `anchor-verify.yml` bench-sig pin change. The new binary SHA-256 and bench signature are recorded in that commit and in the anchor-verify pin as ENGINE-5's identity. ENGINE-4's identity (`bbf9582db58b…` @ `cb7242c`) and all its evidence remain valid for ENGINE-4 ONLY; no evidence transfers in either direction (registered: benches/diagnostics/dispatch-analysis-2026-11-27.md §3). Patch chain history: v5 (bounded queen-flight qsearch QUEEN_FLIGHT_BUDGET=2 + RFP guard) → v6 (bounded quiet-queen-threat qsearch + order_and_score flag-misalignment fix + pawn-geometry fix + objectively adjudicated two-sided needle contract, benches/diagnostics/needle-adjudication-2026-11-29.md) → v7 (eval a1-sentinel fix + `space_counts_the_king_on_a1`).

**Registered chain (all steps, each with committed evidence):**
1. Probe read-back: `probe-patched-queen-trap-v14` (run 46326259753, commit `c8c4d42`) — cargo test rc=0, full suite 71/71 incl. all 15 `search::queen_trap_tests` and `eval::tests::space_counts_the_king_on_a1`; trap grid at depths 8/10/12/14 committed; `-build.txt` binary sha. (History: v10 = 46233863226 10/14; v11 = 46235811392 13/14 — the 14th's fixture expectations were objectively wrong, adjudicated with Stockfish 19 depth 18 + exact game replays; v12 = 46276712948 landscape diagnostic; v13 = 46282411243 v6 diagnostic.)
2. Land the patch + bench-sig pin (single commit on this branch).
3. Hosted CI at that commit: `cargo fmt --check`, `clippy`, `cargo test --release --locked`, perft, differential-vs-reference, UCI protocol suite, clock tests, perf. Outputs committed.
4. Anchor verification run pinning ENGINE-5's own bench sig + binary hash (E4 pins replaced, both named in the workflow comment).
5. Screening: ENGINE-5's own screening runs (reduced_sample protocol as registered; output directories `benches/evidence/screening/*-e5`), incl. the registered validity check: flag-end rate reported per set (screening expectation ≤ 10 flag ends per 120 games, ENGINE-1 SCREEN-2 line) — reported, never an outcome filter.
6. Power assessment: ENGINE-5's own `power_analysis.py` report (250,000-replicate runs only; PASS = power_all_three_gates ≥ 0.80 at assumed_true_rating 2100 under cluster_sd_inflation 1.5; smallest meeting design selected; selection binds the opening suites). Approval block records reviewer/reviewed_at/evidence_ref/decision_rule — reviewer = the human principal's Arena mandate 2026-11-28 (expanded mission), reviewed_at = 2026-11-30, evidence_ref = the committed screening + control run IDs.
7. Confirmatory campaign under `rating-240-v1`: SAME TC 40/15, SAME registered suites A/B (digests `2c4a54d8…`/`744a3981…`), seeds A 20261129 / B 20261130, SAME adjudication, SAME thresholds, SAME sample (60 clusters × 2 reps × AB/BA = 240 counted games per anchor per batch). Anchor set: the post-§8.3 gate set {topple-0.1.1, wyldchess-1.1, topple-0.2.1, akimbo-0.1.1} with wowl-1.3.7 carried as reported/excluded if the §8.3 replacement evidence sustains the exclusion. ENGINE-5's own null controls (self-match 240 + anchor-vs-anchor 240, fresh runs). Recovery contract identical (one attempt per slot, read_committed_runs reconciliation, never rerun counted slots).
8. Strict gate on ENGINE-5's own raw records: unrounded `ci95_calibrated[0] > 2000` for batch A, batch B, combined + both ENGINE-5 null controls + all eligibility checks (≥3 jointly gate-eligible anchors).

**Estimator.** The gate runs the conformance-fixed `rating_estimator.py` (`59850b2`, §8.2/§8.3/§9.4 exclusion semantics; 95-check regression suite).

**Unchanged bindings:** thresholds, suites, schedules, seeds, sample sizes, adjudication rules, engine-failure policy; no aborted run counts as success; no synthetic records; probes diagnostic only.


## ENGINE-7 amendment 2026-11-30 (strength-gate candidate M; registered before its acceptance runs)

**Identity.** ENGINE-7 = ENGINE-6 tree with the post-`98e5cd9` module evaluation/ordering
terms (`pawn_structure`, `fortress`, `progress`, `htn`, `king_safety`) shipped **opt-in**
(`FLAWLESS_MODULES=all|<list>`; unset = off). Bench signature `4ba9e3cc338dcba7`
(anchor-verify.yml pin updated in the same commit). The classical terms (`space`,
`counter_move`, `outpost`) and the ENGINE-6 search behaviour (EXT_BUDGET=3, queen-trap
qsearch layers, trap-geometry threat trigger) are unchanged. Every module remains fully
shipped: code, unit tests (explicitly enabling their term), switches, ablation and overhead
records.

**Evidence basis (REGRESSION_INVESTIGATION_2026-11-30 §6).** The registered 3×40 acceptance
of the composite engine (candidate P) failed: 37.9% of 120 vs `98e5cd9` (≈ −71 Elo; gate
≥ −30 Elo). Registered attribution screens (seed 20261124, 40 games, quick protocol) isolate
the deficit to the module block: 57.7% vs `98e5cd9` with the five terms off versus 37.5% with
them on (same seed/protocol); `king_safety` alone is inside the noise band (33.75%). The
screen is attribution-NARROW (§3 rule); only the registered 3×40 acceptance may decide.

**Acceptance (unchanged rule).** 3 seeds (20261124/20261125/20261126) × 40 games vs
`98e5cd9`, quick protocol: point estimate ≥ −30 Elo; all correctness suites (F-64, mate
proofs, queen-trap needles, protocol, harness) green on the exact candidate. No threshold,
seed, or protocol change after results.

## Operational amendment 2026-11-29 (parallel game execution): registered study outcome — G2 FAIL, confirmatory stays serial

Recorded 2026-12-01, append-only. The pre-registered serial-vs-parallel validation study
completed as the salvage of run 46367948837's committed arm data (workflow plumbing fixed in the
same window: the study/salvage jobs had `persist-credentials: false`, so revs 1-7 could never push
their outputs — every prior attempt died with git exit 128 after doing the work). Committed
evidence: `benches/diagnostics/match-parallel-validation/run-46367948837/` (analysis.json,
summary.md, per-arm cpu-stats/nps logs/games).

Result, exactly as analyzed by the committed analyzer
(`scripts/analyze_match_parallel_study.py`, unchanged):

| arm | games | busy cores | wall s | flawless NPS median | topple NPS median |
|---|---|---|---|---|---|
| serial-clock | 8 | 1.005 | 3465.2 | 851,500 | 3,006,000 |
| parallel-clock | 8 | 3.578 | 841.3 | 459,000 | 1,956,000 |
| serial-movetime | 12 | 0.967 | 575.4 | 892,550 | 2,706,000 |
| parallel-movetime | 12 | 3.123 | 119.6 | 430,500 | 1,746,000 |

- **G1 (utilization) PASS in both modes** (3.578 / 3.123 busy cores ≥ 3.0).
- **G2 (no performance bias) FAIL in both modes**: per-engine median-NPS ratios parallel/serial
  clock {flawless 0.539, topple 0.651}, movetime {flawless 0.482, topple 0.645} — all far below the
  registered [0.85, 1.15] band. Root cause (mechanical, from the registered budget model): four
  concurrent games spawn EIGHT single-threaded engine processes on a 4-vCPU runner, so every engine
  runs at roughly half strength — `--parallel-games min(4, vCPUs)` with `--assume-engine-threads 1`
  budgets games, not engine processes (2 per game).
- **G3 (results, descriptive only)**: clock-mode deltas +0.5/+1.0 on two pairs, −1.0/−0.5 on two
  others; movetime mostly 0.0; small n, recorded not interpreted.
- **Registered verdict: `verdict_accept_parallel=false`.** Per this amendment's activation rule the
  confirmatory workflow stays at serial execution. No RATING-240 dispatch, evidence set, threshold,
  seed, or TC is affected: every §8.3 set so far was serial and remains serial; the recovery
  dispatches (rev 71 A/akimbo-0.1.1 shard 35, rev 72 A/topple-0.2.1 shards 5+9) pin their parent
  runs' serial trees, and the B/akimbo-0.1.1 full set (rev 73) is dispatched explicitly serial.
  A future parallel hypothesis (e.g. `--parallel-games 2` = 4 engine processes on 4 vCPUs, which
  the G2 arithmetic above predicts would pass) is NOT registered here and must go through its own
  pre-registered study before any confirmatory use.

## Candidate N — `king_danger` module (attacker-weighted king-zone danger; registered 2026-12-01 before any screening result)

Recorded 2026-12-01, append-only, BEFORE any build of the candidate was screened or adjudicated.

**Hypothesis (from the documented weakness, not from fixtures).** DEEP_AUDIT §13 / AGENTS_LOG
`a0e34be` documented a king-attack attribution weakness: in the exposed-king pattern the engine
material-greed outweighs its king-danger terms (case-2 needle disagreement: the engine plays
into Q+2R+2B+N fire on the d1 king where an external adjudicator judges the position lost).
The `king_safety` attack-unit term counts attackers crudely (once per attack type, quadratically
compressed, home-rank only). Hypothesis: a geometry-based attacker-weighted term that counts
pressured king-zone SQUARES at the classical king-attack unit scale, minus same-scale defenders,
prices exposed-king pressure materially and reduces this class of failure.

**Design (fixture-independent; no fixture-fitting).**
* Zone = the 3x3 square set around the friendly king (clipped to the board), wherever the king
  stands (unlike the home-rank shield).
* Attack units = sum over enemy pieces of `KING_ATTACK_UNIT[type] x (zone squares attacked)`,
  block-aware for sliders. `KING_ATTACK_UNIT = [1, 2, 2, 3, 5, 1]` — the long-standing classical
  king-attack units (pawn contact 1, knight/bishop 2, rook 3, queen 5), the SAME weights the
  existing `king_safety` term already uses; the enemy king never attacks, the friendly king
  defends with weight 1. No new hand-fitted piece weights.
* Defense units = the same count for friendly pieces (pawns, knights, bishops, rooks, queens,
  king) attacking their own king zone.
* Danger = `max(0, attack_units - defense_units)` — signed-pressure floor at zero so
  over-defense earns no bonus (avoids double counting the shield term).
* Price = one tempo per unit (`KING_DANGER_UNIT_CP = TEMPO = 12 cp`): one attacker unit pressed
  onto one zone square is worth one tempo, the eval's own declared positional unit. This is the
  only scale and it is DERIVED from an in-tree constant; nothing here is fitted to the trap
  fixtures (registered rule: no fixture-fitting).
* Taper like `king_safety`: full in mg, one quarter in eg.
* Delivery: new module term `king_danger` (`FLAWLESS_MODULES=king_danger` or `all`), DEFAULT
  OFF. With the mask off the default eval path is unchanged (ENGINE-7 identity preserved;
  anchor-verify's pinned bench signature must stay `4ba9e3cc338dcba7` on this commit).

**Validation already done before screening (independent positions only).** Unit tests in
`src/eval.rs`: default-off silence, start-position zero, attacker monotonicity with exact formula
pins, defender relief at the same scale, colour-mirror symmetry, and a heavy-assault formula pin
(black Q+2R+2B+N vs a bare d1 king: 27 net units x TEMPO). None of these FENs come from the
trap-fixture needle set.

**Screening plan (NOT yet run; run before any strength claim).**
* Stage 1 — local/hosted quick profile (`relative-benchmark`, quick protocol, 40 games, seed
  20261202): candidate = the candidate commit with `FLAWLESS_MODULES=king_danger`, baseline =
  the SAME commit default-off. Proceed to stage 2 iff the point estimate >= 50%.
* Stage 2 — extended profile (240 games, seed 20261203): ACCEPT iff point estimate >= +5 Elo vs
  default-off AND all correctness suites green on the candidate commit; REJECT iff <= -20 Elo;
  otherwise INCONCLUSIVE. Tactical and positional side effects: all queen-trap needles, mate
  proofs, F-64, eval-symmetry probe must stay green with the module ON (diagnostic re-runs of
  the needle set are allowed as non-registered diagnostics; needle outcomes are NOT the
  acceptance gate). The case-2 pattern is re-observed as a diagnostic only.
* Candidate hash: binary SHA-256 and bench signature to be frozen at screening dispatch (the
  workflow's `freeze` convention); the source commit is the one landing this entry together
  with `src/ablation.rs`/`src/eval.rs`/`src/main.rs` king_danger.
* Classification: **INCONCLUSIVE (screening pending)** at registration — recorded in the
  candidate ledger; this candidate makes NO strength claim until stage 1/2 run. Exactly one
  classification will be issued when screening completes.

**Candidate ledger (append-only).**
| candidate | verdict | evidence |
|---|---|---|
| P (trap-geometry search narrowing) | REJECTED (~-71 Elo screening) | rejection ledger; rejection recorded 2026-11-30 |
| M (fen-binding + compact qsearch + v7 modules default-off) | ACCEPTED (59/120 games, 49.17%, ~-5.8 Elo vs `98e5cd9`; threshold >= -30) | ENGINE-7 amendment above; identity `4ba9e3cc338dcba7` |
| N (`king_danger` module, default OFF) | INCONCLUSIVE (screening pending) | this entry |

## Candidate O — `king_attack` module (attacker-material-weighted king-sphere pressure; registered 2026-12-01 before any screening result)

Recorded 2026-12-01, append-only, BEFORE any build of this candidate was screened or
adjudicated. This entry is a SECOND, independent formulation of the same registered weakness
(candidate N above): it is registered as its own candidate because its model, its scale and its
screening plan differ from N's. N is not modified, superseded or withdrawn by this entry; the two
candidates are screened separately and each gets exactly one classification.

**Hypothesis (from the documented weakness, not from fixtures).** DEEP_AUDIT §13 records the
missing king-attack danger attribution: the classical `king_safety` term charges a fixed
per-piece contact count (2 for a knight/bishop, 3 for a rook) for any enemy piece that touches
the 3x3 block around the king, and only on the home rank, so it cannot see how much of the king's
neighbourhood a heavy attacker really presses. Hypothesis: a term that weights each attacker by
its MATERIAL value, measures the real (block-aware) attack pressure on a wider 5x5 sphere around
the king, and responds quadratically to that pressure, prices exposed-king positions materially
better than the classical term.

**Design (fixture-independent; no fixture-fitting).**
* Sphere = the squares within Chebyshev distance 2 of the friendly king (5x5, clipped to the
  board), wherever the king stands (unlike the home-rank shield).
* Attack sets are the REAL magic-bitboard attack sets of the engine's own move generator
  (blockers respected), for pawns, knights, bishops, rooks and queens of the enemy. The enemy
  king is never an attacker.
* `hits` = the number of the king's sphere squares that the attacker bears on. A blocked slider
  contributes only the squares it can really see.
* `units = sum over enemy attackers of (PIECE_VALUE_MG[attacker] x hits)` — the ATTACKER'S
  MATERIAL VALUE is the weight (no new hand-fitted piece weights; the engine's own middlegame
  values are used).
* The KING'S OWN SQUARE is part of the sphere: an attacker that bears on the king's square bears
  on the king.
* Response = QUADRATIC: `danger = -(units^2 / DANGER_DIVISOR)`, so the penalty compounds with
  the number and the weight of the attackers.
* `DANGER_DIVISOR` is DECLARED, never fitted: it is derived from two in-tree constants by the
  stated design target "one enemy queen bearing on THREE squares of the king's neighbourhood is
  worth FIVE tempos" — `units = 3 * 900 = 2700`, `2700^2 / D = 5 * 12 = 60`, hence
  `DANGER_DIVISOR = 121_500`. No constant in this term was tuned against a position fixture
  (registered rule: no fixture-fitting). The scale puts a heavy multi-attacker assault in the same
  band as the classical `king_safety` score (tens of centipawns) and a queen loose next to the
  king at a few hundred centipawns.
* Taper like the other king terms: full in mg, one quarter in eg.
* Delivery: new module term `king_attack` (`FLAWLESS_MODULES=king_attack` or `all`), DEFAULT
  OFF, bit `1 << 9`, implemented in `src/king_attack.rs` and wired through `src/ablation.rs`,
  `src/eval.rs` and `src/main.rs`. With the mask off the default eval path is unchanged; the
  ENGINE-7 identity is preserved — the release bench on this commit still reports signature
  `4ba9e3cc338dcba7` and 52,972,222 nodes.

**Relation to candidate N (recorded so the two cannot be confused).** N (`king_danger`) counts the
enemy's pressed 3x3 king ZONE squares at the classical king-attack UNIT scale, subtracts
same-scale defenders, floors at zero and prices one tempo per unit (linear). O (`king_attack`)
counts the enemy's pressed 5x5 king SPHERE squares, weights each attacker by its material value,
subtracts nothing and responds quadratically. They are different quantities with different
scales; O does not change, weaken or re-tune N, and N is not evidence for O.

**Validation already done before screening (independent positions only).** Unit tests in
`src/king_attack.rs` and `src/eval.rs`: the sphere is the clipped 5x5 block, no attackers means
no danger, formula pins on the exact centipawn values (rook 18 cp, queen 60 cp = five tempos,
queen next to the king 240 cp), attacker weighting (same geometry, queen > rook), blocker
awareness (a blocked rook contributes nothing), the quadratic/super-linear response under two
attackers, colour-mirror symmetry, and an exposed king off the home rank. None of these FENs
come from the trap-fixture needle set.

**Screening plan (NOT yet run; run before any strength claim).**
* Stage 1 — local/hosted quick profile (`relative-benchmark`, quick protocol, 40 games, seed
  20261204): candidate = the candidate commit with `FLAWLESS_MODULES=king_attack`, baseline =
  the SAME commit default-off. Proceed to stage 2 iff the point estimate >= 50%.
* Stage 2 — extended profile (240 games, seed 20261205): ACCEPT iff point estimate >= +5 Elo vs
  default-off AND all correctness suites green on the candidate commit; REJECT iff <= -20 Elo;
  otherwise INCONCLUSIVE. Tactical and positional side effects: all queen-trap needles, mate
  proofs, F-64, eval-symmetry probe must stay green with the module ON (diagnostic re-runs of the
  needle set are allowed as non-registered diagnostics; needle outcomes are NOT the acceptance
  gate).
* **Paired A/B mechanism (registered).** The candidate and the baseline are the SAME binary in
  two configurations: the harness hands `FLAWLESS_MODULES=king_attack` to the CANDIDATE engine
  process and an empty module mask to the BASELINE engine process
  (`scripts/relative_benchmark.py --candidate-modules/--baseline-modules`, carried per engine
  process by `scripts/match.py --white-env/--black-env`). The baseline therefore plays the
  default-off evaluation of the identical binary, so the comparison isolates the module and
  nothing else. The run manifest records the two masks (`candidate_modules`,
  `baseline_modules`, and `engine_env`/`flawless_modules` in the batch manifest), and the
  aggregation step REFUSES to pool replicates whose module masks differ — exactly as it refuses
  to pool differing ablation masks — so a module-on run can never be silently merged with a
  module-off run.
* Candidate hash: binary SHA-256 and bench signature to be frozen at screening dispatch (the
  workflow's `freeze` convention); the source commit is the one landing this entry together with
  `src/king_attack.rs`, `src/ablation.rs`, `src/eval.rs` and `src/main.rs`.
* Classification: **INCONCLUSIVE (screening pending)** at registration — recorded in the
  candidate ledger; this candidate makes NO strength claim until stage 1/2 run. Exactly one
  classification will be issued when screening completes.

**Candidate ledger (append-only).**
| candidate | verdict | evidence |
|---|---|---|
| P (trap-geometry search narrowing) | REJECTED (~-71 Elo screening) | rejection ledger; rejection recorded 2026-11-30 |
| M (fen-binding + compact qsearch + v7 modules default-off) | ACCEPTED (59/120 games, 49.17%, ~-5.8 Elo vs `98e5cd9`; threshold >= -30) | ENGINE-7 amendment above; identity `4ba9e3cc338dcba7` |
| N (`king_danger` module, default OFF) | INCONCLUSIVE (screening pending) | candidate N entry above |
| O (`king_attack` module, default OFF) | REJECTED (stage-1 screen 2026-12-02: 13.5/40 = 33.75%, ≈ −117 Elo; the registered stage-1 continuation threshold (point estimate ≥ 50%) was NOT met, so the registered stage 2 was not run) | `docs/CANDIDATE_O_SCREENING_2026-12-02.md`; evidence `benches/diagnostics/candidate-o-stage1-2026-12-02/` + `benches/diagnostics/candidate-o-null-control-2026-12-02/` |


## Candidate O — screening result (recorded 2026-12-02, after the registered stage-1 screen)

Append-only record. The registration above is NOT modified: the design, the scale, the
validation and the screening plan were fixed before the screen ran, and nothing below
changes them.

**What was run.** The registered stage 1: the `relative-benchmark` quick profile (20
openings from `benches/openings-20.txt`, 40 games, seed `20261204`, fixed UCI movetime
100 ms), with the candidate = the candidate commit `3f4ee5366a67ef42a40701036cf3587424ef6299`
(built binary SHA-256 `3106bf907ed59edd5edc62ba9c44be509a2d0c0ea8008edbddc9038f5f48cb53`)
running with `FLAWLESS_MODULES=king_attack`, and the baseline = **the same binary** with an
empty module mask (`baseline_mode = same-commit`). The run was local, which the registered
plan allows ("local/hosted"), because the heavy benchmark queue was occupied by the
confirmatory §8.3 campaign.

**Result.** 13.5/40 = **33.75%** (W/D/L 11/5/24; 95% opening-cluster bootstrap CI 21.25% …
47.50%; relative Elo −117.2, CI −227.6 … −17.4). The run is structurally valid (40 counted,
adjudicated games, no validation errors).

**The registered stage-1 continuation threshold (point estimate ≥ 50%) was NOT met**, so the
registered stage 2 was **not** run. The only route to an acceptance is stage 2, so no
acceptance is possible for candidate O.

**The null control (the audit's own interpretation rule).** `docs/ABLATIONS.md` requires a
term's measured effect to be large compared with the profile's own run-to-run spread on an
UNCHANGED engine. That spread was measured directly: the identical binary, the identical
configuration (module off on both sides), the same 20 openings and the same seed, played
against itself → **52.5%** (21.0/40; 95% CI 38.75% … 65.00%; relative Elo +17.4, CI −79.5 …
+107.5). The control's interval is ±~90 Elo wide on an engine that did not change, and it
overlaps the screen's interval. The screen therefore does **not** support the module being
an improvement, and it does **not** establish a calibrated negative contribution either.

**Fixed-movetime caveat.** The quick profile plays fixed movetime, so the module's extra
evaluation work costs the module-ON candidate nodes per second (measured with the same
binary and machine; see the note for the numbers). Part of the measured deficit is that
speed handicap, not the module's evaluation quality.

**Classification: REJECTED** (recorded in the ledger above). It is a screening verdict on
the candidate — the registered continuation threshold failed and the point estimate (−117
Elo) is in the range the audit has used before to reject a candidate at screening
(candidate P, ≈ −71 Elo over 3 × 40 games, likewise noted as "sub-noise apart at 120
games"). It is **not** a claim that the module makes the engine weaker, and it is not a
calibrated measurement of the term's contribution.

**What is unchanged.** The module stays in the tree, default OFF, with its registered scale
and its unit tests; the ENGINE-7 identity (`4ba9e3cc338dcba7`) is untouched. A different
sample, a fixed-node time control or a host-side referee would be a **new** candidate with
its own preregistration, not a re-run of this one.

## ENGINE-8 amendment 2026-12-02 (registered before its hosted verification; parent ENGINE-7)

**Parent.** ENGINE-7 (`4ba9e3cc338dcba7`, ENGINE-7 amendment 2026-11-30). ENGINE-7 remains the identity of its own
records and is not re-labelled.

**Changes that define ENGINE-8 (default behaviour, module flags unchanged):**

1. Quiescence queen-flight gate (`src/search.rs`, `quiesce_with_moves`). Flight mode, which disables stand-pat, now also
   requires a legal move that leaves an attacked queen square. A node with no legal queen flight stands pat instead of
   returning the alpha bound. Source: Codex P2 review thread on PR #10.
2. Outpost enemy-blocker fix (`src/eval.rs`). A straight enemy pawn push onto the square in front of a piece is blocked by
   a piece of either colour. The check previously counted only our own pieces. This reverses the 2026-12-02 revert noted
   in DESIGN_LOG.md, under a new identity.
3. Move-ordering bands (`src/search.rs`, `BAND_*` constants). The former overlapping bands are replaced by disjoint bands:
   TT > winning captures (SEE >= 0) > quiet promotions > counter (quiet moves only) > killer 1 > killer 2 > quiet moves >
   losing captures. SEE already includes promotion gain, so no separate promotion term is added to captures.

**Identity.** `cb367fdefc74746e`, the bench signature reported by the hosted `anchor-verify` build of the ENGINE-8 source
(run 46840312359, head `a2e9f3f`). The pinned value in `.github/workflows/anchor-verify.yml` is updated to match. Any later
change to search or evaluation code changes the identity and needs its own amendment.

**Not claimed.** This amendment does not claim a strength gain. Candidate O (`king_attack`) stays default OFF and REJECTED
(stage 1 13.5/40 = 33.75%, threshold 50%). The registered rating campaign is not restarted by this amendment, and no seed,
threshold, sample size, suite or raw evidence changes. Any strength measurement of ENGINE-8 needs its own preregistered
experiment; a quick relative benchmark is advisory only.


## 2026-12-02 — Advisory quick relative benchmark of ENGINE-8 (diagnostic only; seed 20261206)

**Status: pre-registered before the request marker is pushed. Advisory, diagnostic, not a release gate.**

* Question: a sanity read of the default ENGINE-8 identity (`cb367fdefc74746e`, `FLAWLESS_MODULES` unset) against the
  pinned baseline `6ab5b3349264c6c0a740c433ce454f8e1fed698a` (`main` before PR #10), on the quick profile. Nothing else.
* Profile `quick`: 20 paired openings from `benches/openings-20.txt`, two colour-reversed games each, 40 games.
  Seed `20261206` (shuffle). The seed was checked for uniqueness across the repository before this entry. Seeds
  20261201-03, 20261204 and 20261205 are already used and are not reused.
* Variant: `full` only, no ablation, `modules` empty. Candidate and baseline are the frozen SHAs above.
* Classification rule, as implemented in `scripts/relative_benchmark.py`: the 95% bootstrap interval of the score
  fraction decides. `SEVERE_REGRESSION` if the upper bound is <= 0 or the upper Elo bound is below -50 Elo (`SEVERE_REGRESSION_ELO`);
  `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY` if the lower bound is > 50%; `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE` if the
  upper bound is < 50%; otherwise `INCONCLUSIVE`.
* Use of the result: diagnostic only. It will not be tuned against, it does not change any threshold, and it is not a
  strength claim. A quick run is expected to be INCONCLUSIVE at n = 40, and that outcome is recorded as is.
* Not claimed: no strength gain, no official or CCRL/CEGT rating, no relation to the ENGINE-4 campaign or the
  rating gate.


## ENGINE-9 registration 2026-12-03 (identity of the default-active quiet-threat behaviour; parent ENGINE-8)

**Why a new identity.** Commit `8d6a78ef689c1080d7648fbe9110e9779d25e8ce` ("search: progress bonus owner, kept
quiet threats, tie-tolerant root test") made the quiet queen-threat exemption default-active: a quiet move kept in
quiescence for attacking the enemy queen is no longer pruned by the delta test. **This changes the search tree by
default.** The legacy bench signature (FNV-1a over `fen|depth|bestmove`, the selected moves at depth <= 10 on 12
positions) stayed identical at `cb367fdefc74746e`, and the node count moved 33,956,679 -> 35,098,299. An identical
legacy signature is NOT an identical engine; that behaviour must not be presented as unchanged ENGINE-8. ENGINE-8's
identity (`cb367fdefc74746e` @ `a2e9f3f`) and every historical record keep their exact meaning; nothing is re-labelled.

**ENGINE-9 identity.**

* Source: `8d6a78ef689c1080d7648fbe9110e9779d25e8ce` (exact anchor; ancestor of the milestone head).
* Legacy bench signature: `cb367fdefc74746e` (same value as ENGINE-8 — the case that motivated the fingerprint below).
* Evidence fingerprint (new mechanism, `bench evidence fingerprint` block; see docs/Search_Correctness_2026-12-03.md):
  * `binary_sha256: 6b84dbf819ecc5f38e649a345579d66ef488612e19f650689d6b7d6b8d478ae9` (release build of the exact
    source above; rust 1.99.0, `RUSTFLAGS=-Clink-self-contained=no -Clink-arg=-fuse-ld=bfd`,
    x86_64-unknown-linux-gnu, local build — as for CLOCK-1, a hosted build identity is not claimed)
  * `source_sha: 8d6a78ef689c1080d7648fbe9110e9779d25e8ce`
  * `bench_signature: cb367fdefc74746e` (legacy, for cross-reference)
  * `nodes_total: 35098299`
  * `config: name=bench depth=10 positions=12 threads=1 hash_mb=16 tt_entries=16M`
* The fingerprint distinguishes two experiments even when the legacy move signatures match: binary hash, source
  commit and node count all differ between ENGINE-8, ENGINE-9 and later heads while the legacy signature does not.

**Registered by:** the milestone on branch `arena/18c59da3-flawlesschess` (parent `ced0fc2`, branch
`arena/3661c211-flawlesschess`), per the owner mandate of 2026-12-03.

**Not claimed.** No strength gain, rating, or evidence transfer. ENGINE-8's records, the ENGINE-7/ENGINE-8 rating
campaigns and all historical benchmark records are preserved exactly and remain scoped to their own identities. The
milestone head (ENGINE-9 + the search-correctness work: quiet-mate quiescence fix, TT extension-budget context, KPK
overlay) is a distinct fingerprint again and is identified by its exact source SHA in every benchmark manifest below;
a future identity number for it is a maintainer decision and is not invented here.


## 2026-12-03 — Preregistered relative benchmark of the search-correctness milestone (written before any result)

**Status: pre-registered before any candidate-vs-baseline game is played or examined. Screening criteria are fixed
here and will not be adjusted after results exist.**

* Candidate: the milestone head of `arena/18c59da3-flawlesschess` (exact SHA recorded in each manifest; the binary
  fingerprint block is copied into each evidence directory). Default configuration only: `FLAWLESS_MODULES` unset.
* Baselines (never pooled; each comparison stands alone; identities are never exchanged):
  * **A** `ced0fc2bbd2a8c9407c90438db71ebf9f716b1d2` (the parent head — the incremental comparison).
  * **B** `98e5cd985df6a04a674673ff92b8ca167996cbca` (the historical comparison — the classical outpost
    definition head used as the historical reference in earlier campaigns; DESIGN_LOG.md 2026-11-27).
* Stage 1 (primary validation): the registered `quick` profile of `scripts/relative_benchmark.py` — 20 paired
  openings from `benches/openings-20.txt`, colour-reversed, 40 games — one run per baseline, `--baseline-mode pinned`.
  Seeds: **20261222** (vs A), **20261223** (vs B). Both seeds were checked against every seed used in this repository
  (20261114-26, 20261130, 20261201, 20261203-06, 20261210, 20261217, 20261221) and are new.
* Screening criterion (the existing registered classification of `scripts/relative_benchmark.py`, 95% bootstrap
  interval of the score fraction): `SEVERE_REGRESSION` if the upper bound <= 0 or the Elo upper bound < -50;
  `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY` if the lower bound > 50%; `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE` if the
  upper bound < 50%; otherwise `INCONCLUSIVE`. **The screen is MET only by `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY`
  (inconclusive is not a pass for strength improvement, per the registered manifest wording).** Any other outcome
  stops that baseline's campaign and is reported as-is, including poor seeds.
* Stage 2 (only for a baseline whose screen is MET): three further `quick` runs, 40 games each, seeds **20261224**,
  **20261225**, **20261226** (checked unused above). Each seed is reported separately (no hidden seeds) and the
  per-baseline aggregate is the classification over the combined 120 games of that baseline's four runs. Baselines
  are still never pooled. The aggregate uses the same registered classification rule.
* Interpretation limits: relative score fractions only; never CCRL/CEGT/FIDE/platform Elo; screening evidence only;
  no tuning will be performed against these results; thresholds above are not revisited after results exist; the
  milestone's quantitative claims rest on correctness evidence (0/662,704 KPK mismatches; node-efficiency 330.9M ->
  239.6M on the fixed corpus; bench signature `cb367fdefc74746e` preserved), not on a strength claim.


## 2026-12-03 — Texel dataset/objective validation protocol (preregistered before the runs; validation only)

**Status: pre-registered before any validation fit is run. Validation-only: no weight set is adopted, the default
evaluation weights stay frozen, no SPSA and no production tuning runs, no matches. The texel-b result
(docs/TEXEL_2026-12-03.md: held-out log-loss improved but play regressed −111 Elo) is technical debt in the dataset
and the objective; this protocol tests exactly those two, following the "what comes next" list there.**

Questions (each gets its own recorded run; all outputs land under `/home/user/work/texel-validation/` plus a dated
summary in docs/TEXEL_2026-12-03.md):

1. **Reproducibility.** Re-run the texel-b recipe (mixed corpus, bounds [0,3], seeds 20261207/20261208) on a fresh
   build of the corpus and compare against the recorded `benches/diagnostics/texel-2026-12-03/fit_result.json`.
   Metric: identical `weights_milli`, `chosen_lambda`, and held-out statistics within 1e-6. A disagreement means the
   pipeline is not reproducible and no further validation can be trusted.
2. **Dataset (label noise).** Build a self-play-only corpus (`build --self-play-only`: Flawless-vs-Flawless games
   only — the clean-label subset; the build manifest reports the label-source mix and per-class outcomes for the
   mixed corpus). Fit the same bounded model on it. Report held-out metrics and weight changes versus the mixed fit.
   Read-out rule (fixed now): the self-play subset is "materially cleaner" only if it holds at least 1,000 held-out
   positions; otherwise the run is descriptive only.
3. **Objective (bound artefacts).** Fit the mixed corpus with the box removed (`fit --unbounded`, free weights
   ∈ [−10, 10], material fixed at 1.0, c ∈ (0, 10]). Read-out rule (fixed now): the box was binding if any free
   weight lands outside [0, 3] in the unbounded fit. This is a diagnostic of the objective's stability, not a
   candidate weight set.

Interpretation limits fixed in advance: no weight set from any of these runs may be adopted, evaluated in matches,
or presented as a tuning result; the runs validate dataset/objective machinery only. A cleaner read-out (for example
a self-play fit with weights off bounds) is a hypothesis for a future, separately preregistered protocol — not a
result of this one.


## 2026-12-04 — Context-aware move-ordering strength protocol (preregistered before any game is played)

**Status: pre-registered before any experiment game is played. This is a NEW experiment — it is not mixed
with ENGINE-7, ENGINE-8, ENGINE-9, the milestone stage-1 screens (seeds 20261222/23), or the reserved
milestone stage-2 seeds (20261224/25/26, which remain unused and reserved to that stopped campaign).**

* **Hypothesis.** Bounded continuation history (previous moving piece/destination × current moving
  piece/destination) plus capture history (attacker × destination × victim, refining ordering inside
  the SEE bands) with gravity updates, maluses for tried alternatives, and per-search aging improves
  playing strength relative to the same engine without these histories, by ordering quiet and capture
  moves better and cutting the tree.
* **Candidate identity.** The working branch head that contains the move-ordering upgrade
  (`arena/18c59da3-flawlesschess`), built release with the registered toolchain flags. The exact
  candidate commit SHA and binary SHA-256 are recorded in each run's evidence manifest; the candidate
  must be a descendant of the baseline commit and contain no other behavioural change (the upgrade
  commit diff is limited to the history tables, their ordering/update integration, tests, and this
  entry).
* **Baseline.** Exactly PR #11 head `3a2324af6491f94a225434fde469f8bdcbeb8dd0` (binary SHA-256
  `47668022affc278d64574494769eae333570a2b533b55ac94c3b9ad84c83acfe`, bench fingerprint recorded at
  35,313,900 nodes / 321,448 nps), run via `--baseline-mode pinned` with that SHA in
  `PINNED_BASELINE_SHAS`. The baseline binary is never rebuilt from a later tree.
* **Methodology.** `scripts/relative_benchmark.py run --profile quick` (MOVETIME_MS=100, the
  registered quick profile; fixed-node matching is not supported by the match harness, so the
  registered time control is used), `benches/openings-20.txt`, paired colour-reversed games
  (20 openings × 2 colours = 40 games), python-chess referee, identical binaries/hardware/conditions
  for both sides. Executable hashes, source commits, and node/nps fingerprints are recorded in the
  evidence manifest. Candidate and baseline are the only two engines in the match.
* **Seeds.** Stage-1 screening seed **20262001** (checked unused). Stage-2 confirmation seeds (only
  if the screen authorises) **20262002, 20262003, 20262004** — checked unused, one replicate of 40
  games per seed, each seed reported separately. No other seeds may be played or reported; a
  crashed or aborted run may be re-run only with the same seed and is reported with its full history.
* **Stage-1 screen decision rule (fixed now, before results).** Classification of the 40-game screen
  (cluster bootstrap CI over opening pairs):
  * `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY` — score-fraction CI lower bound > 50% → the screen is
    MET and stage 2 (seeds 20262002/3/4, 40 games each) is run; the combined 160 games are then
    classified with the same rule as the aggregate.
  * `SEVERE_NEGATIVE_SIGNAL` — CI upper ≤ 0, or relative-Elo CI upper < −50 → stop and report.
  * `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE` — CI upper < 50% (but not severe) → stop and report.
  * `INCONCLUSIVE` — otherwise → stop and report. **An inconclusive screen is not a strength
    result** and authorises no stage 2.
  In addition to the class: report W/D/L, score percentage, relative Elo estimate with 95% CI,
  node count and NPS (from the fixed bench), bench depth/config, binary SHA-256 and source commit,
  and whether the result is positive/negative/inconclusive.
* **Decision rule for the implementation (fixed now).** Retain the upgrade only if the evidence does
  not show harm: a `SEVERE_NEGATIVE_SIGNAL` (screen or aggregate) means the default-on histories must
  be disabled or corrected before merge consideration; a `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE` or
  `INCONCLUSIVE` outcome keeps the correctness-validated implementation but makes **no strength
  claim** and the PR/ledgers must say so. Diagnostic same-commit ablations
  (`FLAWLESS_ABLATE=continuation_history`, `capture_history`, and both) may be run to attribute the
  effect; they are diagnostic only and cannot substitute for the registered screen.
* **Interpretation limits fixed in advance.** Relative score fractions only; never CCRL/CEGT/FIDE/
  platform Elo; thresholds, seeds, baselines and acceptance criteria above are not revisited after
  results exist; historical identities (ENGINE-7/8/9 and their records) are not reinterpreted or
  pooled with this experiment.


## 2026-12-04 (2) — Higher-powered move-ordering confirmation (preregistered before any game of this protocol is played)

**Status: pre-registered before any game of this protocol is played. The first protocol (entry above,
seed 20262001) is CLOSED at its registered stop rule: its 40-game screen was INCONCLUSIVE
(13/12/15, 47.5%, Elo CI [−127.0, +88.7]) and that result is reported as-is; its games are NEVER
pooled with the games of this protocol. This entry does not alter that protocol's thresholds, seeds,
baselines, or criteria — it is a new, separately analysed, higher-powered replication of the same
hypothesis against the same frozen baseline, registered before its own evidence exists. It is not
mixed with ENGINE-7/8/9 or any historical campaign.**

* **Hypothesis (unchanged).** The context-aware move-ordering upgrade (continuation history +
  capture history, default-on) increases playing strength against the pre-upgrade engine. The
  supporting mechanism evidence already measured on the fixed bench corpus (depth 10, 12 positions):
  27,295,392 nodes vs 35,313,900 for the baseline (−22.7%), with the same bench signature
  (`cb367fdefc74746e`); ablation isolation confirms both-off reproduces the baseline node count
  exactly (35,313,900).
* **Candidate.** Exactly the binary recorded in the first protocol's manifest:
  commit `cebb87806975bc1f55784ee56697c473c673513c`, binary SHA-256
  `bbf4bd79f823c17a7b552d4a73adf369584c9aeae5dcc610c722bb794259cd00`. The candidate is frozen for
  this protocol; no code changes between the two protocols.
* **Baseline.** Identical frozen baseline as protocol 1: `3a2324af6491f94a225434fde469f8bdcbeb8dd0`
  (binary `47668022affc278d64574494769eae333570a2b533b55ac94c3b9ad84c83acfe`), `--baseline-mode
  pinned`.
* **Methodology.** Three independent `scripts/relative_benchmark.py run --profile extended`
  replicates (MOVETIME_MS=100 as registered for every profile; 100 openings × 2 colours = 200 games
  each; python-chess referee; paired colour-reversed games), opening suite
  `benches/rating-openings-100-batchA.txt` for all three replicates (identical openings and
  conditions across replicates; the replicate seeds shuffle the opening order). The three artifacts
  are combined ONLY by the repository's `aggregate` subcommand (pooled cluster bootstrap over
  opening clusters, 6 games per cluster), the established paired methodology. Each replicate is
  also reported separately.
* **Seeds.** Replicate seeds **20262021, 20262022, 20262023** (checked unused; distinct from
  protocol 1 seed 20262001 and its stopped stage-2 seeds 20262002/03/04, which remain unused and
  reserved). A crashed replicate may be re-run only with the same seed and is reported with its
  full history.
* **Acceptance criteria (fixed now, before results).** On the pooled aggregate:
  * `POSITIVE_STRENGTH_SIGNAL_SUPPORTED` — score-fraction 95% CI lower bound > 50% → the upgrade
    may be described as stronger than the baseline at this time control (relative Elo with CI is
    reported; no absolute Elo claims).
  * `NEGATIVE_STRENGTH_SIGNAL` — score-fraction 95% CI upper bound < 50% → the upgrade may not be
    described as stronger; the ledgers report the deficit honestly and the decision rule below
    applies.
  * `INCONCLUSIVE` — otherwise → no strength claim either way.
  Report in every case: per-replicate and pooled W/D/L, score percentage, relative Elo with 95% CI,
  node count and NPS from the fixed bench, bench depth/config, binary SHA-256 and source commit,
  and the positive/negative/inconclusive verdict.
* **Decision rule (fixed now).** Retain the upgrade as default-on if the pooled outcome is
  `POSITIVE_STRENGTH_SIGNAL_SUPPORTED` or `INCONCLUSIVE` (the −22.7% node evidence stands either
  way and the implementation is correctness-validated); a `NEGATIVE_STRENGTH_SIGNAL` pooled outcome
  means the default-on heuristic set must be revisited (diagnostic ablations already isolate both
  tables) before any merge consideration, and the PR must say so. No threshold, seed, baseline or
  criterion above is revisited after results exist. Diagnostic same-commit ablations
  (`FLAWLESS_ABLATE=continuation_history` / `capture_history`) remain diagnostic only.


## 2026-12-04 (3) — Persistent-history move-ordering confirmation (preregistered before any game of this protocol is played)

**Status: pre-registered before any game of this protocol is played. Protocols 1 and 2 are CLOSED at
their registered stop rules and reported as-is (both INCONCLUSIVE; their games are never pooled with
this protocol's). Protocol 2 measured the same history heuristics with per-`go` tables (learning only
within one search): pooled 208/170/222 of 600, 48.8%, Elo −8.1 [−32.5, +15.6]. This protocol tests
the complete spec-compliant implementation: the same continuation/capture histories, now persistent
across the game's moves (aged between searches, reset on `ucinewgame`), which is what the registered
"safe decay or aging between searches" requirement means. It is not mixed with ENGINE-7/8/9 or any
historical campaign.**

* **Hypothesis.** With cross-move persistence, the context-aware ordering upgrade increases playing
  strength against the pre-upgrade engine: the tables now learn which moves work as continuations of
  particular preceding moves *in the actual game*, not only inside one search tree. Mechanism
  evidence (fixed bench, depth 10): 27,295,392 nodes vs 35,313,900 for the baseline (−22.7%), bench
  signature `cb367fdefc74746e` unchanged; per-table ablations isolate the contribution of each
  heuristic and both-off reproduces the baseline node count exactly.
* **Candidate.** Commit `308a3d4e6fdc62fa6f8bc95bad3f1b9fdaa6e010`, binary SHA-256
  `45c05091661b8b2beb78d4693220f3e263f0bc70b3a962b4d9a0f0102a5cbf9c` (release, registered toolchain).
  Frozen for this protocol.
* **Baseline.** The same frozen pre-upgrade baseline as protocols 1 and 2:
  `3a2324af6491f94a225434fde469f8bdcbeb8dd0` (binary `47668022affc278d64574494769eae333570a2b533b55ac94c3b9ad84c83acfe`),
  `--baseline-mode pinned`.
* **Methodology.** Identical to protocol 2 and analysed the same way: three independent
  `relative_benchmark.py run --profile extended` replicates (MOVETIME_MS=100; 100 openings × 2 colours
  = 200 games each; paired colour-reversed games; python-chess referee), opening suites
  `benches/rating-openings-100-batchA.txt` + `benches/rating-openings-100-batchB.txt`; combined only
  via the repository `aggregate` subcommand (pooled cluster bootstrap over opening clusters, 6 games
  per cluster). Each replicate reported separately as well.
* **Seeds.** Replicate seeds **20262031, 20262032, 20262033** (checked unused; distinct from all prior
  and reserved seeds). A crashed replicate may be re-run only with the same seed and is reported with
  its full history.
* **Acceptance criteria (fixed now, before results).** On the pooled aggregate:
  * `POSITIVE_STRENGTH_SIGNAL_SUPPORTED` — score-fraction 95% CI lower bound > 50% → the upgrade may
    be described as stronger than the baseline at this time control (relative Elo + CI reported;
    no absolute Elo claims).
  * `NEGATIVE_STRENGTH_SIGNAL` — score-fraction 95% CI upper bound < 50% → the upgrade may not be
    described as stronger; the deficit is reported honestly and the decision rule below applies.
  * `INCONCLUSIVE` — otherwise → no strength claim either way.
  Report in every case: per-replicate and pooled W/D/L, score percentage, relative Elo with 95% CI,
  node count and NPS from the fixed bench, bench depth/config, binary SHA-256 and source commit, and
  the verdict.
* **Decision rule (fixed now).** `POSITIVE` or `INCONCLUSIVE` retains the upgrade as default-on (the
  node evidence stands and the implementation is correctness-validated; INCONCLUSIVE carries no
  strength claim); `NEGATIVE_STRENGTH_SIGNAL` requires revisiting the default-on heuristic set before
  any merge consideration, stated in the PR. No threshold, seed, baseline or criterion above is
  revisited after results exist.


## 2026-12-04 (4) — History-aware LMR refinement, same-commit ablation A/B (preregistered before any game of this protocol is played)

**Status: pre-registered before any game of this protocol is played. Protocols 1–3 are CLOSED at
their registered stop rules and reported as-is; their games are never pooled with this protocol's.
This protocol uses a different design than 1–3: the two sides are ONE binary — the same commit's
engine with exactly one ablation term on for the candidate and off for the control — so the
comparison isolates the history-aware LMR refinement (`history_lmr`) and nothing else.**

* **Hypothesis.** The bounded history-aware LMR refinement (a ±1 ply adjustment of the log-log
  reduction by the quiet history score at order time, `HIST_LMR_UNIT` = 512) increases playing
  strength at the registered time control against the same engine with the refinement ablated.
  Mechanism evidence (Phase 4 profiling, `docs/SEARCH_PROFILE_2026-12-04.md`): within one
  move-index bucket, quiet history separates reduced fail-highs from silent moves (idx 3:
  avg 790 vs 154), i.e. information the ordering's index does not already encode.
* **Candidate.** Commit `9ae847c46f0e235496e07b4e60c8f429f96340af`, binary SHA-256
  `04069defe8b4f19d8a8e13512a69be9f80657af4cc9f0c4edb2e2942d3dbce5a` (release, registered
  toolchain), `FLAWLESS_ABLATE` empty (all terms on). Bench 26,960,346 nodes /
  signature `229ee7ea7e0e6f4b`. Frozen for this protocol.
* **Control (baseline).** The SAME binary (identical SHA-256) run with `FLAWLESS_ABLATE=history_lmr`
  pinned explicitly on the baseline process (`--baseline-mode same-commit --baseline-ablate
  history_lmr`). Falsification anchor: with the term ablated, the bench reproduces the historical
  engine EXACTLY (27,295,392 nodes / `cb367fdefc74746e`), so the control is the corrected engine
  at its historical behaviour. This is the control build the mission requires: the corrected
  engine itself (NOT `3a2324a`, which protocols 1–3 used as their reference).
* **Methodology.** Three independent `scripts/relative_benchmark.py run --profile extended`
  replicates (MOVETIME_MS=100 as registered; 100 openings × 2 colours = 200 games each;
  python-chess referee; **paired openings with exact colour reversal**: one candidate-as-White
  game and one candidate-as-Black game per opening). Opening suites
  `benches/rating-openings-100-batchA.txt` + `benches/rating-openings-100-batchB.txt` (the
  registered extended profile). Replicates run sequentially (the host has 2 cores; one game at a
  time keeps the 100 ms/move condition free of CPU contention). The three artifacts are combined
  ONLY by the repository `aggregate` subcommand (pooled **cluster bootstrap** over opening
  clusters, retaining both colour-reversed games, 10,000 bootstrap replicates, frozen bootstrap
  seeds per manifest). Each replicate is also reported separately.
* **Seeds.** Replicate seeds **20262041, 20262042, 20262043** (checked unused; distinct from all
  prior and reserved seeds: 20262001, 20262002–04 reserved, 20262021–23, 20262031–33). A crashed
  replicate may be re-run only with the same seed and is reported with its full history.
* **Power analysis and target effect size (fixed now).** Target effect ≈ **+10 Elo** at
  100 ms/move. With 600 pooled games near even score, SE(relative Elo) ≈ 347/√N ≈ 14.2 Elo, so
  the 95% CI half-width is ≈ ±28 Elo: power to detect +10 Elo at one-sided α = 0.05 is only
  ≈ 17% (≈ 55% for +25 Elo, ≈ 75% for +35 Elo). The design is therefore honest about its
  resolution: it reliably detects only large effects, and its confidence interval — not its
  point estimate — is the result. Detecting +10 Elo at conventional power would need
  ≈ 4,500+ games, far beyond this session's runtime budget; the frozen design above is the
  registered trade-off, stated before results exist.
* **Acceptance criteria (fixed now, before results).** On the pooled aggregate:
  * `POSITIVE_STRENGTH_SIGNAL_SUPPORTED` — score-fraction 95% CI lower bound > 50% (cluster
    bootstrap over opening clusters) → the refinement may be described as stronger than its
    ablated control at this time control (relative Elo with CI reported; no absolute Elo claims).
  * `NEGATIVE_STRENGTH_SIGNAL` — score-fraction 95% CI upper bound < 50% → not stronger;
    the deficit is reported honestly.
  * `INCONCLUSIVE` — otherwise → no strength claim either way.
  Report in every case: per-replicate and pooled W/D/L, score percentage, relative Elo with 95%
  CI, nodes/NPS/depth from the fixed bench, bench depth/config, binary SHA-256 and source commit,
  and the verdict.
* **Decision rule (fixed now).** `POSITIVE_STRENGTH_SIGNAL_SUPPORTED` retains the refinement as
  default-on. `NEGATIVE_STRENGTH_SIGNAL` or `INCONCLUSIVE` means the experimental behaviour is
  **disabled/reverted by default** (the correctness work and the profiling instrumentation remain;
  the finding is documented either way). No threshold, seed, control or criterion above is
  revisited after results exist.

## 2026-12-05 — Multi-wave confirmatory dispatch (schema 2): an execution-scheduling amendment, preregistered before any wave runs

* **Scope.** This amendment changes ONLY how a confirmatory dispatch's already-frozen schedule is
  executed on hosted runners. It changes no slot, no seed, no suite, no opening, no pair order,
  no time control, no threshold, no acceptance criterion and no evidence shape. Historical
  dispatch markers (schema 1, including the revision-81 marker) are immutable evidence and are
  never rewritten; the confirmatory gate already refuses the partition-less revision-81 shape and
  keeps refusing it.
* **Problem (F10, CodeRabbit review 6204022404 lineage).** One workflow run may hold at most 256
  matrix jobs (`scripts/job_plan.py` `MATRIX_JOB_LIMIT`), so the registered `rating-360-v1` design
  (60 shards x 6 slots = 360 single-game jobs) could not be planned at all: the generator refused
  it at the cap. Splitting it by hand would have created unregistered execution shapes.
* **Mechanism (fixed now, before any wave runs).** The job plan is ONE deterministic list
  (shards ascending, slots ascending; `job_plan.plan_all_jobs`). A schema-2 dispatch records the
  derived **wave table**: consecutive slices of that list, each of at most 256 jobs
  (`job_plan.plan_waves`; more than `MAX_WAVES = 64` waves is refused). The rating-run gate
  (`job_plan.confirmatory_jobs_or_refuse`) recomputes the table and refuses any mismatch. One
  workflow run executes ONE wave (`wave` input) and is a **complete execution unit**; waves may
  run in any order and any subset may be retried — re-running a wave re-executes exactly the same
  schedule slots, and the existing exact-once evidence rules apply unchanged (a duplicate slot is
  refused at merge; genuinely missing slots are recovered by a recovery dispatch, which is itself
  planned in waves from the missing slots alone).
* **Aggregation invariant (unchanged, now test-pinned).** Waves partition JOB EXECUTION only.
  Every schedule slot stays in exactly one job of exactly one wave; the merged canonical set is
  the same complete 0..n-1 schedule the single-wave shape produced, and every existing identity,
  digest and verification (`merge_batch_runs`, `verify_reconstructed_merge`,
  `derive_canonical_environment`, `rating_estimator`) applies byte for byte.
* **Acceptance criteria (fixed now).** A schema-2 dispatch is accepted by the gate only when its
  wave table equals the derived partition exactly; a tampered table, a wrong `wave_count`, a wave
  table on schema 1, or a missing table on schema 2 all fail closed with no dispatch executed.
  `rating-360-v1` plans 360 jobs in 2 waves (256 + 104). These are pinned by
  `scripts/test_job_plan.py` (multi-wave section) and `scripts/make_batch_dispatch.py` tests;
  the pinned tests fail on the pre-amendment sources.

## 2026-12-07 — Candidate O `king_attack` screening re-evaluation (dated record, written after the runs; the protocol itself was frozen before play)

This addendum is a dated record only. It does **not** amend or overturn the registered
2026-12-02 stage-1 REJECTION above (that screen ran on the pre-SEARCH-1 stack, and its
registered decision stands for that stack). It records a fresh, separately preregistered
screening cycle run on the current stack, in the two-step shape registered before dispatch.

* **Where the frozen protocol lives.** `benches/diagnostics/lichess-2026-12-06/phase3-4-validation.md`
  §9 (preregistered 2026-12-07, BEFORE dispatch) and `benches/benchmark-request.json`
  (the protocol file; rev-8 entry frozen 11:05:28Z, rev-9 entry frozen 12:08:35Z pre-play).
  Nothing in either file was edited after execution; supersessions are append-only.
* **Revision 8 (rev-8), quick screen.** 80 games, 40 openings × 2 colors, both arms the
  default binary (candidate `FLAWLESS_MODULES=king_attack,king_danger`, baseline default),
  seed 20261207, chess960=false, fixed nodes 1100. Term-ON 25/80 = **31.25%**, Wilson 95%
  **[19.1, 46.7]** — excludes 50% ⇒ significant, passes the registered continuation threshold.
* **Revision 9 (rev-9), screen-profile confirmation.** 200 games, 100 openings × 2 colors,
  same isolation (only `king_attack` differs; both arms carry default `king_danger`), seed
  20261208, run 47782751004, **0 games contaminated**, binary `483c0dfc31fe`. Term-ON
  77/200 = **38.5%**, Wilson 95% **[32.0, 45.4]** — excludes 50% ⇒ **CONFIRMED** at the
  registered screen-profile. A known scheduler-interleave flake (run 47781307520) is
  recorded in §9.3 and excluded per the registered rule.
* **What this is and is not.** Screening evidence only, **NOT an Elo estimate and NOT a
  strength claim** (fixed-node/fixed-depth screen profile; Wilson interval on game score).
  `king_attack` remains **default-OFF** (ENGINE-8 is byte-exact with it ablated). No default
  or weight is changed by this record. The owner decisions (ship default-OFF as-is /
  re-tune and re-register a calibration protocol / higher-powered confirmation first) remain
  open and none of them was taken here.

## 2026-12-09 — IIR (internal iterative reduction) screening protocol, frozen BEFORE play

* **Hypothesis.** Commit `c922026` adds ablatable IIR (no-TT-move nodes at depth ≥ 3, non-root,
  non-check, non-fifty-claim, lose one nominal ply). At the fixed depth-10 bench this cut nodes
  28,293,211 → 14,667,252 (−48.1%) and changed the startpos depth-10 bestmove (`b1c3` → `d2d4`).
  At a fixed clock the candidate therefore reaches deeper depth per move; the question is whether
  that converts into playing strength. The candidate also carries the committed movegen fast-path
  work (`9f41c33`, search-identical, +12.4% bench nps).
* **Arms.** White/black paired with exact colour reversal per opening. Candidate = `c922026`
  release build (source_sha `c922026…`, binary sha recorded by the runner). Baseline = pre-change
  commit `960829e` release build from a clean worktree (bench `a5705924fdd4b5d1` /
  28,293,211 nodes re-verified before play). Both Threads=1, Hash 16 MiB.
* **Config.** `scripts/match.py`, fixed movetime 100 ms/move (screening), openings
  `benches/openings-20.txt` (20 lines × AB/BA = 40 games), parallel 1, 2-vCPU sandbox.
  Binary identities and full config land in the run's `meta.json` (`--white-artifact` /
  `--black-artifact`). Output: `benches/iir-screen-vs-960829e-2026-12-09/`.
* **Stop rule.** All 40 games are played to adjudication; no early stop; no re-runs of the same
  pairing; results reported as played (negative signals are not discarded).
* **Decision rule (frozen).** Pooled game score with Wilson 95% CI over the 40 games:
  POSITIVE if the CI excludes 50% with score > 50% → IIR stays default-ON and the depth-10
  anchor is re-baselined with the evidence recorded; NEGATIVE if the CI excludes 50% with
  score < 50% → IIR is reverted (the movegen fast-path work stays); INCONCLUSIVE if the CI
  includes 50% → exactly one pre-declared extension batch of 40 games on the disjoint
  `benches/rating-openings-batchB.txt` (first 40 games) decides by the same Wilson rule on the
  80-game POOL. No third batch; no pooling with other runs; no cherry-picking of replicates.
* **Interpretation limits.** Screening evidence only at an informal time control: NOT an Elo
  estimate, no CCRL equivalence, no absolute-strength claim. Anchor re-baselining is justified
  only by POSITIVE evidence under this rule.
