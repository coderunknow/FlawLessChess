# Review-thread disposition — PR #6 (2026-12-01 post-`2d46f93` audit)

Scope: every inline review thread on PR #6 was read back from the API
(`GET /pulls/6/comments`, 103 comments: 51 top-level, 62 bot, 41 author) and
checked against the code at `2d46f93` and at the replay-audit head. Each
finding is classified exactly once.

Classification key:

* **FIXED-EARLIER** — the finding was valid when raised and the current code
  already resolves it; the commit that did so is named.
* **NOT-A-DEFECT** — the finding does not describe the current code (already
  fixed at the time it was posted, or the described behaviour is correct).
* **CONFIRMED + FIXED NOW** — a real defect in the current head, fixed in this
  round with a regression test.
* **CONFIRMED + OPEN** — a real defect that cannot be closed inside this
  repository/branch (external blocker named).

The list below covers the 19 threads that had **no author reply** at the time
of this audit, i.e. the only threads whose disposition could not already be
read from the conversation. The 32 threads that did carry an author reply are
recorded in `STATUS.md` / `MERGE_READINESS.md` (`67bee13`, `25d7d66`, `97c8a81`)
and were re-verified in the same pass.

## The 19 unreplied threads

| # | id | file | finding | classification | evidence at this head |
|---|---|---|---|---|---|
| 1 | 4689185539 | `.github/workflows/relative-benchmark.yml` | dispatch seed interpolated into shell source (template injection) | NOT-A-DEFECT | `INPUT_SEED` is passed through step `env:` and consumed as `"$INPUT_SEED"`; the literal seed is never interpolated into a `run:` body (resolve step, lines 104-124) |
| 2 | 4689185569 | `relative-benchmark.yml` | `SEED_BASE` missing in the publishing step | FIXED-EARLIER | `SEED_BASE: ${{ needs.request.outputs.seed }}` present on the publish step; confirmed live by the published title `seeds 20261201..20261203` (AGENTS_LOG addendum) |
| 3 | 4689185577 | `AGENTS_LOG.md` | extended-run entry lacks candidate SHA / run + artifact ids | FIXED-EARLIER | append-only addendum records candidate `13f8162`, workflow run `45546563480`, four artifact ids and the seeds |
| 4 | 4689185592 | `docs/ABLATIONS.md` | batch manifest must record effective `FLAWLESS_ABLATE` | FIXED-EARLIER | `scripts/match.py` writes `flawless_ablate` (unset case `""`) into the pre-game manifest |
| 5 | 4689185620 | `scripts/diagnose_weaknesses.py` | `opp_eval` sign ignores the opponent's colour | NOT-A-DEFECT | `opp_eval` no longer exists; the opponent is `opponent_best_move(board)`, which is board-turn-relative and needs no manual sign |
| 6 | 4689185630 | `diagnose_weaknesses.py` | read loops spin forever at EOF | FIXED-EARLIER | both loops raise `EngineError("... closed stdout ...")` on `""` |
| 7 | 4689185635 | `diagnose_weaknesses.py` | engine left running after `quit` timeout | FIXED-EARLIER | `except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)` in the `finally` |
| 8 | 4689185643 | `diagnose_weaknesses.py` | material loss measured across the engine's own move (always zero) | FIXED-EARLIER | reference material is read after the engine's move and compared after the opponent's reply |
| 9 | 4689185649 | `diagnose_weaknesses.py` | `best.uci()` on a `str` in the error handler | FIXED-EARLIER | handler raises `EngineFailure` with the raw UCI string; no `.uci()` call |
| 10 | 4689185655 | `diagnose_weaknesses.py` | promised losing-game PGNs are discarded | FIXED-EARLIER | `build_pgn(...)` is appended per loss and `losing-games.pgn` is written unconditionally |
| 11 | 4689185677 | `scripts/tactic_test.py` | `win_rook` fixture rejects the safe `d1d2` capture | NOT-A-DEFECT | `winning_captures` already accepts equal-value captures when the destination cannot be recaptured |
| 12 | 4689185685 | `tactic_test.py` | `uciok` wait spins at EOF | FIXED-EARLIER | `if not line: raise EngineError(...)` inside the init loop |
| 13 | 4689185696 | `tactic_test.py` | `quit` write raises `BrokenPipeError` after engine exit | FIXED-EARLIER | `quit` is inside `finally` guarded by `except (BrokenPipeError, ValueError, OSError)` |
| 14 | 4689185705 | `src/eval.rs` | outpost awarded although `b7b6` attacks `c5` | FIXED-EARLIER | `98e5cd9` added the two-rank push check; pinned by `b7_w`/`b7_m` and `no_b7_w` in `tests/correctness.rs` |
| 15 | 4690419666 | `docs/ABLATIONS.md` | summary differences presented as measured contributions | FIXED-EARLIER | §"screening estimate, not a measured contribution" states the reproducibility limit and the evidence bar |
| 16 | 4690419678 | `diagnose_weaknesses.py` | unfinished game (`*`) counted as a loss | FIXED-EARLIER | `engine_lost` requires an explicit `1-0`/`0-1` against the engine; `unfinished` is recorded separately |
| 17 | 4690419687 | `diagnose_weaknesses.py` | stale `losing-games.pgn` survives a loss-free run | FIXED-EARLIER | the file is opened `"w"` on every run |
| 18 | 4690419692 | `scripts/relative_benchmark.py` | perfect score classified `INCONCLUSIVE` | FIXED-EARLIER | the positive branch tests `score_ci[0] > 0.5`, so a clean sweep is a positive signal |
| 19 | 4689185661 | `scripts/relative_benchmark.py` | rows without the candidate stay in the scorable set | FIXED-EARLIER | the `else:` branch records the error **and** `continue`s, so the CI covers exactly the point estimate's games |

