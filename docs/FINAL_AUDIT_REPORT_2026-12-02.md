# Final audit report — PR #6 merge-readiness (mandate deadline 2026-12-02 04:00Z)

Auditor lane: session `arena/bfb12564` (this file). Companion records: `MISSION_CHECKPOINT.md`
(concurrent session), `docs/FINAL_STATE_2026-12-02.md`, `docs/INDEPENDENT_VERIFICATION_2026-12-01.md`,
`MERGE_READINESS.md` (definition-of-done ledger), `AGENTS_LOG.md`.

## Verdict

**NOT MERGE-READY at the goal time — externally compute-blocked, with zero code or audit
blockers.** PR #6 stays **OPEN and UNMERGED** (verified `gh pr view 6` = OPEN, MERGEABLE at
`8e26666`). The only unmet condition is the §8.3 rating gate, whose evidence sets are still
being played by hosted runners at a measured ~2h25m per 4-game shard; at 04:00Z 36 of 60
rev-75 shard jobs had completed and the tail (24 jobs) was running normally. This is hosted
wall-clock, not analysis — every remaining step (rev 78's two recovery shards, the automatic
evidence-bridge/merge commits, the automatic rating-gate re-run) is registered, proven
end-to-end (`docs/GATE_COMPLETION_PROOF_2026-12-01.md`), and requires no further agent
decisions.

## Blocking reasons (concrete, with evidence)

| blocker | evidence at 04:00Z | ETA (measured pace) |
|---|---|---|
| `batchB/akimbo-0.1.1` canonical set (240 games) | rev 75 run 46686668405: **36/60 shard jobs completed success, 24 in progress**, 0 failures; jobs carry named runners and are in the `match.py` shard step | run concludes ≈ 05:00–06:30Z; its evidence job + `try_merge_confirmatory.py` then commit the canonical set automatically |
| `batchA/topple-0.2.1` canonical set (240 = 232 base + 8 recovery) | 232/240 counted; rev 78 (run 46775436963) queues the 8 missing games (shards 5+9, slots 20–23/36–39) — verified 0-run-blocker: the 9 no-op placeholders ahead of it were cancelled fail-closed (ninth pass, `133a468`) and 0 remain | starts as soon as rev 75's run releases the heavy queue; ≈ 2.5h of shard time; canonical merge follows automatically |
| `rating-gate` green flip | `verify_evidence.py --plan benches/gate-plan.json --pool benches/anchor-pool.json` fails closed exactly on `missing benches/evidence/batchA/topple-0.2.1/games.jsonl` (recorded 23:53Z) — the registered incomplete-evidence state, not a defect | automatic on the evidence commits; rule unchanged (`ci95_calibrated[0] > 2000` + both null controls + ≥ 3 eligible → 4 expected) |
| hosted CI re-run on the exact final head | ci.yml/anchor-verify/evidence-bridge at the recent heads are queued behind the 40 campaign jobs saturating the runner pool | completes as the pool frees; the code state is identical to the all-green `dd9bee7` (verified zero `src/`/`tests/`/`Cargo`/`scripts/` changes since) |

## Definition-of-done audit (all 11 mandate items)

See `MERGE_READINESS.md` for the evidence-closed ledger. Summary at the deadline:

1. **P0 blockers fixed — DONE.** Chess-correctness P0s (EVAL-2, tempo semantics, F-52 FEN
   clock, F-64 mate chain / `EXT_BUDGET ≥ 3`); protocol P0s (S-01..S-07 family); evidence P0s
   including the 2026-12-01 replay audit (`4a131ad` reason/clock/flag contract + `d1d070f`
   uncounted-hiding + `e559ddf` opening-book line + counted-record contradictions), merge
   identity (`a5038f5`), seating (`7ce7987`), and the platform-independent digest migration
   (`da40f0e` + the completion of it in `verify_suite_digest`, `merge_batch_runs` canonical LF
   bytes, `test_merge_identity` fixture digests).
2. **In-scope changes implemented or justified — DONE.** Candidate M (ENGINE-7) ACCEPTED at the
   registered bound; candidate N (`king_danger`, default OFF) shipped with screening plumbing
   (`d35988a`) and classified **INCONCLUSIVE (screening pending)** — no strength claim; the
   trap-geometry narrowing stays on the rejection ledger; queen-flight/quiet-queen-threat
   qsearch retained per the adjudicated fixture record.
