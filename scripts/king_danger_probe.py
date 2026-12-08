#!/usr/bin/env python3
"""Independent adjudication probe for the `king_danger` module.

Preregistration: PREREGISTRATION.md, "Candidate N — `king_danger` module"
(registered 2026-12-01 before any screening result; the probe predates that
entry's numbering as an independent-position adjudicator and is registered
under Candidate N's validation section). This
probe never touches the seven adjudicated trap fixtures, the bench positions or
any other existing probe position set: its positions are generated here, from
the two REGISTERED rating opening suites, by a seeded random legal walk with
python-chess as the only oracle.

What it measures, from the committed raw data it writes:

1. Activation statistics: how often the term is nonzero on independent
   positions and how large it gets.
2. Exact mirror symmetry of the whole evaluation with the module enabled over
   the independent set (eval(pos) + eval(mirror(pos)) == 0 in White's point of
   view).
3. Directional agreement with an independent referee (Stockfish 19 WASM via
   npm, single thread, fixed depth): does the term move the engine's White-POV
   evaluation TOWARD the referee's on the positions where it fires?

It is an evaluation-quality diagnostic, NOT a strength claim and not a strength
measurement. Screening happens only in the preregistered relative-benchmark
protocol.

Usage:
  python3 scripts/king_danger_probe.py <engine> [--out DIR] [--limit N]
      [--referee-js PATH] [--referee-depth D] [--seed S] [--skip-referee]
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUITES = [
    ROOT / "benches/rating-openings-batchA.txt",
    ROOT / "benches/rating-openings-batchB.txt",
]
MIN_PLY = 20
MAX_PLY = 45
POSITIONS_PER_OPENING = 2


def engine_eval_batch(engine: Path, fens: list[str], modules: str | None) -> list[int]:
    """White-POV `flawless eval` scores for each FEN, one process per call."""
    env = dict(os.environ)
    env.pop("FLAWLESS_ABLATE", None)
    if modules is None:
        env.pop("FLAWLESS_MODULES", None)
    else:
        env["FLAWLESS_MODULES"] = modules
    scores = []
    for fen in fens:
        proc = subprocess.run(
            [str(engine), "eval", fen],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=True,
        )
        value = None
        for line in proc.stdout.splitlines():
            if line.startswith("total"):
                value = int(line.split()[1])
        if value is None:
            raise RuntimeError(f"no total line for {fen!r}: {proc.stdout!r}")
        scores.append(value)
    return scores


def side_to_move_sign(fen_or_board) -> int:
    """White-POV normalization factor for a side-to-move score: +1 when White
    is to move, -1 when Black is to move.

    `flawless eval` reports from the side to move's point of view, so a score
    must be multiplied by this sign to become White's point of view. Shared by
    main() and the regression tests so the tests exercise production logic
    (review 2026-12-02).
    """
    import chess

    board = (fen_or_board if hasattr(fen_or_board, "turn")
             else chess.Board(fen_or_board))
    return 1 if board.turn == chess.WHITE else -1


def mirror_fen(fen: str) -> str:
    import chess

    return chess.Board(fen).mirror().fen()


def generate_positions(seed: int, limit: int) -> list[str]:
    """Seeded random legal walks from the registered rating opening suites."""
    import chess

    fens: list[str] = []
    openings: list[tuple[str, list[str]]] = []
    for suite in SUITES:
        for raw in suite.read_text(encoding="utf-8").splitlines():
            raw = raw.strip()
            if not raw or raw.startswith("#"):
                continue
            name, _, moves = raw.partition("|")
            openings.append((name.strip(), moves.split()))
    rng = random.Random(seed)
    per_opening = max(1, -(-limit // max(1, len(openings))))
    for name, uci_moves in openings:
        if len(fens) >= limit:
            break
        board = chess.Board()
        try:
            for mv in uci_moves:
                board.push_uci(mv)
        except ValueError:
            continue  # an opening line that no longer replays legally is skipped
        for k in range(per_opening):
            if len(fens) >= limit:
                break
            walk = board.copy()
            target = rng.randint(MIN_PLY, MAX_PLY)
            for _ in range(target - len(walk.move_stack)):
                legal = list(walk.legal_moves)
                if not legal:
                    break
                walk.push(rng.choice(legal))
            # Skip decided or near-dead positions: the term is about king fire.
            if walk.is_game_over() or walk.legal_moves.count() < 5:
                continue
            fens.append(walk.fen())
    print(f"generated {len(fens)} independent positions (seed {seed})")
    return fens


def referee_scores(fens: list[str], js_path: Path, depth: int, chunk: int = 32) -> list[int]:
    """White-POV Stockfish 19 WASM scores (single thread, fixed depth), batched.

    The referee runs as one node subprocess per chunk: all FENs are written to its
    stdin up front and it prints one ``RESULT {"score": cp}`` line per FEN, in
    order, after each fixed-depth search completes. A chunk that returns fewer
    results than it was given is a hard error — the probe fails closed rather
    than reporting a partial adjudication.
    """
    scores: list[int] = []
    for base in range(0, len(fens), chunk):
        window = fens[base : base + chunk]
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", Referee._driver_source(js_path, depth)],
            input="\n".join(window) + "\n",
            capture_output=True,
            text=True,
            timeout=1800,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"referee chunk at {base} failed (rc {proc.returncode}): {proc.stderr[-400:]}"
            )
        results = [ln for ln in proc.stdout.splitlines() if ln.startswith("RESULT ")]
        if len(results) != len(window):
            raise RuntimeError(
                f"referee chunk at {base} returned {len(results)} results for "
                f"{len(window)} fens: {proc.stderr[-400:]}"
            )
        for ln in results:
            scores.append(int(json.loads(ln[len("RESULT ") :])["score"]))
    return scores


class Referee:
    """Kept for the unit tests: the driver source is the referee's contract."""

    @staticmethod
    def _driver_source(js_path: Path, depth: int) -> str:
        # A tiny driver: reads FENs (one per stdin line), searches each at the
        # fixed depth, and prints ``RESULT {"score": cp}`` after every bestmove.
        return f"""
import initEngine from '{js_path}';
const e = initEngine('{js_path}');
let pending = null;
e.listener = (line) => {{
  const s = String(line);
  if (s.length === 0) return;
  if (s.startsWith('info') && s.includes(' score cp ')) {{
    const m = s.match(/ score cp (-?\\d+)/);
    if (m && s.includes(' pv ')) pending = parseInt(m[1], 10);
  }}
  if (s.startsWith('bestmove')) {{
    console.log('RESULT ' + JSON.stringify({{ score: pending }}));
    pending = null;
  }}
}};
e.processCommand('uci');
e.processCommand('setoption name Threads value 1');
e.processCommand('isready');
import readline from 'node:readline';
const rl = readline.createInterface({{ input: process.stdin }});
rl.on('line', (fen) => {{
  if (!fen.trim()) return;
  pending = null;
  e.processCommand('position fen ' + fen.trim());
  e.processCommand('go depth {depth}');
}});
"""


