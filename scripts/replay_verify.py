#!/usr/bin/env python3
"""replay_verify.py — fail-closed replay check of committed counted game records.

`verify_evidence.py` proves that the committed bytes are the ones the
preregistered plan registered (identity hashes, merged digest, record shape,
counted totals, opening/colour schedule). It cannot prove that the recorded
`moves` are a legal chess game, because nothing in plain Python validates
legal move sequences — that needs a real rules oracle.

This module supplies that oracle with the dependency the repository already
pins everywhere else (`chess==1.11.2`). It replays each **counted** record on
a fresh `chess.Board` and fails closed when:

  * a recorded move is not legal in the position it is played from,
  * a counted record carries no moves,
  * the final board does not match the record's recorded `fen`,
  * the record's `move_count` disagrees with the replayed move count,
  * the recorded `result` is not the outcome the replay actually proves,
  * a record that claims to be a decided/terminal game is not terminal on the
    replayed board, and
  * a **clock-forfeit** record (`reason == "flag"`, a registered normal game
    result: "flag-on-time => loss") does not carry a clock that proves the
    claim, or its `result` does not award the game to the side that did NOT
    flag, or the position is in fact already decided by the rules (in which
    case the harness would have ended the game before the clock was consulted), and
  * a counted record's `reason` is not a registered ending reason, or a
    rules-decided record's `reason` disagrees with how the replay actually
    ended (e.g. a record claiming checkmate that the rules terminated as a
    threefold repetition), and
  * an uncounted attempt that had no engine error carries a scored result —
    `counted` decides what enters a score, so it may not be used to hide a
    scored game.

Why the clock checks are strict: `scripts/match.py` flags a side only when
its clock is at or below zero (the pre-move check `left_ms <= 0` and the
post-move `charge()` both record the post-charge value), so a caught flag
ALWAYS records a non-positive remainder for the flagged side and a strictly
positive one for the winner; the game-over check at the top of the harness
loop uses claimable draws, so a flag position can never be rules-terminal or
claimable either. Every one of these properties is verified against all
committed counted evidence (2076 flag games) by the regression suite.

Why this matters: without it a corrupted, truncated, hand-edited or
mis-paired `games.jsonl` could still hash-verify (it hashes against its own
recorded `merged_sha256`) and feed the absolute-rating estimator. The
estimator only looks at `result`, so a single flipped `result` token on an
otherwise untouched file changes the rating and nothing would notice.

The check is pure: it reads records, never writes evidence, and returns a
report. `verify_evidence.py` calls it for every (batch, anchor) and control
directory; `--no-replay` exists only so the pre-existing identity-only
behaviour can be reproduced in a regression test, and the hosted gate never
passes it.

The `chess` import is deliberate and hard: a missing oracle must abort the
gate, never silently downgrade it to "identity hashes only".
"""
from __future__ import annotations

import json
import math

try:  # pragma: no cover - exercised by the fail-closed import test
    import chess
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "replay_verify: python-chess is required for the fail-closed replay check "
        "(pip install chess==1.11.2); refusing to verify evidence without a rules oracle"
    ) from exc


TERMINAL_RESULTS = ("1-0", "0-1", "1/2-1/2")


