#!/usr/bin/env python3
"""analyze_match_parallel_study.py — serial-vs-parallel validation study analysis.

Reads a study root containing four arm directories
(``serial-clock``, ``parallel-clock``, ``serial-movetime``, ``parallel-movetime``),
each with ``out/meta.json``, ``out/games.jsonl``, ``cpu-stats.json`` and optional
``nps-{white,black}.log`` telemetry (scripts/uci_tee.py), applies the
pre-registered gates (PREREGISTRATION.md, "parallel game execution"), and writes
``analysis.json`` + ``summary.md`` into the study root.

Gates (per section: clock, movetime):
  G1 utilization: parallel arm busy-cores >= 3.0
  G2 no performance bias: per-engine median-NPS ratio parallel/serial in
     [0.85, 1.15]; FAILS CLOSED when telemetry is missing/insufficient
  G3 no result bias (descriptive): per-(opening, pair) score deltas from
     Flawless's perspective, color-aware under AB/BA reversal.

The NPS telemetry files are engine-bound (``nps-white.log`` = the --white-cmd
engine, i.e. Flawless in the study layout) regardless of the seat a game's
color reversal assigns. Diagnostic tool: never evidence for a rating gate.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys

ARMS = ("serial-clock", "parallel-clock", "serial-movetime", "parallel-movetime")
MIN_NPS_SAMPLES = 10
NPS_RATIO_LO, NPS_RATIO_HI = 0.85, 1.15
MIN_PARALLEL_BUSY_CORES = 3.0


def load_arm(base: str) -> dict:
    meta = json.load(open(os.path.join(base, "out", "meta.json")))
    games = [json.loads(line) for line in open(os.path.join(base, "out", "games.jsonl"))
             if line.strip()]
    cpu = json.load(open(os.path.join(base, "cpu-stats.json")))
    # tee logs are bound to the COMMAND (= engine identity): "white" log is the
    # --white-cmd engine (Flawless in the study layout), "black" log the
    # --black-cmd engine (the anchor) — in every game, regardless of the seat a
    # color reversal assigns. Key by ENGINE here so gate math cannot mislabel.
    nps = {"flawless": [], "topple": []}
    for side, key in (("white", "flawless"), ("black", "topple")):
        path = os.path.join(base, f"nps-{side}.log")
        if os.path.exists(path):
            for line in open(path):
                m = re.search(r"\bnps (\d+)", line)
                if m:
                    nps[key].append(int(m.group(1)))
    return {"meta": meta, "games": games, "cpu": cpu, "nps": nps}


def score_for(game: dict):
    """Score from Flawless's perspective, honoring AB/BA color reversal."""
    flawless_is_white = game["color_pair"] == "AB"
    if game["result"] == "1/2-1/2":
        return 0.5
    if game["result"] == "*":
        return None
    white_won = game["result"] == "1-0"
    return 1.0 if (white_won == flawless_is_white) else 0.0


def analyze(study_root: str) -> dict:
    arms = {a: load_arm(os.path.join(study_root, a)) for a in ARMS}
    out = {"arms": {}, "gates": {}}
    for a, d in arms.items():
        med = {s: (statistics.median(v) if v else None) for s, v in d["nps"].items()}
        scores = [score_for(g) for g in d["games"]]
        scored = [s for s in scores if s is not None]
        out["arms"][a] = {
            "cpu": d["cpu"],
            "n_games": len(d["games"]),
            "results": [g["result"] for g in d["games"]],
            "score_flawless": (sum(scored) if len(scored) == len(scores) else
                               f"{sum(scored)} over {len(scored)} scored "
                               f"({len(scores) - len(scored)} unadjudicated)"),
            "nps_median": med,
            "nps_samples": {s: len(v) for s, v in d["nps"].items()},
            "wall_seconds_per_game_mean": (round(statistics.mean(
                g["wall_seconds"] for g in d["games"]), 2) if d["games"] else None),
        }
    for mode in ("clock", "movetime"):
        s, p = out["arms"][f"serial-{mode}"], out["arms"][f"parallel-{mode}"]
        sd, pd = arms[f"serial-{mode}"], arms[f"parallel-{mode}"]
        g1 = p["cpu"]["busy_cores_avg"] >= MIN_PARALLEL_BUSY_CORES
        ratios = {}
        g2 = True
        for eng in ("flawless", "topple"):
            ns, npn = s["nps_samples"][eng], p["nps_samples"][eng]
            if ns < MIN_NPS_SAMPLES or npn < MIN_NPS_SAMPLES \
                    or not s["nps_median"][eng] or not p["nps_median"][eng]:
                # FAIL CLOSED: missing telemetry cannot verify G2.
                g2 = False
                ratios[eng] = f"insufficient telemetry (serial={ns}, parallel={npn} samples)"
                continue
            r = p["nps_median"][eng] / s["nps_median"][eng]
            ratios[eng] = round(r, 4)
            if not (NPS_RATIO_LO <= r <= NPS_RATIO_HI):
                g2 = False
        sg, pg = sd["games"], pd["games"]
        deltas = []
        for i in range(min(len(sg), len(pg))):
            sp, pp = score_for(sg[i]), score_for(pg[i])
            deltas.append({"i": i, "pair": sg[i]["color_pair"], "opening": sg[i]["opening"],
                           "serial": sp, "parallel": pp,
                           "delta": None if (sp is None or pp is None) else round(pp - sp, 3)})
        out["gates"][mode] = {"G1_utilization": g1, "G2_nps_ratios": ratios, "G2_pass": g2,
                              "G3_pair_deltas": deltas}
    out["verdict_accept_parallel"] = all(
        g["G1_utilization"] and g["G2_pass"] for g in out["gates"].values())
    return out


def render_summary(out: dict) -> str:
    lines = ["# Serial-vs-parallel validation study", ""]
    for a, d in out["arms"].items():
        lines.append(f"## {a}: {d['n_games']} games, busy_cores={d['cpu']['busy_cores_avg']}, "
                     f"wall={d['cpu']['wall_seconds']}s, nps_med={d['nps_median']}, "
                     f"score_flawless={d['score_flawless']}")
    for mode, g in out["gates"].items():
        lines.append("")
        lines.append(f"### gates/{mode}: G1={g['G1_utilization']} "
                     f"(par {out['arms'][f'parallel-{mode}']['cpu']['busy_cores_avg']} cores) "
                     f"G2={g['G2_pass']} (ratios {g['G2_nps_ratios']})")
        lines.append(f"G3 pair deltas: {json.dumps(g['G3_pair_deltas'])}")
    lines.append("")
    lines.append(f"**VERDICT: gates G1/G2 "
                 f"{'PASS' if out['verdict_accept_parallel'] else 'FAIL'} in both modes.** "
                 f"G3 tables are descriptive (small n).")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("study_root", help="directory containing the four arm directories")
    ap.add_argument("--out", default=None, help="output analysis.json path "
                                                "(default <study_root>/analysis.json)")
    args = ap.parse_args()
    out = analyze(args.study_root)
    summary = render_summary(out)
    out_path = args.out or os.path.join(args.study_root, "analysis.json")
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    with open(os.path.join(os.path.dirname(out_path), "summary.md"), "w") as f:
        f.write(summary + "\n")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