def referee_errors(fens, ref_white, default_stm, white_deltas):
    """Errors against the referee, both in White's point of view.

    `ref_white` is White-POV (the referee's convention). `default_stm` and the module deltas are
    side-to-move POV (`flawless eval`). Only the converted values may be compared.
    Returns (error without the module, error with the module).
    """
    import chess

    stm_to_white = [1 if chess.Board(fen).turn == chess.WHITE else -1 for fen in fens]
    default_white = [sg * off for sg, off in zip(stm_to_white, default_stm)]
    err_off = [sf - off for sf, off in zip(ref_white, default_white)]
    err_on = [sf - (off + d) for sf, off, d in zip(ref_white, default_white, white_deltas)]
    return err_off, err_on


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("engine", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "benches/diagnostics/king-danger-independent-2026-12-01")
    ap.add_argument("--limit", type=int, default=240)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--referee-js", type=Path,
                    default=Path("/tmp/node_modules/stockfish/bin/stockfish-19-single.js"))
    ap.add_argument("--referee-depth", type=int, default=12)
    ap.add_argument("--skip-referee", action="store_true",
                    help="measure activation + symmetry only (no referee)")
    args = ap.parse_args()

    engine = args.engine.resolve()
    if not engine.is_file():
        print(f"engine not found: {engine}", file=sys.stderr)
        return 2
    for suite in SUITES:
        if not suite.is_file():
            print(f"missing opening suite: {suite}", file=sys.stderr)
            return 2

    fens = generate_positions(args.seed, args.limit)
    if not fens:
        print("no positions generated", file=sys.stderr)
        return 1

    # Both arms carry the shipped default terms (king_attack) and differ ONLY in
    # king_danger: the control runs the default configuration, the treatment adds
    # king_danger on top. An explicit spec replaces the default set, so the
    # treatment names both terms (CodeRabbit review 2026-12-07 — the arms used to
    # differ in king_attack too once king_attack became a default term).
    default_scores = engine_eval_batch(engine, fens, modules=None)
    module_scores = engine_eval_batch(engine, fens, modules="king_attack,king_danger")
    deltas = [on - off for off, on in zip(default_scores, module_scores)]

    # White-POV normalized deltas: `flawless eval` is side-to-move POV.
    import chess

    white_deltas = []
    for fen, d in zip(fens, deltas):
        white_deltas.append(side_to_move_sign(fen) * d)

    nonzero = [(fen, d) for fen, d in zip(fens, white_deltas) if d != 0]
    magnitudes = sorted((abs(d) for _f, d in nonzero), reverse=True)

    # Mirror symmetry with the module enabled, over the whole independent set.
    mirror_fens = [mirror_fen(fen) for fen in fens]
    mirror_scores = engine_eval_batch(engine, mirror_fens, modules="king_attack,king_danger")
    asymmetric = []
    for i, (fen, mfen, mscore) in enumerate(zip(fens, mirror_fens, mirror_scores)):
        a = side_to_move_sign(fen) * module_scores[i] + side_to_move_sign(mfen) * mscore
        if a != 0:
            asymmetric.append((fen, a))

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {
        "schema": 1,
        "kind": "king_danger_independent_adjudication",
        "preregistration": 'PREREGISTRATION.md — Candidate N (`king_danger` module; registered 2026-12-01)',
        "engine": str(engine),
        "engine_sha256": __import__("hashlib").sha256(engine.read_bytes()).hexdigest(),
        "position_source": "random legal walks from benches/rating-openings-batch{A,B}.txt "
                           "(registered rating suites; NOT the trap fixtures, bench or probe sets)",
        "seed": args.seed,
        "positions": len(fens),
        "ply_window": [MIN_PLY, MAX_PLY],
        "activation": {
            "nonzero": len(nonzero),
            "max_abs_cp": magnitudes[0] if magnitudes else 0,
            "p95_abs_cp": magnitudes[max(0, len(magnitudes) // 20)] if magnitudes else 0,
            "nonzero_fens_sample": [f for f, _d in nonzero[:12]],
        },
        "mirror_asymmetric_positions": [f for f, _a in asymmetric],
    }

    if not args.skip_referee:
        if not args.referee_js.is_file():
            print(f"referee wasm not found: {args.referee_js} (npm i stockfish@19.0.1)", file=sys.stderr)
            return 2
        ref_scores = referee_scores(fens, args.referee_js.resolve(), args.referee_depth)
        # The referee reports White's point of view; `flawless eval` reports side-to-move. Compare
        # like with like: convert the engine's scores to White before taking the error (CodeRabbit
        # Major). Without this, every Black-to-move position contributed an error with the wrong sign.
        err_off, err_on = referee_errors(fens, ref_scores, default_scores, white_deltas)
        mean_abs = lambda xs: sum(abs(x) for x in xs) / max(1, len(xs))
        top = sorted(range(len(fens)), key=lambda i: -abs(white_deltas[i]))[:20]
        report["referee"] = {
            "kind": "stockfish-19-wasm-single-thread",
            "depth": args.referee_depth,
            "mean_abs_error_default_cp": round(mean_abs(err_off), 2),
            "mean_abs_error_with_module_cp": round(mean_abs(err_on), 2),
            "positions_where_module_fires": len(nonzero),
            "top20": [
                {
                    "fen": fens[i],
                    "delta_cp_white_pov": white_deltas[i],
                    "default_cp_stm": default_scores[i],
                    "module_cp_stm": module_scores[i],
                    "referee_cp_white": ref_scores[i],
                }
                for i in top
            ],
        }

    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (out / "positions.txt").write_text("\n".join(fens) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "referee" and k != "top20"}, indent=2))
    if "referee" in report:
        r = report["referee"]
        print(f"referee depth {r['depth']}: mean|err| default {r['mean_abs_error_default_cp']} cp"
              f" -> with module {r['mean_abs_error_with_module_cp']} cp")
    return 0


if __name__ == "__main__":
    sys.exit(main())
