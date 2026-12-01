#!/usr/bin/env python3
"""Adversarial and negative tests for scripts/cancel_stale_runs.py.

Run: python3 scripts/test_cancel_stale_runs.py   (no pytest required)

Pins the fail-closed state policy of the stale-run cancellation tool:

* scheduled-but-unstarted runs (``pending`` AND ``queued``) are cancelled —
  regression for the 2026-12-01 defect where the inline tool cancelled only
  ``queued`` and silently skipped ``pending`` runs with exit 0;
* ``in_progress``, ``requested``, ``waiting`` and unknown states hard-fail and
  never cancel;
* a ``completed`` run is an idempotent skip only when the marker's premise
  holds (cancelled, or a resolve-only no-op); completed real work is an error;
* head_sha drift and malformed markers hard-fail before anything is touched;
* the post-cancel job audit turns the cancel/start race into a loud incident.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOL = REPO_ROOT / "scripts" / "cancel_stale_runs.py"

PASS = 0
FAIL = 0


def check(condition: bool, message: str) -> None:
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"ok   {message}")
    else:
        FAIL += 1
        print(f"FAIL {message}")


def load_tool():
    spec = importlib.util.spec_from_file_location("cancel_stale_runs", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeClient:
    """Records calls; scripted per run_id."""

    def __init__(self, runs: dict, jobs: dict | None = None,
                 jobs_after_cancel: dict | None = None,
                 runs_after_cancel: dict | None = None) -> None:
        self.runs = runs
        self.jobs = jobs or {}
        self.jobs_after_cancel = jobs_after_cancel or {}
        self.runs_after_cancel = runs_after_cancel or {}
        self.cancelled = []
        self._cancel_count = {}

    def get_run(self, run_id: int) -> dict:
        if run_id in self._cancel_count and run_id in self.runs_after_cancel:
            return self.runs_after_cancel[run_id]
        return self.runs[run_id]

    def get_jobs(self, run_id: int) -> list:
        if run_id in self._cancel_count and run_id in self.jobs_after_cancel:
            return self.jobs_after_cancel[run_id]
        return self.jobs.get(run_id, [])

    def cancel_run(self, run_id: int) -> None:
        self.cancelled.append(run_id)
        self._cancel_count[run_id] = self._cancel_count.get(run_id, 0) + 1


SHA = "a" * 40


def entry(rid: int = 1) -> dict:
    return {"run_id": rid, "head_sha": SHA, "label": "superseded test entry"}


def test_state_policy() -> None:
    mod = load_tool()
    check(mod.plan_action("pending", None) == "cancel",
          "pending (scheduled, not started) is cancelled")
    check(mod.plan_action("queued", None) == "cancel",
          "queued (waiting for a runner) is cancelled")
    for status, why in (("in_progress", "a running campaign must not be touched"),
                        ("requested", "ambiguous pre-start state"),
                        ("waiting", "ambiguous pre-start state"),
                        ("", "empty/unknown status"),
                        ("frobnicating", "unknown status")):
        try:
            mod.plan_action(status, None)
            check(False, f"{status!r} hard-fails ({why})")
        except mod.CancelPolicyError:
            check(True, f"{status!r} hard-fails ({why})")
    check(mod.plan_action("completed", "cancelled") == "skip",
          "completed/cancelled is an idempotent skip")


def test_completed_premise() -> None:
    mod = load_tool()
    check(mod.completed_skip_is_premised("cancelled", ["resolve", "shard0"]),
          "a cancelled run is always a legitimate skip")
    check(mod.completed_skip_is_premised("success", []),
          "an empty no-op run (no jobs) is a legitimate skip")
    check(mod.completed_skip_is_premised("success", ["resolve"]),
          "a resolve-only no-op placeholder is a legitimate skip")
    check(not mod.completed_skip_is_premised("success", ["resolve", "confirmatory-A-x-shard0"]),
          "a completed run with shard jobs contradicts the marker premise")
    check(not mod.completed_skip_is_premised("failure", ["aggregate-and-commit-evidence"]),
          "a completed run with an evidence job contradicts the marker premise")
    check(not mod.completed_skip_is_premised("success", ["resolve", "aggregate-and-commit-evidence"]),
          "a completed aggregation run is never a silent skip")


def test_marker_validation() -> None:
    mod = load_tool()
    good = {"schema": 1, "runs": [entry()]}
    check(mod.validate_marker(good) == good["runs"], "a valid marker is accepted")
    for bad, why in (
        ({"schema": 2, "runs": [entry()]}, "wrong schema"),
        ({"schema": 1, "runs": []}, "empty runs"),
        ({"schema": 1}, "missing runs"),
        ({"schema": 1, "runs": [{"run_id": 1, "head_sha": SHA}]}, "missing label"),
        ({"schema": 1, "runs": [{"run_id": "1", "head_sha": SHA, "label": "x"}]},
         "non-integer run_id"),
        ({"schema": 1, "runs": [{"run_id": 0, "head_sha": SHA, "label": "x"}]},
         "zero run_id"),
        ({"schema": 1, "runs": [{"run_id": 1, "head_sha": "abc", "label": "x"}]},
         "truncated head_sha"),
        ({"schema": 1, "runs": [{"run_id": 1, "head_sha": "A" * 40, "label": "x"}]},
         "non-lowercase head_sha"),
        ({"schema": 1, "runs": [entry(), entry()]}, "duplicate run_id"),
    ):
        try:
            mod.validate_marker(bad)
            check(False, f"marker with {why} is refused")
        except mod.CancelPolicyError:
            check(True, f"marker with {why} is refused")


def test_process_cancels_unstarted() -> None:
    mod = load_tool()
    for status in ("pending", "queued"):
        client = FakeClient(
            runs={1: {"head_sha": SHA, "status": status, "conclusion": None}},
            runs_after_cancel={1: {"head_sha": SHA, "status": "completed",
                                   "conclusion": "cancelled"}},
            jobs_after_cancel={1: [{"id": 7, "name": "cancel-stale", "started_at": None}]},
        )
        logs = []
        rc = mod.process_marker([entry()], client, log=logs.append, sleep=lambda _: None)
        check(rc == 0 and client.cancelled == [1],
              f"a {status} run listed in the marker is actually cancelled")


def test_process_never_touches_running_or_ambiguous() -> None:
    mod = load_tool()
    for status in ("in_progress", "requested", "waiting", "bogus"):
        client = FakeClient(
            runs={1: {"head_sha": SHA, "status": status, "conclusion": None}},
        )
        try:
            mod.process_marker([entry()], client, log=lambda *_: None)
            check(False, f"process_marker hard-fails on status={status!r}")
        except mod.CancelPolicyError:
            check(client.cancelled == [],
                  f"process_marker hard-fails on status={status!r} without cancelling")


def test_process_drift_is_fatal_before_cancel() -> None:
    mod = load_tool()
    client = FakeClient(
        runs={1: {"head_sha": "b" * 40, "status": "queued", "conclusion": None}},
    )
    try:
        mod.process_marker([entry()], client, log=lambda *_: None)
        check(False, "head_sha drift hard-fails")
    except mod.CancelPolicyError as exc:
        check("drifted" in str(exc) and client.cancelled == [],
              "head_sha drift hard-fails before any cancel")


def test_process_completed_with_real_work_fails() -> None:
    mod = load_tool()
    client = FakeClient(
        runs={1: {"head_sha": SHA, "status": "completed", "conclusion": "success"}},
        jobs={1: [{"id": 1, "name": "resolve", "started_at": "t"},
                  {"id": 2, "name": "confirmatory-A-x-shard0", "started_at": "t"}]},
    )
    try:
        mod.process_marker([entry()], client, log=lambda *_: None)
        check(False, "a completed run with real work hard-fails")
    except mod.CancelPolicyError as exc:
        check("premise" in str(exc) and client.cancelled == [],
              "a completed run with real work hard-fails (marker premise false)")


def test_process_completed_idempotent_skip() -> None:
    mod = load_tool()
    for conclusion, names in (("cancelled", ["resolve", "shard0"]),
                              ("success", ["resolve"])):
        client = FakeClient(
            runs={1: {"head_sha": SHA, "status": "completed", "conclusion": conclusion}},
            jobs={1: [{"id": i, "name": n, "started_at": None}
                      for i, n in enumerate(names)]},
        )
        logs = []
        rc = mod.process_marker([entry()], client, log=logs.append)
        check(rc == 0 and client.cancelled == [],
              f"completed/{conclusion} ({names}) is an idempotent skip")


def test_post_cancel_job_audit_is_loud() -> None:
    mod = load_tool()
    client = FakeClient(
        runs={1: {"head_sha": SHA, "status": "queued", "conclusion": None}},
        runs_after_cancel={1: {"head_sha": SHA, "status": "completed",
                               "conclusion": "cancelled"}},
        jobs_after_cancel={1: [{"id": 9, "name": "resolve", "started_at": "2026-12-01T00:00:00Z"}]},
    )
    try:
        mod.process_marker([entry()], client, log=lambda *_: None, sleep=lambda _: None)
        check(False, "a cancel that raced a start is a loud incident")
    except mod.CancelPolicyError as exc:
        check("INCIDENT" in str(exc),
              "a cancel that raced a job start raises a loud INCIDENT error")


def test_noop_cancel_is_detected() -> None:
    mod = load_tool()
    client = FakeClient(
        runs={1: {"head_sha": SHA, "status": "pending", "conclusion": None}},
        runs_after_cancel={1: {"head_sha": SHA, "status": "pending", "conclusion": None}},
    )
    try:
        mod.process_marker([entry()], client, log=lambda *_: None, sleep=lambda _: None)
        check(False, "a cancel request that does not move the run fails closed")
    except mod.CancelPolicyError as exc:
        check("did not take effect" in str(exc),
              "a run still pending after a 'successful' cancel is a loud failure "
              "(the retained-queue no-op cancel regression)")


def test_dry_run_cancels_nothing() -> None:
    mod = load_tool()
    client = FakeClient(
        runs={1: {"head_sha": SHA, "status": "pending", "conclusion": None}},
    )
    logs = []
    rc = mod.process_marker([entry()], client, dry_run=True, log=logs.append)
    check(rc == 0 and client.cancelled == [],
          "--dry-run reports but never cancels")


def main() -> int:
    test_state_policy()
    test_completed_premise()
    test_marker_validation()
    test_process_cancels_unstarted()
    test_process_never_touches_running_or_ambiguous()
    test_process_drift_is_fatal_before_cancel()
    test_process_completed_with_real_work_fails()
    test_process_completed_idempotent_skip()
    test_post_cancel_job_audit_is_loud()
    test_noop_cancel_is_detected()
    test_dry_run_cancels_nothing()
    print(f"\n{PASS} passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
