# PR #10 merge readiness — 2026-12-02

Branch `arena/3661c211-flawlesschess` → `main` (base `6ab5b33`). PR #10 is open, non-draft, mergeable, and
unmerged. This document records the state at head **`b06d488`** and is updated only with verified facts. Anything
not verified is listed as open.

Verdict is in §10. It is set against the latest PR #10 execution mandate (11-item format).

## 1. Head and hosted CI

| item | state at `b06d488` |
|---|---|
| PR #10 | OPEN, not draft, `MERGEABLE`, unmerged |
| CI 46868745255 | **success**: ubuntu-latest, windows-latest, msrv (1.80), windows x64 release artifact |
| anchor-verify 46868745480 | success |
| anchor-research 46868745511 | success |
| concurrency-smoke 46868745468 | success |
| evidence-bridge 46868745505 | success |
| Advisory relative benchmark 46868510958 (`62e29d5`, seed 20261206) | **pending, outcome unknown** (queued behind the heavy-benchmark group; see §7) |

Earlier heads that were not the final head: `aede696` (CI 46867429869) failed on the Windows Python harness. That
failure is diagnosed and fixed in `b06d488` (§3).

## 2. ENGINE-8 identity

* Identity `cb367fdefc74746e`. `WANT_SIG` in `anchor-verify.yml` (L250) matches. Local `flawless bench` reproduces it.
  Hosted anchor-verify reports it.
* Prior identities, kept separate and not mixed: ENGINE-7 `4ba9e3cc338dcba7`; ENGINE-4 `bbf9582…` (the campaign
  binary).
* Quiescence queen-flight, outpost enemy-blocker and ordering-band fixes are in `src/`. Re-audit (this document,
  §5) found no defect-check code left behind (`grep` for defect markers in `src/` shows only historical comments).
* Strength: **no claim.** ENGINE-8's identity is established; its absolute rating is not.

## 3. Workflow changes in this milestone

| commit | change |
|---|---|
| `aede696` | rating-run P1 provenance and P2 job timeout (review threads resolved) |
| `8ff5b03` | removed `continue-on-error` masking: ci.yml ubuntu bench and evidence staging now fail closed; windows bench stays informational with an explicit `::warning::`; match-parallel-validation evidence copies no longer masked by `|| true` |
| `c1bae0d` | pre-registration of the advisory quick benchmark (PREREGISTRATION.md, dated addendum) |
| `62e29d5` | advisory benchmark request marker (`benches/benchmark-request.json` revision 7, quick profile, seed 20261206) |
| `b06d488` | **Windows fix**: the digest-pinned validation record had no `-text` rule, so a CRLF checkout changed its SHA-256 and `test_parallel_policy.py` failed on `windows-latest` (run 46867429869). Reproduced in a simulated `core.autocrlf` clone: the LF digest `ec379071…` became `1134179d…`. Added `-text` for the record and for `benches/openings-20.txt`; added a regression check (24/24 with the rule; 23/24 with it removed, negative control verified). Windows Python harness and full CI then passed (run 46868745255). |

## 4. Rating-run and campaign state (ENGINE-4, reconciliation only)

The rating campaign's evidence is produced by the ENGINE-4 binary (`bbf9582…`), not ENGINE-8. It cannot gate ENGINE-8.

Canonical evidence (`scripts/verify_evidence.py --plan benches/gate-plan.json`) at this head: **FAIL** —
`batch-A/topple-0.2.1: missing benches/evidence/batchA/topple-0.2.1/games.jsonl`. Earlier heads failed the same way
(`fbb3880`, `e7d2092`), and batch B `akimbo-0.1.1` is missing too.

| anchor / batch | committed confirmatory games | canonical | status |
|---|---|---|---|
| A / akimbo-0.1.1 | 240 (`benches/evidence/batchA/akimbo-0.1.1/games.jsonl`) | canonical | — (corrected 2026-12-02: earlier row claimed shard 35 outstanding; the file has 240 lines and 240 distinct schedule slots) |
| A / topple-0.2.1 | 236 distinct slots: 232 (run 46216998860) + 4 (run 46686639799, shard 9) | not merged (no canonical file) | **4 games outstanding: shard 5, slots 20–23** (corrected 2026-12-02: shard 9 is complete, so "shards 5 and 9" was wrong) |
| B / akimbo-0.1.1 | **none in this tree**. A 236-game partial (run 46686668405, 59 shards) exists only on the legacy PR #6 head | not merged | shard 29, slots 116–119 outstanding (rev 83). Not canonical; not imported |
| other 8 pairs | 240 each (committed `benches/evidence/batch{A,B}/*`) | canonical | — |

