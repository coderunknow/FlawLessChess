#!/usr/bin/env python3
"""Negative + positive tests for scripts/validate_evidence_request.py.

The evidence-bridge dispatch marker (benches/evidence-request.json) is the
fail-closed gate for hosted evidence collection: every field the bridge reads
must be present and well-formed BEFORE any artifact download happens. These
tests pin the committed marker as valid and feed adversarial markers to the
validator (the rev-15 incident — a request missing `run_id` — died as a silent
mid-loop KeyError on the runner; that class must be caught here first).
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

from validate_evidence_request import validate  # noqa: E402

POOL_KEYS = {"akimbo-0.1.1", "topple-0.1.1", "topple-0.2.1", "wowl-1.3.7",
             "wyldchess-1.1", "wyldchess-1.2", "weiss-1.2", "leorik-2.5",
             "akimbo-0.5.0", "stockfish-5", "stockfish-8"}


def base_entry() -> dict:
    return {
        "run_id": 46573997411,
        "purpose": "confirmatory",
        "batch": "A",
        "anchor_id": "akimbo-0.1.1",
        "white_engine": "flawless",
        "black_engine": "akimbo-0.1.1",
        "engine_sha256": "b" * 64,
        "opening_suite_sha256": "2" * 64,
        "tc_moves": 40,
        "tc_seconds": 900.0,
        "shard_count": 60,
        "shard_indices": [5, 11],
        "evidence_out": "benches/evidence/confirmatory/batchA/akimbo-0.1.1/run-46573997411",
    }


def base_request(entries: list[dict] | None = None) -> dict:
    return {
        "schema": 1,
        "revision": 17,
        "description": "test",
        "runs": [base_entry()] if entries is None else entries,
    }


class TestEvidenceRequestValidator(unittest.TestCase):
    def assert_valid(self, req: dict) -> None:
        problems = validate(req, POOL_KEYS)
        self.assertEqual(problems, [], f"expected valid, got: {problems}")

    def assert_invalid(self, req: dict, needle: str) -> None:
        problems = validate(req, POOL_KEYS)
        self.assertTrue(problems, "expected problems, got none")
        joined = " | ".join(problems)
        self.assertIn(needle, joined, f"problems missing {needle!r}: {joined}")

    # --- the committed marker itself must stay valid -------------------
    def test_committed_marker_is_valid(self) -> None:
        req = json.load(open(REPO / "benches" / "evidence-request.json"))
        pool = json.load(open(REPO / "benches" / "anchor-pool.json"))
        pool_keys = {e["key"] for e in pool["engines"]}
        problems = validate(req, pool_keys)
        self.assertEqual(problems, [], f"committed marker invalid: {problems}")

    # --- positive ------------------------------------------------------
    def test_valid_full_request(self) -> None:
        self.assert_valid(base_request())

    def test_valid_empty_runs(self) -> None:
        self.assert_valid(base_request(entries=[]))

    def test_valid_legacy_evidence_purpose_layout(self) -> None:
        ent = base_entry()
        del ent["evidence_out"]
        ent["evidence_purpose"] = "screening"
        self.assert_valid(base_request(entries=[ent]))

    # --- adversarial: the rev-15 incident class ------------------------
    def test_missing_run_id(self) -> None:
        ent = base_entry()
        del ent["run_id"]
        self.assert_invalid(base_request(entries=[ent]), "missing required keys ['run_id']")

    def test_each_required_key_is_required(self) -> None:
        for key in ("run_id", "purpose", "batch", "anchor_id", "white_engine",
                    "black_engine", "engine_sha256", "opening_suite_sha256",
                    "tc_moves", "tc_seconds", "shard_indices"):
            ent = base_entry()
            del ent[key]
            self.assert_invalid(base_request(entries=[ent]), key)

    # --- field-level adversarial cases ----------------------------------
    def test_bad_schema(self) -> None:
        req = base_request()
        req["schema"] = 2
        self.assert_invalid(req, "schema must be 1")

    def test_negative_revision(self) -> None:
        req = base_request()
        req["revision"] = -3
        self.assert_invalid(req, "revision must be a positive int")

    def test_bool_revision(self) -> None:
        req = base_request()
        req["revision"] = True
        self.assert_invalid(req, "revision must be a positive int")

    def test_runs_not_a_list(self) -> None:
        req = base_request()
        req["runs"] = {"run_id": 1}
        self.assert_invalid(req, "runs must be a list")

    def test_entry_not_an_object(self) -> None:
        self.assert_invalid(base_request(entries=["nope"]), "entry must be an object")

    def test_bad_purpose(self) -> None:
        ent = base_entry()
        ent["purpose"] = "confirmatory-typo"
        self.assert_invalid(base_request(entries=[ent]), "bad purpose")

    def test_bad_batch(self) -> None:
        ent = base_entry()
        ent["batch"] = "C"
        self.assert_invalid(base_request(entries=[ent]), "bad batch")

    def test_bad_anchor_characters(self) -> None:
        ent = base_entry()
        ent["anchor_id"] = "../escape"
        self.assert_invalid(base_request(entries=[ent]), "bad anchor_id")

    def test_engine_slot_not_in_pool(self) -> None:
        ent = base_entry()
        ent["black_engine"] = "made-up-anchor"
        self.assert_invalid(base_request(entries=[ent]), "black_engine")

    def test_uppercase_engine_hash_rejected(self) -> None:
        ent = base_entry()
        ent["engine_sha256"] = "B" * 64
        self.assert_invalid(base_request(entries=[ent]), "engine_sha256")

    def test_short_suite_hash_rejected(self) -> None:
        ent = base_entry()
        ent["opening_suite_sha256"] = "abcd"
        self.assert_invalid(base_request(entries=[ent]), "opening_suite_sha256")

    def test_zero_tc_moves(self) -> None:
        ent = base_entry()
        ent["tc_moves"] = 0
        self.assert_invalid(base_request(entries=[ent]), "tc_moves")

    def test_negative_tc_seconds(self) -> None:
        ent = base_request()
        ent["runs"][0]["tc_seconds"] = -900.0
        self.assert_invalid(base_request(entries=ent["runs"]), "tc_seconds")

    def test_unsorted_shard_indices(self) -> None:
        ent = base_entry()
        ent["shard_indices"] = [11, 5]
        self.assert_invalid(base_request(entries=[ent]), "unique and sorted")

    def test_duplicate_shard_indices(self) -> None:
        ent = base_entry()
        ent["shard_indices"] = [5, 5]
        self.assert_invalid(base_request(entries=[ent]), "unique and sorted")

    def test_shard_index_out_of_range(self) -> None:
        ent = base_entry()
        ent["shard_indices"] = [5, 60]
        self.assert_invalid(base_request(entries=[ent]), "out of range")

    def test_negative_shard_count(self) -> None:
        ent = base_entry()
        ent["shard_count"] = -1
        self.assert_invalid(base_request(entries=[ent]), "shard_count")

    def test_evidence_out_escapes_evidence_tree(self) -> None:
        ent = base_entry()
        ent["evidence_out"] = "src/engine/evidence"
        self.assert_invalid(base_request(entries=[ent]), "benches/evidence/")

    def test_evidence_out_rejects_traversal_under_the_prefix(self) -> None:
        # Review fix (evidence-bridge.yml L236-237): this value starts with the evidence prefix
        # yet resolves to .github/workflows. The old prefix-only check accepted it.
        for bad in [
            "benches/evidence/../../.github/workflows",
            "benches/evidence/../../../etc",
            "benches/evidence/./x",
            "benches/evidence//x",
            "benches/evidence/x/",
            "benches\\evidence\\x",
            "/benches/evidence/x",
        ]:
            ent = base_entry()
            ent["evidence_out"] = bad
            self.assert_invalid(base_request(entries=[ent]), "benches/evidence/")

    def test_evidence_out_accepts_a_contained_path(self) -> None:
        import validate_evidence_request as v

        self.assertTrue(v.evidence_out_is_contained("benches/evidence/confirmatory/x/run-1"))
        self.assertFalse(v.evidence_out_is_contained("benches/evidence/../../.github/workflows"))

    def test_neither_evidence_out_nor_purpose(self) -> None:
        ent = base_entry()
        del ent["evidence_out"]
        self.assert_invalid(base_request(entries=[ent]), "evidence_out or evidence_purpose")

    def test_duplicate_run_ids(self) -> None:
        self.assert_invalid(base_request(entries=[base_entry(), base_entry()]),
                            "duplicate run_id")

    def test_bool_shard_index_rejected(self) -> None:
        ent = base_entry()
        ent["shard_indices"] = [5, True]
        self.assert_invalid(base_request(entries=[ent]), "non-empty list of ints")


if __name__ == "__main__":
    unittest.main(verbosity=1)
