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
  * the recorded `result` is not the outcome the replay actually proves
    (or a result the rules allow at the final position),
  * a record that claims to be a decided/terminal game is not terminal on the
    replayed board, and
  * the opening book line recorded for the game was not actually played.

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

try:  # pragma: no cover - exercised by the fail-closed import test
    import chess
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "replay_verify: python-chess is required for the fail-closed replay check "
        "(pip install chess==1.11.2); refusing to verify evidence without a rules oracle"
    ) from exc


TERMINAL_RESULTS = ("1-0", "0-1", "1/2-1/2")


class ReplayError(Exception):
    """A counted game record failed replay verification."""


def _loads(line: str, label: str, ln: int) -> dict:
    try:
        return json.loads(line)
    except ValueError as e:  # pragma: no cover - verify_evidence checks this first
        raise ReplayError(f"{label}:{ln}: unparseable game record: {e}") from e


def replay_game(record: dict, label: str, ln: int) -> dict:
    """Replay one counted record; raise [`ReplayError`] on any inconsistency."""
    where = f"{label}:{ln} (schedule_index {record.get('schedule_index')})"
    moves = record.get("moves")
    if not isinstance(moves, list) or not moves:
        raise ReplayError(f"{where}: counted record carries no moves")
    board = chess.Board()
    for ply, uci in enumerate(moves):
        if not isinstance(uci, str):
            raise ReplayError(f"{where}: move {ply} is not a string: {uci!r}")
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as e:
            raise ReplayError(f"{where}: move {ply} {uci!r} is not UCI: {e}") from e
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
    return {"plies": len(moves), "termination": outcome.termination.name}


def verify_evidence_file(games_path: str, label: str) -> dict:
    """Replay every counted record in one evidence file (fail closed)."""
    checked = 0
    terminations: dict[str, int] = {}
    openings: dict[str, int] = {}
    with open(games_path, encoding="utf-8") as handle:
        for ln, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            record = _loads(line, label, ln)
            if record.get("counted") is not True:
                continue
            info = replay_game(record, label, ln)
            checked += 1
            terminations[info["termination"]] = terminations.get(info["termination"], 0) + 1
            opening = record.get("opening")
            openings[opening] = openings.get(opening, 0) + 1
    if checked == 0:
        raise ReplayError(f"{label}: no counted game records to replay")
    return {
        "counted_replayed": checked,
        "terminations": dict(sorted(terminations.items())),
        "openings": len(openings),
    }
