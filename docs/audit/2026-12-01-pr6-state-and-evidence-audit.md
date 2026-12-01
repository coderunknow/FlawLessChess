# PR #6 state, historical identities, and evidence audit — 2026-12-01

Branch of record for this session: `arena/49051b84-flawlesschess` (base `6ab5b33`, `main`).
Verdict for PR #6: **NOT MERGE-READY** (see §5). Nothing in this document is a strength claim.

## 1. Branch and PR state (verified 2026-12-01 ~15:40–16:30 UTC)

| Item | Value | Evidence |
|---|---|---|
| Session branch | `arena/49051b84-flawlesschess`, HEAD `6ab5b33` (= `main` merge of PR #5) | `git rev-parse HEAD`, `git branch --show-current` |
| PR #6 | OPEN, not draft, `MERGEABLE`, base `main`, head `arena/247fe7df-flawlesschess` | `gh pr view 6` |
| PR #6 head | `dba0570` at audit time (was `fc78670` at the first fetch; the head moved during the session) | `gh pr view 6 --json headRefOid` |
| PR #6 vs main | `main` is an ancestor of PR #6 head; 340 commits ahead | `git rev-list --count 6ab5b33..FETCH_HEAD` |

The mandate names `arena/247fe7df-flawlesschess` as the working branch. This session is bound to
`arena/49051b84-flawlesschess` and the session rules forbid switching or pushing to another branch,
so PR #6 was inspected **read-only** (`git fetch`, `git archive` into `/tmp`) and was not modified.
Any fix for PR #6's own code has to land on `arena/247fe7df-flawlesschess`, which this session cannot
push to. Options for the owner: run a session on that branch, or explicitly authorise a different
integration route.

## 2. Hosted CI and review state of PR #6 head `dba0570`

- `rating-gate` — **FAILURE**, job `142778455237`, step "Verify committed evidence against the
  preregistered plan (fail closed)". Local reproduction on the PR #6 tree:
  `verify_evidence.py --plan benches/gate-plan.json` → `FAIL — batch-A/topple-0.2.1: missing
  benches/evidence/batchA/topple-0.2.1/games.jsonl`. This is the registered fail-closed behaviour
  for an incomplete campaign, not a verifier bug.
- `CI` (ubuntu-latest, windows-latest, `windows x64 release artifact`) — still IN_PROGRESS at
  check time; `msrv (rust 1.80)` — SUCCESS; `collect`, `cancel-stale` — SUCCESS; `CodeRabbit` —
  SKIPPED. No hosted run validates `dba0570` as passing.
- Automation: the PR head changes continuously (campaign dispatch and recovery commits). A successful
  run on one commit does not validate a later one.

## 3. Local validation

### 3a. This branch (`6ab5b33`, session HEAD before this audit's commit)

| Command | Exit | Notes |
|---|---|---|
| `cargo fmt --all -- --check` | 0 | |
| `cargo clippy --release --all-targets -- -D warnings` | 0 | |
| `cargo test --release --locked` | 0 | 49 + 3 + 3 + 3 + 3 + 43 + 12 + 51 + 11 = 178 tests |
| `cargo build --release --locked` | 0 | |
| `scripts/final_gate.sh /tmp/gate-main` (fmt, clippy debug/release, builds, debug+release tests, 11 Python suites, perft random differential s10/s11 (20 games, depth 3), legal differential s31, search sweep, UCI protocol/malformed/extreme/grammar fuzz, interleave, resource, FEN extremes, TT bestmove, searchmoves, PV legality, mate-1, MultiPV, negative mate, clock sweep, time budget, self-play clock, full-game en passant) | 0 | `FAILS=0`, tree clean at end |
| CPW perft positions (startpos d5, Kiwipete d4, pos3 d5, pos4 d4, pos5 d4, pos6 d4) | match | 4865609, 4085603, 674624, 422333, 2103487, 3894594 |
| `scripts/perft_random_differential.py 7 30 3` and `99 20 4` | 0 | 0 mismatches |
| `bench` signature | `141943aa23b3fc68` | the pinned baseline identity (ENGINE-3 lineage), not ENGINE-7 |

### 3b. PR #6 head `dba0570` (extracted to `/tmp/pr6`, separate target dir)

| Command | Exit | Notes |
|---|---|---|
| `cargo fmt --check`, `clippy --release --all-targets -D warnings`, `test --release --locked`, `build --release --locked` | 0 / 0 / 0 / 0 | 89 + 3 + 3 + 3 + 45 + 12 + 51 + 11 tests pass |
| `flawless bench` | signature `4ba9e3cc338dcba7`, 52,972,222 nodes | matches ENGINE-7 as documented; local binary SHA-256 `38d830e7…` (not a registered hash) |

## 4. Historical identities

| Identity | Registered value | Verification | Result |
|---|---|---|---|
| ENGINE-7 (accepted development identity) | bench `4ba9e3cc338dcba7`, candidate M 59/120 (49.17%) | rebuilt PR #6 head; bench signature reproduced; nodes 52,972,222 match the registered run in `docs/REGRESSION_INVESTIGATION_2026-11-30.md` | **Reproduced** on PR #6 head. Not present on `main`, which has `141943aa23b3fc68`. |
| ENGINE-4 source | `cb7242c` | `cb7242c` is a descendant of `c59da29` (2026-11-25); `git diff` of `src/`, `Cargo.toml`, `Cargo.lock`, `rust-toolchain.toml` between `cb7242c` and the hosted-build merge commit `8fa6756` is empty | **Source tree verified** |
| ENGINE-4 binary | `bbf9582db58b1fe8fb0aa8f3675e4bedcc7e62062e8f1fe41de9e6526af0c329` | Hosted attestation check-run `139331041790` (`verify-flawless`, conclusion success) annotation: `binary_sha256=bbf9582…`, `bench_signature=849a85bf7e8e1eba`, image `ubuntu24 20261116.133.1`, rustc 1.99.0, gcc 13.3.0 | **Attested by hosted run.** Local rebuild of `cb7242c` with the locked toolchain here gives `9265fe707ebff7637f51a4feab7ccf580ce0bff6d91bad76e6e4ce7bfcb22c30`, which does **not** match. The repository's own records (PREREGISTRATION.md, ENGINE-4 freeze) state that sandbox builds differ by linker, so the binary hash is not reproducible in this sandbox. |
| Gate-plan engine hash | `benches/gate-plan.json` `engine_sha256` | equals `bbf9582…` | consistent with ENGINE-4 |

ENGINE-4 evidence is attributed only to `bbf9582…`. No ENGINE-4 evidence was re-attributed.

## 5. Campaign and gate status (PR #6 head `dba0570`)

| Batch | Anchor | Committed counted games | Status |
|---|---|---|---|
| A | akimbo-0.1.1, topple-0.1.1, wowl-1.3.7, wyldchess-1.1 | 240 each | present |
| A | topple-0.2.1 | — | **MISSING** (recovery lead, unresolved) |
| B | topple-0.1.1, topple-0.2.1, wowl-1.3.7, wyldchess-1.1 | 240 each | present |
| B | akimbo-0.1.1 | — | **MISSING** (full-set dispatch, unresolved) |

Controls `flawless-self` and `topple-0.1.1-vs-topple-0.2.1` are present (240 counted games each).
The power assessment in `benches/rating-100-power-assessment*.json` and the Batch A/B strict
lower bounds were not computed in this session. No absolute-rating claim is supportable until the
gate passes, so none is made here.

## 6. Confirmed defect on this branch — EV-1 (fixed here)

`scripts/verify_evidence.py` checked identity hashes, `merged_sha256`, counts, and schedule, but
never replayed a move. The estimator reads only `result`. Reproduction on `6ab5b33` (see
`FAILURE_LEDGER.md` EV-1): a counted drawn game flipped to `1-0`, and separately an illegal move, each
with `merged_sha256` recomputed, were both **accepted** by the verifier.

Fix on this branch: `scripts/replay_verify.py` (ported from PR #6 and reviewed) is called by default
from `verify_merged_evidence` and therefore from `verify_all`; the identity-only path is reachable only
through `replay=False`, used by tests. After the fix both tampered files are rejected and all 8
committed evidence sets (968 counted records) replay with 0 failures.

## 7. Audit of main's engine and tooling (no confirmed engine defect)

Checked and found consistent with the documented contract: UCI command lifecycle (`stop`, `go`,
`position`, `setoption`, `ucinewgame`, `quit` while idle and while searching) through the repository's
protocol probes; malformed and oversized input; go-limit extremes (zero, negative, overflowing, and
huge values, which saturate or run until `stop`); mate-in-1 positions returned with mate scores; checkmated and
stalemated roots returning `bestmove 0000`; invalid FENs (two kings, pawns on back ranks) rejected
with an info string. Hard-coded ENGINE-7/ENGINE-4 identities appear only in documentation and
workflow pins. Workflow inputs reach shell code only through `env:` blocks. No `shell=True`, `eval`,
`os.system` or `pickle` in `scripts/`.

Not confirmed as defects (recorded so they are not mistaken for findings):
- `go movetime` with overflowing values runs until `stop` (documented saturating parse).
- The PR #6 bench tree is about 17× larger than `main`'s at depth 10 (52.97M vs 3.12M nodes on the
  same 12 positions). This follows from PR #6's search changes and is a search-cost question for
  PR #6, not a confirmed bug; it needs its own analysis before any performance or strength claim.

## 8. Open items (not done in this session)

1. PR #6 code and evidence fixes must be made on `arena/247fe7df-flawlesschess`, which this session
   cannot push to (see §1).
2. Campaign completion: A/topple-0.2.1 recovery and B/akimbo-0.1.1 full set are not committed; the
   gate cannot pass until they are. No dispatch was made in this session.
3. King-attack danger attribution (PR #6 docs: "registered follow-up engineering") needs a
   preregistered candidate, an independent adjudication set, and matches. Not attempted here.
4. Hosted CI for this branch: the CI workflow triggers on pushes to `main` and on pull requests.
   This branch has no open PR, so hosted CI does not run on push. The local equivalent gate above
   was run instead; it is not hosted evidence.
5. PR #6 provenance and calibration checks in `verify_evidence.py` (`7dabdaa`, `d1d070f`) depend on
   PR #6-only infrastructure and were not ported.
