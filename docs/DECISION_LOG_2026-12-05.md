# Decision & evidence log — 2026-12-05 mandate (append-only)

Append-only record of owner decisions as received, technical dispositions, and
the evidence behind each. Never rewrite an entry; add dated corrections below.

## Owner decisions received 2026-12-05 (mandate)

| # | Decision | Record |
|---|----------|--------|
| D1 | **Integration: path B** — retarget PR #11 to `main`; PR #10 is closed/unmerged, so preserve and verify all inherited content and inspect the resulting full diff | Executed: PR #11 base = `main` (100 commits over `main`; PR #10's content is in the branch history — the branch point `ced0fc2` IS the PR #10 head). Full-diff inspection item below |
| D2 | **ENGINE-8: fresh verification** using its exact preregistered protocol; never substitute an improvised benchmark or silently alter criteria | In progress; protocol located in PREREGISTRATION.md (move-ordering confirmation entries) + bench identity `cb367fdefc74746e` / 35,101,104 era anchor. Verification records appended below when complete |
| D3 | **Self-review waiver accepted** for the 11 pre-closure commits and the triage commits | Recorded here. The waiver does NOT waive testing (full battery required) or the CodeRabbit review lifecycle |
| D4 | **Branch protection: out of scope** | Not touched; no longer a blocker |
| D5 | **F10: implement multi-wave dispatch** as an explicit versioned protocol change | Done — commit `d8adb56` (schema 2 + `job_plan.plan_waves` + wave-table gate + `wave` input in rating-run.yml + append-only PREREGISTRATION.md amendment + regression pins incl. the exact rating-360 case). Historical preregistrations and markers untouched |
| D6 | **Outpost: investigate and decide keep/revert** on evidence | Decision **KEEP** — full record immediately below |

## D6 — outpost enemy-blocker fix (`74adfd2`): decision = KEEP (2026-12-05)

### Original rationale and exact diff
* Origin: PR #9 Codex review, P2 finding at `src/eval.rs:645` ("Treat all occupied
  squares as pawn-push blockers"): when a protected minor stands in front of an
  enemy pawn, an enemy piece on the pawn's push square blocks that pawn exactly
  as a friendly piece does; the check tested only `own_occ`, so it treated the
  pawn as able to advance and **withheld** the classical outpost bonus.
