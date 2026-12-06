#!/usr/bin/env python3
"""Apply the PREREGISTERED anchor-selection rule to screening-2 evidence and emit
benches/gate-plan.json (plus a human-readable justification on stdout).

The rule (PREREGISTRATION.md, frozen 2026-11-14, unchanged):
  pick >= 3 pool anchors with expected |d| <= 400 around the screening estimate
  and straddling it within +-200 where the pool permits; include the widest
  available low/high discriminators. If the frozen pool cannot satisfy the rule
  at the screening estimate, the nearest compliant set is chosen and justified —
  never tuned to the outcome.

Inputs: benches/evidence/screening-2/<anchor>/games.jsonl (+ manifests with the
pinned engine hash), benches/anchor-pool.json.
Output: benches/gate-plan.json (schema 1) or exit 1 with the documented tension.

This tool NEVER tunes thresholds and never reports a rating.

Registered §8.3 replacement mode (--replacement-8-3, PREREGISTRATION.md
"Rating-100 amendment 2026-11-28 (evening)"): wowl-1.3.7 is excluded from the
ENGINE-4 gate (Batch A boundary s=1.000, §8.3/§9.4; Batch B saturated, §8.2)
and replaced by the two nearest calibrated pool anchors with no flag pathology
(topple-0.2.1, akimbo-0.1.1). The gate re-runs over wowl-1.3.7 (reported,
excluded by the estimator's registered §8.2/§8.3 semantics), topple-0.1.1,
wyldchess-1.1, topple-0.2.1 and akimbo-0.1.1. This mode refuses any anchor set
other than the registered five — the tool cannot tune the set, only emit it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys

ENGINE_FOCUS = "flawless"

# PREREGISTRATION.md, "Rating-100 amendment 2026-11-28 (evening)": the §8.3/§9.4
# replacement mechanism replaces wowl-1.3.7 in the ENGINE-4 rating gate with the
# two nearest calibrated pool anchors that have no flag pathology (topple-0.2.1,
# akimbo-0.1.1). The registered gate re-run enumerates exactly these five keys
# (wowl-1.3.7 stays in the inputs, reported and excluded by the estimator's
# registered §8.2/§8.3 semantics). Frozen here so the tool can never emit a
# tuned set.
REGISTERED_8_3_ANCHORS = sorted([
    "wowl-1.3.7",
    "topple-0.1.1",
    "wyldchess-1.1",
    "topple-0.2.1",
    "akimbo-0.1.1",
])
REGISTERED_8_3_RULE = (
    "PREREGISTRATION.md §8.3 replacement (registered 2026-11-28 evening, before any "
    "replacement dispatch): wowl-1.3.7 excluded (Batch A boundary s=1.000 §8.3/§9.4; "
    "Batch B saturated §8.2) and replaced by the two nearest calibrated pool anchors "
    "with no flag pathology (topple-0.2.1 2439±14, akimbo-0.1.1 2441±19); the gate "
    "re-runs over all five with the unchanged rule (unrounded ci95_calibrated[0] > 2000 "
    "for Batch A, Batch B and combined, both registered null controls, >=3 jointly "
    "gate-eligible anchors). Thresholds, suites, schedules, seeds and sample sizes "
    "unchanged; the original 2026-11-14 rule remains valid history for the first "
    "confirmatory selection."
)


def elo_from_score(s: float) -> float:
    if s <= 0.0 or s >= 1.0:
        return math.inf if s >= 1.0 else -math.inf
    return -400.0 * math.log10(1.0 / s - 1.0)


def focus_score(g: dict) -> float:
    w = 1.0 if g["result"] == "1-0" else (0.0 if g["result"] == "0-1" else 0.5)
    if g["white"].casefold().startswith(ENGINE_FOCUS):
        return w
    return 1.0 - w


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            # CRLF-normalized (platform-independent) like verify_evidence.sha256_file:
            # a Windows checkout may CRLF-ify committed LF files (core.autocrlf).
            h.update(chunk.replace(b"\r\n", b"\n"))
    return h.hexdigest()


def write_replacement_8_3_plan(args) -> None:
    """Emit the registered §8.3 plan by transforming a verified plan verbatim.

    Everything except `batches.A.anchors` / `batches.B.anchors` and the
    selection rule text is carried byte-for-byte from --from-plan (engine
    hash, threshold, time control, sample sizes, suites, seeds, controls,
    registered screening history). The anchor set itself is frozen to
    REGISTERED_8_3_ANCHORS (validated in main) — there is no input that can
    tune it.
    """
    carried = json.load(open(args.from_plan))
    if carried.get("schema") != 1:
        sys.exit(f"--from-plan {args.from_plan}: schema must be 1")
    for batch in ("A", "B"):
        bp = carried.get("batches", {}).get(batch)
        if not bp or not bp.get("anchors"):
            sys.exit(f"--from-plan {args.from_plan}: missing batches.{batch}.anchors")
        outside = [a for a in bp["anchors"] if a not in REGISTERED_8_3_ANCHORS]
        if outside:
            sys.exit(f"--from-plan {args.from_plan}: batches.{batch} carries anchors outside the "
                     f"registered §8.3 set: {outside}")
    old_sel = carried.get("selection", {})
    for field in ("screening_estimate", "per_anchor"):
        if field not in old_sel:
            sys.exit(f"--from-plan {args.from_plan}: selection.{field} missing (registered "
                     "screening history must be carried, not recomputed)")

    plan = json.loads(json.dumps(carried))  # deep copy
    for batch in ("A", "B"):
        plan["batches"][batch]["anchors"] = list(REGISTERED_8_3_ANCHORS)
    plan["selection"] = {
        "rule": REGISTERED_8_3_RULE,
        "screening_estimate": old_sel["screening_estimate"],
        "per_anchor": old_sel["per_anchor"],
        "selected": list(REGISTERED_8_3_ANCHORS),
        "supersedes_rule": old_sel.get("rule"),
        "replaced": {
            "wowl-1.3.7": "excluded per §8.3/§9.4 (Batch A boundary s=1.000) and §8.2 "
                          "(Batch B saturated); kept in the estimator inputs, reported "
                          "and excluded by the registered estimator semantics",
            "added": ["topple-0.2.1", "akimbo-0.1.1"],
        },
    }
    with open(args.out, "w") as f:
        json.dump(plan, f, indent=2)
    print(f"§8.3 replacement plan written to {args.out} (anchors {REGISTERED_8_3_ANCHORS}, "
          f"engine_sha256 {plan['engine_sha256'][:12]}…, carried verbatim from {args.from_plan})")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--anchors", nargs="+", required=False, default=None,
                    help="screened anchor keys (evidence must exist for each); required unless "
                         "--replacement-8-3 is given")
    ap.add_argument("--evidence-root", default="benches/evidence/screening-2")
    ap.add_argument("--pool", default="benches/anchor-pool.json")
    ap.add_argument("--suite-a", default="benches/rating-openings-100-batchA.txt")
    ap.add_argument("--suite-b", default="benches/rating-openings-100-batchB.txt")
    ap.add_argument("--control-suite-sha256",
                    default="2c4a54d8a16f36d597cb2378ff74c1faafc636568647a257313274bd0969fc96")
    ap.add_argument("--threshold", type=float, default=2000.0)
    ap.add_argument("--min-games", type=int, default=100)
    ap.add_argument("--exact-counted-games", type=int, default=100)
    ap.add_argument("--required-openings", type=int, default=50)
    ap.add_argument("--games-per-opening", type=int, default=2)
    ap.add_argument("--bootstrap-seed", type=int, default=20261121)
    ap.add_argument("--control-av", default="benches/evidence/control/topple-0.1.1-vs-topple-0.2.1/games.jsonl")
    ap.add_argument("--control-self", default="benches/evidence/control/flawless-self-r/games.jsonl")
    ap.add_argument("--out", default="benches/gate-plan.json")
    ap.add_argument("--replacement-8-3", action="store_true",
                    help="emit the registered §8.3 replacement plan (see module docstring) by "
                         "transforming the verified plan at --from-plan: engine hash, suites, "
                         "controls, thresholds, seeds and the registered screening history are "
                         "carried verbatim; only batches.*.anchors and the selection rule change. "
                         "Requires --batch-anchors and refuses any other set. Mutually exclusive "
                         "with the screening-estimate inputs (--anchors etc.)")
    ap.add_argument("--batch-anchors", nargs="+", default=None,
                    help="anchor keys for both batches; only valid with --replacement-8-3 "
                         "and must equal the registered §8.3 set exactly")
    ap.add_argument("--from-plan", default="benches/gate-plan.json",
                    help="plan to transform in --replacement-8-3 mode (default: the committed "
                         "gate-plan.json; it must verify clean against the pool)")
    args = ap.parse_args()

    if args.replacement_8_3:
        if not args.batch_anchors:
            ap.error("--replacement-8-3 requires --batch-anchors (the registered §8.3 set)")
        if sorted(args.batch_anchors) != REGISTERED_8_3_ANCHORS:
            sys.exit(
                "--batch-anchors must be exactly the registered §8.3 set "
                f"{REGISTERED_8_3_ANCHORS} (the tool never tunes the anchor set); got "
                f"{sorted(args.batch_anchors)}"
            )
        write_replacement_8_3_plan(args)
        return 0
    if args.batch_anchors:
        ap.error("--batch-anchors is only valid together with --replacement-8-3")
    if not args.anchors:
        ap.error("--anchors is required unless --replacement-8-3 is given")

    if args.exact_counted_games != args.required_openings * args.games_per_opening:
        ap.error("--exact-counted-games must equal --required-openings × --games-per-opening")
    if args.min_games != args.exact_counted_games:
        ap.error("--min-games must equal the exact counted-game requirement")
    suites = {}
    for batch, path in (("A", args.suite_a), ("B", args.suite_b)):
        with open(path) as f:
            names = [line.partition("|")[0].strip() for line in f
                     if line.strip() and not line.lstrip().startswith("#")]
        if len(names) != args.required_openings or len(set(names)) != args.required_openings:
            ap.error(f"Batch {batch} suite must contain exactly {args.required_openings} unique openings")
        suites[batch] = {"path": path, "names": names, "sha256": sha256_file(path)}
    overlap = set(suites["A"]["names"]) & set(suites["B"]["names"])
    if overlap:
        ap.error(f"Batch A/B opening suites overlap: {sorted(overlap)[:5]}")

    pool = json.load(open(args.pool))
    entries = {e["key"]: e for e in pool["engines"]}
    engine_sha = None

    # 1. Per-anchor screening estimates (point estimates; selection-only).
    # --anchors accepts either "<key>" (evidence under --evidence-root/<key>,
    # the SCREEN-2/SCREEN-2R layout) or "<key>=<dir>" (explicit evidence dir,
    # e.g. SCREEN-3's benches/evidence/screening-3/<key> — the registered rule
    # is unchanged; only the evidence location is named explicitly).
    ests = []
    per_anchor = []
    for spec in args.anchors:
        key, _, override = spec.partition("=")
        base = override if override else os.path.join(args.evidence_root, key)
        games_path = os.path.join(base, "games.jsonl")
        man = json.load(open(os.path.join(base, "manifest.json")))
        if engine_sha is None:
            engine_sha = man["engine_sha256"]
        elif man["engine_sha256"] != engine_sha:
            sys.exit(f"engine hash differs between screening manifests: {man['engine_sha256']}")
        games = [json.loads(l) for l in open(games_path) if l.strip()]
        counted = [g for g in games if g.get("counted") and not g.get("engine_error")]
        n_flags = sum(1 for g in counted if g.get("reason") == "flag"
                      and not (g["white"].casefold().startswith(ENGINE_FOCUS)))
        s = sum(focus_score(g) for g in counted) / len(counted)
        d = elo_from_score(s)
        R = entries[key]["published_elo"]
        ests.append(R + d)
        per_anchor.append({"key": key, "n": len(counted), "score": s, "d": d,
                           "published": R, "abs": R + d,
                           "flawless_flag_wins": n_flags})
        print(f"{key}: n={len(counted)} score={s:.4f} d={d:+.1f} published={R} "
              f"abs={R + d:.1f} (anchor flag losses to flawless: {n_flags})")

    est = sum(ests) / len(ests)
    print(f"\nSCREENING ESTIMATE est = {est:.1f}")

    if args.replacement_8_3:
        # Registered §8.3 replacement: emit the frozen five-anchor set verbatim.
        # The screening block above stays selection-only history; nothing here
        # recomputes, widens, or tunes the set.
        anchors = REGISTERED_8_3_ANCHORS
        print(f"REGISTERED §8.3 REPLACEMENT SET (verbatim, never tuned): {anchors}")
        selection = {
            "rule": REGISTERED_8_3_RULE,
            "screening_estimate": est,
            "per_anchor": per_anchor,
            "selected": anchors,
        }
    else:
        # 2. Registered selection rule, applied mechanically.
        non_sat = [k for k, e in entries.items() if abs(est - e["published_elo"]) <= 400.0]
        print(f"non-saturating pool anchors (|est - R_a| <= 400): {sorted(non_sat)}")
        if len(non_sat) < 3:
            print("\nRULE UNSATISFIABLE: fewer than 3 non-saturating anchors at the frozen pool.")
            print("Registered escape clause: document the tension; nearest compliant set would be:")
            near = sorted(entries, key=lambda k: abs(est - entries[k]["published_elo"]))[:3]
            for k in near:
                e = entries[k]
                print(f"   {k}: R={e['published_elo']} expected_d={est - e['published_elo']:+.0f} "
                      f"(saturating={abs(est - e['published_elo']) > 400})")
            sys.exit(2)

        lo_band = [k for k in non_sat if est - 200 <= entries[k]["published_elo"] <= est + 200]
        chosen = set(lo_band)
        # widest discriminators available among non-saturating anchors
        chosen.add(min(non_sat, key=lambda k: entries[k]["published_elo"]))
        chosen.add(max(non_sat, key=lambda k: entries[k]["published_elo"]))
        anchors = sorted(chosen, key=lambda k: entries[k]["published_elo"])
        print(f"straddling within ±200: {sorted(lo_band)}; widest low/high discriminators included")
        print(f"SELECTED ANCHOR SET: {anchors}")
        selection = {
            "rule": "PREREGISTRATION.md BATCH-A/B anchor set rule (frozen 2026-11-14, unchanged)",
            "screening_estimate": est,
            "per_anchor": per_anchor,
            "selected": anchors,
        }

    # 3. Emit the machine plan (schema 1, consumed by rating-gate.yml).
    ctrl_av_path, ctrl_self_path = args.control_av, args.control_self
    av_names = ("topple-0.1.1", "topple-0.2.1")
    plan = {
        "schema": 1,
        "focus": ENGINE_FOCUS,
        "engine_sha256": engine_sha,
        "threshold": args.threshold,
        "time_control": {"mode": "clock", "period_moves": 40, "period_seconds": 900.0},
        "min_games": args.min_games,
        "exact_counted_games": args.exact_counted_games,
        "required_openings": args.required_openings,
        "games_per_opening": args.games_per_opening,
        "bootstrap": 10000,
        "bootstrap_seed": args.bootstrap_seed,
        "batches": {
            "A": {"suite_path": suites["A"]["path"], "suite_sha256": suites["A"]["sha256"],
                 "anchors": anchors},
            "B": {"suite_path": suites["B"]["path"], "suite_sha256": suites["B"]["sha256"],
                 "anchors": anchors},
        },
        "controls": {
            "anchor_vs_anchor": {
                "evidence": ctrl_av_path,
                "names": list(av_names),
                "white_sha256": entries[av_names[0]]["sha256"],
                "black_sha256": entries[av_names[1]]["sha256"],
                "suite_sha256": args.control_suite_sha256,
            },
            "self_match": {
                "evidence": ctrl_self_path,
                "white_sha256": engine_sha,
                "black_sha256": engine_sha,
                "suite_sha256": args.control_suite_sha256,
            },
        },
        "selection": selection,
    }
    with open(args.out, "w") as f:
        json.dump(plan, f, indent=2)
    print(f"\ngate plan written to {args.out} (engine_sha256 {engine_sha[:12]}…)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
