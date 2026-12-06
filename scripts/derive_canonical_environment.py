#!/usr/bin/env python3
"""derive_canonical_environment.py — append measured environment facts to canonical evidence.

WHY THIS EXISTS
---------------
Every canonical batch manifest carries exactly ONE `calibration` block — the
frozen runner-calibration record (`benches/rating-calibration-record.json`:
Stockfish 10 bench, 3,939,338 nodes, factor_k 1.0291). That record describes ONE
machine. The committed confirmatory evidence, however, was produced by 11 runs
whose own manifests record measured CPU-model lists spanning up to SEVEN
distinct models inside a single canonical set — including out-of-family silicon
(AMD EPYC 7763 = Zen 3, Intel Xeon Platinum 6973P-C = Raptor Lake class) that
never ran the calibration bench. So the committed calibration record does not
describe the machines that actually played most of the games.

The registered policy (benches/anchor-pool.json `calibration`, RATING_PROTOCOL
§9) is: batches play the registered 40/15 wall-clock TC, the runner deviation
from the i7-4770K equivalence is DOCUMENTED in the manifest, and the two null
controls experimentally validate score transferability. An undocumented
environment is therefore a documentation defect, not a reason to discard
evidence — but it must not be silently assumed away either.

FAIL-CLOSED CONTRACT
--------------------
`verify_evidence.verify_merge_identity` refuses a canonical set that mixes
out-of-family hardware unless the canonical manifest records it in
`hardware_out_of_family_units`. This tool derives the audit fields from the
committed run directories and writes them into the canonical manifest WITHOUT
touching the raw evidence:

  * `games.jsonl`            — never rewritten (merged_sha256 stays valid)
  * `provenance`             — never rewritten (already committed; it is the
                               merge record and stays the historical source)
  * `units`, `schedule`, `hardware_*`  — ADDED (derived facts + the schedule
                               contract the merge enforced)
  * if a derived value contradicts a committed value, the tool REFUSES; a
    correction would be an append-only addendum, never an in-place edit.

The command is idempotent: running it twice changes nothing the second time.

Usage:
  python3 scripts/derive_canonical_environment.py --write
  python3 scripts/derive_canonical_environment.py --check   # CI / audit mode
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from verify_evidence import (  # noqa: E402
    ANCHOR_POOL_CALIBRATION_FAMILY,
    EvidenceError,
    load_json,
    provenance_units,
    provenance_runs_root,
    shard_block,
)

CANONICAL_GLOB = os.path.join("benches", "evidence", "batch*", "*", "manifest.json")


def derive(label: str, man: dict, games_path: str) -> dict:
    """Derive the audit fields a canonical manifest must carry."""
    provenance = man.get("provenance")
    if not isinstance(provenance, list) or not provenance:
        raise EvidenceError(f"{label}: canonical manifest carries no provenance list")
    runs_root = provenance_runs_root(games_path)
    units = provenance_units(label, games_path, runs_root, provenance)
    if units is None:
        raise EvidenceError(
            f"{label}: the committed run directories named by provenance are not all "
            f"present under {runs_root}; cannot derive the measured environment")

    expected = man.get("n_counted")
    if type(expected) is not int or expected <= 0:
        raise EvidenceError(f"{label}: manifest carries no usable n_counted")
    declared_shards = sum(unit["n_shards"] for unit in units)
    if not declared_shards or expected % declared_shards != 0:
        raise EvidenceError(
            f"{label}: n_counted {expected} is not divisible by the {declared_shards} "
            f"declared shards")
    per_shard = expected // declared_shards

    # Recovery runs own arbitrary (non-contiguous) shard subsets, so the contract
    # is checked per shard, exactly as the verifier does it.
    seen: dict[int, str] = {}
    unit_rows = []
    out_of_family = []
    for prov, unit in zip(provenance, units):
        indices = unit["schedule_indices"]
        claimed: dict[int, str] = {}
        for shard in unit["shard_ids"]:
            start, width = shard_block(shard, per_shard)
            for value in range(start, start + width):
                if value in claimed:
                    raise EvidenceError(
                        f"{label}: run {unit['run']} claims schedule index {value} twice")
                claimed[value] = shard
        if sorted(indices) != sorted(claimed):
            stray = sorted(set(indices) - set(claimed))
            short = sorted(set(claimed) - set(indices))
            raise EvidenceError(
                f"{label}: run {unit['run']} records and shard manifest disagree "
                f"(uncovered records {stray[:5]}, unrecorded slots {short[:5]})")
        for value in indices:
            if value in seen:
                raise EvidenceError(
                    f"{label}: schedule index {value} produced by two units "
                    f"({seen[value]} and {unit['run']})")
            seen[value] = unit["run"]
        models = unit["cpu_models"]
        if not models:
            raise EvidenceError(
                f"{label}: run {unit['run']} records no measured CPU model")
        flagged = sorted({m for m in models if m not in ANCHOR_POOL_CALIBRATION_FAMILY})
        if flagged:
            out_of_family.append(unit["run"])
        unit_rows.append({
            "run": unit["run"],
            "n_counted": prov.get("n_counted"),
            "first_schedule_index": min(indices),
            "last_schedule_index": max(indices),
            "n_shards": unit["n_shards"],
            "shards": list(unit["shard_ids"]),
            "schedule_indices": sorted(indices),
            "cpu_models": models,
            "out_of_family_models": flagged,
        })

    coverage = sorted(seen)
    if coverage != list(range(expected)):
        missing = sorted(set(range(expected)) - set(coverage))
        raise EvidenceError(
            f"{label}: schedule coverage broken — {len(missing)} indices missing "
            f"(first: {missing[:5]})")
    return {
        "schedule": {
            "expected_games": expected,
            "games_per_shard": per_shard,
            "shards_declared": declared_shards,
            "rule": "each shard owns games_per_shard contiguous schedule indices; the "
                    "runs' shard sets must be disjoint and cover 0..expected_games-1 "
                    "exactly once (recovery runs own arbitrary shard subsets)",
        },
        "units": unit_rows,
        "hardware_cpu_models": sorted({m for u in unit_rows for m in u["cpu_models"]}),
        "hardware_out_of_family_units": out_of_family,
        "hardware_family": sorted(ANCHOR_POOL_CALIBRATION_FAMILY),
        "hardware_provenance": {
            "source": "derived from the committed run-<id> manifests' measured "
                      "hardware_cpu_model lists (scripts/derive_canonical_environment.py)",
            "calibration_record_scope": "the single `calibration` block is the frozen "
                                        "runner-calibration reference; it describes the "
                                        "documented family, not every machine that played",
            "policy": "benches/anchor-pool.json `calibration` + RATING_PROTOCOL §9: a "
                      "documented deviation is allowed; transferability is validated by "
                      "the two registered null controls",
        },
    }


def overlap_merge(committed, derived, where: str):
    """Overlap-compare derived audit facts with committed manifest facts.

    Only SHARED facts are compared: producer-only fields are kept verbatim,
    derived-only fields are additions, and a shared field whose committed value
    disagrees with the derived one is a contradiction. Lists of dicts align by
    the `run` key when both sides carry one, else positionally, and must have
    equal length. Returns (merged, conflicts): `merged` is `committed` with the
    missing derived facts added and nothing removed; `conflicts` names the
    paths whose committed value contradicts the derived one.
    """
    conflicts: list[str] = []
    if isinstance(derived, dict):
        if not isinstance(committed, dict):
            return committed, [f"{where}: committed value is not an object"]
        merged = dict(committed)
        for key, dval in derived.items():
            if key not in merged:
                merged[key] = dval
            else:
                merged[key], sub = overlap_merge(committed[key], dval, f"{where}.{key}")
                conflicts.extend(sub)
        return merged, conflicts
    if isinstance(derived, list) and derived and all(isinstance(x, dict) for x in derived):
        if not isinstance(committed, list) or len(committed) != len(derived):
            return committed, [f"{where}: rows cannot be aligned with the derived rows"]
        keyed = (all(isinstance(c, dict) and "run" in c for c in committed)
                 and all("run" in d for d in derived))
        if keyed and [c["run"] for c in committed] != [d["run"] for d in derived]:
            return committed, [f"{where}: run lineage disagrees with the derived rows"]
        merged_rows = []
        for i, (crow, drow) in enumerate(zip(committed, derived)):
            mrow, sub = overlap_merge(crow, drow, f"{where}[{i}]")
            conflicts.extend(sub)
            merged_rows.append(mrow)
        return merged_rows, conflicts
    if committed != derived:
        return committed, [where]
    return committed, conflicts


def check_or_write(paths: list[str], write: bool) -> int:
    problems = 0
    for path in sorted(paths):
        label = path.split("evidence/", 1)[-1]
        man = load_json(path)
        games_path = os.path.join(os.path.dirname(path), "games.jsonl")
        try:
            derived = derive(label, man, games_path)
        except EvidenceError as exc:
            print(f"derive: FAIL — {exc}", file=sys.stderr)
            problems += 1
            continue
        # Overlap comparison (review 2026-12-05): producer-only fields stay,
        # derived-only facts are added, and only a shared fact whose committed
        # value disagrees with the derived one conflicts. The previous
        # whole-object block comparison classified schema additions (the merge
        # tool's schedule.n_counted/opening_clusters/slots_per_opening, the
        # derived units' schedule_indices) as conflicting evidence, so --write
        # could never add audit fields to a producer-shaped manifest.
        merged = dict(man)
        conflicts: list[str] = []
        additions: dict[str, object] = {}
        for key, value in derived.items():
            if key in man:
                merged[key], sub = overlap_merge(man[key], value, key)
                conflicts.extend(sub)
                if merged[key] != man[key]:
                    additions[key] = merged[key]
            else:
                merged[key] = value
                additions[key] = value
        if conflicts:
            print(
                f"derive: CONFLICT {label} — committed fields disagree with the "
                f"derived values: {sorted(set(conflicts))}; leaving the manifest unchanged",
                file=sys.stderr)
            problems += 1
            continue
        if not additions:
            print(f"derive: OK (unchanged) {label}")
            continue
        # --write only ADDS missing derived facts and never rewrites raw
        # evidence or producer-only fields (review 2026-12-02): a contradiction
        # is handled above and leaves the manifest untouched.
        if not write:
            print(
                f"derive: STALE {label} — missing audit facts in: "
                f"{sorted(additions)}", file=sys.stderr)
            problems += 1
            continue
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(merged, handle, indent=2, sort_keys=True)
            handle.write("\n")
        print(f"derive: WROTE {label} — added audit facts in {sorted(additions)}")
    return 1 if problems else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--write", action="store_true",
                    help="write the derived fields into the canonical manifests "
                         "(never rewrites raw evidence or provenance)")
    ap.add_argument("--paths", nargs="*", default=None,
                    help="explicit canonical manifest paths (default: every "
                         "benches/evidence/batch*/<anchor>/manifest.json)")
    args = ap.parse_args()
    paths = args.paths if args.paths is not None else sorted(glob.glob(CANONICAL_GLOB))
    if not paths:
        print("derive: no canonical manifests found", file=sys.stderr)
        return 1
    return check_or_write(paths, args.write)


if __name__ == "__main__":
    raise SystemExit(main())