3. **Regression tests for every repaired defect — DONE.** 33/33 Python suites green at the
   deadline head (replay-verify, verify-seating, merge-identity, king_danger probe, screen-gate,
   …); king_danger unit tests use independent positions only (formula pins, monotonicity,
   defender relief, mirror symmetry).
4. **Mandatory validation suites — DONE (code state).** `cargo fmt/clippy/test/build` green on
   hosted CI at `dd9bee7` (ubuntu + windows + msrv + windows-artifact) with zero code changes
   since; 33/33 local suites + `refresh_run_table.py --check` green at `8e26666`; the 29-suite→
   33-suite growth all registered in `ci.yml`.
5. **Hosted CI green on the exact final head — EXTERNALLY QUEUED** (runner pool saturated by the
   campaign; code-identical to `dd9bee7`; see blockers table).
6. **Review findings resolved — DONE.** 51/51 review threads resolved (GraphQL re-verified at
   03:47Z); 19 earlier findings dispositioned in `docs/REVIEW_DISPOSITION_2026-12-01.md`.
7. **Historical identities intact — DONE.** ENGINE-7 bench signature `4ba9e3cc338dcba7`
   unchanged (the `king_danger` term is default-OFF; anchor-verify holds); ENGINE-4 campaign
   identity (`bbf9582d…`/`cb7242c`) and all recorded hashes untouched; no rebase/force-push.
8. **Experimental claims honest — DONE.** Candidate ledger in `PREREGISTRATION.md`: P REJECTED,
   M ACCEPTED, N INCONCLUSIVE — exactly one classification each; the 232-position king_danger
   probe evidence is labelled diagnostic, not a strength claim.
9. **Docs reconciled — DONE.** PR body matches the implementation (updated 17:4xZ: candidate N,
   campaign state, architecture honesty); `docs/ABLATIONS.md` registry synced;
   `docs/ARCHITECTURE_STATUS_2026-12-01.md` states plainly: KPK not implemented (registered
   future work), Syzygy = fail-closed root-only seam with **no format reader**, SMP
   single-threaded by design (Threads capped at 1), NNUE = evaluator-trait seam only.
10. **Coherent diff pushed — DONE.** PR head `8e26666`, MERGEABLE vs `6ab5b33`; session and
    integration refs both pushed.
11. **PR open and unmerged — DONE.** Verified OPEN; no merge/tag/release created by this lane.

## Integrity notes

* The registered thresholds, seeds, sample sizes, anchor eligibility and CI requirements were
  never altered; no result was fabricated; historical evidence bytes were never rewritten (all
  digest work is platform-consistency only — LF-normalized reads of LF-committed content).
* Two sandbox recycles (fresh `.git` at `6ab5b33`, working tree preserved) were recovered with
  zero loss because every milestone had been pushed immediately; the one in-flight edit was
  independently landed upstream.
* Concurrent-lane races (dispatch markers, the cancel marker, test fixes) were resolved by
  union/merge, never by rebase or force-push.

## What happens after this report (registered, automatic)

1. Rev 75's run concludes; its evidence job aggregates 60 shard artifacts;
   `try_merge_confirmatory.py` commits canonical `batchB/akimbo-0.1.1` at 240/60×4.
2. Rev 78 runs both recovery shards concurrently; the evidence bridge adds their 8 games;
   `try_merge_confirmatory.py` promotes `batchA/topple-0.2.1` to canonical 240.
3. Every evidence push re-runs `rating-gate.yml`: `verify_evidence.py` (fail-closed incl.
   replay/provenance/seating/schedule-identity) then the registered estimator
   (`python3 scripts/rating_estimator.py gate $(tr '\n' ' ' < /tmp/gate-args.txt)`). With both
   sets canonical the eligible anchors become topple-0.1.1, wyldchess-1.1, topple-0.2.1,
   akimbo-0.1.1 (4 ≥ 3) under the unchanged rule.
4. Hosted CI/anchor-verify/evidence-bridge complete for the final head.

A successor session must not re-dispatch any counted slot, must not re-run the campaign, and
must only verify the automatic chain above (the runbook §8.3 and
`docs/GATE_COMPLETION_PROOF_2026-12-01.md` are the authoritative procedures).
