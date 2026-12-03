#!/usr/bin/env python3
"""Paired A/B match between two UCI engine binaries (development tool, not evidence).

Purpose: a fast, fixed-node head-to-head used while developing the engine. Results are
written to a scratch directory and are NOT registered evidence (no artifact hashing, no
schedule identity). Use scripts/match.py for registered, rating-grade batches.

Design:
  * Each opening is played twice, colours reversed (paired), so colour and opening bias
    cancel at the pair level.
  * Limits are fixed NODES per move by default (deterministic, machine-independent).
  * The statistic is computed over opening PAIRS, so the standard error reflects the
    correlation between the two games of one opening (no inflated confidence).
  * Rules come from python-chess. Mates, stalemates and automatic draws are scored by the
    rules; a move-cap draw is recorded as such.
  * Engine protocol errors (no bestmove, illegal move, exit) forfeit the game and are
    recorded, so a crashing candidate cannot pass silently.

Usage:
  python3 scripts/ab_match.py --a ./candidate --b ./baseline \
      --openings benches/openings-20.txt --nodes 30000 --out /tmp/ab/run1
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import chess

MOVE_CAP_PLIES = 300


class EngineError(RuntimeError):
    pass


class Uci:
    """A single UCI engine process. Waits for every reply it depends on."""

    def __init__(self, exe: str, timeout: float = 60.0) -> None:
        self.timeout = timeout
        self.p = subprocess.Popen(
            [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1,
        )
        self._send("uci")
        self._wait_for(lambda s: s == "uciok")
        self._send("isready")
        self._wait_for(lambda s: s == "readyok")

    def _send(self, line: str) -> None:
        if self.p.poll() is not None or self.p.stdin is None:
            raise EngineError("engine exited")
        self.p.stdin.write(line + "\n")
        self.p.stdin.flush()

    def _readline(self) -> str:
        assert self.p.stdout is not None
        line = self.p.stdout.readline()
        if line == "":
            raise EngineError("engine closed stdout")
        return line.strip()

    def _wait_for(self, pred) -> str:
        # The engine replies in order; a wall-clock guard turns a hang into a forfeit.
        start = time.monotonic()
        while True:
            if time.monotonic() - start > self.timeout:
                raise EngineError("timeout waiting for reply")
            line = self._readline()
            if pred(line):
                return line

    def bestmove(self, moves: list[str], nodes: int) -> str:
        self._send("position startpos" + (" moves " + " ".join(moves) if moves else ""))
        self._send(f"go nodes {nodes}")
        line = self._wait_for(lambda s: s.startswith("bestmove"))
        parts = line.split()
        if len(parts) < 2:
            raise EngineError(f"malformed bestmove line: {line!r}")
        return parts[1]

    def close(self) -> None:
        try:
            self._send("quit")
            self.p.wait(timeout=5)
        except Exception:  # noqa: BLE001 - best-effort shutdown of a scratch process
            self.p.kill()


def load_openings(path: str) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            name, _, moves = line.partition("|")
            out.append((name.strip(), moves.split()))
    return out


def play_game(exe_white: str, exe_black: str, opening: list[str], nodes: int,
              plies_cap: int) -> dict:
    """Play one game. Returns result from White's point of view plus the move list."""
    board = chess.Board()
    for mv in opening:
        board.push_uci(mv)
    moves = list(opening)
    engines = {chess.WHITE: Uci(exe_white), chess.BLACK: Uci(exe_black)}
    reason = ""
    forfeit_by: bool | None = None
    try:
        while True:
            outcome = board.outcome(claim_draw=True)
            if outcome is not None:
                if outcome.winner is None:
                    result, reason = "1/2-1/2", outcome.termination.name.lower()
                else:
                    result = "1-0" if outcome.winner == chess.WHITE else "0-1"
                    reason = outcome.termination.name.lower()
                break
            if len(moves) >= plies_cap:
                result, reason = "1/2-1/2", "move_cap"
                break
            side = board.turn
            try:
                mv_text = engines[side].bestmove(moves, nodes)
                move = chess.Move.from_uci(mv_text)
                if move not in board.legal_moves:
                    raise EngineError(f"illegal move {mv_text}")
            except (EngineError, ValueError) as exc:
                forfeit_by = side
                result = "0-1" if side == chess.WHITE else "1-0"
                reason = f"engine_error:{exc}"
                break
            board.push(move)
            moves.append(mv_text)
    finally:
        for e in engines.values():
            e.close()
    return {"result": result, "reason": reason, "plies": len(moves),
            "moves": " ".join(moves), "forfeit_by_white": forfeit_by is chess.WHITE
            if forfeit_by is not None else None}


