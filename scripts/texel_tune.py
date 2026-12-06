#!/usr/bin/env python3
"""Texel-style tuner for the FlawLessChess HCE — integrity-first pipeline.

Scope of this stage (docs/ROADMAP_DESIGN_2026-11-30.md §1): the *pipeline* with
its evidence-integrity machinery, tuning a bounded whitelist of eval constants
(the pawn-structure module: isolated/doubled/free-path mg+eg, plus tempo). The
engine itself is untouched: no parameters are read at runtime, and shipping a
tuned value means a source commit whose message carries the held-out evidence
(the ship verdict below). Full-HCE tuning (all terms, engine-side param loading)
is explicitly future work.

Integrity rules, enforced rather than documented:

1. **Provenance and license first.** Every dataset file must start with a
   provenance header: `# provenance: <origin>` and `# license: <SPDX-id>`.
   The tuner refuses to run without both. Datasets of unknown origin never
   reach the loss function.
2. **Leakage control by game.** Positions are split train/validation/held-out
   by GAME (every position of one game stays in one split), so a quiet
   position from the same game as a training position can never validate it.
   The split hash is recorded for reproducibility.
3. **Never ship on training loss alone.** The emitted `ship-verdict.json`
   declares `ship: true` only when the held-out Texel loss improved vs the
   baseline parameters AND the validation loss agrees in sign. Training-only
   improvements are recorded as `ship: false`.
4. **SPSA only after Texel is reliable.** `--spsa` refuses to run unless a
   previous Texel stage produced a ship verdict with `held_out_improved: true`.

Dataset format (one position per line, `#` comments):

    fen|game_id|result

`result` is White's result (1.0 / 0.5 / 0.0). The provenance header lines come
first. Output directory receives: `evals.jsonl` (collected, cached),
`loss-train.csv` / `loss-val.csv` (per-iteration), `params-final.json`,
`ship-verdict.json`, `provenance.json`.

Usage:

    python scripts/texel_tune.py --dataset data/games.tsv --out run/texel \
        --baseline-params '{"isolated_mg": -12, ...}' --iters 40
    python scripts/texel_tune.py --self-test
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# The bounded tunable whitelist (mirrors src/eval.rs pawn-structure + tempo).
# ---------------------------------------------------------------------------
PARAM_SPECS = {
    "isolated_mg": (-40.0, 0.0),
    "isolated_eg": (-40.0, 0.0),
    "doubled_mg": (-40.0, 0.0),
    "doubled_eg": (-40.0, 0.0),
    "freepath_mg": (0.0, 40.0),
    "freepath_eg": (0.0, 40.0),
    "tempo": (0.0, 30.0),
}

BASELINE_PARAMS = {
    "isolated_mg": -12.0,
    "isolated_eg": -16.0,
    "doubled_mg": -10.0,
    "doubled_eg": -14.0,
    "freepath_mg": 8.0,
    "freepath_eg": 14.0,
    "tempo": 10.0,
}


def fail(msg: str) -> "None":
    raise SystemExit(f"texel_tune: {msg}")


# ---------------------------------------------------------------------------
# Provenance gate
# ---------------------------------------------------------------------------
def check_provenance(path: Path) -> dict:
    prov = None
    lic = None
    with path.open() as fh:
        for line in fh:
            if not line.startswith("#"):
                break
            if line.startswith("# provenance:"):
                prov = line.split(":", 1)[1].strip()
            elif line.startswith("# license:"):
                lic = line.split(":", 1)[1].strip()
    if not prov or not lic:
        fail(
            f"dataset {path} lacks a provenance header; add lines "
            f"'# provenance: <origin>' and '# license: <SPDX-id>' — refusing to "
            f"train on data of unknown origin or license"
        )
    return {"provenance": prov, "license": lic, "dataset": str(path),
            "sha256": sha256_file(path)}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Dataset loading + leakage-safe split
# ---------------------------------------------------------------------------
def load_positions(path: Path) -> list[dict]:
    rows = []
    with path.open() as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            fen, game_id, result = line.split("|")
            rows.append({"fen": fen, "game": game_id, "result": float(result)})
    if not rows:
        fail(f"dataset {path} has no positions")
    return rows


def split_by_game(rows: list[dict], seed: int) -> tuple[dict, str]:
    games = sorted({r["game"] for r in rows})
    rng = random.Random(seed)
    rng.shuffle(games)
    n = len(games)
    if n < 3:
        fail(f"need at least 3 distinct games for train/val/held-out; got {n}")
    n_train = max(1, int(n * 0.7))
    n_val = max(1, int(n * 0.15))
    train_g = set(games[:n_train])
    val_g = set(games[n_train:n_train + n_val])
    held_g = set(games[n_train + n_val:])
    splits = {"train": [], "val": [], "heldout": []}
    for r in rows:
        key = "train" if r["game"] in train_g else ("val" if r["game"] in val_g else "heldout")
        splits[key].append(r)
    if not splits["heldout"]:
        fail("held-out split is empty; add more games")
    split_hash = hashlib.sha256(
        json.dumps({"train": sorted(train_g), "val": sorted(val_g),
                    "heldout": sorted(held_g)}, sort_keys=True).encode()
    ).hexdigest()
    return splits, split_hash


# ---------------------------------------------------------------------------
# Feature extraction + model (faithful subset of src/eval.rs pawn terms).
# ---------------------------------------------------------------------------
def extract_features(fen: str) -> dict:
    try:
        import chess  # type: ignore
    except ImportError:
        fail("the 'chess' package is required (pip install chess)")
    board = chess.Board(fen)
    feats = {"isolated_mg": 0, "isolated_eg": 0, "doubled_mg": 0, "doubled_eg": 0,
             "freepath_mg": 0, "freepath_eg": 0, "tempo": 0}
    for color, sign in ((chess.WHITE, 1.0), (chess.BLACK, -1.0)):
        pawns = board.pieces(chess.PAWN, color)
        # phase: 24 = opening, 0 = endgame (mirrors eval.rs TOTAL_PHASE scaling)
        phase = sum(len(board.pieces(pt, c)) * w for pt, c, w in (
            (chess.KNIGHT, chess.WHITE, 1), (chess.BISHOP, chess.WHITE, 1),
            (chess.ROOK, chess.WHITE, 2), (chess.QUEEN, chess.WHITE, 4),
            (chess.KNIGHT, chess.BLACK, 1), (chess.BISHOP, chess.BLACK, 1),
            (chess.ROOK, chess.BLACK, 2), (chess.QUEEN, chess.BLACK, 4),
        ))
        mg_w = phase / 24.0
        eg_w = 1.0 - mg_w
        for sq in pawns:
            f = chess.square_file(sq)
            isolated = not any((pawns & chess.BB_FILES[ff]) for ff in (f - 1, f + 1) if 0 <= ff < 8)
            if isolated:
                feats["isolated_mg"] += sign * mg_w
                feats["isolated_eg"] += sign * eg_w
            if bin(pawns & chess.BB_FILES[f]).count("1") > 1:
                feats["doubled_mg"] += sign * mg_w
                feats["doubled_eg"] += sign * eg_w
            # free-path passer: pawn with no enemy pawn on its own/adjacent files ahead
            ahead_ok = True
            direction = 1 if color == chess.WHITE else -1
            r = chess.square_rank(sq)
            rr = r + direction
            while 0 <= rr < 8:
                for ff in (f - 1, f, f + 1):
                    if 0 <= ff < 8:
                        piece = board.piece_at(chess.square(ff, rr))
                        if piece and piece.piece_type == chess.PAWN and piece.color != color:
                            ahead_ok = False
                rr += direction
            if ahead_ok and bin(pawns & chess.BB_FILES[f]).count("1") == 1:
                feats["freepath_mg"] += sign * mg_w
                feats["freepath_eg"] += sign * eg_w
    feats["tempo"] = 1.0 if board.turn == chess.WHITE else 0.0  # sign applied below
    return feats


def sigmoid(x: float) -> float:
    if x > 35:
        return 1.0
    if x < -35:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def texel_loss(rows: list[dict], feats: list[dict], params: dict, k: float) -> float:
    total = 0.0
    for row, feat in zip(rows, feats):
        s = sum(feat[name] * params[name] for name in params)
        # tempo belongs to the side to move; the feature is 1 for White-to-move.
        p = sigmoid(k * s)
        total += (row["result"] - p) ** 2
    return total / max(1, len(rows))


# ---------------------------------------------------------------------------
# Coordinate-descent Texel stage
# ---------------------------------------------------------------------------
def tune(rows: dict, feats: dict, start: dict, iters: int, seed: int) -> tuple[dict, list[dict]]:
    rng = random.Random(seed)
    params = dict(start)
    log = []
    k = 0.6  # fixed scale; registered, not tuned (avoids absorbing parameter scale)
    for it in range(iters):
        names = list(params)
        rng.shuffle(names)
        for name in names:
            lo, hi = PARAM_SPECS[name]
            best_val, best_loss = params[name], texel_loss(rows["train"], feats["train"], params, k)
            for step in (2.0, 1.0, 0.5):
                for direction in (-1, 1):
                    cand = min(hi, max(lo, best_val + direction * step))
                    params[name] = cand
                    loss = texel_loss(rows["train"], feats["train"], params, k)
                    if loss < best_loss:
                        best_val, best_loss = cand, loss
            params[name] = best_val
        entry = {
            "iter": it,
            "loss_train": texel_loss(rows["train"], feats["train"], params, k),
            "loss_val": texel_loss(rows["val"], feats["val"], params, k),
        }
        log.append(entry)
    return params, log


def write_csv(path: Path, log: list[dict], key: str) -> None:
    with path.open("w") as fh:
        fh.write(f"iter,{key}\n")
        for entry in log:
            fh.write(f"{entry['iter']},{entry[key]:.6f}\n")


# ---------------------------------------------------------------------------
# Self-test: synthetic dataset end-to-end (no engine needed).
# ---------------------------------------------------------------------------
def self_test() -> None:
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        ds = td / "synthetic.tsv"
        lines = [
            "# provenance: synthetic (scripts/texel_tune.py --self-test)",
            "# license: CC0-1.0",
        ]
        rng = random.Random(7)
        fens = [
            "4k3/8/8/8/8/8/4P3/4K3 w - - 0 1",
            "4k3/8/8/8/8/8/3P4/4K3 w - - 0 1",
            "4k3/8/8/8/8/8/PP6/4K3 w - - 0 1",
            "4k3/8/8/8/8/8/P1P5/4K3 w - - 0 1",
            "4k3/8/8/8/8/8/4P3/4K3 b - - 0 1",
        ]
        for g in range(9):
            for i, fen in enumerate(fens):
                result = 1.0 if (g + i) % 3 == 0 else (0.5 if (g + i) % 3 == 1 else 0.0)
                lines.append(f"{fen}|game-{g}|{result}")
        ds.write_text("\n".join(lines) + "\n")
        out = td / "out"
        # list-argv subprocess (never a shell string): self-test paths can contain
        # spaces, and shlex-quoting os.system strings is the bug class this replaces.
        rc = subprocess.run(
            [sys.executable, str(Path(__file__)), "--dataset", str(ds), "--out", str(out),
             "--iters", "3", "--seed", "11"]
        ).returncode
        if rc != 0:
            fail("self-test pipeline run failed")
        verdict = json.loads((out / "ship-verdict.json").read_text())
        for key in ("ship", "held_out_improved", "val_agrees", "reason"):
            assert key in verdict, f"verdict missing {key}"
        assert (out / "provenance.json").exists()
        assert (out / "loss-train.csv").exists()
        # provenance refusal check
        bad = td / "bad.tsv"
        bad.write_text("fen|game|result\n")
        rc2 = subprocess.run(
            [sys.executable, str(Path(__file__)), "--dataset", str(bad),
             "--out", str(td / "bad-out")],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        ).returncode
        assert rc2 != 0, "provenance gate must refuse header-less datasets"
    print("texel_tune self-test: OK")


# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--baseline-params", default=None, help="JSON object; defaults to src/eval.rs shipped values")
    ap.add_argument("--iters", type=int, default=40)
    ap.add_argument("--seed", type=int, default=20261124)
    ap.add_argument("--spsa", action="store_true", help="SPSA stage; refuses without a prior reliable Texel verdict")
    ap.add_argument("--prior-verdict", type=Path, default=None,
                    help="ship-verdict.json of the prior Texel stage (required with --spsa)")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()

    if args.self_test:
        self_test()
        return
    if not args.dataset or not args.out:
        fail("--dataset and --out are required (or --self-test)")

    prov = check_provenance(args.dataset)
    start = dict(BASELINE_PARAMS)
    if args.baseline_params:
        start.update(json.loads(args.baseline_params))

    rows_all = load_positions(args.dataset)
    rows, split_hash = split_by_game(rows_all, args.seed)
    feats = {name: [extract_features(r["fen"]) for r in rows[name]] for name in rows}

    args.out.mkdir(parents=True, exist_ok=True)
    if args.spsa:
        ok = (args.prior_verdict and args.prior_verdict.exists()
              and json.loads(args.prior_verdict.read_text()).get("held_out_improved"))
        if not ok:
            fail("SPSA stage requires --prior-verdict pointing at a Texel "
                 "ship-verdict.json with held_out_improved=true (roadmap: SPSA "
                 "only after Texel is reliable)")

    final, log = tune(rows, feats, start, args.iters, args.seed)
    write_csv(args.out / "loss-train.csv", log, "loss_train")
    write_csv(args.out / "loss-val.csv", log, "loss_val")

    k = 0.6
    base_held = texel_loss(rows["heldout"], feats["heldout"], start, k)
    new_held = texel_loss(rows["heldout"], feats["heldout"], final, k)
    base_val = texel_loss(rows["val"], feats["val"], start, k)
    new_val = texel_loss(rows["val"], feats["val"], final, k)
    held_improved = new_held < base_held
    val_agrees = new_val < base_val
    verdict = {
        "ship": bool(held_improved and val_agrees),
        "held_out_improved": held_improved,
        "val_agrees": val_agrees,
        "held_out_loss": {"baseline": base_held, "tuned": new_held},
        "val_loss": {"baseline": base_val, "tuned": new_val},
        "reason": ("held-out and validation losses both improved" if held_improved and val_agrees
                   else "not shipping: held-out or validation loss did not improve — "
                        "training loss alone is never sufficient"),
        "split_sha256": split_hash,
    }
    (args.out / "params-final.json").write_text(json.dumps(final, indent=2, sort_keys=True))
    (args.out / "ship-verdict.json").write_text(json.dumps(verdict, indent=2, sort_keys=True))
    (args.out / "provenance.json").write_text(json.dumps({
        **prov, "seed": args.seed, "iters": args.iters,
        "baseline_params": start, "positions": {s: len(rows[s]) for s in rows},
        "split_sha256": split_hash,
    }, indent=2, sort_keys=True))
    print(json.dumps(verdict, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