Campaign run state read from the API (no action taken on any of them):

| run | identity | state | note |
|---|---|---|---|
| 46798906101 | rev 80, A/topple shard 5 (ENGINE-4) | **in progress** since 02:57Z | valid; not touched |
| 46839107259 | rev 83, B/akimbo shard 29 (ENGINE-4) | pending | recovery re-issued after rev 82 was cancelled in error (`c826afb`) |
| 46839278956 | rev 83 copy (`162ccd6`) | pending | duplicate; see `c826afb` |
| 46849718798 | rev 83 copy (`52f0ae1`) | pending | duplicate; see `c826afb` |
| 46810190148 | rev 81, A/topple shard 5 recovery | **cancelled** 08:02:54Z | not one of this session's cancels (§4 note) |
| 46686668405 | rev 75, B/akimbo | cancelled 07:47:51Z; 236 counted games (59 shards) | **not in PR #10 HEAD** (corrected 2026-12-02: the earlier note said "committed"). Preserved only on the legacy PR #6 head `pr/6` (see §8) |
| 46793262711 | rev 80 | failure; rejected at the queue door (`Queue is full`) | never ran |

Note on 46810190148: `c826afb` records that the marker builder mistakenly cancelled the rev-82 run `46836392946` and
kept a duplicate of 46810190148. No marker entry names 46810190148 as cancelled, and this session did not cancel it.
Its cancellation is recorded as "cause not traceable to a single marker." Nothing is claimed beyond that.

Rating-gate fail-closed status: unchanged. No rating campaign or gate was dispatched by this session. No seed,
threshold, sample size, suite, schedule, hash or raw evidence was changed.

## 5. Re-audit of the ENGINE-8 code (this milestone)

* `src/search.rs` `quiesce_with_moves`: `queen_flight_mode` is entered only when a legal move leaves an attacked
  queen square (the empty-flight case that the regression tests cover). Stand-pat is kept otherwise. The enemy-queen
  buffer holds 16 queens (ENGINE-8 review).
* `src/search.rs` `BAND_*`: disjoint bands, descending TT > winning capture > quiet promotion > counter > killer 1 >
  killer 2 > quiet > losing capture. Quiet moves top out at `1_103_500`, below killers. History is clamped at
  `100_000`, progress at `1_500`.
* `src/eval.rs` outpost: a straight push onto the attacked square is blocked by a piece of either colour. The rank
  range is `4..=5` (white) and `2..=3` (black), so an enemy pawn two ranks away can never double-push onto the
  attacked square from a non-outpost rank. The one-step check is therefore exact for the registered ranks.

## 6. Branch protection (read-only audit; no change made)

| endpoint | result |
|---|---|
| `branches/main` | 200; `protected: false` |
| `branches/main/protection` | **403** "Resource not accessible by integration" |
| `branches/main/protection/required_status_checks` | **403** |
| `branches/main/protection/required_pull_request_reviews` | **403** |
| `rulesets`, `rules/branches/main` | 200; `[]` (no rulesets) |

The token reports `admin: true` on the repo, but the classic protection endpoints are still unreadable. Required-check
names, review and conversation-resolution rules, and the admin/bypass setting **cannot be verified from this session.**

**Owner action** (to verify the classic protection on `main`): with a token that has repository administration read
access, run `gh api repos/coderunknow/FlawLessChess/branches/main/protection` and record the output. Verify that the
required checks include the correctness, Ubuntu, Windows and MSRV jobs, and that review, code-owner and
conversation-resolution are enforced. Do not weaken any setting. The existing protections are not to be changed by
this audit.

