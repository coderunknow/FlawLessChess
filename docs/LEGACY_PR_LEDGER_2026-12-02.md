# Legacy PR ledger — 2026-12-02

Purpose: account for every unique change in legacy PRs #2, #6, #7, #8 and #9 before any of them is closed.
Closing a PR does not delete its branch, so no history is lost by closing. This ledger is the record of
where each unique change now lives, or why it is intentionally not carried forward.

Scope: PR #10 head at the time of writing is recorded in the readiness document
(`docs/PR10_MERGE_READINESS_2026-12-02.md`). The ledger is re-checked against the final head before closure.

## Method

1. Commit accounting: `git cherry HEAD pr/N` (patch-ID match). A commit listed with `+` is patch-unique to
   the legacy PR. Patch-ID matching is strict, so a reworked commit can appear unique even when its intent
   is carried forward. Every unique commit is therefore assigned a disposition below.
2. File accounting: for every file that a legacy PR changes against `main`, compare its bytes with PR #10.
   Files are identical, differ, or are absent. Differences in append-only logs were checked for the legacy
   text being an exact prefix of the PR #10 text (superset). Differences in code, workflow and script files
   were classified by reading the diff.

## Counts (corrected 2026-12-02)

| PR | state | head | unique commits (`git cherry`) | merge-base with `main` |
|---|---|---|---|---|
| #2 | OPEN | `5f952b1` | 201 unique, 0 patch-equal | **none returned** (unrelated history) |
| #6 | CLOSED 2026-12-02 | `69319b0` (at close; analysed earlier at `52f0ae1`) | 13 unique at `69319b0` (12 at `52f0ae1`) | `6ab5b33` |
| #7 | OPEN (probe) | `522b5b4` | 18 unique | `6ab5b33` |
| #8 | OPEN | `3f81652` | 0 unique (fully contained) | `6ab5b33` |
| #9 | OPEN | `b5eadfe` | 1 unique | `6ab5b33` |

Correction: an earlier note said #2 had 202 commits with one patch-equal, and #6 had 13. The current
`git cherry` output is the source of truth: #2 has 201 unique and no patch-equal commits; #6 has 12.

File accounting (files each legacy PR changes against `main`):

| PR | identical in PR #10 | differs | absent in PR #10 |
|---|---|---|---|
| #2 | 4 | 107 | 26 |
| #6 | 315 | 35 | 2 |
| #7 | 263 | 57 | 65 |
| #8 | 341 | 26 | 0 |
| #9 | 314 | 33 | 0 |

## Dispositions

### PR #2 (201 unique commits; unrelated history)

No merge-base exists, so the commits cannot be placed by ancestry. Each unique change was classified by the
content it carried:

* Mate-band change (`32ad8ab`): the score-output edge case was checked on PR #10. A checkmated position returns
  `bestmove 0000` with no score line, and `mate -0` is unreachable. No code change is needed.
* PVS full-window re-search defect (`708d53c`): the defect is absent in PR #10 by behaviour. Its two regression
  tests are ported as permanent guards in commit `bafffaf`
  (`root_score_equals_best_single_move_score`, `root_move_is_the_best_move`). A negative control that emulates
  the defect makes both fail with the commit's own messages.
* Castling occupancy (`adda48e`): PR #10 has no separate occupancy model. Legality is by make-move and a
  king-safety test. It is guarded by the Kiwipete depth-3 perft (97,862) and the CPW 3–6 perft references.
* Ordering-band changes: superseded by the ENGINE-8 band redesign (`9b03f68`, `BAND_*` constants, with
  regression tests).
* Zero external dependencies, Apache-2.0 and no Stockfish-derived material: verified. `Cargo.toml` has an empty
  `[dependencies]`. A commit (`f0a2a55`, "remove accidentally committed node_modules") exists only in PR #2's
  history. Verified: it is **not** an ancestor of PR #10's head, and no PR #10 tree entry carries its content.
  It must not be carried forward.
* Files: 146 files changed against `main`; 107 differ from PR #10 and 26 are absent. Source-file differences are
  the superseded ordering and evaluation work above.

Disposition: **close without merge after PR #10 is verified.** Unique behaviour is accounted for above.

### PR #6 (12 unique commits: campaign dispatch, cancel and evidence)

* Engine diff (8 source files, +847/−68): the source differences are the ENGINE-7 and earlier identity states
  and the superseded ordering work. `htn.rs` and `endgame.rs` are byte-identical to PR #10. ENGINE-8 is the
  current identity (`cb367fdefc74746e`). ENGINE-7 is `4ba9e3cc338dcba7`. An anchor-verify comment cites
  `141943aa23b3fc68` for ENGINE-7. **This identity discrepancy is unresolved and is recorded here, not
  reconciled.**