## Confirmed defect fixed in this round

### EV-R1 — the gate accepted games that are not legal chess

`scripts/verify_evidence.py` verified identity hashes, the manifest digest,
record shape, counted totals and the opening/colour schedule, but nothing ever
replayed a move. The absolute-rating estimator reads only `result`, so a single
flipped result token on an otherwise untouched `games.jsonl` moved the gate
number while every check still passed. The merged digest could not catch it:
the digest is recomputed over the tampered bytes.

Severity: **P0 evidence integrity** — this is the one path by which invalid
data could silently become a positive absolute-rating claim.

Fix: `scripts/replay_verify.py` replays every counted record on a fresh
`python-chess` board and fails closed on an illegal move, a non-UCI token, an
empty move list, a final position that differs from the recorded `fen`, a
`move_count` disagreement, a non-adjudicated result, a non-terminal replayed
position, or a recorded result the rules do not prove. A missing rules oracle
aborts the gate (hard import) so the audit can never silently degrade to
identity-only. Wired into `verify_evidence.verify_merged_evidence`/
`verify_all` with `replay=True` default, which is the path `rating-gate.yml`
calls.

Regression coverage: `scripts/test_replay_verify.py` (14 checks) plus the new
tampered-result case in `scripts/test_rating_estimator.py`
(`test_verify_evidence_fail_closed`) that proves a recomputed-digest tampered
result fails closed under replay while identity-only mode accepts it.

Audit result on the committed evidence: **7,319 counted records over 47
evidence files replay legally, 0 mismatches** — including all 2,076 reviewed as
registered clock forfeits, which are now verified against the harness's own
flag semantics (flagged side remainder `<= 0`, winner `> 0`, flagged side
derived from the replay, position not already rules-decided). The 8 canonical
(batch, anchor) sets each verify at exactly 240 counted games with end-to-end
provenance, and both null controls verify.

One intermediate version of this check used a 100 ms tolerance for a flagged
side's remainder. That was unjustified — `match.py` flags only at or below
zero — and the committed evidence confirmed it (0 positive remainders in 2,076
flag games). The tolerance was removed rather than kept "just in case".

## Confirmed items, not closable in this repository

### EV-R2 — the §8.3 gate is one canonical anchor short

Not a defect: the registered gate rule is met by the collected evidence and
the only unmet eligibility condition is missing execution. See
`docs/GATE_EVIDENCE_STATE_2026-12-01.md` for the exact slot-level state.
Reproducing the gate locally at this head gives the same verdict as the hosted
check (`verify_evidence: FAIL — batch-A/akimbo-0.1.1: missing .../games.jsonl`),
which is the registered incomplete-evidence state.