def _finite_number(value: object, where: str, what: str) -> float:
    """Return `value` as a finite float, or raise [`ReplayError`].

    JSON parsing accepts `NaN`/`Infinity`, and they defeat every comparison
    downstream (`abs(nan - x) > tol` is always False), so a non-finite clock
    reading would pass each clock check. Reject bool (an `int` subclass), other
    non-numbers, and non-finite numerics here — fail closed.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReplayError(f"{where}: {what} is not a number: {value!r}")
    # `math.isfinite` raises OverflowError on integers beyond the float range
    # (e.g. 10**400); map that onto the same fail-closed error (review
    # 2026-12-05) instead of letting it escape as an uncaught exception.
    try:
        number = float(value)
    except OverflowError as exc:
        raise ReplayError(f"{where}: {what} is not finite: {value!r}") from exc
    if not math.isfinite(number):
        raise ReplayError(f"{where}: {what} is not finite: {value!r}")
    return number
# Registered non-rules terminations. `scripts/match.py` ends a game on a flag
# fall and records `reason: "flag"` with the winner being the side that did not
# run out of time; the resulting position is by construction NOT rules-terminal,
# so the rules oracle can never prove that result. 2076 of the 4275 counted
# games in the committed campaign evidence end this way, so rejecting them
# would reject half the registered sample — the honest check is to verify the
# clock claim itself, which is done below.
CLOCK_REASONS = ("flag",)

# Endings the rules oracle can prove from the move list alone, and the
# replayed-termination names each registered `reason` may map to. Tolerances:
# a fifty-move claim recorded where the (automatic) seventy-five-move rule
# also holds, and a threefold claim where the fivefold rule also holds, still
# end in the same recorded draw — the harness adjudicates claimable draws
# before the automatic rules can accumulate. Any other mismatch is corruption.
RULE_DECIDED_REASONS = {
    "checkmate",
    "stalemate",
    "fifty_moves",
    "threefold_repetition",
    "insufficient_material",
}
REASON_TERMINATIONS = {
    "checkmate": {"CHECKMATE"},
    "stalemate": {"STALEMATE"},
    "fifty_moves": {"FIFTY_MOVES", "SEVENTYFIVE_MOVES"},
    "threefold_repetition": {"THREEFOLD_REPETITION", "FIVEFOLD_REPETITION"},
    "insufficient_material": {"INSUFFICIENT_MATERIAL"},
}
COUNTED_REASONS = set(RULE_DECIDED_REASONS) | set(CLOCK_REASONS)


class ReplayError(Exception):
    """A counted game record failed replay verification."""


def _loads(line: str, label: str, ln: int) -> dict:
    try:
        return json.loads(line)
    except ValueError as e:  # pragma: no cover - verify_evidence checks this first
        raise ReplayError(f"{label}:{ln}: unparseable game record: {e}") from e


def replay_game(record: dict, label: str, ln: int,
                book_moves: list[str] | None = None) -> dict:
    """Replay one counted record; raise [`ReplayError`] on any inconsistency.

    `book_moves`, when given, is the registered opening line (UCI) the game is
    filed under; the record's moves must start with it. That is the only check
    that catches a game moved between schedule slots and relabelled: the moves
    stay legal and the result stays provable, only the opening it was actually
    played from is wrong.
    """
    where = f"{label}:{ln} (schedule_index {record.get('schedule_index')})"
    moves = record.get("moves")
    if not isinstance(moves, list) or not moves:
        raise ReplayError(f"{where}: counted record carries no moves")
    if book_moves is not None and moves[: len(book_moves)] != book_moves:
        raise ReplayError(
            f"{where}: moves do not start with the registered book line for "
            f"{record.get('opening')!r}: expected prefix {book_moves}, "
            f"got {moves[: len(book_moves)]}"
        )
    board = chess.Board()
    for ply, uci in enumerate(moves):
        if not isinstance(uci, str):
            raise ReplayError(f"{where}: move {ply} is not a string: {uci!r}")
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as e:
            raise ReplayError(f"{where}: move {ply} {uci!r} is not UCI: {e}") from e
        # The harness ends a game the moment the rules end it (match.py checks
        # `is_game_over(claim_draw=True)` before every move, so 75-move/fivefold
        # automatic ends and claimable threefold/50-move all terminate before a
        # further move is requested — INCLUDING book moves: match.py's
        # `apply_opening`/`load_openings` refuse a book line that continues past
        # a rules-terminal ply, review 2026-12-05). A record with moves past
        # that point can be
        # produced by NO honest run: reject them here rather than relying on
        # illegality alone (moves past an automatic end can still be legal and
        # would replay to a fabricated continuation).
        if board.is_game_over(claim_draw=True):
            raise ReplayError(
                f"{where}: move {ply} {uci!r} continues a game the rules already "
                f"ended at {board.fen()}"
            )
        if move not in board.legal_moves:
            raise ReplayError(f"{where}: move {ply} {uci!r} is illegal in {board.fen()}")
        board.push(move)

    if record.get("move_count") is not None and record["move_count"] != len(moves):
        raise ReplayError(
            f"{where}: move_count {record['move_count']} != replayed {len(moves)}"
        )

    recorded_fen = record.get("fen")
    if not isinstance(recorded_fen, str) or board.fen() != recorded_fen:
        raise ReplayError(
            f"{where}: final position {board.fen()} != recorded fen {recorded_fen!r}"
        )

    result = record.get("result")
    if result not in TERMINAL_RESULTS:
        raise ReplayError(f"{where}: counted result {result!r} is not an adjudicated result")

    # Contradictions the registered runner can never produce on a counted
    # record: `scripts/match.py` records engine failures uncounted (they are
    # replayed, never scored) and only move-cap records carry
    # `adjudicated: False` alongside `result: "*"`.
    if record.get("engine_error"):
        raise ReplayError(f"{where}: counted record carries engine_error markers")
    if record.get("error_side") is not None:
        raise ReplayError(f"{where}: counted record carries error_side {record['error_side']!r}")
    if record.get("adjudicated") is False:
        raise ReplayError(f"{where}: counted record is marked adjudicated=False")

    reason = record.get("reason")
    if reason not in COUNTED_REASONS:
        raise ReplayError(
            f"{where}: counted reason {reason!r} is not a registered ending "
            f"reason (registered: {sorted(COUNTED_REASONS)})"
        )
    if reason in CLOCK_REASONS:
        return _verify_clock_result(record, board, where, result)

    outcome = board.outcome(claim_draw=True)
    if outcome is None:
        # A counted (adjudicated) game must end in a position where the rules
        # actually prove a result. `board.outcome` covers checkmate, stalemate,
        # the seventy-five-move rule, insufficient material, fivefold repetition
        # and (with claim_draw) the claimable fifty-move / threefold rules.
        raise ReplayError(
            f"{where}: recorded result {result} but the replayed position is not a terminal "
            f"or claimable draw/win ({board.fen()})"
        )
    replayed = outcome.result()
    if replayed != result:
        raise ReplayError(
            f"{where}: recorded result {result} but replay proves {replayed} ({outcome.termination.name})"
        )
    if outcome.termination.name not in REASON_TERMINATIONS[reason]:
        raise ReplayError(
            f"{where}: reason {reason!r} but the replay ended by "
            f"{outcome.termination.name}"
        )
    return {"plies": len(moves), "termination": outcome.termination.name}


def _verify_clock_result(record: dict, board, where: str, result: str) -> dict:
    """Verify a registered clock-forfeit result against the recorded clock.

    The flagged side is derived from the REPLAY (the harness flags the side to
    move, so `board.turn` at the final position is the side whose flag fell),
    which cross-checks the clock claim against the rules oracle instead of
    trusting the record's own accounting. The clock claim must then match the
    exactly what `scripts/match.py` can produce: the flagged side at or below
    zero, the winner strictly positive, nothing else.
    """
    if board.outcome(claim_draw=True) is not None:
        raise ReplayError(
            f"{where}: record claims a clock forfeit but the replayed position is already "
            f"decided by the rules ({board.fen()}); the harness ends such games before "
            f"consulting the clock")
    clock = record.get("clock_ms_at_end")
    if not isinstance(clock, dict) or set(clock) != {"w", "b"}:
        raise ReplayError(
            f"{where}: clock-forfeit record carries no usable clock_ms_at_end: {clock!r}")
    values = {}
    for side in ("w", "b"):
        values[side] = _finite_number(
            clock[side], where, f"clock_ms_at_end[{side!r}]")
    flagged = "w" if board.turn == chess.WHITE else "b"
    winner = "b" if flagged == "w" else "w"
    if values[flagged] > 0 or values[winner] <= 0:
        raise ReplayError(
            f"{where}: clock claim contradicts the harness semantics — the flagged "
            f"side ({flagged}) must record a remainder at or below zero and the "
            f"winner ({winner}) strictly positive, got w={values['w']!r} b={values['b']!r}")
    expected = "1-0" if winner == "w" else "0-1"
    if result != expected:
        raise ReplayError(
            f"{where}: clock forfeit of side {flagged} means {expected}, but the record says "
            f"{result}")
    return {"plies": len(board.move_stack),
            "termination": f"CLOCK_FORFEIT_{flagged.upper()}"}


def verify_evidence_file(games_path: str, label: str,
                         openings_book: dict[str, list[str]] | None = None) -> dict:
    """Replay every counted record in one evidence file (fail closed).

    `openings_book`, when given, maps registered opening labels to their book
    lines (UCI); every counted record must carry one of those labels and its
    moves must start with that line.
    """
    checked = 0
    anomalies: list[str] = []
    terminations: dict[str, int] = {}
    openings: dict[str, int] = {}
    with open(games_path, encoding="utf-8") as handle:
        for ln, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            record = _loads(line, label, ln)
            if "counted" in record and type(record["counted"]) is not bool:
                # `counted` decides what enters a score: a non-boolean value
                # (e.g. 1/0/null from a different serialiser or tampering) must
                # fail verification, never silently classify the game.
                raise ReplayError(
                    f"{label}:{ln}: counted field is not a boolean: "
                    f"{record['counted']!r}"
                )
            if record.get("counted") is not True:
                # `counted` is the ONE field the estimator and the gate trust to
                # decide what enters a score, so it is also the cheapest thing to
                # tamper with: flip it on the game that moved the number and the
                # game silently leaves every check. The registered harness only
                # leaves an attempt uncounted in two shapes: unscored ('*' /
                # `move_cap_unadjudicated`), or scored-but-forfeited after an
                # engine error (`err_result`, which sets `engine_error: true`).
                # An uncounted attempt without an engine error that carries a
                # scored result is neither, so it fails closed.
                if not record.get("engine_error"):
                    result = record.get("result")
                    if result in TERMINAL_RESULTS:
                        raise ReplayError(
                            f"{label}:{ln}: uncounted non-error attempt carries the scored result "
                            f"{result!r}; the registered harness leaves an attempt uncounted "
                            f"only when it is unscored '*' or forfeited on an engine error"
                        )
                continue
            book_moves = None
            if openings_book is not None:
                opening = record.get("opening")
                if opening not in openings_book:
                    raise ReplayError(
                        f"{label}:{ln}: counted record carries unregistered opening "
                        f"label {opening!r}"
                    )
                book_moves = openings_book[opening]
            info = replay_game(record, label, ln, book_moves=book_moves)
            checked += 1
            terminations[info["termination"]] = terminations.get(info["termination"], 0) + 1
            if info.get("flag_anomaly"):
                anomalies.append(f"{info['flag_anomaly']} at schedule_index "
                                 f"{record.get('schedule_index')}")
            opening = record.get("opening")
            openings[opening] = openings.get(opening, 0) + 1
    if checked == 0:
        raise ReplayError(f"{label}: no counted game records to replay")
    return {
        "counted_replayed": checked,
        "terminations": dict(sorted(terminations.items())),
        "openings": len(openings),
        "flag_remainder_anomalies": anomalies,
    }
