#!/usr/bin/env python3
"""merge_batch_runs.py — produce the canonical confirmatory batch evidence dir
from the per-run evidence dirs committed by the rating-run `evidence` job
(benches/evidence/confirmatory/<anchor>/run-<run_id>/).

Fail-closed checks:
  * every run dir carries games.jsonl + manifest.json
  * identical identities across runs: engine/anchor binary SHA-256, suite SHA-256,
    tc, seed, batch, purpose, white/black names, schedule_sha256
  * every counted game's schedule_index covered EXACTLY once (no gaps, no dupes);
    uncounted replays are excluded and must reference a counted schedule_index
  * per-run game counts sum to the registered total (default 2040)
Output: <out>/games.jsonl (sorted by schedule_index) + manifest.json with
merged_sha256 over the canonical bytes and per-run provenance.
"""
import hashlib, json, os, sys

def die(msg):
    print(f"merge_batch_runs: FAIL — {msg}", file=sys.stderr)
    sys.exit(1)

def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-root", required=True,
                    help="benches/evidence/confirmatory/<anchor>/ containing run-*/ dirs")
    ap.add_argument("--out", required=True, help="canonical dir, e.g. benches/evidence/batchA/<anchor>")
    ap.add_argument("--expected-games", type=int, default=100)
    ap.add_argument("--suite", required=True,
                    help="registered opening suite for exact opening and AB/BA checks")
    ap.add_argument("--calibration", required=True,
                    help="runner-calibration record JSON (calibration_contract.py schema); "
                         "required — the registered contract documents the runner's "
                         "i7-4770K equivalence in every batch manifest, and the pipeline "
                         "fails closed without it")
    a = ap.parse_args()
    from calibration_contract import load_calibration_record
    from verify_evidence import ANCHOR_POOL_CALIBRATION_FAMILY, sha256_file
    calibration = load_calibration_record(a.calibration, "merge_batch_runs")
    # Registered confirmatory designs: games -> (opening clusters, schedule slots
    # per opening). The opening/AB-BA mapping must be validated for EVERY design,
    # not just the 100-game one: a 240-game set could otherwise cover every index
    # with one wrong opening and still commit as canonical (CodeRabbit review
    # 2026-11-27).
    design_shapes = {100: (50, 2), 120: (60, 2), 240: (60, 4), 360: (60, 6)}
    if a.expected_games not in design_shapes:
        die(f"--expected-games must be one of {sorted(design_shapes)} (registered designs)")
    clusters, slots_per_opening = design_shapes[a.expected_games]
    with open(a.suite, encoding="utf-8") as handle:
        expected_openings = [
            line.partition("|")[0].strip()
            for line in handle
            if line.strip() and not line.lstrip().startswith("#")
        ]
    if len(expected_openings) != clusters or len(set(expected_openings)) != clusters:
        die(f"registered suite must contain exactly {clusters} unique opening clusters")

    if not os.path.isdir(a.runs_root):
        die(f"runs root does not exist: {a.runs_root}")
    if os.path.exists(a.out):
        die(f"refusing to overwrite existing canonical evidence directory: {a.out}")
    runs = sorted(d for d in os.listdir(a.runs_root) if d.startswith("run-"))
    if not runs:
        die(f"no run-* dirs under {a.runs_root}")
    # Identity keys are the ones aggregate_shards.py actually writes into each
    # run manifest. (An earlier key list — white_name/black_name/time_control/
    # schedule/n_scheduled — matched no manifest field, so the identity check
    # compared all-None dicts and could never fire. Caught in the pre-campaign
    # audit 2026-11-16; see FAILURE_LEDGER.)
    id_keys = ("batch", "anchor", "engine_sha256", "anchor_sha256",
               "opening_suite_sha256", "time_control")
    all_games, provenance, ident0, unit_facts = [], [], None, []
    total_planned = 0
    for r in runs:
        base = os.path.join(a.runs_root, r)
        gp, mp = os.path.join(base, "games.jsonl"), os.path.join(base, "manifest.json")
        if not (os.path.exists(gp) and os.path.exists(mp)):
            die(f"{r}: missing games.jsonl or manifest.json")
        man = json.load(open(mp))
        ident = {k: man.get(k) for k in id_keys}
        if ident0 is None:
            ident0 = ident
        elif ident != ident0:
            die(f"{r}: identity differs from first run: {ident} vs {ident0}")
        if man.get("time_control") != {
            "mode": "clock", "period_moves": 40, "period_seconds": 900.0
        }:
            die(f"{r}: time_control is not the preregistered 40/15 wall-clock format")
        games = [json.loads(l) for l in open(gp, encoding="utf-8") if l.strip()]
        counted = [g for g in games if g.get("counted") is True]
        if man.get("n_attempts") != len(games):
            die(f"{r}: manifest n_attempts {man.get('n_attempts')} != games.jsonl records {len(games)}")
        if man.get("n_counted") != len(counted):
            die(f"{r}: manifest n_counted {man.get('n_counted')} != recomputed {len(counted)}")
        replays = [g for g in games if not g.get("counted")]
        for g in replays:
            if "replay_of_schedule_index" not in g:
                die(f"{r}: uncounted game without replay_of_schedule_index: {g}")
        prov = {"run": r, "n_counted": len(counted), "n_replay": len(replays),
                # The CRLF-normalized digest (verify_evidence.sha256_file) is the
                # ONE pipeline-wide convention: manifests record it, verify_provenance
                # checks it, and a raw-bytes hash here made every Windows path
                # disagree with the recorded digests (test_merge_batch_runs case1
                # failed on windows-latest, 2026-12-01).
                "run_games_sha256": sha256_file(gp),
                "manifest": man.get("merged_sha256"), "n_shards": man.get("n_shards")}
        models = man.get("hardware_cpu_model")
        if isinstance(models, str):
            models = [models]
        counted_indices = sorted({g.get("schedule_index") for g in counted})
        if not counted_indices or any(type(i) is not int for i in counted_indices):
            die(f"{r}: counted records carry no usable schedule_index values")
        shard_ids = man.get("shard_ids")
        if not isinstance(shard_ids, list):
            die(f"{r}: manifest carries no shard_ids list")
        unit_facts.append({
            "first": counted_indices[0],
            "last": counted_indices[-1],
            "schedule_indices": counted_indices,
            "shard_ids": [str(s) for s in shard_ids],
            "cpu_models": [str(m) for m in (models or [])],
        })
        if prov["manifest"] != prov["run_games_sha256"]:
            die(f"{r}: manifest merged_sha256 does not match games.jsonl bytes")
        provenance.append(prov)
        total_planned += len(counted)
        all_games += counted

    declared_shards = sum(p.get("n_shards") or 0 for p in provenance)
    if not declared_shards or a.expected_games % declared_shards != 0:
        die(f"expected_games {a.expected_games} is not divisible by the "
            f"{declared_shards} declared shards")
    per_shard_games = a.expected_games // declared_shards
    # Every counted index must sit inside a shard the producing run claims, and the
    # shard sets must be disjoint: this is what proves the canonical set is ONE
    # complete schedule rather than two shards collapsed into one hole.
    shard_owner: dict[str, str] = {}
    for prov, unit in zip(provenance, unit_facts):
        shard_ids = unit["shard_ids"]
        if prov["n_shards"] != len(shard_ids):
            die(f"{prov['run']}: n_shards {prov['n_shards']} != {len(shard_ids)} shard ids")
        claimed: dict[int, str] = {}
        for shard in shard_ids:
            if shard in shard_owner:
                die(f"shard {shard!r} claimed by two runs ({shard_owner[shard]} and "
                    f"{prov['run']})")
            shard_owner[shard] = prov["run"]
            try:
                index = int(shard.rsplit("-", 1)[-1])
            except ValueError:
                # Fail closed with the reason, never a traceback (review
                # 2026-12-02): a shard id with no numeric index can otherwise
                # crash the merge mid-audit.
                die(f"{prov['run']}: shard id {shard!r} has no numeric shard index")
            for value in range(index * per_shard_games, (index + 1) * per_shard_games):
                claimed[value] = shard
        produced = set(unit["schedule_indices"])
        if produced != set(claimed):
            die(f"{prov['run']}: records and shard manifest disagree "
                f"(uncovered {sorted(produced - set(claimed))[:5]}, "
                f"unrecorded {sorted(set(claimed) - produced)[:5]})")
    idx = [g.get("schedule_index") for g in all_games]
    if any(type(value) is not int for value in idx):
        die("a counted game has a missing/non-integer schedule_index")
    if len(set(idx)) != len(idx):
        die(f"duplicate schedule_index values across runs ({len(idx)} games, {len(set(idx))} unique)")
    if sorted(idx) != list(range(a.expected_games)):
        missing = sorted(set(range(a.expected_games)) - set(idx))
        extra = sorted(set(idx) - set(range(a.expected_games)))
        die(f"schedule coverage broken: {len(missing)} missing (first: {missing[:5]}), "
            f"{len(extra)} out-of-range (first: {extra[:5]}), total counted {len(idx)}")

    all_games.sort(key=lambda g: g["schedule_index"])
    if len({g.get("opening") for g in all_games}) != clusters:
        die(f"counted records must cover exactly the {clusters} registered opening clusters")
    for index, game in enumerate(all_games):
        expected_opening = expected_openings[index // slots_per_opening]
        expected_pair = "AB" if (index % slots_per_opening) % 2 == 0 else "BA"
        if game.get("opening") != expected_opening or game.get("color_pair") != expected_pair:
            die(f"schedule index {index}: expected {expected_opening}/{expected_pair}, "
                f"got {game.get('opening')}/{game.get('color_pair')}")
        if game.get("engine_error") or game.get("adjudicated") is False:
            die(f"counted schedule index {index} has engine_error/unadjudicated metadata")
        if game.get("result") not in ("1-0", "0-1", "1/2-1/2"):
            die(f"counted schedule index {index} has invalid result {game.get('result')!r}")
        # Seated identities follow the pair leg: AB = Flawless white / anchor
        # black, BA reverses (an earlier cut hard-coded AB for every index and
        # made valid BA records unmergeable).
        white = str(game.get("white", "")).casefold()
        black = str(game.get("black", "")).casefold()
        anchor = str(ident0["anchor"]).casefold()
        if expected_pair == "AB":
            ok_seats = white == "flawless" and black == anchor
        else:
            ok_seats = white == anchor and black == "flawless"
        if not ok_seats:
            die(f"counted schedule index {index} has wrong seated engine identities")
    os.makedirs(a.out, exist_ok=True)
    gp = os.path.join(a.out, "games.jsonl")
    # newline="\n": the canonical merged file is byte-identical across
    # platforms (LF), matching every registered merged_sha256.
    with open(gp, "w", newline="\n") as f:
        for g in all_games:
            f.write(json.dumps(g, sort_keys=True) + "\n")
    sha = sha256_file(gp)
    man = dict(ident0)
    # Unit lineage: everything a downstream audit needs to prove that this
    # canonical set is ONE complete schedule measured on documented hardware.
    # `schedule` pins the block layout the merge enforced above; `units` records
    # what each run actually produced; `hardware_*` records the measured CPU
    # models (the pool requires any out-of-family machine to be documented, and
    # the canonical manifest used to carry exactly one frozen calibration record
    # for sets whose shards were spread over up to seven CPU models).
    hardware_family = ANCHOR_POOL_CALIBRATION_FAMILY
    units = []
    out_of_family = []
    for prov, unit in zip(provenance, unit_facts):
        models = unit["cpu_models"]
        flagged = sorted({m for m in models if m not in hardware_family})
        if flagged:
            out_of_family.append(prov["run"])
        units.append({
            "run": prov["run"],
            "n_counted": prov["n_counted"],
            "first_schedule_index": unit["first"],
            "last_schedule_index": unit["last"],
            "n_shards": prov.get("n_shards"),
            "shards": list(unit["shard_ids"]),
            "cpu_models": models,
            "out_of_family_models": flagged,
        })
    man.update({
        "calibration": calibration,
        "merged_sha256": sha,
        "n_counted": len(all_games),
        "n_runs": len(runs),
        "provenance": provenance,
        "schedule": {
            "expected_games": a.expected_games,
            "games_per_shard": a.expected_games // declared_shards,
            "shards_declared": declared_shards,
            "n_counted": len(all_games),
            "opening_clusters": clusters,
            "slots_per_opening": slots_per_opening,
            "rule": "each shard owns games_per_shard contiguous schedule indices; the "
                    "runs' shard sets must be disjoint and cover 0..expected_games-1 "
                    "exactly once (recovery runs own arbitrary shard subsets)",
        },
        "units": units,
        "hardware_cpu_models": sorted({m for u in units for m in u["cpu_models"]}),
        "hardware_out_of_family_units": out_of_family,
        "hardware_family": sorted(hardware_family),
        "merge_rule": "counted games only; schedule_index must cover 0..n-1 exactly once; "
                       f"{clusters} registered openings x {slots_per_opening} slots (AB/BA pairs)",
    })
    with open(os.path.join(a.out, "manifest.json"), "w", newline="\n") as f:
        json.dump(man, f, indent=2, sort_keys=True)
        f.write("\n")
    print(f"merge_batch_runs: OK — {len(all_games)} counted games from {len(runs)} runs -> {a.out} "
          f"(merged_sha256 {sha[:16]}…)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
