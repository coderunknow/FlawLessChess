# Audit finding: PGN text numbering ignored FEN start fields

**Found:** 2026-12-15 UTC during the fresh audit of PR #33.
**Status:** Product fix is in source commit `811e8465700a05c6063d60331162257025f066a1`. The exact-head gate on `e5445c2` exposed a FEN-fuzz oracle mismatch (not a product defect); after correction, the gate on `1b7bbd5` passed `FAILS=0`. Hosted Windows CI then exposed a wall-time assertion in an unrelated ponder-node regression; the test now checks actual node-count growth and passed three focused release runs. A fresh 80-step exact-head gate on `6f86a1393267ad0573f256a134c49d77766ee039` completed cleanly with `FAILS=0`.

The subsequent workflow audit found and fixed an undeclared relative-benchmark job output, with focused regressions and actionlint passing. A post-fix full gate and hosted checks/review for this local patch remain pending; the recorded V1 rating gate is NOT PASSED while confirmatory evidence is missing.

## Requirement and feature coverage

The existing PR scope was independently checked against the requirement for at least two integrated, tested, documented features:

| Feature | Acceptance criteria | Integration and regression evidence | Documentation |
|---|---|---|---|
| UCI opening-book and clock compatibility | Advertise standard `OwnBook` while retaining `Book` as an alias; default remains enabled. `Move Overhead` is bounded to 0–5000 ms, subtracts only from the engine's clock, leaves explicit `movetime` unchanged, and is snapshotted for `ponderhit`. | `tests/book_uci.rs`, `tests/uci_compat.rs`, and UCI unit tests in `src/uci.rs` cover advertisement, toggling, malformed/out-of-range values, side selection, saturation, movetime identity, and ponder snapshot. | `README.md` UCI option section; `CHANGELOG.md`; UCI module/API comments. |
| PGN import and export | Parse and legally replay main lines; preserve FEN starts; support text, JSONL, and reusable UCI `position` output; reject malformed SAN and oversized exported commands. | `scripts/test_pgn_reader.py` exercises CLI integration, python-chess expected positions, malformed input, JSON validity, UCI replay, and line-limit boundaries; `src/pgn.rs` unit tests cover parser and SAN edge cases. | `README.md` PGN section; `CHANGELOG.md`; `src/pgn.rs` scope/contract documentation. |

Both features predate this follow-up. This audit added a PGN text-numbering correction and one-based FEN boundary validation, rather than adding a third independent feature.

## Reproduction and cause

The text renderer in `cmd_pgn` numbered SAN tokens from their zero-based index (`j / 2 + 1`). That silently assumed every game starts with White to move on fullmove 1, even though PGN replay already accepts a custom `FEN` header and starts from its side/fullmove fields.

With this FEN and legal one-move main line:

```text
[FEN "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 42"]

42... O-O *
```

the pre-fix CLI returned success and printed `moves: 1. O-O`. A corresponding White-to-move FEN at fullmove 42 also printed move 1. The defect was presentation-only: SAN replay and the final position were correct.

## Fix and acceptance criteria

- Text output derives the initial side and fullmove number from the game's FEN (or the standard start position when absent).
- A Black-to-move first ply prints `N...`; a White-to-move ply prints `N.`; subsequent numbering advances after Black's move and preserves the existing compact notation for Black replies.
- Existing legal replay, result/header output, and error handling remain intact.
- A FEN fullmove number of zero is rejected; FEN fullmove numbering is one-based.

The renderer now follows `Position.side` and `Position.fullmove`; Black increments the display counter with saturation, matching the engine's move application behavior at `u32::MAX`. `pgn::start_position` centralizes parsing of a PGN's initial position. FEN parsing now rejects zero explicitly.

## Regression coverage and validation so far

- `scripts/test_pgn_reader.py` covers a Black-to-move FEN at move 42 through `42... O-O 43. Ke2 Rf7`, a White-to-move FEN at move 42, and rejection of a PGN FEN with fullmove zero. `python-chess` independently constructs the expected final positions for the legal lines.
- `src/position.rs` unit test pins zero rejection and acceptance of fullmove 1.
- Targeted Rust tests passed: PGN unit tests (18 passed) and the zero-fullmove test (1 passed). `cargo fmt --all -- --check` passed.
- `cargo build --release --locked` and the complete `scripts/test_pgn_reader.py` suite passed after the numbering fix (0 failures). An earlier run before the implementation reproduced both 42-to-1 numbering failures; a first malformed test fixture was corrected before the passing run.
- No engine-search or move-generation code changed, so a performance benchmark is not relevant to this CLI-only formatting/parser fix. No engine-strength claim is implied.

The exact-head consolidated gate, full repository audit, PR review, and hosted checks must be rerun after all edits; the results above are focused evidence only.

## Exact-head gate follow-up (2026-12-15 UTC)

