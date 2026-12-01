#!/usr/bin/env python3
"""Regression tests for the runner-calibration evidence contract."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from calibration_contract import (
    CalibrationError,
    REQUIRED_FIELDS,
    load_calibration_record,
    validate_calibration_record,
)


ROOT = Path(__file__).resolve().parents[1]
CALIBRATION_PATH = ROOT / "benches" / "rating-calibration-record.json"


class CalibrationContractTests(unittest.TestCase):
    def setUp(self):
        with CALIBRATION_PATH.open() as handle:
            self.record = json.load(handle)

    def test_registered_record_is_valid(self):
        self.assertEqual(
            load_calibration_record(str(CALIBRATION_PATH), "test"),
            self.record,
        )

    def test_missing_required_fields_are_rejected(self):
        for field in REQUIRED_FIELDS:
            with self.subTest(field=field):
                record = copy.deepcopy(self.record)
                del record[field]
                with self.assertRaises(CalibrationError):
                    validate_calibration_record(record, "test")

    def test_wrong_registered_method_or_reference_is_rejected(self):
        for field, value in (
            ("method", "unregistered benchmark"),
            ("ref_nodes", 1),
            ("ref_ms", 1),
        ):
            with self.subTest(field=field):
                record = copy.deepcopy(self.record)
                record[field] = value
                with self.assertRaises(CalibrationError):
                    validate_calibration_record(record, "test")

    def test_inconsistent_runner_measurements_are_rejected(self):
        invalid_values = (
            ("runner_runs_ms", []),
            ("runner_runs_ms", [0]),
            ("runner_median_ms", 1),
            ("factor_k", 1),
            ("equivalent_tc_minutes_per_40_moves", 1),
            ("source", "  "),
        )
        for field, value in invalid_values:
            with self.subTest(field=field):
                record = copy.deepcopy(self.record)
                record[field] = value
                with self.assertRaises(CalibrationError):
                    validate_calibration_record(record, "test")

    def test_unreadable_or_malformed_record_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "calibration.json"
            with self.assertRaises(CalibrationError):
                load_calibration_record(str(path), "test")
            path.write_text("{", encoding="utf-8")
            with self.assertRaises(CalibrationError):
                load_calibration_record(str(path), "test")


if __name__ == "__main__":
    unittest.main()