def score_for(result: str, a_is_white: bool) -> float:
    if result == "1/2-1/2":
        return 0.5
    white_won = result == "1-0"
    return 1.0 if white_won == a_is_white else 0.0


def elo_from_score(p: float) -> float:
    p = min(max(p, 1e-9), 1 - 1e-9)
    return -400.0 * math.log10(1.0 / p - 1.0)


def pair_statistics(pair_scores: list[float]) -> dict:
    """Summary over opening pairs. Each pair score is in [0, 2] (sum of two games)."""
    n = len(pair_scores)
    if n == 0:
        raise ValueError("no pairs")
    per_game = [x / 2.0 for x in pair_scores]
    mean = sum(per_game) / n
    if n > 1:
        var = sum((x - mean) ** 2 for x in per_game) / (n - 1)
    else:
        var = 0.0
    se = math.sqrt(var / n)
    lo, hi = mean - 1.96 * se, mean + 1.96 * se
    return {
        "pairs": n,
        "score": mean,
        "se_score": se,
        "elo": elo_from_score(mean),
        "elo_lo95": elo_from_score(lo),
        "elo_hi95": elo_from_score(hi),
    }


def run_match(exe_a: str, exe_b: str, openings: list[tuple[str, list[str]]], nodes: int,
              out_dir: str, workers: int, plies_cap: int) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    jobs = []
    for idx, (name, moves) in enumerate(openings):
        jobs.append((idx, name, moves, True))   # A is White
        jobs.append((idx, name, moves, False))  # A is Black

    def work(job):
        idx, name, moves, a_white = job
        if a_white:
            res = play_game(exe_a, exe_b, moves, nodes, plies_cap)
        else:
            res = play_game(exe_b, exe_a, moves, nodes, plies_cap)
        res.update({"opening_index": idx, "opening": name, "a_is_white": a_white,
                    "score_a": score_for(res["result"], a_white)})
        return res

    with ThreadPoolExecutor(max_workers=workers) as pool:
        games = list(pool.map(work, jobs))

    with open(os.path.join(out_dir, "games.jsonl"), "w", encoding="utf-8") as fh:
        for g in games:
            fh.write(json.dumps(g) + "\n")

    by_opening: dict[int, float] = {}
    for g in games:
        by_opening[g["opening_index"]] = by_opening.get(g["opening_index"], 0.0) + g["score_a"]
    pair_scores = [by_opening[i] for i in sorted(by_opening)]
    wins = sum(1 for g in games if g["score_a"] == 1.0)
    losses = sum(1 for g in games if g["score_a"] == 0.0)
    draws = len(games) - wins - losses
    summary = {
        "a": exe_a, "b": exe_b, "nodes": nodes, "games": len(games),
        "wins_a": wins, "draws": draws, "losses_a": losses,
        "forfeits": sum(1 for g in games if g["reason"].startswith("engine_error")),
        "stats": pair_statistics(pair_scores),
    }
    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True, help="candidate engine binary")
    ap.add_argument("--b", required=True, help="baseline engine binary")
    ap.add_argument("--openings", required=True)
    ap.add_argument("--nodes", type=int, default=30000)
    ap.add_argument("--max-openings", type=int, default=0, help="0 = all openings in the file")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--plies-cap", type=int, default=MOVE_CAP_PLIES)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    openings = load_openings(args.openings)
    if args.max_openings:
        openings = openings[: args.max_openings]
    s = run_match(args.a, args.b, openings, args.nodes, args.out, args.workers, args.plies_cap)
    st = s["stats"]
    print(json.dumps(s, indent=2))
    print(f"A vs B: +{s['wins_a']} ={s['draws']} -{s['losses_a']} over {s['games']} games; "
          f"score {100 * st['score']:.1f}%  Elo {st['elo']:+.1f} "
          f"[{st['elo_lo95']:+.1f}, {st['elo_hi95']:+.1f}] (95%, paired-opening SE)",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
