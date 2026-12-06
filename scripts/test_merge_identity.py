#!/usr/bin/env python3
"""Regression checks for the canonical-merge integrity audit (AUDIT-1).

Three properties a canonical batch must satisfy that were previously unchecked:

1. **Schedule identity** — the runs named by `provenance` must own disjoint
   schedule blocks that cover `0..n-1` exactly once, and every counted record
   must sit inside a shard the producing run claims. Before this, a canonical
   `games.jsonl` whose records were re-labelled (or whose units were permuted,
   duplicated, or short by a whole shard) still passed every check, because each
   digest only proves a file was not edited *after* it was written.
2. **Shard identity** — `n_shards` must equal the number of distinct shard ids,
   and no shard may be claimed by two runs. A merged set that replayed one shard
   artifact into two schedule slots used to satisfy both the per-run digests and
   the per-run counted totals.
3. **Single measured environment** — the committed canonical evidence mixes
   shards from up to seven CPU models inside one set while carrying exactly one
   frozen calibration record. Out-of-family hardware may play counted games only
   when the canonical manifest documents the unit (`hardware_out_of_family_units`);
   an undocumented unit fails closed.

The suite builds synthetic canonical + run directories, tampers with each
property, and asserts the verifier refuses. It also pins the committed-evidence
behaviour: the derivation tool must be idempotent and the real repository's
canonical sets must stay verifiable.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from verify_evidence import (  # noqa: E402
    ANCHOR_POOL_CALIBRATION_FAMILY,
    EvidenceError,
    sha256_file,
    shard_block,
    sha256_file,
    verify_merge_identity,
    verify_provenance,
)

CHECKS = 0
FAILS = []


def check(condition, message):
    global CHECKS
    CHECKS += 1
    if not condition:
        FAILS.append(message)
        print(f"FAIL: {message}")


def expect_error(fn, message, needle=None):
    try:
        fn()
    except EvidenceError as exc:
        if needle is not None:
            check(needle in str(exc), f"{message}: unexpected reason {exc}")
        else:
            check(True, message)
        return
    check(False, f"{message}: verifier accepted it")


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True)
        fh.write("\n")


def write_games(path, records):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for record in records:
            fh.write(json.dumps(record, sort_keys=True) + "\n")


FAMILY_MODEL = "AMD EPYC 9V74 80-Core Processor"
OUT_OF_FAMILY_MODEL = "Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz"
assert FAMILY_MODEL in ANCHOR_POOL_CALIBRATION_FAMILY
assert OUT_OF_FAMILY_MODEL not in ANCHOR_POOL_CALIBRATION_FAMILY


def build_canonical(root, games_per_shard=4, units=((0, 1), (2, 3), (4, 5)),
                    anchor="topple-0.1.1", batch="A", engine="e" * 64,
                    unit_models=None):
    """Build a canonical batch + its run directories under `root`.

    Shards are `games_per_shard` games wide; each entry in `units` is the tuple
    of shard indices one run produced.
    """
    evidence = os.path.join(root, "benches", "evidence")
    canonical_dir = os.path.join(evidence, f"batch{batch}", anchor)
    runs_root = os.path.join(evidence, "confirmatory", f"batch{batch}", anchor)
    total_shards = sum(len(u) for u in units)
    expected = total_shards * games_per_shard
    provenance = []
    all_records = []
    unit_models = unit_models or {}
    for unit_index, shards in enumerate(units):
        run = f"run-{1000 + unit_index}"
        records = []
        for shard in shards:
            start, width = shard_block(f"confirmatory-{batch}-{anchor}-{shard}",
                                       games_per_shard)
            for offset in range(width):
                records.append({"schedule_index": start + offset, "counted": True,
                                "result": "1/2-1/2", "moves": ["e2e4"],
                                "replay_depth": 0})
        run_dir = os.path.join(runs_root, run)
        write_games(os.path.join(run_dir, "games.jsonl"), records)
        write_json(os.path.join(run_dir, "manifest.json"), {
            "batch": batch, "anchor": anchor, "engine_sha256": engine,
            "opening_suite_sha256": "s" * 64,
            "time_control": {"mode": "clock", "period_moves": 40,
                             "period_seconds": 900.0},
            "n_attempts": len(records), "n_counted": len(records),
            "shard_ids": sorted(f"confirmatory-{batch}-{anchor}-{s}" for s in shards),
            "n_shards": len(shards),
            "hardware_cpu_model": unit_models.get(run, [FAMILY_MODEL]),
        })
        provenance.append({
            "run": run, "n_counted": len(records),
            "run_games_sha256": sha256_file(os.path.join(run_dir, "games.jsonl")),
        })
        all_records.extend(records)
    write_games(os.path.join(canonical_dir, "games.jsonl"),
                sorted(all_records, key=lambda r: r["schedule_index"]))
    man = {
        "batch": batch, "anchor": anchor, "engine_sha256": engine,
        "opening_suite_sha256": "s" * 64,
        "n_counted": expected, "provenance": provenance,
        "schedule": {"expected_games": expected,
                     "games_per_shard": games_per_shard,
                     "shards_declared": total_shards,
                     "n_counted": expected},
        "hardware_out_of_family_units": [],
    }
    write_json(os.path.join(canonical_dir, "manifest.json"), man)
    games_path = os.path.join(canonical_dir, "games.jsonl")
    return games_path, runs_root, man


def audit(games_path, runs_root, man):
    label = "audit"
    provenance_report = verify_provenance(label, man, games_path, runs_root)
    from verify_evidence import provenance_units
    units = provenance_units(label, games_path, runs_root, man["provenance"])
    return verify_merge_identity(label, man, provenance_report, runs_root, units)


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="merge-identity-")
    try:
        # 1. Happy path: three runs owning shards {0,1}, {2,3}, {4,5} of 4 games each.
        games_path, runs_root, man = build_canonical(tmp)
        report = audit(games_path, runs_root, man)
        check(len(report["schedule_blocks"]) == 3, "three units reported")
        check(report["shard_identity"]["distinct_shards"] == 6,
              "six distinct shards reported")
        check(report["hardware"]["documented_out_of_family"] == [],
              "no out-of-family units documented in the clean fixture")

        # 2. Recovery runs own NON-contiguous shards (run 46573997411 is {5, 11}).
        #    Positional-block ownership would reject the committed evidence; the
        #    shard-based contract must accept it.
        tmp2 = tempfile.mkdtemp(prefix="merge-recovery-")
        games_path, runs_root, man = build_canonical(
            tmp2, units=((0, 2), (1,)))
        report = audit(games_path, runs_root, man)
        check(report["schedule_blocks"][0]["shards"] ==
              ["confirmatory-A-topple-0.1.1-0", "confirmatory-A-topple-0.1.1-2"],
              "recovery unit keeps its non-contiguous shard set")
        shutil.rmtree(tmp2, ignore_errors=True)

        # 3. A counted record OUTSIDE the shards its run claims.
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-outside-")
        games_path, runs_root, man = build_canonical(tmp)
        bad = json.loads(json.dumps(man))
        run_dir = os.path.join(runs_root, "run-1000")
        records = [json.loads(l) for l in open(os.path.join(run_dir, "games.jsonl"))]
        records[0]["schedule_index"] = 8          # shard 2, not claimed by run-1000
        write_games(os.path.join(run_dir, "games.jsonl"), records)
        # keep provenance honest so ONLY the ownership guard can fire
        bad["provenance"][0]["run_games_sha256"] = sha256_file(
            os.path.join(run_dir, "games.jsonl"))
        expect_error(lambda: audit(games_path, runs_root, bad),
                     "record outside the run's claimed shards is rejected",
                     needle="do not cover")

        # 4. One run claims the same shard twice (a re-run artifact reused
        #    instead of a fresh shard). Provenance stays byte-honest because the
        #    run's own files are unchanged; only its manifest repeats a shard id.
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-dup-shard-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        run_man_path = os.path.join(runs_root, "run-1000", "manifest.json")
        run_man = json.load(open(run_man_path))
        # Same shard recorded twice (a re-used shard artifact): declared shard
        # count rises to 3, so the contract must be restated at 3 x 4 = 12 for
        # the arithmetic to be exact and only the duplicate to be wrong. The
        # canonical file still holds 8 games, so the count guard would fire
        # FIRST — assert that instead of pretending the case is isolated.
        run_man["shard_ids"] = ["confirmatory-A-topple-0.1.1-0",
                                "confirmatory-A-topple-0.1.1-0"]
        run_man["n_shards"] = 2
        write_json(run_man_path, run_man)
        expect_error(lambda: audit(games_path, runs_root, man),
                     "a duplicated shard artifact is rejected",
                     needle="shards")

        # 5. n_shards inconsistent with the recorded shard ids.
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-nshards-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        run_man_path = os.path.join(runs_root, "run-1000", "manifest.json")
        run_man = json.load(open(run_man_path))
        run_man["n_shards"] = 2                    # claims two, names one
        write_json(run_man_path, run_man)
        expect_error(lambda: audit(games_path, runs_root, man),
                     "n_shards disagreeing with the recorded shard ids is rejected",
                     needle="shards")

        # 6. A whole shard's records missing (the exact 'shard silently skipped'
        #    failure mode).
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-missing-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,), (2,)))
        run_games = os.path.join(runs_root, "run-1002", "games.jsonl")
        kept = [json.loads(l) for l in open(run_games)][:-1]   # 3 of 4 games
        write_games(run_games, kept)
        run_man_path = os.path.join(runs_root, "run-1002", "manifest.json")
        run_man = json.load(open(run_man_path))
        run_man["n_counted"] = 3
        run_man["n_attempts"] = 3
        write_json(run_man_path, run_man)
        bad = json.loads(json.dumps(man))
        bad["provenance"][2]["n_counted"] = 3
        bad["provenance"][2]["run_games_sha256"] = sha256_file(run_games)
        bad["n_counted"] = 11
        # contract restated so the arithmetic is exact (12 would not divide by a
        # short unit); the missing schedule index still has to be caught.
        bad["schedule"] = {"expected_games": 12, "games_per_shard": 4,
                           "shards_declared": 3, "n_counted": 12}
        expect_error(lambda: audit(games_path, runs_root, bad),
                     "a run short of its own shard block is rejected",
                     needle="schedule contract covers")

        # 7. Undocumented out-of-family hardware.
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-hw-")
        games_path, runs_root, man = build_canonical(
            tmp, units=((0,), (1,)),
            unit_models={"run-1001": [OUT_OF_FAMILY_MODEL]})
        expect_error(lambda: audit(games_path, runs_root, man),
                     "undocumented out-of-family hardware is rejected",
                     needle="out-of-family hardware")

        # 8. The same set passes once the deviation is documented.
        man["hardware_out_of_family_units"] = ["run-1001"]
        report = audit(games_path, runs_root, man)
        check(report["hardware"]["documented_out_of_family"] == ["run-1001"],
              "documented deviation is accepted and reported")
        flagged = [u for u in report["hardware"]["units"]
                   if u["run"] == "run-1001"][0]
        check(flagged["out_of_family"] == [OUT_OF_FAMILY_MODEL],
              "the flagged model is reported, not silently dropped")

        # 9. The documented list may not name a run that is not in provenance.
        man["hardware_out_of_family_units"] = ["run-1001", "run-9999"]
        expect_error(lambda: audit(games_path, runs_root, man),
                     "documenting a non-provenance run is rejected",
                     needle="not in the provenance")

        # 10. A missing schedule contract fails closed (no silent pass).
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-noschedule-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        man.pop("schedule")
        expect_error(lambda: audit(games_path, runs_root, man),
                     "a manifest without a schedule contract is rejected",
                     needle="no usable schedule contract")

        # 11. No unit evidence is reported as unavailable, never as a pass.
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        report = verify_merge_identity("audit", man, None, None, None)
        check(report["unavailable"] == ["schedule_blocks", "shard_identity", "hardware"],
              "missing unit evidence is reported as unavailable")
        check(report["schedule_blocks"] is None,
              "missing unit evidence never yields a fabricated schedule report")

        # 12. shard_block refuses a shard id with no numeric index.
        expect_error(lambda: shard_block("confirmatory-A-x", 4),
                     "a shard id without a numeric index is rejected",
                     needle="numeric shard index")

        # 13. Duplicate counted schedule_index values within one run must fail
        #     verification before any set conversion (review 2026-12-02): each
        #     scheduled game is recorded exactly once.
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-dup-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        run_games = os.path.join(runs_root, "run-1000", "games.jsonl")
        rows = [json.loads(line) for line in open(run_games, encoding="utf-8")
                if line.strip()]
        rows.append(dict(rows[0]))  # the same schedule_index recorded twice
        write_games(run_games, rows)
        from verify_evidence import provenance_units
        expect_error(lambda: provenance_units("audit", games_path, runs_root,
                                              man["provenance"]),
                     "a duplicate counted schedule_index in one run is rejected",
                     needle="duplicate counted schedule_index")

        # 14. derive --write only ADDS missing audit fields. A committed field
        #     disagreeing with the derived value is a conflict: reported and
        #     the manifest is left unchanged (review 2026-12-02).
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-write-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        man_path = os.path.join(os.path.dirname(games_path), "manifest.json")
        from derive_canonical_environment import check_or_write, derive as derive_fn
        man.update(derive_fn("fixture", man, games_path))
        write_json(man_path, man)
        check(check_or_write([man_path], write=True) == 0,
              "a manifest whose audit fields are present and equal derives clean")
        man = json.load(open(man_path, encoding="utf-8"))
        man.pop("hardware_family")
        write_json(man_path, man)
        check(check_or_write([man_path], write=True) == 0 and
              "hardware_family" in json.load(open(man_path, encoding="utf-8")),
              "--write adds missing audit fields")
        man = json.load(open(man_path, encoding="utf-8"))
        man["schedule"]["expected_games"] = 999  # disagree with the derived value
        write_json(man_path, man)
        before_bytes = open(man_path, "rb").read()
        check(check_or_write([man_path], write=True) == 1,
              "a committed field disagreeing with the derived value is a conflict")
        check(open(man_path, "rb").read() == before_bytes,
              "on conflict the manifest is left unchanged, never overwritten")

        # 15. The canonical games must BE the deterministic merge of the named
        #     runs: the byte digests prove only self-consistency (review
        #     2026-12-02). Changed, missing and additional canonical records
        #     are rejected; unchanged canonical evidence passes.
        from verify_evidence import verify_reconstructed_merge
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-recon-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        rep = verify_reconstructed_merge("audit", games_path, runs_root,
                                         man["provenance"])
        check(rep["records_compared"] == 8,
              "unchanged canonical evidence passes the re-merge comparison")
        rows = [json.loads(line) for line in open(games_path, encoding="utf-8")
                if line.strip()]
        write_games(games_path, [dict(rows[0], result="1-0")] + rows[1:])
        expect_error(lambda: verify_reconstructed_merge("audit", games_path,
                                                        runs_root, man["provenance"]),
                     "a CHANGED canonical record is rejected against the re-merge",
                     needle="differs from the deterministic merge")
        write_games(games_path, rows[:-1])
        expect_error(lambda: verify_reconstructed_merge("audit", games_path,
                                                        runs_root, man["provenance"]),
                     "a MISSING canonical record is rejected",
                     needle="deterministic merge of its provenance runs")
        write_games(games_path, rows + [dict(rows[0], schedule_index=999)])
        expect_error(lambda: verify_reconstructed_merge("audit", games_path,
                                                        runs_root, man["provenance"]),
                     "an ADDITIONAL canonical record is rejected",
                     needle="deterministic merge of its provenance runs")

        # 16. A PRODUCER-shaped manifest (merge_batch_runs output: schedule with
        #     the merge-only facts n_counted/opening_clusters/slots_per_opening,
        #     units WITHOUT schedule_indices, no hardware_provenance) must NOT
        #     be classified as conflicting evidence: schema additions are
        #     additions, and only a contradicting shared fact conflicts
        #     (review 2026-12-05). --write adds the missing audit facts,
        #     keeps the producer-only ones, and stays idempotent.
        shutil.rmtree(tmp, ignore_errors=True)
        tmp = tempfile.mkdtemp(prefix="merge-producer-")
        games_path, runs_root, man = build_canonical(tmp, units=((0,), (1,)))
        man_path = os.path.join(os.path.dirname(games_path), "manifest.json")
        full = derive_fn("fixture", man, games_path)
        producer = dict(man)
        producer["schedule"] = dict(full["schedule"],
                                    n_counted=man["n_counted"],
                                    opening_clusters=2, slots_per_opening=4)
        producer["units"] = [
            {k: v for k, v in row.items() if k != "schedule_indices"}
            for row in full["units"]
        ]
        producer["hardware_cpu_models"] = full["hardware_cpu_models"]
        producer["hardware_out_of_family_units"] = full["hardware_out_of_family_units"]
        producer["hardware_family"] = full["hardware_family"]
        write_json(man_path, producer)
        check(check_or_write([man_path], write=True) == 0,
              "a producer-shaped manifest derives without conflict "
              "(pre-fix: whole-object comparison reported CONFLICT)")
        after = json.load(open(man_path, encoding="utf-8"))
        check(all("schedule_indices" in u for u in after["units"]),
              "--write adds the derived schedule_indices to producer units")
        check(after["schedule"].get("n_counted") == man["n_counted"] and
              after["schedule"].get("opening_clusters") == 2,
              "--write keeps producer-only schedule facts")
        check("hardware_provenance" in after,
              "--write adds the derived hardware_provenance block")
        before_bytes = open(man_path, "rb").read()
        check(check_or_write([man_path], write=True) == 0 and
              open(man_path, "rb").read() == before_bytes,
              "the derivation is idempotent on a producer-shaped manifest")
        # A contradicting shared fact still conflicts, on a producer shape too.
        after["schedule"]["expected_games"] = 999
        write_json(man_path, after)
        before_bytes = open(man_path, "rb").read()
        check(check_or_write([man_path], write=True) == 1 and
              open(man_path, "rb").read() == before_bytes,
              "a contradicting shared fact conflicts even on a producer shape")
        # A units row that cannot be aligned (run lineage disagrees) conflicts.
        after = json.load(open(man_path, encoding="utf-8"))
        after["schedule"]["expected_games"] = full["schedule"]["expected_games"]
        after["units"][0]["run"] = "run-9999"
        write_json(man_path, after)
        check(check_or_write([man_path], write=True) == 1,
              "a units run-lineage disagreement is a conflict")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    # 13. The repository's committed canonical evidence stays verifiable, and the
    #     derivation tool is idempotent (no drift after --write).
    derive = subprocess.run([sys.executable, os.path.join(HERE,
                                                          "derive_canonical_environment.py")],
                            capture_output=True, text=True, cwd=ROOT)
    check(derive.returncode == 0,
          f"committed canonical evidence derives cleanly: {derive.stderr[-400:]}")
    canonical = sorted(glob.glob(os.path.join(ROOT, "benches", "evidence",
                                              "batch*", "*", "manifest.json")))
    check(len(canonical) >= 7, f"expected the committed canonical sets, got {len(canonical)}")
    for path in canonical:
        man = json.load(open(path))
        label = path.split("evidence/", 1)[-1]
        games_path = os.path.join(os.path.dirname(path), "games.jsonl")
        runs_root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(path))),
                                 "confirmatory",
                                 os.path.basename(os.path.dirname(os.path.dirname(path))),
                                 os.path.basename(os.path.dirname(path)))
        report = audit(games_path, runs_root, man)
        check(report["shard_identity"]["distinct_shards"] == 60,
              f"{label}: committed set reports 60 distinct shards")
        check(all(block["n"] > 0 for block in report["schedule_blocks"]),
              f"{label}: every committed unit carries counted records")

    print(f"\nmerge-identity audit checks: {CHECKS} run, {len(FAILS)} failed")
    if FAILS:
        for message in FAILS:
            print(f"  FAILED: {message}")
        return 1
    print("all merge-identity audit checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