**Owner action, precisely.** The session token is an installation-style `GH_TOKEN` with no OAuth scopes. It returns
403 on every classic protection endpoint and on GraphQL `branchProtectionRules` ("Resource not accessible by
integration"). The owner must read the protection with a credential that has **repository administration read**
(`administration:read`). Read-only endpoints needed:

* `GET repos/coderunknow/FlawLessChess/branches/main/protection`, including `required_status_checks`,
  `required_pull_request_reviews` (code owners, approval count, stale-review dismissal),
  `required_conversation_resolution`, and `enforce_admins` / bypass settings.
* `GET repos/coderunknow/FlawLessChess/actions/permissions` (Actions policy, if the owner also reviews it).
* GraphQL `repository(owner:..., name:...) { branchProtectionRules { nodes { pattern requiresStatusChecks
  requiredStatusCheckContexts requiresCodeOwnerReviews requiresConversationResolution isAdminEnforced } } }`.

The owner should confirm that `requiredStatusCheckContexts` contains the correctness, Ubuntu, Windows and MSRV job
names as they appear in the current `ci.yml`. It must **not** invent check names. Any missing name is reported,
not added.

**Before/after capture.** No change was made, so before and after are the same record: `main` `protected: false`,
rulesets `[]`, classic protection unreadable (403). Nothing was removed or weakened. No token was printed or stored.

## 7. Advisory relative benchmark (diagnostic only; not a release gate)

* Pre-registered in `PREREGISTRATION.md` (2026-12-02 entry) **before** the marker was pushed. Seed `20261206`, checked
  unused across the repository. Quick profile: 20 paired openings, 40 games, `full` variant, `FLAWLESS_MODULES` unset,
  candidate `cb367fdefc74746e`, baseline `6ab5b33`.
* Marker `benches/benchmark-request.json` revision 7 pushed at `62e29d5`. Resolver dry-run accepts it (`profile=quick`,
  `seed=20261206`, 20-opening suite, pinned baseline).
* Run **46868510958: pending, outcome unknown.** It has been queued behind the shared heavy-benchmark concurrency group
  since 11:10Z. The group is held by the campaign runs in §4, which this session will not cancel. **No classification
  is recorded.** The result will be reported when it completes and will not be tuned against.
* Expected interpretation (pre-registered): a 40-game quick run is expected to be INCONCLUSIVE. It is not a strength
  claim.

## 8. ENGINE-4 and legacy items not resolved here

* Legacy PRs #2, #6, #7, #8, #9 are **not closed.** The per-commit ledger is now written in
  `docs/LEGACY_PR_LEDGER_2026-12-02.md`. Closure still requires PR #10 strictly verified on its final head and the
  ledger re-checked against that head. PR #7 remains a temporary probe channel and must not enter release history.
  Unique raw evidence is recorded as preserved, not imported: the B/akimbo partial run 46686668405 (236 games) lives
  only on the PR #6 head.
* The `workflow_dispatch` relative-benchmark route returns 403 for this token. The push route (§7) is the only route
  used.

## 9. Documentation changed in this milestone

* `docs/WORKFLOW_CONCURRENCY.md`, `docs/GATE_COMPLETION_RUNBOOK.md`: dated addenda (partition: one counted game per
  job, 360-minute timeout; the earlier 600-minute setting is superseded).
* `FAILURE_LEDGER.md`, `DESIGN_LOG.md`, `AGENTS_LOG.md`: append-only dated entries. A correction records that the
  validation record has no date field.
* `PREREGISTRATION.md`: append-only advisory-benchmark entry.

## 10. Verdict

**NOT MERGE-READY.**

Reasons, in the mandate's terms:

1. The hosted CI on the final head `b06d488` is green, including the Windows Python harness that failed earlier.
2. ENGINE-8 identity `cb367fdefc74746e` is established locally and in hosted CI. Its absolute rating is **not**
   established, and no claim is made.
3. The rating gate remains FAIL on canonical evidence (`topple-0.2.1` batch A, `akimbo-0.1.1` batch B). The gate is an
   ENGINE-4 campaign gate. It does not gate ENGINE-8, and the mandate does not require it to pass for PR #10.
4. Branch-protection configuration cannot be read from this session (403). Required-check configuration is unknown,
   and the owner action is in §6.
5. The advisory quick benchmark (46868510958) has not produced a result. It is diagnostic only and not a gate.
6. Legacy PRs #2, #6, #7, #8, #9 are not yet closed. They remain open until PR #10 is verified and their unique work is
   accounted for.
7. The final-head review (fresh independent review of the diff vs `main`) is not complete.

Items 4 and 7 are the blockers for a MERGE-READY verdict. Item 4 needs owner action. Item 7 is pending in this
session.

_Update rule: append a dated addendum when a state here changes. Do not rewrite the verified facts above._
