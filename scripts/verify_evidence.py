#!/usr/bin/env python3
"""verify_evidence.py — fail-closed verification of COMMITTED raw evidence.

The evidence bot (rating-run `evidence` job / evidence-bridge) commits, per
(batch, label): games.jsonl (raw per-game records) and manifest.json (identity
+ counts + merged_sha256), produced by the strict aggregator from hash-verified
runner artifacts. This tool re-verifies that committed evidence against the
preregistered gate plan (benches/gate-plan.json) and the frozen anchor pool:

  * every planned (batch, anchor) evidence directory exists
  * manifest identity: engine/anchor binary SHA-256, opening-suite SHA-256, TC
  * merged_sha256 matches the committed games.jsonl bytes
  * game-record integrity: valid results, counted flag consistency, no
    duplicate (shard_id, schedule_index, replay_depth), engine-error accounting
  * counted-game totals vs the plan's minimum
  * SEATING: every counted record must name the two engines the plan registered
    for that evidence, on the side the schedule says they sat on. The record's
    `white`/`black` fields are what the estimator uses to decide which side is
    the focus engine, so a record whose seating is inverted silently inverts
    the score — and an anchor-vs-anchor control with its two engines swapped
    would still pass every hash, digest, replay and schedule check.
  * PROVENANCE: a canonical batch manifest must account for every counted game
    it holds. Its `provenance` list must total exactly `n_counted`, each entry
    must name the committed `run-<id>` directory it came from, that directory's
    own `games.jsonl` digest must match the entry's recorded
    `run_games_sha256` (so a rewritten run file cannot silently keep a stale
    provenance entry), and no run directory may be claimed by two different
    canonical merges of the same (batch, anchor). Without this, a canonical
    manifest whose evidence skipped a shard was indistinguishable from a
    complete 240-game set: both counted 240 and both hashed consistently.
  * REPLAY: every counted record replays as a legal chess game on a fresh
    python-chess board, ends at the fen it records, and its recorded `result`
    is the outcome the rules actually prove (scripts/replay_verify.py)
  * control evidence paths exist and carry counted games

Exit 0 only if everything verifies. Any mismatch exits non-zero with the exact
reason. Nothing here computes a rating — the estimator recomputes from these
same files; this tool only proves the files are the ones the plan registered.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from reduced_sample import SampleDesignError, validate_counted_sample
from replay_verify import ReplayError, verify_evidence_file


class EvidenceError(Exception):
    pass


# CPU models the registered runner calibration (benches/anchor-pool.json,
# `calibration` block = Stockfish 10 bench on the GitHub-hosted ubuntu-24.04
# pool) actually measured. The pool documents the hosted fleet as MIXED
# (docs/ENVIRONMENT.md) and requires any deviation to be *documented*, so this
# set is the documented family, not an identity field: an out-of-family machine
# may still have played counted games, but only when the canonical manifest
# records that unit in `hardware_out_of_family_units`.
ANCHOR_POOL_CALIBRATION_FAMILY = frozenset({
    "AMD EPYC 7763 64-Core Processor",
    "AMD EPYC 9V45 96-Core Processor",
    "AMD EPYC 9V74 80-Core Processor",
    # Xeon 6973P-C and Platinum 8370C appear in committed run manifests but the
    # registered calibration never measured them (the fleet record is
    # 7763/9V45/9V74/8573C/6975P-C); keep them out of the family so the gate
    # reports them instead of assuming them.
    "INTEL(R) XEON(R) PLATINUM 8573C",
    "Intel(R) Xeon(R) 6975P-C",
})


def sha256_file(path: str) -> str:
    """Platform-independent file digest.

    Reads in binary mode and normalizes Windows CRLF line endings to LF so the
    digest matches the git-normalized content recorded in provenance, regardless
    of the checkout's ``core.autocrlf`` setting (actions/checkout defaults to
    true on Windows, which would otherwise CRLF-ify committed LF files and break
    every ``run_games_sha256`` / ``merged_sha256`` / suite digest check).
    """
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk.replace(b"\r\n", b"\n"))
    return h.hexdigest()


def load_json(path: str) -> dict:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise EvidenceError(f"cannot read {path}: {e}") from e


def provenance_runs_root(games_path: str) -> str:
    """Committed run-directory root that a canonical batch must stay traceable to.

    Canonical evidence lives at `benches/evidence/batch<Y>/<anchor>/`; the raw
    runs it was merged from live at
    `benches/evidence/confirmatory/batch<Y>/<anchor>/run-<id>/`.
    """
    canonical = os.path.dirname(games_path)
    anchor = os.path.basename(canonical)
    batch = os.path.basename(os.path.dirname(canonical))
    root = os.path.join(os.path.dirname(os.path.dirname(canonical)), "confirmatory", batch, anchor)
    return root


def provenance_units(label: str, games_path: str, runs_root: str | None,
                     provenance: list) -> list | None:
    """Ordered per-run evidence for `verify_merge_identity` (None when unavailable).

    The units are the committed `run-<id>` directories named by provenance, in
    commit order (which is the order they were merged in). Each carries the
    *measured* facts a merge audit needs: the schedule indices that run's own
    records contain, its declared and recorded shard ids, and the CPU models the
    run's shards reported. Everything is read from committed bytes, so the audit
    is reproducible from the repository alone.
    """
    if runs_root is None:
        return None
    units = []
    for entry in provenance:
        run_name = entry.get("run")
        base = os.path.join(runs_root, run_name)
        run_games = os.path.join(base, "games.jsonl")
        run_manifest = os.path.join(base, "manifest.json")
        if not (os.path.exists(run_games) and os.path.exists(run_manifest)):
            return None
        man = load_json(run_manifest)
        indices = []
        for line in open(run_games, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except ValueError as e:
                raise EvidenceError(f"{label}: run {run_name} games.jsonl unparseable: {e}") from e
            if record.get("counted") is True:
                indices.append(record.get("schedule_index"))
        if any(type(i) is not int for i in indices):
            raise EvidenceError(
                f"{label}: run {run_name} has a counted record without an integer "
                f"schedule_index")
        if len(indices) != len(set(indices)):
            dup = sorted({i for i in indices if indices.count(i) > 1})
            # Each scheduled game is recorded exactly once: a duplicated
            # schedule_index must fail verification here, not be silently
            # collapsed by the set conversion below (review 2026-12-02).
            raise EvidenceError(
                f"{label}: run {run_name} has duplicate counted schedule_index "
                f"values {dup[:5]}; each scheduled game is recorded exactly once")
        shard_ids = man.get("shard_ids")
        if not isinstance(shard_ids, list) or any(not isinstance(x, str) for x in shard_ids):
            raise EvidenceError(f"{label}: run {run_name} carries no usable shard_ids list")
        models = man.get("hardware_cpu_model")
        if isinstance(models, str):
            models = [models]
        units.append({
            "run": run_name,
            "schedule_indices": sorted(indices),
            "shard_ids": list(shard_ids),
            "n_shards": man.get("n_shards"),
            "cpu_models": [str(m) for m in (models or [])],
        })
    return units


def verify_seating(label: str, records: list, white_engine: str, black_engine: str,
                   color_pair_field: bool = True) -> dict:
    """Fail-closed seating audit: which engine sat on which side, per colour pair."""
    if not color_pair_field:
        # A control whose records carry no AB/BA label: the seating requirement is
        # that every counted game seats exactly the two registered engines, in one
        # of the two orders, and that both orders actually occur (a control played
        # with one fixed seating is not colour-balanced).
        wanted = {(white_engine, black_engine), (black_engine, white_engine)}
        observed = {(r.get("white"), r.get("black")) for r in records
                    if r.get("counted") is True}
        if not observed:
            raise EvidenceError(f"{label}: no counted records to audit seating on")
        if not observed <= wanted:
            raise EvidenceError(
                f"{label}: seated {sorted(map(str, observed - wanted))}, not the registered "
                f"{white_engine!r}/{black_engine!r} in either order")
        if white_engine != black_engine and observed != wanted:
            raise EvidenceError(
                f"{label}: only one seating occurred ({sorted(map(str, observed))}); the "
                f"control must be colour-balanced")
        return {"color_pairs": {"AB+BA": sorted(map(list, observed))}}

    seats: dict[str, set] = {}
    for record in records:
        if record.get("counted") is not True:
            continue
        pair = str(record.get("color_pair"))
        seats.setdefault(pair, set()).add((record.get("white"), record.get("black")))
    if not seats:
        raise EvidenceError(f"{label}: no counted records to audit seating on")
    for pair, observed in seats.items():
        if len(observed) != 1:
            raise EvidenceError(
                f"{label}: colour_pair {pair} carries more than one seating: "
                f"{sorted(map(str, observed))}")
        white, black = next(iter(observed))
        if white_engine == black_engine:
            # Self-match or anchor-vs-anchor with one name: the two names must be
            # exactly the registered pair, in either seat.
            if (white, black) not in {(white_engine, black_engine),
                                      (black_engine, white_engine)}:
                raise EvidenceError(
                    f"{label}: colour_pair {pair} seated {white!r}/{black!r}, not the "
                    f"registered {white_engine!r}/{black_engine!r}")
            continue
        expected = (white_engine, black_engine) if pair == "AB" else (black_engine, white_engine)
        if pair not in ("AB", "BA"):
            raise EvidenceError(f"{label}: unexpected colour_pair label {pair!r}")
        if (white, black) != expected:
            raise EvidenceError(
                f"{label}: colour_pair {pair} seated {white!r} (white) / {black!r} (black), "
                f"but the registered schedule seats {expected[0]!r} / {expected[1]!r}")
    return {"color_pairs": {pair: list(observed)[0] for pair, observed in seats.items()}}


def verify_provenance(label: str, man: dict, games_path: str,
                      runs_root: str | None = None) -> dict:
    """Fail-closed provenance audit of a canonical batch manifest."""
    provenance = man.get("provenance")
    n_counted = man.get("n_counted")
    if not isinstance(provenance, list) or not provenance:
        raise EvidenceError(
            f"{label}: canonical manifest carries no provenance list — a merged canonical "
            f"batch must record which run-<id> directories its counted games came from")
    total = 0
    runs = []
    for entry in provenance:
        if not isinstance(entry, dict):
            raise EvidenceError(f"{label}: provenance entry is not an object: {entry!r}")
        run_name = entry.get("run")
        if not isinstance(run_name, str) or not run_name.startswith("run-"):
            raise EvidenceError(
                f"{label}: provenance entry names no run-<id> directory: {run_name!r}")
        if run_name in runs:
            raise EvidenceError(f"{label}: run {run_name} appears twice in provenance")
        runs.append(run_name)
        entry_counted = entry.get("n_counted")
        if type(entry_counted) is not int or entry_counted < 0:
            raise EvidenceError(
                f"{label}: provenance entry {run_name} has no non-negative integer n_counted")
        total += entry_counted
        digest = entry.get("run_games_sha256")
        if not isinstance(digest, str) or len(digest) != 64:
            raise EvidenceError(
                f"{label}: provenance entry {run_name} carries no run_games_sha256 digest")
        if runs_root is not None:
            run_games = os.path.join(runs_root, run_name, "games.jsonl")
            run_manifest = os.path.join(runs_root, run_name, "manifest.json")
            if not os.path.exists(run_games):
                raise EvidenceError(
                    f"{label}: provenance names {run_name}, but {run_games} is not "
                    f"committed — canonical evidence must stay traceable to its raw runs "
                    f"(merge_batch_runs.py writes exactly this directory tree)")
            actual = sha256_file(run_games)
            if actual != digest:
                raise EvidenceError(
                    f"{label}: run {run_name} games.jsonl digest {actual} != the "
                    f"run_games_sha256 {digest} recorded in the canonical provenance")
            run_man = load_json(run_manifest)
            if run_man.get("n_counted") != entry_counted:
                raise EvidenceError(
                    f"{label}: provenance claims {entry_counted} counted games from "
                    f"{run_name}, but its own manifest records {run_man.get('n_counted')}")
            if run_man.get("engine_sha256") != man.get("engine_sha256"):
                raise EvidenceError(
                    f"{label}: run {run_name} was produced by engine "
                    f"{run_man.get('engine_sha256')}, not {man.get('engine_sha256')}")
            if run_man.get("opening_suite_sha256") != man.get("opening_suite_sha256"):
                raise EvidenceError(
                    f"{label}: run {run_name} used a different opening suite")
    if total != n_counted:
        raise EvidenceError(
            f"{label}: provenance accounts for {total} counted games but the manifest "
            f"reports n_counted {n_counted} — the merge lost or double-counted a run")
    return {"runs": runs, "provenance_counted": total}


SHARD_ID_RE = re.compile(r"^(?P<prefix>.+)-(?P<index>\d+)$")


def shard_block(shard_id: str, per_shard: int) -> tuple[int, int]:
    """Map a shard id to the schedule block it must have produced.

    `scripts/match.py` schedules openings opening-major and the dispatch slices
    the schedule into one shard per opening cluster, so shard `i` owns exactly
    `[i * per_shard, (i + 1) * per_shard)`. The shard id's trailing integer is
    the shard index (e.g. `confirmatory-A-akimbo-0.1.1-11` -> 11).
    """
    match = SHARD_ID_RE.match(shard_id or "")
    if not match:
        raise EvidenceError(
            f"shard id {shard_id!r} does not end in a numeric shard index")
    index = int(match.group("index"))
    return index * per_shard, per_shard


def verify_reconstructed_merge(label: str, games_path: str, runs_root: str,
                               provenance: list) -> dict:
    """Reconstruct the deterministic merge from the named runs and compare.

    The byte digests prove only that each file was not edited after it was
    written: they do not prove the canonical games ARE the merge of the named
    runs. This rebuilds the canonical rows exactly as merge_batch_runs.py
    writes them (each run's counted records) and requires record-for-record
    equality with the committed canonical games.jsonl — rejecting changed,
    missing or additional canonical records while unchanged canonical evidence
    passes (review 2026-12-02).
    """
    expected: list[dict] = []
    for entry in provenance:
        run_name = entry.get("run")
        run_games = os.path.join(runs_root, run_name, "games.jsonl")
        with open(run_games, encoding="utf-8") as handle:
            for ln, raw in enumerate(handle, 1):
                if not raw.strip():
                    continue
                try:
                    rec = json.loads(raw)
                except ValueError as e:
                    raise EvidenceError(
                        f"{label}: {run_name}:{ln}: unparseable record: {e}") from e
                if rec.get("counted") is True:
                    expected.append(rec)
    actual: list[dict] = []
    with open(games_path, encoding="utf-8") as handle:
        for ln, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            try:
                actual.append(json.loads(raw))
            except ValueError as e:
                raise EvidenceError(
                    f"{label}: games.jsonl:{ln}: unparseable record: {e}") from e
    if len(actual) != len(expected):
        raise EvidenceError(
            f"{label}: canonical games.jsonl holds {len(actual)} records but the "
            f"named runs merge to {len(expected)} — canonical evidence must be "
            f"exactly the deterministic merge of its provenance runs")
    expected.sort(key=lambda r: r.get("schedule_index"))
    actual.sort(key=lambda r: r.get("schedule_index"))
    for i, (a, e) in enumerate(zip(actual, expected)):
        if a != e:
            raise EvidenceError(
                f"{label}: canonical record {i} (schedule_index "
                f"{a.get('schedule_index')!r}) differs from the deterministic merge "
                f"of the named runs — changed, missing or additional canonical "
                f"records are rejected")
    return {"records_compared": len(actual)}


def verify_merge_identity(label: str, man: dict, provenance_report: dict | None,
                          runs_root: str | None, units: list | None) -> dict:
    """Fail-closed audit of what a canonical merge actually mixed together.

    Provenance alone proves *which* runs a canonical set was merged from; it does
    not prove the merge was a single schedule. Three properties are required and
    were previously unchecked, so a corrupt canonical set could pass:

    * **Schedule identity.** Every unit (a run directory) must have produced a
      disjoint, contiguous block of `schedule_index` values, and their union must
      be exactly `0..expected-1`. The committed invariant is one direction: a
      shard set is a contiguous slice of the opening-major schedule, so unit `j`
      of `n` owns `[j * per_unit, (j + 1) * per_unit)`. Without this, a canonical
      file whose counted records were silently re-labelled (or whose units were
      permuted, duplicated, or short by a whole shard) still satisfied every
      byte-level digest, because each digest only proves the file was not edited
      after it was written.
    * **Shard identity.** `n_shards` must equal the number of distinct shard ids,
      and no shard id may be claimed by two units. A merged canonical set that
      reused a shard artifact (same shard played twice into different schedule
      slots) would otherwise satisfy both the per-unit digests and the per-run
      counted totals.
    * **Single measurement environment.** The units must have produced the
      canonical set on the same machine class. The committed evidence shows
      measured run-hardware lists spanning up to seven CPU models inside ONE
      canonical set (out-of-family AMD EPYC 7763 / Ryzen-9-class 6973P against the
      in-family EPYC 9V45/9V74/Xeon 6975P), while the canonical manifest records
      exactly one frozen calibration record — so the committed calibration proves
      one machine that did not play all of the games. The registered decision
      (benches/anchor-pool.json `calibration`, RATING_PROTOCOL §9) is that a
      *documented* deviation is acceptable, so an out-of-family unit is allowed
      only when the set explicitly records it in `hardware_out_of_family_units`;
      an undocumented one fails closed.

    `units` is the ordered list of unit information dicts built from the run
    manifests; `None` means the caller has no unit evidence (the unit-carrying
    checks are then reported as unavailable rather than silently passing).
    """
    report = {"schedule_blocks": None, "shard_identity": None,
              "hardware": None, "unavailable": []}
    if provenance_report is None or runs_root is None or units is None:
        report["unavailable"] = ["schedule_blocks", "shard_identity", "hardware"]
        return report

    # 1. Schedule identity: contiguous disjoint blocks covering 0..n-1.
    schedule = man.get("schedule") or {}
    expected = schedule.get("expected_games")
    per_shard = (schedule.get("games_per_shard") if schedule.get("games_per_shard")
                 is not None else schedule.get("games_per_unit"))
    if type(expected) is not int or expected <= 0 or type(per_shard) is not int or per_shard <= 0:
        raise EvidenceError(
            f"{label}: canonical manifest carries no usable schedule contract "
            f"(schedule.expected_games / schedule.games_per_shard), so the merge cannot be "
            f"proved to be one complete schedule; got {schedule!r}")
    if schedule.get("n_counted") is not None and schedule["n_counted"] != man.get("n_counted"):
        raise EvidenceError(
            f"{label}: schedule contract covers {schedule['n_counted']} games but the "
            f"manifest counts {man.get('n_counted')}")
    # A shard is one opening cluster = `games_per_shard` counted games, and the
    # shards of a set must tile the schedule exactly once.
    declared_shards = sum(unit["n_shards"] for unit in units)
    if per_shard * declared_shards != expected:
        raise EvidenceError(
            f"{label}: schedule contract {expected} games over {declared_shards} shards "
            f"does not divide into {per_shard} games per shard")
    index_owner: dict[int, int] = {}
    blocks = []
    for unit_index, unit in enumerate(units):
        indices = unit["schedule_indices"]
        # Recovery runs own arbitrary, non-contiguous shard sets (run 46573997411
        # is shards {5, 11}), so ownership is NOT a positional block of provenance
        # order. What must hold is the union: disjoint, complete, and — because a
        # shard is a contiguous slice of the opening-major schedule — every
        # produced index must lie inside one of the shards the unit claims.
        claimed = set()
        for shard in unit["shard_ids"]:
            start, width = shard_block(shard, per_shard)
            if start + width > expected:
                raise EvidenceError(
                    f"{label}: shard {shard!r} maps to schedule [{start}..{start + width - 1}] "
                    f"outside the registered 0..{expected - 1}")
            claimed.update(range(start, start + width))
        stray = [value for value in indices if value not in claimed]
        if stray:
            raise EvidenceError(
                f"{label}: run {unit['run']} produced schedule indices {stray[:6]} that its "
                f"own shard ids do not cover — the records and the shard manifest disagree")
        short = sorted(claimed - set(indices))
        if short:
            raise EvidenceError(
                f"{label}: run {unit['run']} claims shard(s) covering schedule indices "
                f"{short[:6]} but produced no counted record for them")
        for value in indices:
            if value in index_owner:
                raise EvidenceError(
                    f"{label}: schedule index {value} was produced by two units "
                    f"({units[index_owner[value]]['run']} and {unit['run']})")
            index_owner[value] = unit_index
        blocks.append({"run": unit["run"],
                       "first": min(indices) if indices else None,
                       "last": max(indices) if indices else None,
                       "n": len(indices),
                       "shards": list(unit["shard_ids"])})
    if sorted(index_owner) != list(range(expected)):
        missing = sorted(set(range(expected)) - set(index_owner))
        raise EvidenceError(
            f"{label}: schedule coverage broken — {len(missing)} indices missing "
            f"(first: {missing[:5]})")
    report["schedule_blocks"] = blocks

    # 2. Shard identity: declared counts agree, and no shard is claimed twice.
    shard_owner: dict[str, str] = {}
    for unit in units:
        run_name, shard_ids = unit["run"], unit["shard_ids"]
        if unit["n_shards"] != len(shard_ids):
            raise EvidenceError(
                f"{label}: run {run_name} declares n_shards {unit['n_shards']} but "
                f"carries {len(shard_ids)} shard ids")
        for shard in shard_ids:
            if shard in shard_owner:
                raise EvidenceError(
                    f"{label}: shard {shard!r} is claimed by two units "
                    f"({shard_owner[shard]} and {run_name}) — a merged set may not replay "
                    f"the same shard into different schedule slots")
            shard_owner[shard] = run_name
    total_shards = sum(unit["n_shards"] for unit in units)
    if len(shard_owner) != total_shards:
        raise EvidenceError(
            f"{label}: {total_shards} declared shards but {len(shard_owner)} distinct shard "
            f"ids across the merged units")
    report["shard_identity"] = {"units": len(units), "distinct_shards": len(shard_owner)}

    # 3. Single measurement environment (documented deviation only).
    family = ANCHOR_POOL_CALIBRATION_FAMILY
    allowed = man.get("hardware_out_of_family_units") or []
    if not isinstance(allowed, list):
        raise EvidenceError(
            f"{label}: hardware_out_of_family_units must be a list of run names, got "
            f"{allowed!r}")
    if len(set(allowed)) != len(allowed):
        raise EvidenceError(f"{label}: hardware_out_of_family_units lists a unit twice")
    unknown = [name for name in allowed if name not in {u["run"] for u in units}]
    if unknown:
        raise EvidenceError(
            f"{label}: hardware_out_of_family_units names runs that are not in the "
            f"provenance: {unknown}")
    per_unit_hardware = []
    for unit in units:
        models = unit["cpu_models"]
        if not models or any(m in ("None", "unknown", "") for m in models):
            raise EvidenceError(
                f"{label}: run {unit['run']} carries no usable CPU model record: {models!r}")
        out_of_family = sorted({m for m in models if m not in family})
        documented = unit["run"] in allowed
        if out_of_family and not documented:
            raise EvidenceError(
                f"{label}: run {unit['run']} was measured on out-of-family hardware "
                f"{out_of_family} but the canonical manifest does not document it — a "
                f"canonical set's calibration record must describe the machines that "
                f"actually played it (document the unit in "
                f"hardware_out_of_family_units, or re-derive the calibration)")
        per_unit_hardware.append({"run": unit["run"], "models": models,
                                  "out_of_family": out_of_family,
                                  "documented": documented})
    report["hardware"] = {"registered_family": sorted(family),
                          "units": per_unit_hardware,
                          "documented_out_of_family": list(allowed)}
    return report


def verify_merged_evidence(label: str, games_path: str, manifest_path: str,
                           plan_entry: dict, white_sha256: str, black_sha256: str,
                           min_games: int, exact_games: int | None = None,
                           required_openings: int | None = None,
                           games_per_opening: int | None = None,
                           expected_openings: list[str] | None = None,
                           openings_book: dict[str, list[str]] | None = None,
                           replay: bool = True,
                           runs_root: str | None = None,
                           seating: tuple[str, str] | None = None,
                           color_pair_field: bool = True) -> dict:
    if not os.path.exists(games_path):
        raise EvidenceError(f"{label}: missing {games_path}")
    if not os.path.exists(manifest_path):
        raise EvidenceError(f"{label}: missing {manifest_path}")
    man = load_json(manifest_path)

    # Calibration record (registered contract: anchor-pool.json calibration block,
    # RATING_PROTOCOL §9 records; implemented in scripts/calibration_contract.py).
    # Fail closed: a manifest without a complete, self-consistent runner-calibration
    # record cannot serve the gate.
    from calibration_contract import CalibrationError, validate_calibration_record
    if "calibration" not in man:
        raise EvidenceError(
            f"{label}: manifest carries no calibration block — the registered contract "
            f"documents the runner's i7-4770K equivalence in every batch manifest")
    try:
        validate_calibration_record(man["calibration"], label)
    except CalibrationError as exc:
        raise EvidenceError(str(exc)) from exc

    # Identity vs plan: the manifest must carry the exact frozen hashes of the
    # two seated sides (white first, black second).
    if man.get("engine_sha256") != white_sha256:
        raise EvidenceError(f"{label}: manifest white/engine hash {man.get('engine_sha256')} "
                            f"!= frozen {white_sha256}")
    if man.get("anchor_sha256") != black_sha256:
        raise EvidenceError(f"{label}: manifest black/anchor hash {man.get('anchor_sha256')} "
                            f"!= frozen {black_sha256}")
    if man.get("opening_suite_sha256") != plan_entry.get("suite_sha256"):
        raise EvidenceError(f"{label}: suite hash {man.get('opening_suite_sha256')} != plan "
                            f"{plan_entry.get('suite_sha256')}")
    if plan_entry.get("time_control") is not None:
        if man.get("time_control") != plan_entry["time_control"]:
            raise EvidenceError(f"{label}: manifest time_control {man.get('time_control')} "
                                f"!= registered {plan_entry['time_control']}")
    if man.get("merged_sha256") != sha256_file(games_path):
        raise EvidenceError(f"{label}: merged_sha256 mismatch — committed games.jsonl differs "
                            f"from the manifest's recorded merge")

    # Game-record integrity + counts.
    seen = set()
    n_counted = 0
    n_engine_errors = 0
    records = []
    for ln, line in enumerate(open(games_path), 1):
        line = line.strip()
        if not line:
            continue
        try:
            g = json.loads(line)
        except ValueError as e:
            raise EvidenceError(f"{label}:{ln}: unparseable game record: {e}") from e
        if not g.get("moves") or not g.get("result"):
            raise EvidenceError(f"{label}:{ln}: incomplete game record")
        if g.get("result") not in ("1-0", "0-1", "1/2-1/2", "*"):
            raise EvidenceError(f"{label}:{ln}: unknown result {g.get('result')!r}")
        key = (g.get("_shard_id"), g.get("schedule_index"), g.get("replay_depth"))
        if key in seen:
            raise EvidenceError(f"{label}:{ln}: duplicate game record {key}")
        seen.add(key)
        records.append(g)
        if g.get("engine_error"):
            n_engine_errors += 1
        if g.get("counted"):
            n_counted += 1
    if man.get("n_counted") != n_counted:
        raise EvidenceError(f"{label}: manifest n_counted {man.get('n_counted')} != recomputed {n_counted}")
    if min_games and n_counted < min_games:
        raise EvidenceError(f"{label}: counted games {n_counted} < required {min_games}")
    # Legal-move replay. Identity hashes prove the bytes are the bytes the plan
    # registered; they cannot prove the bytes describe LEGAL GAMES, and the
    # estimator reads only `result`, so a flipped result token on an otherwise
    # untouched file would silently move the absolute rating. This replays every
    # counted record on a fresh rules oracle and fails closed on any
    # inconsistency. `replay=False` exists only for the identity-only regression
    # test; the hosted gate always replays.
    replay_report = None
    if replay:
        try:
            replay_report = verify_evidence_file(games_path, label,
                                                 openings_book=openings_book)
        except ReplayError as e:
            raise EvidenceError(f"{label}: replay verification failed: {e}") from e

    seating_report = None
    if seating is not None:
        seating_report = verify_seating(label, records, seating[0], seating[1],
                                        color_pair_field=color_pair_field)

    provenance_report = None
    merge_identity = None
    reconstructed = None
    if runs_root is not None:
        provenance_report = verify_provenance(label, man, games_path, runs_root)
        units = provenance_units(label, games_path, runs_root,
                                 man.get("provenance") or [])
        merge_identity = verify_merge_identity(label, man, provenance_report,
                                               runs_root, units)
        reconstructed = verify_reconstructed_merge(label, games_path, runs_root,
                                                   man.get("provenance") or [])

    sample = None
    if exact_games is not None:
        try:
            sample = validate_counted_sample(
                records, exact_games=exact_games,
                required_openings=int(required_openings),
                games_per_opening=int(games_per_opening),
                expected_openings=expected_openings,
            )
        except (SampleDesignError, TypeError, ValueError) as e:
            raise EvidenceError(f"{label}: reduced-sample validation failed: {e}") from e
    return {"label": label, "n_counted": n_counted,
            "n_engine_errors": n_engine_errors, "n_records": len(seen),
            "sample_design": sample, "replay": replay_report,
            "provenance": provenance_report, "merge_identity": merge_identity,
            "reconstructed_merge": reconstructed,
            "seating": seating_report}


def verify_all(plan_path: str, pool_path: str, replay: bool = True) -> dict:
    plan = load_json(plan_path)
    pool = load_json(pool_path)
    if plan.get("schema") != 1:
        raise EvidenceError("gate-plan schema must be 1")
    pool_by_key = {e.get("key"): e for e in pool.get("engines", [])}
    engine_sha = plan["engine_sha256"]
    expected_time_control = plan.get("time_control")
    exact_games = plan.get("exact_counted_games")
    # A plan that registers an exact counted sample already pins the required
    # size; the `min_games` default of 2000 would silently OVERRIDE a 240-game
    # registered design (every verified set would then be rejected) and a future
    # default change would silently lower the size requirement.
    min_games = (int(exact_games) if exact_games is not None
                 else int(plan.get("min_games", 2000)))
    required_openings = plan.get("required_openings")
    games_per_opening = plan.get("games_per_opening")
    report = {"engine_sha256": engine_sha, "batches": {}, "controls": {}}

    for batch, bp in plan["batches"].items():
        label = f"batch-{batch}"
        plan_entry = {"suite_sha256": bp["suite_sha256"]}
        # Seating needs the focus engine's name; a synthetic plan without one
        # (fixtures that isolate identity/hash rules) simply skips the audit.
        focus_engine = plan.get("focus")
        if expected_time_control is not None:
            plan_entry["time_control"] = expected_time_control
        expected_openings = None
        suite_book = None
        if bp.get("suite_path"):
            if sha256_file(bp["suite_path"]) != bp["suite_sha256"]:
                raise EvidenceError(f"{label}: committed opening suite bytes differ from the registered SHA-256")
        if bp.get("suite_path"):
            try:
                suite_book = {}
                with open(bp["suite_path"]) as suite_file:
                    for line in suite_file:
                        if line.strip() and not line.lstrip().startswith("#"):
                            name, _, rest = line.partition("|")
                            suite_book[name.strip()] = rest.strip().split()
            except OSError as e:
                raise EvidenceError(f"{label}: cannot read registered opening suite: {e}") from e
            expected_openings = list(suite_book)
        per_anchor = []
        for anchor_key in bp["anchors"]:
            if anchor_key not in pool_by_key:
                raise EvidenceError(f"{label}/{anchor_key}: not a frozen-pool anchor key")
            base = f"benches/evidence/batch{batch}/{anchor_key}"
            per_anchor.append(verify_merged_evidence(
                f"{label}/{anchor_key}", f"{base}/games.jsonl", f"{base}/manifest.json",
                plan_entry, engine_sha, pool_by_key[anchor_key]["sha256"], min_games,
                exact_games=int(exact_games) if exact_games is not None else None,
                required_openings=int(required_openings) if required_openings is not None else None,
                games_per_opening=int(games_per_opening) if games_per_opening is not None else None,
                expected_openings=expected_openings, openings_book=suite_book,
                replay=replay,
                runs_root=provenance_runs_root(f"{base}/games.jsonl"),
                seating=(focus_engine, anchor_key) if focus_engine else None))
        report["batches"][batch] = {"anchors": per_anchor}

    for name, cp in plan["controls"].items():
        games_path = cp["evidence"]
        manifest_path = os.path.join(os.path.dirname(games_path), "manifest.json")
        # Controls have no min-games gate here (their own thresholds live in the
        # estimator); require at least one counted game.
        plan_entry = {"suite_sha256": cp.get("suite_sha256")}
        control_seating = None
        if cp.get("names"):
            control_seating = (cp["names"][0], cp["names"][1])
        info = verify_merged_evidence(f"control/{name}", games_path, manifest_path,
                                      plan_entry, cp["white_sha256"], cp["black_sha256"],
                                      int(cp.get("min_counted", 1)), replay=replay,
                                      seating=control_seating,
                                      color_pair_field=name != "anchor_vs_anchor")
        report["controls"][name] = info
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--plan", default="benches/gate-plan.json")
    ap.add_argument("--pool", default="benches/anchor-pool.json")
    ap.add_argument(
        "--no-replay",
        action="store_true",
        help="identity-only mode: skip the legal-move replay audit. For the "
             "regression test that pins the pre-replay behaviour only; the "
             "hosted gate must never pass this flag.",
    )
    args = ap.parse_args()
    try:
        report = verify_all(args.plan, args.pool, replay=not args.no_replay)
    except EvidenceError as e:
        print(f"verify_evidence: FAIL — {e}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    print("verify_evidence: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
