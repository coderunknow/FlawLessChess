# Fresh full-diff audit — 2026-11-29 (parallel game execution deliverable)

Scope: the full PR #6 diff (`6ab5b33..HEAD`), with deep review of the
increments since the previous audit (`docs/FULL_DIFF_AUDIT_2026-11-28.md`,
taken at `739b2b3`): workflow concurrency policy (`1c0c5f4`, `61ac698`,
`c015374`), deliberate top-commit gates (`b9258a6`), parallel game execution
(`e797224` + follow-ups), and the validation-study dispatch (`576b421`).
A final full-diff audit at the exact final HEAD is still a standing merge
condition and will be repeated there.

## Method

1. Automated danger-class scans over `src/`, `scripts/`, `.github/` hunks:
   shell piping of remote scripts, secret handling, token permissions,
   force-push patterns, credential exfiltration patterns, `chmod 777`.
2. Threshold/integrity scans: gate values (2000/2100), power sizes (250k),
   seeds (20261121/20261122) must appear nowhere in `src/`/estimator hunks.
3. `benches/` change scoping: since `739b2b3` only dispatch/request/marker/
   diagnostics files changed; `benches/evidence/` untouched by the increment.
4. Manual line review of every increment hunk (`match.py` refactor, worker
   scaffolding, `aggregate_shards.py` sort, `uci_tee.py`, workflow wiring,
   gates, validation workflow, marker).
5. Syntax verification: YAML parse of all workflows; `bash -n` of every `run:`
   block of touched workflows; `ast.parse` of every embedded Python heredoc
   (including `<<'PY' | tee` forms).
6. Full 20-suite test battery (see below).

## Findings and dispositions

