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
import sys
from reduced_sample import SampleDesignError, validate_counted_sample
from replay_verify import ReplayError, verify_evidence_file


class EvidenceError(Exception):
    pass


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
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


def verify_merged_evidence(label: str, games_path: str, manifest_path: str,
                           plan_entry: dict, white_sha256: str, black_sha256: str,
                           min_games: int, exact_games: int | None = None,
                           required_openings: int | None = None,
                           games_per_opening: int | None = None,
                           expected_openings: list[str] | None = None,
                           replay: bool = True,
                           runs_root: str | None = None,
                           expected_anchor: str | None = None,
                           expected_batch: str | None = None) -> dict:
    if not os.path.exists(games_path):
        raise EvidenceError(f"{label}: missing {games_path}")
    if not os.path.exists(manifest_path):
        raise EvidenceError(f"{label}: missing {manifest_path}")
    man = load_json(manifest_path)

    # Manifest identity vs the label it stands in for. A manifest filed under
    # the wrong directory (a merge or copy mistake) can be internally
    # self-consistent and still not be THIS anchor's evidence; the recorded
    # identity must match the expected (anchor, batch) exactly. Fail closed on
    # a missing field too — silence is not identity.
    if expected_anchor is not None:
        if man.get("anchor") != expected_anchor:
            raise EvidenceError(
                f"{label}: manifest anchor {man.get('anchor')!r} != expected "
                f"{expected_anchor!r} — the manifest was filed under the wrong label")
        if expected_batch is not None and man.get("batch") != expected_batch:
            raise EvidenceError(
                f"{label}: manifest batch {man.get('batch')!r} != expected "
                f"{expected_batch!r} — the manifest was filed under the wrong batch")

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
            # A counted game is one that entered the statistics: it must be
            # decisive or a draw and it must be clean. An unfinished result
            # ("*") or an engine-error record standing in as counted is a
            # provenance contradiction — fail closed rather than let it move
            # the rating.
            if g.get("result") == "*":
                raise EvidenceError(
                    f"{label}:{ln}: counted record carries result '*' — an unfinished "
                    f"game can never enter the statistics")
            if g.get("engine_error"):
                raise EvidenceError(
                    f"{label}:{ln}: counted record carries engine_error — a failed "
                    f"game can never enter the statistics")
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
            replay_report = verify_evidence_file(games_path, label)
        except ReplayError as e:
            raise EvidenceError(f"{label}: replay verification failed: {e}") from e

    provenance_report = None
    if runs_root is not None:
        provenance_report = verify_provenance(label, man, games_path, runs_root)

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
            "provenance": provenance_report}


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
        if expected_time_control is not None:
            plan_entry["time_control"] = expected_time_control
        expected_openings = None
        if bp.get("suite_path"):
            if sha256_file(bp["suite_path"]) != bp["suite_sha256"]:
                raise EvidenceError(f"{label}: committed opening suite bytes differ from the registered SHA-256")
        if bp.get("suite_path"):
            try:
                with open(bp["suite_path"]) as suite_file:
                    expected_openings = [
                        line.partition("|")[0].strip()
                        for line in suite_file
                        if line.strip() and not line.lstrip().startswith("#")
                    ]
            except OSError as e:
                raise EvidenceError(f"{label}: cannot read registered opening suite: {e}") from e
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
                expected_openings=expected_openings, replay=replay,
                runs_root=provenance_runs_root(f"{base}/games.jsonl"),
                expected_anchor=anchor_key, expected_batch=batch))
        report["batches"][batch] = {"anchors": per_anchor}

    for name, cp in plan["controls"].items():
        games_path = cp["evidence"]
        manifest_path = os.path.join(os.path.dirname(games_path), "manifest.json")
        # Controls have no min-games gate here (their own thresholds live in the
        # estimator); require at least one counted game.
        plan_entry = {"suite_sha256": cp.get("suite_sha256")}
        info = verify_merged_evidence(f"control/{name}", games_path, manifest_path,
                                      plan_entry, cp["white_sha256"], cp["black_sha256"],
                                      int(cp.get("min_counted", 1)), replay=replay,
                                      expected_anchor=os.path.basename(
                                          os.path.dirname(os.path.abspath(games_path))),
                                      expected_batch="CTRL")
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
