#!/usr/bin/env python3
"""Texel outcome fit over the engine's own evaluation terms (development tool, not evidence).

Replaces the feature extractor in scripts/texel_tune.py, which re-implemented eval.rs in Python
and disagreed with it. Here the features come from the engine itself: `flawless features`
prints, for each FEN, the per-term middlegame and endgame values (White minus Black, before
tapering). This script checks that the printed terms reproduce the engine's own total exactly
on every row, for both sides to move, before any fitting happens.

Stages (each reads only the previous stage's outputs):
  build     deduplicate counted games, split by game, sample positions  -> WORK/{train,val,heldout}.tsv
  features  run the engine on every FEN, verify exact reconstruction     -> WORK/features.txt
  fit       5-fold game-grouped CV on train+val, choose lambda by out-of-fold loss,
            fit the final model on train+val, one held-out check with a game-clustered bootstrap

Model (see docs/TEXEL_2026-12-03.md for the protocol and its dated corrections):
  p_white = sigmoid(c * ln10 * S / 400)
  S = sum_i w_i * x_i + w_tempo * tempo_white,  x_i = (phase*mg_i + (24-phase)*eg_i) / 24
  Material is fixed at 1.0 (it sets the search scale); other weights are box-bounded to [0, 3];
  terms that are identically zero in the corpus keep weight 1.0 because the data cannot identify them.

Dependencies: the build and verify stages use only the standard library and python-chess.
The fit needs numpy and scipy, which are imported lazily so that the unit tests (stdlib only)
run without them.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys

RESULT_TO_WHITE = {"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5}
SPLIT_NAMES = ("train", "val", "heldout")

# Engine term order, identical to src/eval.rs TERM_NAMES. Fit column i corresponds to TERM_NAMES[i].
TERM_NAMES = [
    "material", "pst", "mobility", "passed", "pawn_structure", "rook_file",
    "space", "outpost", "bishop_pair", "king_safety", "king_danger", "king_attack",
]
TEMPO = 12
TOTAL_PHASE = 24
MATERIAL_INDEX = 0
# Terms the corpus never activates (their modules are opt-in and off by default). Their weights
# are not identifiable from outcomes and stay at 1.0.
UNIDENTIFIED = {"pawn_structure", "king_safety", "king_danger", "king_attack"}
WEIGHT_LO, WEIGHT_HI = 0.0, 3.0
LAMBDAS = (0.0, 1e-3, 1e-2)
FOLDS = 5


def game_key(moves):
    return hashlib.sha256(" ".join(moves).encode()).hexdigest()


def split_of(key):
    """Deterministic game-level split on the first 8 hex digits of the move-list hash."""
    v = int(key[:8], 16) / 0xFFFFFFFF
    if v < 0.70:
        return "train"
    if v < 0.85:
        return "val"
    return "heldout"


def include_game(rec):
    """Primary-corpus rule. Flag-terminated and engine-error games are excluded: a flag result is
    a clock outcome, not a board outcome."""
    return bool(rec.get("counted")) and rec.get("reason") != "flag" \
        and not rec.get("engine_error") and rec.get("result") in RESULT_TO_WHITE


FLAWLESS_ALIASES = ("candidate", "baseline")
"""Exact process aliases `scripts/relative_benchmark.py` gives its two Flawless builds.
Exact-only on purpose: `candidate-stockfish` names another engine that merely
borrows the alias as a prefix (review 2026-12-05)."""


def is_flawless(name: str) -> bool:
    """True when `name` is one of this engine's identities.

    The engine's own name matches as a TOKEN, never as a substring: `flawless`,
    `Flawless`, the UCI id string `Flawless 0.1.0-dev.1`, and historical
    versioned build names like `flawless-308a3d4` all count, while an external
    engine called `superflawlessbot` does not (review 2026-12-04). The
    `candidate`/`baseline` aliases are EXACT (review 2026-12-05):
    `candidate-stockfish` is not Flawless. Everything else is another engine.
    """
    if not isinstance(name, str):
        return False
    n = name.strip().lower()
    if not n:
        return False
    if n in FLAWLESS_ALIASES:
        return True
    head = re.split(r"[\s_\-]+", n)[0]
    return head == "flawless"


def opponent_class(rec):
    """Label-source class of one game: `selfplay` (Flawless vs Flawless — the clean-label
    subset), `vs_other` (one Flawless and one other engine — mixed-opponent labels add noise
    to the outcome), `other_vs_other` (neither side is Flawless). `scripts/relative_benchmark.py`
    names its two Flawless processes `candidate` and `baseline`, so those names count too."""
    w_f = is_flawless(rec.get("white", ""))
    b_f = is_flawless(rec.get("black", ""))
    if w_f and b_f:
        return "selfplay"
    if w_f or b_f:
        return "vs_other"
    return "other_vs_other"


def iter_games(evidence_dir):
    """Yields (path, record) for every evidence record, in sorted file order."""
    for path in sorted(glob.glob(os.path.join(evidence_dir, "**", "games.jsonl"), recursive=True)):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield path, json.loads(line)


def sample_positions(moves, result_white, board_factory):
    """Yields (fen) for quiet positions from ply 8 onward, every third ply (so both parities of
    side to move appear). Illegal moves raise ValueError."""
    board = board_factory()
    for ply, uci in enumerate(moves):
        move = board.parse_uci(uci)  # raises ValueError on an illegal or malformed move
        board.push(move)
        n = ply + 1
        if n >= 8 and n % 3 == 0 and not board.is_check() and not board.is_game_over(claim_draw=False):
            yield board.fen()


def cmd_build(args):
    import chess

    os.makedirs(args.work, exist_ok=True)
    games = {}
    label_source = {}
    for _path, rec in iter_games(args.evidence):
        if not include_game(rec):
            continue
        cls = opponent_class(rec)
        if args.self_play_only and cls != "selfplay":
            continue
        key = game_key(rec["moves"])
        if key in games:
            continue
        games.setdefault(key, rec)  # first occurrence wins; duplicates across files are dropped
        src = label_source.setdefault(cls, {"games": 0, "white": 0, "draw": 0, "black": 0})
        src["games"] += 1
        r = rec["result"]
        src["white" if r == "1-0" else "black" if r == "0-1" else "draw"] += 1
    outs = {name: open(os.path.join(args.work, f"{name}.tsv"), "w", encoding="utf-8") for name in SPLIT_NAMES}
    counts = {name: {"positions": 0, "games": 0} for name in SPLIT_NAMES}
    illegal = 0
    try:
        for key, rec in sorted(games.items()):
            split = split_of(key)
            counts[split]["games"] += 1
            result = RESULT_TO_WHITE[rec["result"]]
            try:
                for fen in sample_positions(rec["moves"], result, chess.Board):
                    outs[split].write(f"{key[:16]}\t{result}\t{fen}\n")
                    counts[split]["positions"] += 1
            except ValueError:
                illegal += 1
    finally:
        for fh in outs.values():
            fh.close()
    manifest = {"unique_games": len(games), "illegal_move_games": illegal, "splits": counts,
                "self_play_only": bool(args.self_play_only),
                "label_source": label_source,
                "rule": "counted, reason != flag, no engine_error, dedupe by move-list sha256, "
                        "ply>=8, every 3rd ply, not in check"}
    with open(os.path.join(args.work, "build_manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=1)
    print(json.dumps(manifest, indent=1))
    if illegal:
        raise SystemExit("illegal moves found in evidence; refusing to continue")


def reconstruct_total(row, white_to_move):
    """Engine total (side to move) from one `flawless features` row. Integer arithmetic matches
    the Rust code: division truncates toward zero. Returns (predicted_total, fortress_flag)."""
    phase, fortress, tempo = int(row[0]), int(row[1]), int(row[2])
    mg = eg = 0
    for i in range(len(TERM_NAMES)):
        mg += int(row[4 + 2 * i])
        eg += int(row[5 + 2 * i])
    num = mg * phase + eg * (TOTAL_PHASE - phase)
    tapered = int(num / TOTAL_PHASE)  # truncation toward zero
    relative = tapered if white_to_move else -tapered
    return relative + tempo, fortress


def cmd_features(args):
    fens = []
    for name in SPLIT_NAMES:
        with open(os.path.join(args.work, f"{name}.tsv"), encoding="utf-8") as fh:
            fens.extend(line.rstrip("\n").split("\t")[2] for line in fh)
    proc = subprocess.run([args.flawless, "features"], input="\n".join(fens) + "\n",
                          capture_output=True, text=True, check=True)
    rows = [line.split() for line in proc.stdout.strip().split("\n")]
    if len(rows) != len(fens):
        raise SystemExit(f"row count mismatch: {len(rows)} rows for {len(fens)} FENs")
    bad = 0
    white_count = 0
    for fen, row in zip(fens, rows):
        if len(row) != 4 + 2 * len(TERM_NAMES):
            raise SystemExit(f"unexpected field count {len(row)} in features output")
        white = fen.split()[1] == "w"
        white_count += white
        predicted, fortress = reconstruct_total(row, white)
        if fortress == 0 and predicted != int(row[3]):
            bad += 1
    if bad:
        raise SystemExit(f"{bad} rows fail exact reconstruction; refusing to fit")
    with open(os.path.join(args.work, "features.txt"), "w", encoding="utf-8") as fh:
        fh.write(proc.stdout)
    summary = {"rows": len(rows), "exact_match": len(rows), "white_to_move": white_count,
               "black_to_move": len(rows) - white_count}
    with open(os.path.join(args.work, "features_manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps(summary, indent=1))


def load_split(work, name, feature_rows, offset):
    import numpy as np

    gids, ys, fens = [], [], []
    with open(os.path.join(work, f"{name}.tsv"), encoding="utf-8") as fh:
        for line in fh:
            g, r, fen = line.rstrip("\n").split("\t")
            gids.append(g)
            ys.append(float(r))
            fens.append(fen)
    n = len(ys)
    arr = np.array([[float(v) for v in row] for row in feature_rows[offset:offset + n]])
    phase = arr[:, 0]
    terms = arr[:, 4:].reshape(-1, len(TERM_NAMES), 2)
    x = (terms[:, :, 0] * phase[:, None] + terms[:, :, 1] * (TOTAL_PHASE - phase)[:, None]) / TOTAL_PHASE
    stm = np.array([1.0 if f.split()[1] == "w" else -1.0 for f in fens])
    tempo_white = TEMPO * stm
    X = np.concatenate([x, tempo_white[:, None]], axis=1)
    return {"g": np.array(gids), "y": np.array(ys), "X": X}


def cmd_fit(args):
    import numpy as np
    from scipy.optimize import minimize

    with open(os.path.join(args.work, "features.txt"), encoding="utf-8") as fh:
        feature_rows = [line.split() for line in fh if line.strip()]
    sets = {}
    offset = 0
    for name in SPLIT_NAMES:
        with open(os.path.join(args.work, f"{name}.tsv"), encoding="utf-8") as fh:
            n = sum(1 for _ in fh)
        sets[name] = load_split(args.work, name, feature_rows, offset)
        offset += n
    if offset != len(feature_rows):
        raise SystemExit("feature rows and split rows disagree")

    n_cols = len(TERM_NAMES) + 1  # terms + tempo
    names = TERM_NAMES + ["tempo"]
    fixed_one = {MATERIAL_INDEX} | {i for i, n in enumerate(TERM_NAMES) if n in UNIDENTIFIED}
    free = [i for i in range(n_cols) if i not in fixed_one]

    def full(theta):
        w = np.ones(n_cols)
        w[free] = theta[1:]
        return np.concatenate([[theta[0]], w])

    def loss_grad(theta, X, y, lam):
        p = full(theta)
        c, w = p[0], p[1:]
        s = X @ w
        z = c * math.log(10) * s / 400.0
        pr = 1 / (1 + np.exp(-np.clip(z, -500, 500)))
        eps = 1e-12
        L = -np.mean(y * np.log(pr + eps) + (1 - y) * np.log(1 - pr + eps))
        dz = (pr - y) / len(y)
        gc = np.sum(dz * math.log(10) * s / 400.0)
        gw = X.T @ (dz * c * math.log(10) / 400.0)
        L += lam * np.sum((w - 1.0) ** 2)
        gw = gw + 2 * lam * (w - 1.0)
        g_full = np.concatenate([[gc], gw])
        return L, np.concatenate([[g_full[0]], g_full[1:][np.array(free)]])

    def fit_model(X, y, lam):
        th0 = np.concatenate([[0.45], np.ones(len(free))])
        if args.unbounded:
            # Validation diagnostic (PREREGISTRATION.md 2026-12-03): the box is
            # removed to test whether the [0, 3] box was binding the fit. Not a
            # candidate weight set; nothing is adopted from it.
            free_bounds = (-10.0, 10.0)
        else:
            free_bounds = (WEIGHT_LO, WEIGHT_HI)
        bounds = [(0.01, 10.0)] + [free_bounds] * len(free)
        r = minimize(loss_grad, th0, args=(X, y, lam), jac=True, method="L-BFGS-B", bounds=bounds)
        return full(r.x)

    def baseline_fit(X, y):
        r = minimize(lambda c: loss_grad(np.concatenate([c, np.ones(len(free))]), X, y, 0.0)[0],
                     [0.45], method="Nelder-Mead")
        return np.concatenate([r.x, np.ones(n_cols)])

    def logloss(p, X, y):
        c, w = p[0], p[1:]
        z = c * math.log(10) * (X @ w) / 400.0
        pr = 1 / (1 + np.exp(-np.clip(z, -500, 500)))
        eps = 1e-12
        return -(y * np.log(pr + eps) + (1 - y) * np.log(1 - pr + eps))

    Xtv = np.concatenate([sets["train"]["X"], sets["val"]["X"]])
    ytv = np.concatenate([sets["train"]["y"], sets["val"]["y"]])
    gtv = np.concatenate([sets["train"]["g"], sets["val"]["g"]])
    ug = np.unique(gtv)
    rng = np.random.default_rng(args.cv_seed)
    perm = rng.permutation(len(ug))
    fold_of = {g: i % FOLDS for i, g in enumerate(ug[perm])}
    fold = np.array([fold_of[g] for g in gtv])

    cv = {}
    for lam in LAMBDAS:
        per_fold = []
        for k in range(FOLDS):
            tr, te = fold != k, fold == k
            p = fit_model(Xtv[tr], ytv[tr], lam)
            pb = baseline_fit(Xtv[tr], ytv[tr])
            per_fold.append(float(np.mean(logloss(p, Xtv[te], ytv[te])) - np.mean(logloss(pb, Xtv[te], ytv[te]))))
        cv[lam] = per_fold
    chosen = min(LAMBDAS, key=lambda lam: float(np.mean(cv[lam])))

    final = fit_model(Xtv, ytv, chosen)
    base = baseline_fit(Xtv, ytv)
    weights = {names[i]: float(final[1 + i]) for i in range(n_cols)}
    weights_milli = {n: int(round(v * 1000)) for n, v in weights.items()}

    Xh, yh, gh = sets["heldout"]["X"], sets["heldout"]["y"], sets["heldout"]["g"]
    diff = logloss(final, Xh, yh) - logloss(base, Xh, yh)
    ug_h, inv = np.unique(gh, return_inverse=True)
    gsum = np.bincount(inv, weights=diff)
    gcnt = np.bincount(inv)
    boot_rng = np.random.default_rng(args.boot_seed)
    boots = []
    for _ in range(2000):
        idx = boot_rng.integers(0, len(ug_h), len(ug_h))
        boots.append(gsum[idx].sum() / gcnt[idx].sum())
    lo, hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))

    result = {
        "protocol": "docs/TEXEL_2026-12-03.md",
        "term_order": names,
        "cv_seed": args.cv_seed,
        "boot_seed": args.boot_seed,
        "unbounded": bool(args.unbounded),
        "weight_bounds": [-10.0, 10.0] if args.unbounded else [WEIGHT_LO, WEIGHT_HI],
        "lambda_grid": list(LAMBDAS),
        "cv_per_fold_loss_diff_tuned_minus_base": {str(k): v for k, v in cv.items()},
        "cv_mean": {str(k): float(np.mean(v)) for k, v in cv.items()},
        "chosen_lambda": chosen,
        "weights_float": weights,
        "weights_milli": weights_milli,
        "c_tuned": float(final[0]),
        "c_baseline": float(base[0]),
        "heldout_loss_tuned": float(np.mean(logloss(final, Xh, yh))),
        "heldout_loss_base": float(np.mean(logloss(base, Xh, yh))),
        "heldout_diff_mean": float(np.mean(diff)),
        "heldout_bootstrap_95": [lo, hi],
        "heldout_games": int(len(ug_h)),
        "heldout_positions": int(len(yh)),
        "note": "heldout was observed for an earlier unconstrained fit; treat this check as post-selection",
    }
    os.makedirs(os.path.dirname(args.result) or ".", exist_ok=True)
    with open(args.result, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=1)
    print(json.dumps({k: result[k] for k in ("chosen_lambda", "cv_mean", "weights_milli",
                                              "heldout_diff_mean", "heldout_bootstrap_95")}, indent=1))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--evidence", default="benches/evidence")
    b.add_argument("--work", required=True)
    b.add_argument("--self-play-only", action="store_true",
                   help="keep only Flawless-vs-Flawless games (the clean-label subset); "
                        "the build manifest reports the label-source mix either way")
    b.set_defaults(fn=cmd_build)
    f = sub.add_parser("features")
    f.add_argument("--work", required=True)
    f.add_argument("--flawless", default="target/release/flawless")
    f.set_defaults(fn=cmd_features)
    t = sub.add_parser("fit")
    t.add_argument("--work", required=True)
    t.add_argument("--result", required=True)
    t.add_argument("--unbounded", action="store_true",
                   help="validation diagnostic: drop the [0, 3] weight box (material stays 1.0) "
                        "to test whether the box was binding; not a candidate weight set")
    t.add_argument("--cv-seed", type=int, default=20261207)
    t.add_argument("--boot-seed", type=int, default=20261208)
    t.set_defaults(fn=cmd_fit)
    args = ap.parse_args(argv)
    args.fn(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