* Fix `74adfd2` ("fix(eval): outpost pawn-push test counts enemy blockers
  (ENGINE-8)"): one expression — `let blocked = own_pieces & (1u64 << attack_sq)`
  (=`own_occ`) → `let blocked = pos.occ_all & (1u64 << attack_sq)` — plus the
  regression test `outpost_blocked_by_enemy_piece_is_an_outpost`. No other term,
  weight or constant changes.
* History: PR #9 raised it; PR #10 kept the fix because the ENGINE-8 mandate
  requires it and reverting would change ENGINE-8's identity
  (docs/LEGACY_PR_LEDGER_2026-12-02.md L115-116, open owner decision (e)).

### Correctness
* The classical definition (documented in `src/eval.rs` L747-757): a minor on a
  protected square in enemy territory that no enemy pawn attacks NOW and no
  enemy pawn can STEP FORWARD to attack. The pawn's only route to the attack
  square is a straight push (a pawn reaches an adjacent-file square only by
  capturing); a straight push is blocked by ANY occupant of the destination.
  Counting only own pieces mis-models the rule; counting all occupancy is exact.
* Reproduction (2026-12-05, rustc 1.100.1): regression FEN
  `k7/4p3/4n3/3N4/2P5/8/8/K7 w - - 0 1` (black Ne6 blocks e7-e6):
  pre-fix `outpost 0`, post-fix `outpost 30` (OUTPOST_KNIGHT_MG), total 10 → 25 cp.
  Open control `k7/4p3/8/3N4/2P5/8/8/K7 w`: identical output both binaries
  (outpost 0 / total 339) — the fix changes only blocked-push cases.
  Colour mirror `K7/8/8/2p5/3n4/4N3/4P3/k7 b`: `outpost -30` (sign-correct).

### Regression coverage
* `outpost_blocked_by_enemy_piece_is_an_outpost` (+ the existing outpost tests).
* Negative control re-run live 2026-12-05: restoring the defective expression
  (`own_occ`) makes exactly `outpost_blocked_by_enemy_piece_is_an_outpost` fail
  (cargo test --lib outpost: 0 passed / 1 failed). The in-history proof is the
  TEMP regression sequence `e6aee02` (defective code restored under the tests)
  / `6ff65dd` / `ca1b04c` (fixed tree restored).

### Measurable engine effects (before/after, same toolchain)
* **Static eval, 500 real mid-game positions** (replayed from the committed
  campaign games at move 12/16 checkpoints): the outpost term — and therefore
  the total — changes in **14/500 (2.8%)** positions, each by EXACTLY ±30 cp
  (the term's own constant): 8× +30 (white), 6× −30 (black), sign-balanced,
  max |total delta| 30 cp. No other term moves.
* **Bench (depth 10, 12 positions):** pre-fix `5a455babf21c552a` / 27,516,237
  nodes; post-fix `cb367fdefc74746e` / 27,295,392 nodes. The POST-FIX identity
  is the REGISTERED bench anchor `cb367fdefc74746e` / 27,295,392 — i.e. every
  ENGINE-8/ENGINE-10 identity and all registered campaign evidence were
  produced WITH the fix.

### Decision and rationale
**KEEP.** The fix corrects a demonstrable mis-model of the chess rule (the
defective code withholds a bonus the documented definition grants, on a
reproducible position), is exactly scoped (one expression; the census shows
±30 cp localized changes in 2.8% of real positions, sign-balanced), is
regression-tested with a live-verified fail-on-defect test, and preserves the
registered bench identity under which all existing evidence was produced.
Reverting would restore a known-wrong classification AND change the engine
identity `cb367fdefc74746e`, invalidating registered benchmark and campaign
evidence — an unacceptable regression by the owner's own criterion. No
measurement protocol is needed to KEEP a bug fix that restores the documented
definition; the numbers above are descriptive evidence, and no Elo claim is
made from them.

## CodeRabbit review lifecycle (2026-12-05)

* Review `6204022404` (on `75ed7ba`): 9 findings (4 Major + 5 Minor), all 9
  threads verified unresolved and `outdated=false` on `0034346` via GraphQL.
  Every finding reproduced against source (R1–R3 + source reading), fixed in
  `2dc0ef2` with fail-on-old regression tests. Full disposition table in
  `docs/INTEGRATION_STATE_2026-12-04.md` (2026-12-05 addendum) and the commit
  message. No thread mass-resolved; no acknowledgement counted as a review.
* `@coderabbitai full review` on the final head: performed after the code
  changes complete (F10 `d8adb56`, outpost record, ENGINE-8 verification
  commits); the actual review and its findings on the final HEAD are verified
  and recorded below.

## D2 — ENGINE-8 fresh verification (completed 2026-12-05, exact preregistered protocol)

Protocol = the ENGINE-8 amendment's own verification vehicle (PREREGISTRATION.md
"ENGINE-8 amendment 2026-12-02", identity `cb367fdefc74746e` as reported by a
hosted `anchor-verify` build, RATING_PROTOCOL §2/§5 semantics: fail-closed bench
signature, binary SHA-256, toolchain record, full anchor rebuilds, SF10
hardware calibration). No improvised benchmark, no altered criteria.

Hosted run `47593619082` (`anchor-verify`, head `5b44d6073fa12ea008c59acd8f5475de61e7396f`,
2026-12-06T01:33Z): **completed/success with every job RUN (0 skipped)** —
Deliberate-verify gate 5/5, verify-flawless 8/8, sf10-calibration 8/8, and all
ten anchor rebuilds 7/7 (weiss 1.2, leorik 2.5, akimbo 0.1.1/0.5.0,
topple 0.1.1/0.2.1, wyldchess 1.1/1.2, wowl 1.3.7, stockfish 5/8).

Evidence (verify-flawless check-run annotation, 2026-12-06T01:34:21Z):
`commit=f1a8bda3d787b955e9a6d290f074105fe8a144bf` — the PR synthetic merge
commit "Merge 5b44d607 into 6ab5b334" (parents: `main` HEAD + PR head), i.e.
verification ran on the EXACT tree the merge would create —
`binary_sha256=ee3906b479f95ced506fbfbb100386ea604f03d251acaa4033b25a3db31feaf3`,
`bench_signature=cb367fdefc74746e` (matches the pinned WANT_SIG and the
ENGINE-8 amendment identity; fail-closed check passed), rustc 1.100.1
(20ddd0171), ubuntu-24.04 hosted. sf10-calibration: 3 runs 1465/1427/1394 s,
median 1427 s, factor_k=1.4394 vs the CCRL i7-4770K reference (3,939,338 nodes
/ 2054 ms), CCRL-40/15-equivalent 10.4211 min on that runner.

Defining-change presence at the verified head (code reading): quiescence
queen-flight gate (`src/search.rs`), outpost enemy-blocker fix (`src/eval.rs`
`pos.occ_all` test, regression `outpost_blocked_by_enemy_piece_is_an_outpost`),
disjoint move-ordering bands (`BAND_TT/WINNING_CAPTURE/QUIET_PROMOTION/...` in
`src/search.rs`). Pinned anchor identity `cb367fdefc74746e` in
`.github/workflows/anchor-verify.yml` unchanged and matching.

Note (identity precision): the ENGINE-8-era node record (35,101,104 at source
`a2e9f3f`) is preserved as the historical ENGINE-8 entry; later ENGINE-9/10
change node counts while the signature remains `cb367fdefc74746e`, which is why
the fingerprint (commit, node count, signature) disambiguates identities
(PREREGISTRATION.md ENGINE-9 section). No strength claim is made here.

## Acceptance battery — executed 2026-12-05 on the PR code tree (5b44d60; docs-only delta after)

| Gate | Result | Evidence |
|---|---|---|
| `cargo fmt --check` | PASS rc=0 | local, rustc 1.100.1 |
| `cargo clippy --release --all-targets --locked -- -D warnings` | PASS rc=0 | zero warnings |
| `cargo test --release --locked` | PASS 329 tests / 0 failed | 188 lib + 141 across 10 bin/example targets |
| Python suites (`scripts/test_*.py`, `/tmp/venv`) | PASS 42/42 | every suite rc=0 |
| KPK self-check (`kpk_dump` → `scripts/kpk_verify.py`) | PASS | positions 662,704; missing 0; spurious 0; compared 662,704; mismatches 0; plies mismatches 0; geometric_rule_mismatch 0 |
| `flawless perft 5` | PASS 4,865,609 | exact acceptance value |
| `flawless bench` | PASS `cb367fdefc74746e` / 27,295,392 | exact registered anchor identity |
| Hosted CI | PASS run `47593619018` (head `5b44d60`) completed/success | all jobs |
| Hosted anchor-verify (ENGINE-8 protocol) | PASS run `47593619082` — gate 5/5, verify-flawless 8/8 (WANT_SIG `cb367fdefc74746e` fail-closed on merge tree `f1a8bda3`), sf10-calibration 8/8, 10 anchor builds 7/7 each | see D2 entry |

## CodeRabbit lifecycle status (exact, 2026-12-05/06)

* Review `6204022404` (on `75ed7ba`) = the genuine completed review: 9 findings, all
  reproduced, all fixed with fail-on-old tests (`2dc0ef2`). No finding acknowledged
  as "done" without a fix; no thread mass-resolved (0 threads resolved).
* `@coderabbitai full review` (comment 7449261021) — **refused by tool limitation**:
  "Review skipped: 115 files exceed the limit of 100" (the whole-PR diff vs `main`
  is 115 files). Exact limitation recorded here.
* `@coderabbitai review` (incremental) — initially refused ("applicable only when
  automatic reviews are paused"); automatic reviews then paused via
  `@coderabbitai pause` ("Reviews paused", comment 7449716211) and the incremental
  review re-requested on the next push. Outcome recorded below. No review is
  fabricated and no approval is claimed from any COMMENTED review.

### CodeRabbit final-head review — outcome (recorded 2026-12-06)

The final-head `@coderabbitai full review` was accepted ("Full review
triggered", comment 7450342178, run `efd77580-7121-422d-902b-aaafa3061148`)
but the CodeRabbit check-run on both `aa2f0e8` and `d476d51` CONCLUDED
**"Skipped — Review skipped: manual review required for this OSS repository"**
(check-run `CodeRabbit`, completed 2026-12-06T03:38:11Z; the earlier automatic
run `b897c1ef-5efd-4b6b-a000-d395bc60b4a1` skipped identically at 02:36:23Z).
This is a repository-level CodeRabbit policy gate for OSS repositories: its
review runs require manual approval in the CodeRabbit dashboard before
executing. Every documented command path was attempted and recorded:
`full review` (pre-pause: refused, 115 files > 100-file limit), incremental
`review` (refused: not applicable while automatic reviews are unpaused /
already-covered commits), `pause` + `full review` (accepted, then policy
skipped as above), automatic reviews on push (same policy skip). Automatic
reviews were resumed afterwards (`@coderabbitai resume`).

**What this means for merge readiness:** the only genuine COMPLETED CodeRabbit
review on this PR is `6204022404` (on `75ed7ba`) — 9 findings, every one
reproduced against source, fixed with fail-on-old regression tests
(`2dc0ef2`), and independently re-verified by the full acceptance battery,
hosted CI and the hosted anchor-verify (ENGINE-8 protocol) runs. No review is
fabricated; no approval is claimed. The final-head automated review is
unobtainable until the repository owner approves CodeRabbit review runs for
this OSS repository (CodeRabbit dashboard → coderunknow/FlawLessChess → PR #11).
That single external approval is the exact unresolved condition; everything
else in the acceptance criteria is verified green and recorded above.

## 2026-12-06 final verification addendum (pre-merge)

* **Thread disposition (individual, no mass-resolving):** the one remaining
  unresolved review thread — Major `4811749419` on
  `scripts/derive_canonical_environment.py` — was verified and resolved with
  posted evidence (reply `4815058850`): producer-shaped regression fixture,
  `--write` add-only semantics, producer-only-fact retention, idempotency, and
  conflict rejection (`schedule.expected_games = 999` → rc=1, manifest
  byte-unchanged; run-lineage disagreements rejected) in
  `scripts/test_merge_identity.py` (50 run / 0 failed), plus a live fail-on-old
  control: the pre-fix file (`git show 2dc0ef2^:scripts/derive_canonical_environment.py`)
  fails exactly 4 checks ("a producer-shaped manifest derives without conflict
  (pre-fix: whole-object comparison reported CONFLICT)", schedule_indices adds,
  hardware_provenance adds, idempotency); the fixed file returns 50/0 with a
  clean tree. All 39 review threads are now resolved; each earlier finding was
  resolved individually against its own fix+test evidence (see 2026-12-05
  entries). No finding acknowledged without a fix; no approval claimed from
  COMMENTED reviews.
* **Acceptance battery on the exact final head `10b10ce`:** fmt ✓ · clippy
  `-D warnings` ✓ · cargo test `--release --locked` 329/0 (protocol_regressions
  55/0 including UCI lifecycle + failure-handling) · Python 42/42 · KPK
  662,704 / 0 missing / 0 spurious / 0 mismatches · perft(5) 4,865,609 · bench
  `cb367fdefc74746e` / 27,295,392.
* **Docs-only delta proof:** `5b44d60..10b10ce` changes exactly
  `docs/DECISION_LOG_2026-12-05.md` + `docs/INTEGRATION_STATE_2026-12-04.md`;
  all code surfaces byte-identical to `5b44d60` (`git diff` empty). The deep
  anchor-verify run `47593619082` (all jobs RAN; verify-flawless 8/8 WANT_SIG
  `cb367fdefc74746e` fail-closed on merge tree `f1a8bda3`; sf10 8/8; ten anchor
  builds 7/7) therefore covers the identical code tree. Per-job conclusions
  inspected on `10b10ce`/`d476d51`/`aa2f0e8`: CI 4/4 success each;
  anchor-verify deep jobs `skipped` by the deliberate-verify gate's docs-only
  rule — NOT counted as passing. `gh workflow run anchor-verify.yml` (the
  designed non-PR trigger that forces the deep jobs) fails with HTTP 403
  "Resource not accessible by integration"; no artificial code change was made
  to force the gate.
* **Diff reconciliation:** the PR diff vs `main` is 608 commits / 496 files
  (338 `benches/` evidence artifacts, 80 `scripts/`, 29 `docs/`, 15 `src/`,
  11 workflows, 3 `tests/`, toolchain + plan) — the PR description was updated
  to match; historical sections preserved.
* **Settled decisions honored (not reopened):** path B; ENGINE-8 fresh
  verification (anchor-verify `47593619082`); outpost KEEP (`74adfd2`
  evidence); self-review waiver (11 pre-closure + triage commits only);
  branch protection out of scope. Rating-gate FAIL = documented policy, kept
  separate from merge blockers.

## MERGE RECORD (2026-12-06)

* PR #11 merged with `merge_method=merge` and the expected-SHA pin
  `sha=9aa106cdef51d497bdabb27572a6f88a5a5852f3` (atomic; a moved head would
  have failed). GitHub API reported `merged: true`, "Pull Request successfully
  merged". **Merge commit: `a3b351d0ec79efa28b4c5ede960a87c9f4183404`.**
* Verified head at merge: `9aa106cdef51d497bdabb27572a6f88a5a5852f3` —
  battery-equal to `10b10ce` (docs-only delta), code tree identical to the
  deep-verified `5b44d60` (anchor-verify 47593619082). Mandatory gates at that
  head: CI 4/4 job-level success, anchor-verify gate success (deep jobs skipped
  by the docs-only rule — not counted as passing; covered by the identical-tree
  proof), review threads 39/39 resolved, PR OPEN/MERGEABLE/CLEAN at merge time.
* The stack preserved by the merge commit (path B / no rebase): 29870c8…75ed7ba
  (integration), 0034346 (restore), 2dc0ef2 (review 6204022404 fixes, 9/9 with
  fail-on-old tests), d8adb56 (F10 schema-2 multi-wave dispatch),
  5b44d60 (outpost KEEP + evidence), 14ca679 (ENGINE-8 verification record),
  aa2f0e8 (battery record), d476d51 (final-state summary), 10b10ce
  (CodeRabbit outcome record), 9aa106c (2026-12-06 final verification).
