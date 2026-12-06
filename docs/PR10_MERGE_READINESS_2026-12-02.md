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

> **Superseded in part, 2026-12-02 (after closure of PR #6).** The `A / topple-0.2.1` row below is out of date for the
> legacy branch. Commit `69319b0` on `arena/247fe7df-flawlesschess` (the PR #6 head at closure) adds the canonical
> `benches/evidence/batchA/topple-0.2.1/games.jsonl`: 240 counted games, 240 distinct slots, manifest present. It is not
> in PR #10's tree, and it is not imported here. The `B / akimbo-0.1.1` gap stands. See
> `docs/LEGACY_PR_LEDGER_2026-12-02.md` (addendum).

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

## 11. Final-head audit (supersedes §1 and §10 for head and verdict)

This section replaces the head and verdict in §1 and §10. Those sections are kept as the record of their date.

### 11.1 Acceptance matrix

**Labelled reconstruction, not verbatim.** The mandate's 11 execution items were not recovered word for word. The rows
below are rebuilt from the decisions recorded in the session. Status uses only: DONE (verified in the repo or hosted),
PENDING (not yet resolved), NOT RUN (not executed), or OPEN (owner action or decision).

| ID | Item (reconstructed) | Status | Evidence |
|---|---|---|---|
| M1 | Review finding: ablation race (`PRRT_kwDOVgPdlM6-kogr`) | DONE | `a984e0c`; reproducer `override_is_not_visible_to_other_threads` failed on the old code (mask 1016, expected 0) and passes now; replied and resolved |
| M2 | Review finding: Windows `.exe` hash (`PRRT_kwDOVgPdlM6-lCiw`) | DONE (artifact unverified) | `45cc937`; hosted 46876523314 on `45cc937`: all four jobs success. Artifact contents not verified (download blob EOF); replied and resolved |
| M3 | Review findings: cancel verification (`PRRT_kwDOVgPdlM6-l4Du`) and screen-cleanup polling and fail-closed (`PRRT_kwDOVgPdlM6-mcEj`) | DONE | `633057d`, `3ce59e4`; both replied to and resolved. `3ce59e4` also turned a failed cancel request from a warning into a failure |
| M4 | rating-run P1/P2 (timeout, provenance) and job-partition consumers | DONE | `aede696`; collector per-game support `4f9b5ac`; `aggregate_shards.py`, `try_merge_confirmatory.py`, `rating_estimator.py` checked, no change needed (§11.3) |
| M5 | Workflow security, concurrency and triggers audit | DONE with one stated gap | §11.4. Masking removed `7aec91a`, `349bc6a`. Gap: first-party `actions/*` are pinned to major tags, not commit SHAs |
| M6 | ENGINE-8 re-audit and bench signature | DONE | `cb367fdefc74746e` on the final code (33,956,679 nodes); `WANT_SIG` matches |
| M7 | Advisory quick relative benchmark (diagnostic only) | PENDING / NOT RUN | `46868510958` (`62e29d5`, seed 20261206) pending in the heavy queue since 11:10:12Z. Not cancelled. Not a gate. No result claimed |
| M8 | ENGINE-4 reconciliation | DONE as reconciliation | §4 corrected (`e2a543f`); superseded in part for the legacy branch (A/topple canonical file at `69319b0`, not imported). Gate FAIL on PR #10's canonical tree (`B/akimbo-0.1.1` absent). Not a PR #10 merge requirement. No campaign dispatched or cancelled |
| M9 | Documentation rewrite | DONE, PR body PENDING | `78b57e5`, `99c57e3`, addenda in STATUS, MERGE_READINESS, MISSION_CHECKPOINT, AGENTS_LOG, DESIGN_LOG, FAILURE_LEDGER. PR title and body are rewritten after the final hosted run |
| M10 | Fresh independent review of the final diff | NOT INDEPENDENT | No subagent tool exists in this session. A direct self-review was done (§11.5) and is labelled as such. It is not an independent review |
| M11 | Legacy PR closure, PR #7 excluded | PENDING | Ledger done (`docs/LEGACY_PR_LEDGER_2026-12-02.md`). Closure waits for the final hosted run. PR #7 excluded from release history |
| M12 | Review finding: nonpositive fixed limits in the match harness (`PRRT_kwDOVgPdlM6-mqpc`) | DONE | `d573cf7`; `--movetime`, `--depth`, `--nodes` must be positive; new test fails on the old `match.py` (9/9 checks) and passes on the fix (139/139); replied and resolved |
| M-CI | Final hosted CI on the verified head | DONE for `d573cf7` | CI `46884700150` success on all four jobs; `anchor-verify` `46884699938`, `evidence-bridge` `46884700010`, `anchor-research` `46884700099`, `concurrency-smoke` `46884700072` all success. The final docs head is verified in the PR description (§11.6) |
| M-BP | Branch-protection audit | OPEN (owner action) | §6. Unreadable for this token (403). No change made |
| M-NS | No merge, tag, release, or published artifact; PR stays open | DONE | PR #10 open and unmerged; no tag, release, or package |

### 11.2 Review findings

Five review threads came from this audit and its heads. Each was checked against the code before it was accepted:
`kogr` (ablation race), `lCiw` (Windows `.exe` hash), `l4Du` (cancel verification), `mcEj` (screen-cleanup verification,
found by re-reading the same file after `l4Du`), and `mqpc` (nonpositive limits in `match.py`). Each is replied to and
resolved, citing its fix commit. The current head has 12 threads in total and none unresolved. The §4 table correction
is in `e2a543f`. The ledger counts and the B/akimbo partial are in `docs/LEGACY_PR_LEDGER_2026-12-02.md`.

The `match.py` finding (`mqpc`) was a real defect in evidence recording. `--nodes 0` was accepted, sent to the engine as
`go nodes 0`, counted as a game, and labelled `movetime` in the manifest. The new test fails on the previous file for all
nine checks, and passes on the fix. No seed, sample size, suite or threshold was changed.

### 11.3 Partition consumers

* `collect_completed_shards.py`: **defect found and fixed** (`4f9b5ac`). It used the matrix job number as the shard index.
  The declared `shard_index` is now authoritative. Several per-game jobs for one shard are accepted only with disjoint
  declared schedule slots. Negative control: the old collector fails the new case with "shard indices out of range: [2]".
* `aggregate_shards.py`: keys games by the unique per-job shard id and the `(shard, schedule_index, replay_depth)` triple.
  No change needed.
* `try_merge_confirmatory.py` and `rating_estimator.py`: read only the merged output. No change needed.

### 11.4 Workflow audit (mechanical checks; re-read at the final head, 2026-12-02)

* **Triggers, verified from the YAML.** Rating workflows have no PR trigger. `rating-run` is `workflow_dispatch` only.
  `rating-gate` is `workflow_dispatch` plus `workflow_run` on `rating-run`. `relative-benchmark` is a push on `arena/**`
  filtered to the request marker, plus `workflow_dispatch`. `evidence-bridge` was `pull_request` on the marker path. It is
  now `push` on `arena/**` filtered to `benches/evidence-request.json` (commit `34d2f58`). It holds `contents: write` and
  collects rating-run evidence, so the mandate's "no PR-triggered rating execution" rule applies to it. The earlier text
  said it was "not a rating workflow". That was wrong and is corrected here.
* **Triggers that remain on `pull_request`.** `ci`, `anchor-research`, `anchor-verify`, `concurrency-smoke`. All four hold
  `contents: read` only. None is a rating workflow. Under GitHub's default policy, fork PRs get a read-only token and no
  secrets. Their write scope is therefore unavailable to fork code.
* **Permissions and why each write scope is needed.** Default for every workflow is `contents: read`. Write scopes:
  - `engine-probe` `contents: write` (push). It commits probe output to the branch, and the output is the deliverable.
  - `match-parallel-validation` `contents: write` (push). It commits study outputs to the branch.
  - `rating-run` `contents: write`, at job level on the evidence job only (L777). It commits raw per-game evidence.
  - `evidence-bridge` `contents: write` (push). It commits bridge-collected evidence to the branch it was pushed to.
  - `relative-benchmark` `pull-requests: write`. It posts the advisory summary comment. Its publish step returns 0 when there
    is no PR or the comment fails, and it prints a `::warning::` (`publish_benchmark_summary.py`).
  - `cancel-stale-runs` `actions: write` (push). It cancels superseded runs. See `FAILURE_LEDGER` (mandate addendum).
  - `actions: read` on `evidence-bridge`, `rating-run`, `match-parallel-validation`, `relative-benchmark`. Needed to read
    run jobs and artifacts. No write action token is held there.
* **Untrusted input in shell.** Mechanical check: no `run:` block interpolates `github.event.*`, `head_ref`, `ref_name`,
  or `inputs.*`. Event values reach scripts only through `env:`. This check is a grep, not a proof.
* **Failure masking, removed.** No `continue-on-error` remains in any workflow (`7aec91a`, `349bc6a`). No `|| true` remains.
  `set +e` remains at five sites (`anchor-verify` 3, `engine-probe` 1, `match-parallel-validation` 1). Each is
  capture-then-check: it restores `set -e` and tests the captured status, or records it and fails the job. `engine-probe`
  no longer defaults an unset test result to pass (`91d632e`).
* **Pinning decision.** Third-party actions: one, `dtolnay/rust-toolchain`, pinned to the full commit SHA
  `df2a88e9fe4098bad09cb42c3dec7187f15861fc` in `ci.yml` (3 uses). This meets the mandate. First-party `actions/*`
  (`checkout`, `cache`, `setup-python`, `upload-artifact`, `download-artifact`) are pinned to the major tag `@v4` or `@v5`
  (48 uses in total). **Decision: keep the major-tag pin for first-party actions.** They are maintained by GitHub, and a SHA
  pin would be a broad, unverified change that the mandate does not require. This is a stated residual, not a finding.
* **Known benign finding.** `anchor-verify`'s gate has overlapping `case` patterns (SC2221). The shadowed patterns are
  skip paths, and the skip result is the same either way. Not reordered.

### 11.5 Self-review of the final diff (not independent)

Reviewed directly: the ablation thread-local and its release-build exclusion; the collector change and its negative
control; the cancel poll (bounded, fail-closed); the bench step (no masking, pipefail); the engine-probe final step
(commit path kept, job fails on test failure); the anchor-verify timing guard. No blocking defect found in this review.
This review was done by the same agent that wrote the changes. It is not an independent review (M10).

### 11.6 Verdict rule

The verdict depends on hosted results for the head that carries it. A commit cannot record the result for itself, so the
verdict is written in the PR #10 description, for the head named there. The verdict is `MERGE-READY` or `NOT MERGE-READY`
in the mandate's format, and it lists the open items above.

**Caveats that the verdict must carry:** M7 is not run and is not a gate. M10 is a self-review, not an independent one.
M11 is pending and runs only after verification. M-BP is an owner action. ENGINE-8's absolute rating is not established.
The rating gate is FAIL on canonical evidence and is not a PR #10 requirement.

### 11.7 Verdict at the final head (2026-12-02)

**Verdict: NOT MERGE-READY (technical).** Recorded for the head that carries this section. The hosted results are the
CI run that the PR body names for that head. This section is the only place the verdict reasoning is kept.

Hosted results on `800e0b9` (the head before this section was added): CI `46895498224` success on ubuntu-latest,
windows-latest, msrv 1.80 and the windows x64 release artifact. `anchor-verify` `46895498091`, `concurrency-smoke`
`46895498201` and `anchor-research` `46895498219` also success. `evidence-bridge` did not run (no marker movement).

Why the verdict is NOT MERGE-READY, and not MERGE-READY:

* **M10 and M13 are not met.** The mandate requires a fresh independent review of the final diff. None exists.
  CodeRabbit's manual review was skipped for the final diff: "310 files exceed the limit of 100" (comment `7346980710`).
  Codex reports its usage limit is reached. Qodo reports billing is blocked. No subagent is available in this session.
  The only review is §11.5, by the agent that wrote the changes. That review is not independent, so it cannot support
  MERGE-READY.
* **Nothing else blocks.** Hosted CI on the final head is green. The review threads are 12 of 12 resolved. The Python
  suites pass 41 of 41. Rust source has not changed since `349bc6a`, where the Rust gate passed. The mate oracle and the
  differential perft found no defect.

Not blocking, and not claimed: the rating gate (FAIL on canonical evidence, an ENGINE-4 campaign item), branch
protection (unreadable, owner action), the advisory benchmark (not run, diagnostic only), the ENGINE-7 identity
conflict (`4ba9e3cc338dcba7` against `141943aa23b3fc68`, an owner decision before any gate claim), and the outpost
revert (an owner decision).

What would change the verdict to MERGE-READY: an independent review of the final head that finds nothing blocking, and
a green hosted CI on the head that review covered. Any later push needs both repeated.

### 11.8 Dated correction (2026-12-02): the "ENGINE-7 conflict" was a misreading

This addendum supersedes the ENGINE-7 wording in §11.7 ("the ENGINE-7 identity conflict ... an owner decision
before any gate claim") and in §1 (L28). The text above is kept as written; this section corrects it.

* `141943aa23b3fc68` is the **ENGINE-3** identity, not ENGINE-7. `.github/workflows/anchor-verify.yml`
  (lineage comment, L228–248) records that ENGINE-3 "carried the pinned-baseline signature 141943aa23b3fc68", and
  that ENGINE-4 is `849a85bf7e8e1eba`.
* `4ba9e3cc338dcba7` is **ENGINE-7**, and the same comment states it is the identity of ENGINE-7's own records.
* The two signatures are different engines, so nothing conflicts. The earlier reading compared an ENGINE-7 identity
  with the ENGINE-3 identity that the pinned baseline also carries. That was a lookup error. No evidence was mixed.
* No owner decision is needed for this item. ENGINE-8 is `cb367fdefc74746e` (`WANT_SIG`, `anchor-verify.yml` L250),
  separate from ENGINE-7 and ENGINE-4, as §11 already states.

Effect on the verdict: none. This item was listed under "not blocking, and not claimed", so removing it does not
change §11.7's reasoning. The verdict stays NOT MERGE-READY (technical), for the reason §11.7 gives: no independent
review of the final head.

### 11.9 Verdict at head `2cf6890` (2026-12-02; supersedes §11.7 for head and verdict)

**Verdict: NOT MERGE-READY.** The reason is M10, the independent review of the final head. Everything else that §11.6
requires is met for this head.

Hosted results on `2cf6890` (the last code head; `3b53180` changes only this document):
* CI `46911774713` success on ubuntu-latest, windows-latest, msrv 1.80 and the windows x64 release artifact.
* `anchor-verify`, `concurrency-smoke` and `anchor-research` success on the same head.

Local gates at `2cf6890`: 41 of 41 Python suites pass. `cargo fmt --check` clean. `cargo clippy --release --locked
--all-targets -D warnings` clean. `cargo test --release --locked --no-fail-fast` 263 passed, 0 failed (the earlier
262 plus the UCI boundary-policy test).

Changes since §11.7, one commit each:
* `21f8142` relative-benchmark: duplicate variants, dead PR path, run_attempt in artifact names, integer seed.
* `3bcc494` cancel-stale-runs: fail closed on an unreadable or truncated list, push-only screen cleanup, one
  verification budget, lost-race handling.
* `acb6dc3` relative_benchmark: a pinned run must name the verified baseline commit.
* `a1ed657` king_danger_probe: engine and referee scores in one point of view (a sign error for Black to move).
* `16aa542` refresh_run_table: unclassified and other-baseline runs kept out of the range.
* `e056472` engine-probe: a conflicted replay fails closed (`scripts/engine_probe_pick.sh`, 5/5 tests; the old block
  fails three of them).
* `acc2b2b`, `ed0d0c9` uci: the go-value boundary policy pinned by a test, and its rustfmt fix. The commit `acc2b2b`
  failed the hosted Format step before `ed0d0c9` fixed it. It is kept as history and is superseded.
* `2cf6890` rating_estimator: a missing or non-finite batch variance raises EvidenceError (thread PRRT_kwDOVgPdlM6-qCGt
  resolved).
* `6f0cdbc` FAILURE_LEDGER: the quiet-mate quiescence finding recorded as a documented deferral.

Review state:
* Independent review (M10): **not available.** CodeRabbit reports "Review rate limited" (included-review quota) on
  the four requests at 14:43, 14:46, 15:09 and 15:19 (comments 7349043757, 7349115802, 7349811779, 7350136357), and its 15:19 check says "manual review required for this OSS repository".
  No subagent is available in this session. The owner must either restore the review quota or arrange an independent
  reviewer. Until then the verdict stays NOT MERGE-READY.
* Review threads: 13 total, 0 unresolved after PRRT_kwDOVgPdlM6-qCGt was resolved.
* CodeRabbit findings from `cc5ae87` (143 items): the Majors were triaged, and the valid ones are fixed or recorded. The
  Minor items have not been individually triaged and remain open. This is stated, not hidden.

Still open, and not claimed:
* M10 independent review (above). The only blocker to MERGE-READY.
* Quiet-mate quiescence (`src/search.rs`, queen-flight mode): a documented deferral. A fix changes the ENGINE-8
  identity and needs an explicit decision (FAILURE_LEDGER, 2026-12-02).
* Branch protection: unreadable (403). Owner action (§6).
* Rating gate: FAIL on canonical evidence. Not a PR #10 requirement (ENGINE-8 rating is not established).
* Outpost revert: an owner decision.
* The advisory benchmark `46868510958`: pending, diagnostic only.

What would change the verdict: an independent review of `2cf6890` (or a later head) that finds nothing blocking, and a
green hosted CI on the head that review covered. Any later push needs both repeated.

## 12. Review triage and head `c582611` (supersedes §11 for head and findings)

Head: `c582611` (pushed fast-forward from `9eb9719`; no history rewritten). Hosted CI on this exact head: CI
`47042668722`, anchor-research, anchor-verify and concurrency-smoke all `success`; the anchor-verify step
`Verify bench signature and hash` passed. Local: `cargo fmt --check` ok, `clippy -D warnings` ok, 265 Rust tests
passed / 0 failed, 41/41 Python suites, all workflows parse.

### 12.1 What changed (four code commits, each with its guarding test)

| commit | change | guard | default-active? |
|---|---|---|---|
| `8d6a78e` | Progress bonus only for the root side's recorded piece (`progress_side`); quiet queen threats exempt from delta pruning; tie-tolerant root test | `progress_bonus_is_not_given_to_an_opponent_piece_on_the_square` (fails on the old square-only rule: 1000040 vs 1000000) | Quiet-threat change: **yes** (changes the search tree). Progress: module-only. |
| `560fcdd` | Fortress F2 rejects a chain with a legal pawn capture | `fortress_rejects_a_chain_with_a_legal_pawn_capture` (fails with the capture check removed) | No (`fortress` is opt-in). |
| `7587fa0` | `evidence_out` traversal rejected (normalised containment, shared rule in validator and bridge) | `test_evidence_out_rejects_traversal_under_the_prefix` (fails on the prefix rule) | n/a (tooling) |
| `c582611` | Seed arithmetic uses `10#`; PR write scope narrowed to the two publishing jobs | verified: only `quick` and `extended-aggregate` call the publisher | n/a (workflow) |

### 12.2 ENGINE-8 identity: an open question the owner must decide

The bench signature is unchanged: `cb367fdefc74746e` on the 12 bench positions, locally and in hosted anchor-verify.
The signature hashes only `(fen, depth, bestmove)` (`src/main.rs` L154–158), so it cannot see the search tree.
The quiet-threat change does alter the tree. Bench node count moved **33,956,679 → 35,098,299** (depth 10, 12 positions).

§2 and §5 above describe `cb367fdefc74746e` as the identity "on the final code (33,956,679 nodes)". That node
count is now stale. The file `docs/PR10_MERGE_READINESS_2026-12-02.md` §2 and `FAILURE_LEDGER.md` (2026-12-02 addendum)
(§7 of this document, the "Quiet-mate quiescence" entry, L375) says that a quiescence fix "changes the ENGINE-8
identity and needs an explicit decision", citing FAILURE_LEDGER 2026-12-02. The phrase is in this document, not in
FAILURE_LEDGER.md. This head is that
change, in default-active code. The signature check alone does not show it, so this record does not claim the identity
is unchanged in substance. **Owner decision required:** accept `c582611` as ENGINE-8 with the new tree, or treat it as
a new identity needing its own verification. No campaign or gate is affected by this choice, because rating gates
are not PR #10 requirements (§2). The code is not reverted: the quiet-threat fix corrects a real pruning defect.

### 12.3 Findings: disposition

Source: 142 parsed CodeRabbit items (115 follow-up, 27 review body) plus 1 inline comment. Each was checked against
the current code before a decision. Severity labels are CodeRabbit's, not ours.

**Fixed in this milestone**
* `evidence-bridge.yml` L236–237, path traversal in `evidence_out` (`7587fa0`). Confirmed: prefix check passes
  `benches/evidence/../../.github/workflows`.
* `relative-benchmark.yml` seed arithmetic, L564 and L641 (`c582611`), in addition to L159 which already used `10#`.
  The resolver already normalised the value. Valid seeds unchanged.
* `relative-benchmark.yml` L46, PR write scope (`c582611`). Narrowed to `quick` and `extended-aggregate`.
* `src/search.rs` progress bonus applied to any piece on the origin square (`8d6a78e`). Module-only.
* `src/search.rs` quiet queen threat pruned by its zero material gain (`8d6a78e`). Default-active; see §12.2.
* `src/search.rs` `root_move_is_the_best_move` required one tie-broken move (`8d6a78e`). Test now checks value.
* `src/eval.rs` fortress F2 accepted a chain with a legal capture (`560fcdd`). Module-only.
* `src/eval.rs` `locked_chains` test had a false positive case (`560fcdd`). The case was not a locked chain.

**Already fixed before this milestone (verified in code; no change)**
* `relative-benchmark.yml` L159 seed `10#` (first site) and the L148 digits-only seed guard. The pinned-baseline
  provenance finding (`0e6299d51fb58a`) is in `scripts/relative_benchmark.py`: a pinned run must name
  `PINNED_BASELINE_SHA`, and an empty value is refused (around L434).

**Verified, not fixed here (deferred with reason)**
* `src/search.rs` TT cutoff ignores the remaining check-extension budget (default-active). Changing it changes the
  search tree and needs its own measured tactical case before a tree change. Deferred; see §12.2.
* `src/search.rs` L1224 quiet mating replies in queen-flight mode (Major, `db4ee81427173f`). Same as Major 8 in
  `FAILURE_LEDGER.md` (2026-12-02). Fix changes the search tree; not made silently.
* `scripts/refresh_run_table.py` score range and grouping (Major). `BRANCH` is hard-coded to the legacy branch and
  the script must not run with `--write` (mandate). Fixing the output without running it is not verifiable here.
* `scripts/rating_estimator.py` joint-eligibility for combined bounds (Major). `combine_batches` already weights by
  each batch's `eligible_anchors` and falls back to the full list only for legacy JSON. Verification needs a rerun
  of the registered estimator, which is not part of this milestone.
* `scripts/merge_batch_runs.py`, `scripts/verify_evidence.py`, `scripts/test_recovery_dispatch.py`, `scripts/rating-run.yml`
  (Majors on campaign tooling). Not triaged further in this milestone: they affect the rating campaign, and the
  campaign is not a PR #10 requirement (§2). Recorded for follow-up.
* Minors on tooling and tests not individually verified in this milestone (the remaining ~90 Minors). They are
  recorded, not resolved. None is a verdict blocker on its own, but none is claimed fixed.

**Declined with reason**
* `scripts/refresh_run_table.py` and any change that needs `--write`: not run (mandate).
* CodeRabbit file-count skip: the 101 reviewable files are real code, workflows and config (75 scripts, 11 workflows,
  10 `src/`, 3 tests, 2 root). Excluding them to fit the limit would remove review coverage the mandate requires.
  The skip is a tool limit and is recorded as such. `.coderabbit.yaml` is unchanged.

### 12.4 Campaign and advisory state (re-checked at this head)

Unchanged by this milestone. No campaign run was cancelled or modified. Advisory `46868510958` remains the diagnostic
result of §7 (35.0%, `NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE`), not a strength claim and not tuned against.

### 12.5 Verdict (restated for head `c582611`)

**NOT MERGE-READY.** The blockers are the owner decision on ENGINE-8 (§12.2), the unreviewed CodeRabbit findings
(§12.3), independent review (M10, unavailable), branch protection (unreadable, §6), and the outpost revert (owner).