| # | Finding | Disposition |
|---|---------|-------------|
| 1 | `match-parallel-validation.yml` checkouts defaulted to `persist-credentials: true`; the job compiles upstream code (cargo builds) with the workspace token reachable | **FIXED** — `persist-credentials: false` on both checkouts |
| 2 | Study analysis scored `score_flawless` without honoring AB/BA color reversal (BA games scored backwards) | **FIXED** — color-aware scoring helper |
| 3 | Study analysis G2 gate failed OPEN when NPS telemetry samples were missing | **FIXED** — insufficient telemetry now fails G2 closed |
| 4 | Dead loop + misleading `white`/`black` telemetry labels (logs are engine-bound, not seat-bound) | **FIXED** — removed dead code, labels renamed to engine identities |
| 5 | `workflow_dispatch` cannot fire branch-only workflows (GHA default-branch rule) | **FIXED** — deliberate registered-marker push trigger (the repo's engine-probe pattern), parameters in `benches/diagnostics/match-parallel-validation-request.json` |
| 6 | `curl https://sh.rustup.rs \| sh` in `engine-probe.yml` | **Documented, accepted** (pre-existing): official host, `--proto '=https' --tlsv1.2`, pinned toolchain `1.99.0`, minimal profile |
| 7 | `GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}` in two commit steps | **Documented, accepted** (pre-existing): explicit least-privilege `permissions:` blocks declared per workflow |
| 8 | Sniffing harness support via `"--parallel-games" in open("scripts/match.py").read()` is textual | **Accepted**: deterministic for all shipped trees (old frozen trees lack the string; new trees carry it in `add_argument`); failure mode is conservative (stays serial) |

## Invariants re-verified

* Serial mode (default / `--parallel-games 1`) is byte-compatible: 119/119 of
  `test_match.py` plus the explicit serial-equivalence test (identical records
  incl. `game_index` numbering).
* Authoritative game key `(shard_id, schedule_index, replay_depth)` unchanged;
  duplicate keys fail closed in the aggregator (tested).
* `merged_sha256` now depends only on the record set (canonical merge order) —
  shuffled-order determinism tested end-to-end (aggregate + estimator inputs).
* Engine-error replay/abort policy (protocol §3) and exact-schedule recovery
  semantics unchanged (tested under concurrency).
* Oversubscription is refused fail-closed unless the CPU budget is verifiable.
* The §8.3 evidence path is untouchable by this increment: those runs execute
  `scripts/match.py` from the frozen tree `356a3ef70d495204d7cb41bb0234870af0b42894`
  (pre-feature); the workflow appends parallel flags only when the checked-out
  harness supports them.
* No threshold, seed, suite, TC, sample-size, adjudication, or evidence-format
  edits (scan #2 = 0 hits; `test_rating_estimator.py` 95/95).

## Validation results (all re-run post-change)

* `scripts/test_match.py` 119/119 (incl. the alternating-seat abort regression)
  · `scripts/test_match_parallel.py` 63/63 (incl. study-analyzer checks) ·
  `scripts/test_workflow_concurrency.py` 76/76 (covers the new workflow) ·
  full 20-suite battery green (`test_rating_estimator.py` 95/95,
  `test_aggregate_60.py` PASS, `test_run_table.py` 121/121, etc.).
* YAML parse: all workflows OK. `bash -n`: all run blocks OK.
  `ast.parse`: all embedded heredocs OK.
* Live serial-vs-parallel study dispatched (run 46269740125, diagnostic);
  results to be committed under `benches/diagnostics/match-parallel-validation/`
  before any parallel-mode evidence dispatch (activation rule in
  PREREGISTRATION.md).

## Session extension 2026-11-29 (deep-bug pass, work-until mandate)

Additional findings, verification and sweeps:

| # | Finding | Disposition |
|---|---------|-------------|
| 9 | Engine-error abort counting keyed by SEAT split one engine's failures across AB/BA colors (4 tolerated where §3 says 2 per engine/anchor) | **FIXED** (`c44ca11`): per-engine-identity counting (`error_engine`), mutation-verified regression, PREREG-registered, no recorded evidence affected |
| 10 | `--assume-engine-threads 1` unverified for non-topple anchors | **VERIFIED IN SOURCE**: topple 0.2.1/0.1.1 `threads = 1` default; akimbo/wowl/wyld have no threading APIs or Threads option; Flawless clamped 1 — recorded in `docs/MATCH_PARALLEL.md` |
| 11 | pyflakes sweep over `scripts/` (22 hits) | **No real bugs**: unused imports in probe/diagnostics; `make_batch_dispatch.py:275` unused `power` is an intentional side-effect call (`validate_power` dies on invalid approval — the registered approval gate); `refresh_run_table.py:361` walrus artifact; `screen2_partial_stats.py` leftover list. Evidence-adjacent code left untouched (minimal-change discipline) |
| 12 | Whole-repo workflow script sweep (93 run blocks, all embedded heredocs, bash + ast) | **Clean** |
| 13 | E5 preconditions re-verified: `queen-trap-fix-v5.patch` (`6013f95a…`) applies cleanly to `cb7242c`; E5 prereg draft consistent (fill-ins: date/seeds/anchor set at commit) | **Verified** |
| 14 | Gate wrapper `.arena-drafts/run-gate-when-evidence-complete.sh` dry-run on current tree | **EXIT=2 fail-closed** (missing replacement sets) — correct |
| 15 | Chaos stress (5 rounds × concurrency-critical tests), parallel suite ×3 | **Stable** (25/25 per round; 51/51 ×3) |

Re-verified invariants: downstream record consumers (`aggregate_shards`,
`verify_evidence`, `reduced_sample.validate_counted_sample`,
`merge_batch_runs`, estimator) are all order-insensitive (set/dict/sorted-key
based) — canonical merge reordering cannot change any verdict; the tee
wrapper's PDEATHSIG covers `UciEngine.quit()`'s `proc.kill()` path exactly.

---

## Session extension 2 — 15:00–16:40Z (study salvage machinery + mission-critical path audit)

| # | Area checked | Method | Result / disposition |
|---|---|---|---|
| 16 | Study-analysis factor-out (`scripts/analyze_match_parallel_study.py`) | new test `test_study_analysis` (12 checks) drove the implementation | **2 real bugs caught before commit** (telemetry key mapping; summary-dict key) — fixed; suite now 63/63 |
| 17 | `match-parallel-validation.yml` resolve/study/salvage rewrite | bash -n + heredoc AST + policy suite (76/76) | clean; salvage path (`actions/download-artifact@v4` run-id) verified structurally |
| 18 | Evidence bridge: `evidence-bridge.yml`, `collect_completed_shards.py`, `aggregate_shards.py` | line-by-line review of every fail-closed rule; traced the `"*"` record lifecycle through `match.py` counted rules (:1050-1070) to `rating_estimator.py:100` | **clean**; `"*"` (move-cap unadjudicated) records are `counted=False`, skipped by the estimator — `focus_score` in `make_gate_plan.py` filters `counted` first (:109) so its draw-default cannot inflate screening scores. `aggregate_shards.py` present since `6ab5b33` (all dispatch refs) |
| 19 | `merge_batch_runs.py` + `try_merge_confirmatory.py` + gate wrapper | line-by-line; cross-checked identities (id_keys), TC chain `parse_tc("40/15")`=900 s == aggregator/merge `period_seconds 900.0`, AB/BA seat checks per pair leg, digest read-back | **clean**; registered design table (100/120/240/360) and per-index opening/pair/seats validation complete |
| 20 | `reduced_sample.py` + `make_gate_plan.py` + `verify_opening_subsets.py` header + rating-run resolve validation block | reviewed each fail-closed rule against the frozen protocol (240 = 60×4 with AB/BA per rep; exact-count; suite shapes) | **clean**; `validate_counted_sample` covers the 4-games-per-opening AB/BA via its per-index pair check |

Remaining known limitations (unchanged): CodeRabbit availability (silent >2.5 h on the
large diff — this audit is the documented equivalent); `gh run download` blocked in the
working sandbox (mitigated by the committed study analyzer + salvage job).