* Campaign dispatch and cancel commits: superseded by the current dispatch revisions (`benches/dispatch.json`
  rev 81, gate plan). Their campaign-state records are historical.
* **Unique raw evidence:** `benches/evidence/confirmatory/batchB/akimbo-0.1.1/run-46686668405/` (`games.jsonl`,
  `manifest.json`). This is a partial campaign run: 236 counted games across 59 shards. Shard 29 (slots 116–119)
  is missing. Its counted slots were verified: 236 distinct, no duplicates. It is **not canonical**, and it is
  not present in PR #10's tree. It is preserved on the legacy PR #6 head and is not imported, because importing
  an incomplete run into the canonical evidence set would misrepresent the gate.
* Other #6 unique commits: the cancel-marker and evidence-bridge commits are superseded by later revisions
  (`benches/cancel-stale-runs.json`).
* Campaign state: no campaign was cancelled or dispatched by this ledger. The runs in the concurrency queue are
  recorded in the readiness document §4.

Disposition: **close without merge after PR #10 is verified.** The partial evidence stays on the PR #6 branch.
It is recorded here as not canonical.

### PR #7 (18 unique commits; probe channel)

PR #7 is a temporary probe channel. Its unique commits are probe-only, and the mandate forbids it from entering
release history. None is carried forward. Its 263 identical files are shared history with PR #10. Its 65 absent
files are 59 under `probe-out/`, two probe request files, a probe report, and three script and workflow files.
The script and workflow files were not inspected one by one. PR #7 is excluded in full, as the mandate requires.

Disposition: **excluded. Close without merge after PR #10 is verified.** The probe branch is preserved.

### PR #8 (0 unique commits; fully contained)

Every commit of PR #8 is an ancestor of PR #10 (`git cherry` returns nothing unique). Candidate O is
`src/king_attack.rs`, identical in PR #10. Candidate O is **default OFF** and **REJECTED** at stage 1
(13.5/40 = 33.75% vs 50%). See `docs/CANDIDATE_O_SCREENING_2026-12-02.md`. The 26 differing files are later
workflow and script revisions, which PR #10 supersedes.

Disposition: **fully contained. Close without merge after PR #10 is verified.**

### PR #9 (1 unique commit: `b5eadfe`, a status log)

`b5eadfe` records that hosted CI was green on `e7d2092`. That is true for CI, but the same head's rating-gate
run `46816734532` failed. Its AGENTS_LOG entry is already in PR #10 (dated, append-only). Its MERGE_READINESS
row 5 claim is superseded by the current readiness record. Findings (a)–(d) of PR #9 are applied in PR #10.

**Open owner decision (e):** PR #9 proposed reverting the outpost fix. PR #10 keeps the fix, because the
mandate requires the outpost enemy-blocker fix in ENGINE-8. Reverting it would change ENGINE-8's identity and
require a new identity and new evidence. This ledger does not make that change.

Disposition: **status log not carried forward (superseded). Close without merge after PR #10 is verified.**
Finding (e) is an owner decision and is listed as open.

## Preservation

* Closing a PR does not delete its branch. Every legacy head above remains reachable on origin.
* Local refs `refs/remotes/pr/1`–`pr/10` were fetched for this ledger.
* No legacy PR is merged. No history is rewritten. No source branch is pushed to.

## Closure gate

Close each PR only after all of the following hold:

1. PR #10's final head has green hosted CI on the exact head (see readiness record §1).
2. The disposition above has been re-checked against that final head.
3. The closing comment cites this ledger.

## Addendum (2026-12-02, after closure): PR #6 closed at head 69319b0

When PR #6 was closed, its head was `69319b0`, not `52f0ae1` as this ledger first recorded. The branch
`arena/247fe7df-flawlesschess` is preserved on origin at `69319b0`. The one extra commit is
`69319b0 evidence: raw per-game results (confirmatory A topple-0.2.1, run 46798906101)`. Its disposition:

* `benches/evidence/batchA/topple-0.2.1/games.jsonl` (240 lines, 240 counted games, 240 distinct schedule slots,
  no duplicates) and `manifest.json` are the **canonical A/topple-0.2.1 batch A evidence**, which this tree lacks.
  The shard-5 slice is `run-46798906101` (slots 20–23). The run itself completed `success`.
* Disposition: **preserved on the PR #6 branch; NOT imported into PR #10.** Importing campaign evidence is a
  separate evidence decision with its own verification, and the rating gate is not a PR #10 merge requirement.
* Result on PR #10's tree: the gate still FAILS for **both** pairs. `A/topple-0.2.1` is absent from this tree and present
  only on the legacy branch. `B/akimbo-0.1.1` is absent from this tree and from the legacy branch in canonical form.

Also in the PR #6 section: the earlier statement that the B/akimbo partial is the only unique raw evidence is
incomplete. The canonical A/topple-0.2.1 file is unique to the legacy branch as well.