- `scripts/final_gate.sh` ran on `e5445c2c76e978ce4524d9ad2b4a9de46e7902b3` (tree
  `3b4bcd43bab2d5352525a85ab34d8d1a48bb702f`), clean at start/end. It returned `FAILS=1` solely
  because `scripts/fuzz_fen_extremes.py` counted a python-chess-accepted fullmove-zero FEN as a valid
  engine comparison position. The engine's `fen: fullmove number must be at least 1` refusal is the
  intended one-based FEN contract and is explicitly covered above; no product failure was found.
- Corrected `oracle_valid` to exclude fullmove values below 1 from its valid-position set while still
  exercising those FENs against the engine. This is a test-oracle correction only; its targeted
  rerun passed (400 cases, zero failures).

## Exact-head gate and hosted check follow-up (2026-12-15 UTC)

- The consolidated gate on commit `1b7bbd5b9c0a4201c6d93242cd5f1777664ab2eb`, tree
  `34b6a53fe320eadab9e85b72c06f6aac9e496dda`, completed cleanly at start/end with `FAILS=0`.
  Release artifact SHA-256: `8a5ba8df839278f7df78f61bf4225f9a6342d92ebda81de9181d2a7f23339c57`.
- Hosted checks on that commit passed Ubuntu, MSRV 1.80, Windows x64 artifact, CCRL fetch, and the
  anchor build/calibration/Deliberate-verify jobs. `windows-latest` failed in
  `ponder_node_cap_counts_from_ponderhit_when_pondering_passed_it`: a 50 ms elapsed-time assertion
  observed 284.1 µs after `ponderhit` despite a pre-hit report of 143,184 nodes. Because the test did
  not inspect final node count, the failure was not enough to diagnose engine cap handling.
- The manual CodeRabbit review on `997805d` (inline comment `4926943805`) correctly found that the
  first node-count replacement compared the final count to a stale progress sample, not the actual
  hit-time count, and could false-pass if ponder advanced by CAP before the command was processed.
  The finding was verified and the assertion was not accepted as a cap-rebase proof.
- Corrected the test design: the process-level regression covers continued ponder/held-bestmove
  behavior after the initial node allowance; `search::node_cap_tests::ponder_node_cap_rebases_from_known_hit_count`
  checks exactly CAP additional nodes from a deterministic hit-time count; and
  `uci::tests::ponderhit_requests_node_cap_rebase` verifies the UCI handoff flag. `cargo fmt --all
  -- --check` and all three focused release tests passed. The patch is test-only; no search behavior
  changed. The finding was replied to and its review thread was resolved. Hosted run `49507910105`
  on `a7182a9` subsequently failed its Python step on Ubuntu and Windows because the generated
  `STATUS.md` quick-run attribution still named `811e846`, even though the added `#[cfg(test)]` modules
  made `a7182a9` the last `src/` change. `scripts/refresh_run_table.py --write` refreshed only that
  attribution; `scripts/test_run_table.py` now passes all 135 checks. The exact gate run on `a7182a9`
  was stopped before completion, and fresh exact-head validation, hosted checks, and review on the
  post-refresh commit remained pending at that point.

## Exact-head gate and workflow-output follow-up (2026-12-14 UTC)

- `scripts/final_gate.sh` completed on `6f86a1393267ad0573f256a134c49d77766ee039` (tree
  `4d6ea751c996be6463333fe5f58827e0e4211db3`), clean at start and end, with 80 steps and
  `FAILS=0`. The release binary SHA-256 was
  `c8fc1d2db5b42d50c0135f66db6fe6f4a67958e2e946c3f856d6d3d467b9f65b`. After unshallowing the
  clone, the run-table suite passed all 135 checks.
- The fresh workflow audit confirmed `.github/workflows/relative-benchmark.yml` consumed
  `needs.request.outputs.modules` in the extended job while `jobs.request.outputs` did not declare
  `modules`. The resolver already emits `steps.resolve.outputs.modules`; the workflow now promotes
  that value to the request job output.
- Added `test_relative_benchmark_exports_resolved_modules_to_extended_job` in
  `scripts/test_workflow_injection.py` to pin both the job-output forwarding and extended-job
  consumer. Post-fix local validation passed: workflow injection (397 checks), benchmark request
  resolver (80 checks), relative benchmark (198 checks), actionlint with ShellCheck and pyflakes on
  `.github/workflows/*.yml`, pyflakes on the modified regression file, and `git diff --check`.
- Rechecked older CodeRabbit comments against the current source: `4f91ea6` added the PGN
  position-command byte bound and corrected UCI child-exit status assertions; the two-coordinate
  SAN fixture already exists as `san_disambiguation_uses_both_file_and_rank_when_both_are_needed`;
  the ponder node-cap test was made deterministic in `a7182a9`. No duplicate SAN fixture was added.
  The hosted CodeRabbit check is green on the remote pre-fix head, not on this local patch.
- The 80-step gate above predates the workflow patch. A full post-fix gate and hosted checks/review
  on the updated patch are still pending. The V1 rating gate remains NOT PASSED; Batch A shard 5 and
  Batch B confirmatory evidence are still recorded as missing, so prospective power remains blocked.
